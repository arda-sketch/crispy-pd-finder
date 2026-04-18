from __future__ import annotations

import importlib.util
import os
import signal
import shutil
from concurrent.futures import FIRST_COMPLETED, ProcessPoolExecutor, wait
from contextlib import contextmanager
from dataclasses import asdict
from pathlib import Path
from time import monotonic
from typing import Callable

from .classify import categories_from_groups, resolve_uz
from .detect import detect_entities, summarize_confirmed_by_group
from .extract import extract_file
from .models import DEFAULT_INCLUDE_EXTS, FileScanResult, ScanConfig
from .writer import write_result_csv


class PreflightError(RuntimeError):
    pass


ProgressCallback = Callable[[str], None]


@contextmanager
def _time_limit(seconds: int):
    if seconds <= 0:
        yield
        return

    def _handle_timeout(signum, frame):  # type: ignore[no-untyped-def]
        raise TimeoutError(f"File processing exceeded {seconds}s")

    old_handler = signal.getsignal(signal.SIGALRM)
    signal.signal(signal.SIGALRM, _handle_timeout)
    signal.setitimer(signal.ITIMER_REAL, float(seconds))
    try:
        yield
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0.0)
        signal.signal(signal.SIGALRM, old_handler)


def parse_include_exts(raw: str | None) -> set[str]:
    if not raw:
        return set(DEFAULT_INCLUDE_EXTS)
    values = {
        item.strip().lower().lstrip(".")
        for item in raw.split(",")
        if item.strip()
    }
    return values or set(DEFAULT_INCLUDE_EXTS)


def ensure_runtime_dependencies(include_exts: set[str]) -> None:
    missing: list[str] = []

    for binary in ("tesseract", "ffmpeg"):
        if shutil.which(binary) is None:
            missing.append(f"binary:{binary}")

    def need_module(module_name: str) -> None:
        if importlib.util.find_spec(module_name) is None:
            missing.append(f"python:{module_name}")

    if include_exts & {"html", "htm", "php"}:
        need_module("bs4")
    if include_exts & {"docx"}:
        need_module("docx")
    if include_exts & {"rtf"}:
        need_module("striprtf")
    if include_exts & {"pdf"}:
        need_module("fitz")
    if include_exts & {"csv", "json", "txt", "doc"}:
        pass
    if include_exts & {"xls", "xlsx"}:
        need_module("pandas")
        need_module("openpyxl")
        if "xls" in include_exts:
            need_module("xlrd")
    if include_exts & {"parquet"}:
        need_module("pyarrow")
    if include_exts & {"tif", "tiff", "jpg", "jpeg", "png", "gif", "pdf", "mp4"}:
        need_module("PIL")
        need_module("pytesseract")
    if include_exts & {"pdf", "mp4", "txt", "doc", "docx", "rtf", "html", "htm", "php", "csv", "json", "xls", "xlsx", "parquet"}:
        need_module("chardet")
    if include_exts:
        need_module("natasha")

    if missing:
        details = ", ".join(sorted(missing))
        raise PreflightError(
            "Preflight failed. Install missing runtime dependencies first: " + details
        )


def discover_files(root: Path, include_exts: set[str]) -> list[Path]:
    files: list[Path] = []
    for current_root, _, names in os.walk(root):
        base = Path(current_root)
        for name in names:
            path = base / name
            ext = path.suffix.lower().lstrip(".")
            if ext in include_exts:
                files.append(path)
    files.sort()
    return files


def _scan_single_file(path_str: str, config_dict: dict) -> dict:
    path = Path(path_str)
    root = Path(config_dict["root"])
    include_exts = set(config_dict["include_exts"])

    config = ScanConfig(
        root=root,
        out_dir=Path(config_dict["out_dir"]),
        workers=int(config_dict["workers"]),
        context_lines=int(config_dict["context_lines"]),
        structured_context=int(config_dict["structured_context"]),
        max_pdf_ocr_pages=int(config_dict["max_pdf_ocr_pages"]),
        ocr_lang=str(config_dict["ocr_lang"]),
        include_exts=include_exts,
        progress_interval_sec=int(config_dict.get("progress_interval_sec", 5)),
        show_slowest=int(config_dict.get("show_slowest", 3)),
        file_timeout_sec=int(config_dict.get("file_timeout_sec", 0)),
    )

    ext = path.suffix.lower().lstrip(".")
    rel_path = path.relative_to(root).as_posix()

    try:
        with _time_limit(config.file_timeout_sec):
            extracted = extract_file(path, ext, config)
            detections = detect_entities(
                extracted.units,
                context_lines=config.context_lines,
                structured_context=config.structured_context,
            )
            confirmed_by_group = summarize_confirmed_by_group(detections)
            categories = categories_from_groups(confirmed_by_group)
            confirmed_count = sum(confirmed_by_group.values())
            uz = resolve_uz(confirmed_by_group)

            result = FileScanResult(
                rel_path=rel_path,
                ext=ext,
                categories=categories,
                confirmed_count=confirmed_count,
                uz=uz,
                warnings=extracted.warnings,
                errors=[],
            )
            return asdict(result)
    except Exception as exc:
        result = FileScanResult(
            rel_path=rel_path,
            ext=ext,
            categories=[],
            confirmed_count=0,
            uz="нет признаков",
            warnings=[],
            errors=[f"{type(exc).__name__}: {exc}"],
        )
        return asdict(result)


