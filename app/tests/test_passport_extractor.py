from __future__ import annotations

import unittest

from pii_scan.detect.regexes import extract_passport_rf


class PassportExtractorTest(unittest.TestCase):
    def test_series_with_spaces(self) -> None:
        hits = extract_passport_rf("Паспорт: серия 35 37 номер: 234567")
        values = {value for value, _, _ in hits}
        self.assertIn("3537 234567", values)

    def test_series_compact(self) -> None:
        hits = extract_passport_rf("серия:3537 номер:234567")
        values = {value for value, _, _ in hits}
        self.assertIn("3537 234567", values)

    def test_generic_pattern(self) -> None:
        hits = extract_passport_rf("паспорт 35 37 234567 выдан ...")
        values = {value for value, _, _ in hits}
        self.assertIn("3537 234567", values)


if __name__ == "__main__":
    unittest.main()
