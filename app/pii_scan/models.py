from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

Status = Literal["candidate", "confirmed"]
Group = Literal["common", "gov", "payment", "biometric", "special"]
Kind = Literal["text", "structured"]


@dataclass(slots=True)
class ScanConfig:
    root: Path
    out_dir: Path
    workers: int
    context_lines: int
    structured_context: int
    max_pdf_ocr_pages: int
    ocr_lang: str
    include_exts: set[str]
    progress_interval_sec: int = 5
    show_slowest: int = 3
    file_timeout_sec: int = 0


@dataclass(slots=True)
class Loc:
    line: int | None = None
    col_start: int | None = None
    col_end: int | None = None
    page: int | None = None
    row: int | None = None
    col: str | None = None
    col_index: int | None = None
    sheet: str | None = None
    frame_ts_sec: float | None = None


@dataclass(slots=True)
class TextUnit:
    index: int
    text: str
    kind: Kind
    record_index: int
    loc: Loc


@dataclass(slots=True)
class Detection:
    entity_type: str
    group: Group
    status: Status
    value: str
    unit_index: int
    loc: Loc
    validators: list[str] = field(default_factory=list)
    context_hits: list[str] = field(default_factory=list)
    near_entity_types: list[str] = field(default_factory=list)


@dataclass(slots=True)
class FileScanResult:
    rel_path: str
    ext: str
    categories: list[str]
    confirmed_count: int
    uz: str
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


DEFAULT_INCLUDE_EXTS = {
    "pdf",
    "doc",
    "docx",
    "rtf",
    "txt",
    "html",
    "htm",
    "php",
    "csv",
    "json",
    "parquet",
    "xls",
    "xlsx",
    "tif",
    "tiff",
    "jpg",
    "jpeg",
    "png",
    "gif",
    "mp4",
}

GROUP_TO_CATEGORY = {
    "common": "обычные",
    "gov": "гос_идентификаторы",
    "payment": "платежные",
    "biometric": "биометрические",
    "special": "специальные",
}

CATEGORY_ORDER = [
    "обычные",
    "гос_идентификаторы",
    "платежные",
    "биометрические",
    "специальные",
]
