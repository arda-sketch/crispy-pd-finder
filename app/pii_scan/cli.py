from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from .models import DEFAULT_INCLUDE_EXTS, ScanConfig
from .scan import PreflightError, parse_include_exts, run_scan


def _default_workers() -> int:
    cpu = os.cpu_count() or 2
    return max(1, cpu - 1)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="pii-scan")
    sub = parser.add_subparsers(dest="command", required=True)

    scan = sub.add_parser("scan", help="Recursively scan files and generate result.csv")
    scan.add_argument("--root", required=True, type=Path, help="Root directory for recursive scan")
    scan.add_argument("--out-dir", required=True, type=Path, help="Directory for output artifacts")
    scan.add_argument("--workers", type=int, default=_default_workers(), help="Worker processes")
    scan.add_argument("--context-lines", type=int, default=2, help="Context window in lines for text")
    scan.add_argument(
        "--structured-context",
        type=int,
        default=0,
        help="Context window in rows for structured formats",
    )
    scan.add_argument(
        "--max-pdf-ocr-pages",
        type=int,
        default=1,
        help="Max scan-like PDF pages to OCR",
    )
    scan.add_argument("--ocr-lang", default="rus+eng", help="OCR language pack for tesseract")
    scan.add_argument(
        "--include-exts",
        default=",".join(sorted(DEFAULT_INCLUDE_EXTS)),
        help="Comma-separated extension whitelist",
    )
    scan.add_argument(
        "--progress-interval-sec",
        type=int,
        default=5,
        help="Heartbeat interval in seconds when no files are finishing",
    )
    scan.add_argument(
        "--show-slowest",
        type=int,
        default=3,
        help="How many currently slowest in-flight files to display in heartbeat",
    )
    scan.add_argument(
        "--file-timeout-sec",
        type=int,
        default=0,
        help="Per-file processing timeout in seconds (0 disables timeout)",
    )

    return parser


def run_scan_command(args: argparse.Namespace) -> int:
    root = args.root.resolve()
    out_dir = args.out_dir.resolve()

    if not root.exists() or not root.is_dir():
        print(f"--root must be an existing directory: {root}", file=sys.stderr)
        return 2

    include_exts = parse_include_exts(args.include_exts)
    config = ScanConfig(
        root=root,
        out_dir=out_dir,
        workers=max(1, int(args.workers)),
        context_lines=max(0, int(args.context_lines)),
        structured_context=max(0, int(args.structured_context)),
        max_pdf_ocr_pages=max(0, int(args.max_pdf_ocr_pages)),
        ocr_lang=str(args.ocr_lang),
        include_exts=include_exts,
        progress_interval_sec=max(1, int(args.progress_interval_sec)),
        show_slowest=max(1, int(args.show_slowest)),
        file_timeout_sec=max(0, int(args.file_timeout_sec)),
    )

    try:
        output = run_scan(config, progress_cb=lambda msg: print(f"[pii-scan] {msg}", file=sys.stderr))
    except PreflightError as exc:
        print(str(exc), file=sys.stderr)
        return 2

    print(output.as_posix())
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "scan":
        return run_scan_command(args)

    parser.error("Unknown command")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