def run_scan(config: ScanConfig, progress_cb: ProgressCallback | None = None) -> Path:
    def emit(message: str) -> None:
        if progress_cb is not None:
            progress_cb(message)

    emit("Starting preflight checks...")
    ensure_runtime_dependencies(config.include_exts)
    emit("Preflight checks passed.")

    files = discover_files(config.root, config.include_exts)
    indexed_files = list(enumerate(files))
    total = len(indexed_files)
    emit(f"Discovered {total} files to scan.")

    by_index: dict[int, FileScanResult] = {}
    errors_count = 0

    worker_payload = {
        "root": str(config.root),
        "out_dir": str(config.out_dir),
        "workers": config.workers,
        "context_lines": config.context_lines,
        "structured_context": config.structured_context,
        "max_pdf_ocr_pages": config.max_pdf_ocr_pages,
        "ocr_lang": config.ocr_lang,
        "include_exts": sorted(config.include_exts),
        "progress_interval_sec": config.progress_interval_sec,
        "show_slowest": config.show_slowest,
        "file_timeout_sec": config.file_timeout_sec,
    }

    if config.workers <= 1:
        for idx, path in indexed_files:
            raw = _scan_single_file(str(path), worker_payload)
            row = FileScanResult(**raw)
            by_index[idx] = row
            if row.errors:
                errors_count += 1
            processed = len(by_index)
            if processed % 25 == 0 or processed == total:
                emit(f"Processed {processed}/{total} files...")
    else:
        with ProcessPoolExecutor(max_workers=config.workers) as executor:
            max_inflight = max(config.workers * 2, config.workers)
            submit_ptr = 0
            inflight: dict = {}
            heartbeat_every = max(1, int(config.progress_interval_sec))

            def submit_one() -> bool:
                nonlocal submit_ptr
                if submit_ptr >= total:
                    return False
                idx, path = indexed_files[submit_ptr]
                future = executor.submit(_scan_single_file, str(path), worker_payload)
                inflight[future] = (idx, path.relative_to(config.root).as_posix(), monotonic())
                submit_ptr += 1
                return True

            while len(inflight) < max_inflight and submit_one():
                pass

            while inflight:
                done, _ = wait(
                    set(inflight.keys()),
                    timeout=heartbeat_every,
                    return_when=FIRST_COMPLETED,
                )

                if not done:
                    running = len(inflight)
                    processed = len(by_index)
                    now = monotonic()
                    slowest = sorted(
                        (
                            (now - started_at, rel_path)
                            for (_, rel_path, started_at) in inflight.values()
                        ),
                        reverse=True,
                    )[: max(1, int(config.show_slowest))]
                    slowest_view = "; ".join(
                        f"{rel_path} ({elapsed:.1f}s)"
                        for elapsed, rel_path in slowest
                    )
                    emit(
                        f"Heartbeat: processed {processed}/{total}, in-flight {running}. "
                        f"Slowest: {slowest_view}"
                    )
                    continue

                for future in done:
                    idx, rel_path, _ = inflight.pop(future)
                    try:
                        raw = future.result()
                        row = FileScanResult(**raw)
                    except Exception as exc:
                        row = FileScanResult(
                            rel_path=rel_path,
                            ext=Path(rel_path).suffix.lower().lstrip("."),
                            categories=[],
                            confirmed_count=0,
                            uz="нет признаков",
                            warnings=[],
                            errors=[f"WorkerError: {type(exc).__name__}: {exc}"],
                        )
                    by_index[idx] = row
                    if row.errors:
                        errors_count += 1
                    processed = len(by_index)
                    if processed % 25 == 0 or processed == total:
                        emit(f"Processed {processed}/{total} files...")

                while len(inflight) < max_inflight and submit_one():
                    pass

    ordered_rows = [by_index[idx] for idx, _ in indexed_files]

    output_path = config.out_dir / "result.csv"
    write_result_csv(output_path, ordered_rows)
    emit(
        "Scan completed. "
        f"Files: {total}, with read/parse errors: {errors_count}, output: {output_path.as_posix()}"
    )
    return output_path
