from __future__ import annotations

import csv
import importlib.util
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from pii_scan.models import ScanConfig
from pii_scan.scan import run_scan


def _has_module(name: str) -> bool:
    return importlib.util.find_spec(name) is not None


def _runtime_ready() -> bool:
    required_modules = [
        "chardet",
        "bs4",
        "docx",
        "striprtf",
        "fitz",
        "PIL",
        "pytesseract",
        "natasha",
    ]
    if not all(_has_module(m) for m in required_modules):
        return False
    if shutil.which("tesseract") is None or shutil.which("ffmpeg") is None:
        return False
    return True


@unittest.skipUnless(_runtime_ready(), "Integration scan requires OCR/video stack")
class IntegrationScanTest(unittest.TestCase):
    def test_scan_generates_result_csv(self) -> None:
        from docx import Document
        from PIL import Image, ImageDraw
        import fitz

        with tempfile.TemporaryDirectory(prefix="pii-scan-it-") as tmp:
            root = Path(tmp) / "root"
            out = Path(tmp) / "out"
            root.mkdir(parents=True, exist_ok=True)

            (root / "sample.txt").write_text(
                "Контактная почта: user@example.com\nПаспорт: серия 35 37 номер 234567",
                encoding="utf-8",
            )
            (root / "sample.html").write_text(
                "<html><body><p>Phone: +7 (999) 111-22-33</p></body></html>",
                encoding="utf-8",
            )
            (root / "sample.csv").write_text(
                "name,card,cvv\nIvan,4111111111111111,123",
                encoding="utf-8",
            )
            (root / "sample.json").write_text(
                '{"snils": "112-233-445 95", "address": "ул. Ленина, дом 1"}',
                encoding="utf-8",
            )
            (root / "sample.rtf").write_text(
                r"{\rtf1\ansi Паспорт серия 3537 номер 234567}",
                encoding="utf-8",
            )

            docx_doc = Document()
            docx_doc.add_paragraph("Email: docx-user@example.com")
            docx_doc.save(str(root / "sample.docx"))

            pdf = fitz.open()
            page = pdf.new_page()
            page.insert_text((72, 72), "СНИЛС 112-233-445 95")
            pdf.save(str(root / "sample.pdf"))

            tif_path = root / "sample.tif"
            image = Image.new("RGB", (1200, 800), color="white")
            draw = ImageDraw.Draw(image)
            draw.text((50, 50), "Passport series 3537 number 234567", fill="black")
            image.save(str(tif_path))

            png_frame = root / "frame.png"
            image2 = Image.new("RGB", (1280, 720), color="white")
            draw2 = ImageDraw.Draw(image2)
            draw2.text((40, 40), "user@example.com", fill="black")
            image2.save(str(png_frame))

            mp4_path = root / "sample.mp4"
            proc = subprocess.run(
                [
                    "ffmpeg",
                    "-hide_banner",
                    "-loglevel",
                    "error",
                    "-y",
                    "-loop",
                    "1",
                    "-i",
                    str(png_frame),
                    "-t",
                    "2",
                    "-pix_fmt",
                    "yuv420p",
                    str(mp4_path),
                ],
                check=False,
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc.returncode, 0, msg=proc.stderr)

            config = ScanConfig(
                root=root,
                out_dir=out,
                workers=1,
                context_lines=2,
                structured_context=0,
                max_pdf_ocr_pages=1,
                ocr_lang="rus+eng",
                include_exts={"txt", "html", "csv", "json", "docx", "rtf", "pdf", "tif", "mp4"},
            )

            result_path = run_scan(config)
            self.assertTrue(result_path.exists())

            with result_path.open("r", encoding="utf-8", newline="") as f:
                rows = list(csv.DictReader(f))

            self.assertEqual(
                rows[0].keys(),
                {"путь", "категории_ПДн", "количество_находок", "УЗ", "формат_файла"},
            )
            self.assertEqual(len(rows), 9)
            self.assertTrue(any(row["УЗ"] != "нет признаков" for row in rows))


if __name__ == "__main__":
    unittest.main()
