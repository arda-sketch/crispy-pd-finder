from __future__ import annotations

import unittest

from pii_scan.detect.validators import inn_check, luhn_check, snils_check


class ValidatorsTest(unittest.TestCase):
    def test_luhn(self) -> None:
        self.assertTrue(luhn_check("4111 1111 1111 1111"))
        self.assertFalse(luhn_check("4111 1111 1111 1112"))

    def test_snils(self) -> None:
        self.assertTrue(snils_check("112-233-445 95"))
        self.assertFalse(snils_check("112-233-445 94"))

    def test_inn(self) -> None:
        self.assertTrue(inn_check("7707083893"))
        self.assertTrue(inn_check("500100732259"))
        self.assertFalse(inn_check("7707083894"))
        self.assertFalse(inn_check("500100732258"))


if __name__ == "__main__":
    unittest.main()
