from __future__ import annotations

import csv
import json
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ..models import Loc, ScanConfig, TextUnit


@dataclass(slots=True)
class ExtractionOutput:
    units: list[TextUnit] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def _decode_bytes(raw: bytes) -> str:
    if not raw:
        return ""
    encoding = "utf-8"
    try:
        import chardet

        detected = chardet.detect(raw)
        encoding = detected.get("encoding") or "utf-8"
    except Exception:
        encoding = "utf-8"
    try:
        return raw.decode(encoding, errors="replace")
    except Exception:
        return raw.decode("utf-8", errors="replace")


def _truncate_text(value: str, max_chars: int = 8000) -> str:
    if len(value) <= max_chars:
        return value
    head = value[: max_chars // 2]
    tail = value[-max_chars // 2 :]
    return f"{head} ... {tail}"


def _flatten_json(payload: Any, prefix: str = "") -> list[tuple[str, str]]:
    items: list[tuple[str, str]] = []

    if isinstance(payload, dict):
        for key, value in payload.items():
            next_prefix = f"{prefix}.{key}" if prefix else str(key)
            items.extend(_flatten_json(value, next_prefix))
        return items

    if isinstance(payload, list):
        for idx, value in enumerate(payload):
            next_prefix = f"{prefix}[{idx}]" if prefix else f"[{idx}]"
            items.extend(_flatten_json(value, next_prefix))
        return items

    if payload is None:
        return []

    items.append((prefix or "value", str(payload)))
    return items


def _looks_like_header(row: list[str]) -> bool:
    if not row:
        return False
    alpha_cells = sum(1 for cell in row if any(ch.isalpha() for ch in cell))
    if alpha_cells < max(1, len(row) // 2):
        return False
    normalized = [cell.strip().lower() for cell in row]
    return len(set(normalized)) == len(normalized)


def extract_file(path: Path, ext: str, config: ScanConfig) -> ExtractionOutput:
    output = ExtractionOutput()
    next_index = 0
    structured_record_counter = 0

    def append_unit(text: str, loc: Loc, kind: str, record_index: int | None = None) -> None:
        nonlocal next_index
        clean = text.strip()
        if not clean:
            return
        if record_index is None:
            record_index = next_index
        output.units.append(
            TextUnit(index=next_index, text=clean, kind=kind, record_index=record_index, loc=loc)
        )
        next_index += 1

    def append_text_lines(text: str, page: int | None = None, frame_ts: float | None = None) -> None:
        for line_no, line in enumerate(text.splitlines(), start=1):
            append_unit(
                line,
                Loc(line=line_no, col_start=1, col_end=max(1, len(line)), page=page, frame_ts_sec=frame_ts),
                kind="text",
            )

    def append_structured_row(cells: list[tuple[str | None, int, str]], row: int, sheet: str | None = None) -> None:
        nonlocal structured_record_counter
        structured_record_counter += 1
        record_index = structured_record_counter
        for col_name, col_idx, value in cells:
            append_unit(
                _truncate_text(value),
                Loc(row=row, col=col_name, col_index=col_idx, sheet=sheet),
                kind="structured",
                record_index=record_index,
            )

    if ext in {"txt", "doc"}:
        raw = path.read_bytes()
        append_text_lines(_decode_bytes(raw))
        return output

    if ext in {"html", "htm", "php"}:
        from bs4 import BeautifulSoup

        raw = path.read_bytes()
        text = _decode_bytes(raw)
        soup = BeautifulSoup(text, "html.parser")
        append_text_lines(soup.get_text("\n"))
        return output

    if ext == "docx":
        from docx import Document

        doc = Document(str(path))
        for paragraph in doc.paragraphs:
            append_unit(paragraph.text, Loc(line=1, col_start=1, col_end=max(1, len(paragraph.text))), kind="text")
        for table in doc.tables:
            for row in table.rows:
                for cell in row.cells:
                    append_unit(cell.text, Loc(line=1, col_start=1, col_end=max(1, len(cell.text))), kind="text")
        return output

    if ext == "rtf":
        from striprtf.striprtf import rtf_to_text

        raw = path.read_bytes()
        text = rtf_to_text(_decode_bytes(raw))
        append_text_lines(text)
        return output

    if ext == "pdf":
        import fitz
        import pytesseract
        from PIL import Image

        doc = fitz.open(str(path))
        scan_like_pages: list[int] = []
        for page_idx, page in enumerate(doc, start=1):
            page_text = page.get_text("text") or ""
            alnum = sum(1 for ch in page_text if ch.isalnum())
            append_text_lines(page_text, page=page_idx)
            if alnum < 50:
                scan_like_pages.append(page_idx)

        if scan_like_pages and config.max_pdf_ocr_pages > 0:
            for page_idx in scan_like_pages[: config.max_pdf_ocr_pages]:
                page = doc[page_idx - 1]
                pix = page.get_pixmap(dpi=220)
                mode = "RGB" if pix.alpha == 0 else "RGBA"
                image = Image.frombytes(mode, (pix.width, pix.height), pix.samples)
                ocr_text = pytesseract.image_to_string(image, lang=config.ocr_lang)
                append_text_lines(ocr_text, page=page_idx)
            output.warnings.append(
                f"pdf_ocr_applied_pages={','.join(str(p) for p in scan_like_pages[: config.max_pdf_ocr_pages])}"
            )
        return output

    if ext == "csv":
        raw = path.read_bytes()
        decoded = _decode_bytes(raw)
        rows = list(csv.reader(decoded.splitlines()))
        if not rows:
            return output

        header: list[str] | None = None
        data_start = 0
        if _looks_like_header(rows[0]):
            header = rows[0]
            data_start = 1

        for row_idx, row in enumerate(rows[data_start:], start=1):
            cells: list[tuple[str | None, int, str]] = []
            for col_idx, cell in enumerate(row):
                col_name = header[col_idx] if header and col_idx < len(header) else None
                cells.append((col_name, col_idx, cell))
            append_structured_row(cells, row=row_idx)
        return output

    if ext == "json":
        raw = path.read_bytes()
        payload = json.loads(_decode_bytes(raw) or "null")

        if isinstance(payload, list):
            for row_idx, item in enumerate(payload, start=1):
                flat = _flatten_json(item)
                cells = [(key, idx, value) for idx, (key, value) in enumerate(flat)]
                append_structured_row(cells, row=row_idx)
        elif isinstance(payload, dict):
            flat = _flatten_json(payload)
            cells = [(key, idx, value) for idx, (key, value) in enumerate(flat)]
            append_structured_row(cells, row=1)
        return output

    if ext == "parquet":
        import pyarrow.parquet as pq

        pq_file = pq.ParquetFile(str(path))
        row_idx = 0
        for batch in pq_file.iter_batches(batch_size=512):
            data = batch.to_pydict()
            columns = list(data.keys())
            if not columns:
                continue
            rows_count = len(data[columns[0]])
            for ridx in range(rows_count):
                row_idx += 1
                cells: list[tuple[str | None, int, str]] = []
                for col_idx, col_name in enumerate(columns):
                    value = data[col_name][ridx]
                    if value is None:
                        continue
                    cells.append((col_name, col_idx, str(value)))
                append_structured_row(cells, row=row_idx)
        return output

    if ext in {"xls", "xlsx"}:
        import pandas as pd

        sheets = pd.read_excel(str(path), sheet_name=None, dtype=str)
        for sheet_name, df in sheets.items():
            df = df.fillna("")
            cols = [str(c) for c in df.columns]
            for row_idx, (_, row) in enumerate(df.iterrows(), start=1):
                cells: list[tuple[str | None, int, str]] = []
                for col_idx, col_name in enumerate(cols):
                    value = str(row.iloc[col_idx])
                    if not value.strip() or value == "nan":
                        continue
                    cells.append((col_name, col_idx, value))
                append_structured_row(cells, row=row_idx, sheet=sheet_name)
        return output

    if ext in {"tif", "tiff", "jpg", "jpeg", "png", "gif"}:
        import pytesseract
        from PIL import Image

        should_ocr = ext in {"tif", "tiff"}
        with Image.open(str(path)) as image:
            width, height = image.size
            if not should_ocr:
                should_ocr = min(width, height) >= 900 and path.stat().st_size >= 200 * 1024
            if not should_ocr:
                output.warnings.append("image_skipped_non_document_like")
                return output

            text = pytesseract.image_to_string(image, lang=config.ocr_lang)
            append_text_lines(text)
            return output

    if ext == "mp4":
        import pytesseract
        from PIL import Image

        with tempfile.TemporaryDirectory(prefix="pii-scan-") as temp_dir:
            frame_path = Path(temp_dir) / "frame.png"
            cmd = [
                "ffmpeg",
                "-hide_banner",
                "-loglevel",
                "error",
                "-y",
                "-ss",
                "1.0",
                "-i",
                str(path),
                "-frames:v",
                "1",
                str(frame_path),
            ]
            proc = subprocess.run(cmd, check=False, capture_output=True, text=True)
            if proc.returncode != 0 or not frame_path.exists():
                output.warnings.append("mp4_frame_extract_failed")
                return output

            with Image.open(frame_path) as image:
                text = pytesseract.image_to_string(image, lang=config.ocr_lang)
            append_text_lines(text, frame_ts=1.0)
        return output

    output.warnings.append(f"unsupported_extension:{ext}")
    return output
