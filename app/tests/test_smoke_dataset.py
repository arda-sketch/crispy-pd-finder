from __future__ import annotations

import csv
import os
import unittest
from pathlib import Path

from pii_scan.models import DEFAULT_INCLUDE_EXTS, ScanConfig
from pii_scan.scan import PreflightError, run_scan


DATASET_ROOT = Path(__file__).resolve().parents[2] / "ПДнDataset" / "share"


@unittest.skipUnless(os.environ.get("RUN_PII_SMOKE") == "1", "Set RUN_PII_SMOKE=1 to run dataset smoke")
class SmokeDatasetTest(unittest.TestCase):
    def test_dataset_smoke(self) -> None:
        self.assertTrue(DATASET_ROOT.exists(), f"Dataset not found: {DATASET_ROOT}")

        out_dir = Path(__file__).resolve().parents[1] / "out_smoke"
        config = ScanConfig(
            root=DATASET_ROOT,
            out_dir=out_dir,
            workers=2,
            context_lines=2,
            structured_context=0,
            max_pdf_ocr_pages=1,
            ocr_lang="rus+eng",
            include_exts=set(DEFAULT_INCLUDE_EXTS),
        )

        try:
            result_path = run_scan(config)
        except PreflightError as exc:
            self.fail(f"PreflightError: {exc}")

        self.assertTrue(result_path.exists())
        with result_path.open("r", encoding="utf-8", newline="") as f:
            rows = list(csv.DictReader(f))
        self.assertGreater(len(rows), 1000)


if __name__ == "__main__":
    unittest.main()
