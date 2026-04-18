from __future__ import annotations

import unittest

from pii_scan.classify import categories_from_groups, resolve_uz


class ClassifyTest(unittest.TestCase):
    def test_uz_rules(self) -> None:
        self.assertEqual(resolve_uz({"special": 1}), "УЗ-1")
        self.assertEqual(resolve_uz({"biometric": 1}), "УЗ-1")
        self.assertEqual(resolve_uz({"payment": 1, "gov": 1}), "УЗ-2")
        self.assertEqual(resolve_uz({"payment": 3, "gov": 2}), "УЗ-2")
        self.assertEqual(resolve_uz({"gov": 1}), "УЗ-3")
        self.assertEqual(resolve_uz({"common": 5}), "УЗ-3")
        self.assertEqual(resolve_uz({"common": 1}), "УЗ-4")
        self.assertEqual(resolve_uz({}), "нет признаков")

    def test_categories_order(self) -> None:
        categories = categories_from_groups(
            {
                "payment": 1,
                "special": 1,
                "common": 2,
                "biometric": 1,
                "gov": 1,
            }
        )
        self.assertEqual(
            categories,
            ["обычные", "гос_идентификаторы", "платежные", "биометрические", "специальные"],
        )


if __name__ == "__main__":
    unittest.main()
