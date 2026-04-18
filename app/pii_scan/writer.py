from __future__ import annotations

import csv
from pathlib import Path

from .models import FileScanResult

RESULT_COLUMNS = ["путь", "категории_ПДн", "количество_находок", "УЗ", "формат_файла"]


def write_result_csv(path: Path, rows: list[FileScanResult]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=RESULT_COLUMNS)
        writer.writeheader()
        for row in rows:
            writer.writerow(
                {
                    "путь": row.rel_path,
                    "категории_ПДн": "|".join(row.categories) if row.categories else "нет",
                    "количество_находок": row.confirmed_count,
                    "УЗ": row.uz,
                    "формат_файла": row.ext,
                }
            )
