from __future__ import annotations

import unittest

from pii_scan.detect.context_confirm import confirm_detections
from pii_scan.models import Detection, Loc, TextUnit


class ContextConfirmTest(unittest.TestCase):
    def test_passport_confirmed_by_keywords(self) -> None:
        units = [
            TextUnit(
                index=0,
                text="Паспорт: серия 35 37 номер 234567",
                kind="text",
                record_index=0,
                loc=Loc(line=1, col_start=1, col_end=32),
            )
        ]
        det = Detection(
            entity_type="passport_rf",
            group="gov",
            status="candidate",
            value="3537 234567",
            unit_index=0,
            loc=units[0].loc,
            validators=["passport_series_number"],
        )
        result = confirm_detections([det], units, context_lines=2, structured_context=0)
        self.assertEqual(result[0].status, "confirmed")

    def test_special_requires_identity(self) -> None:
        units = [
            TextUnit(
                index=0,
                text="Политические убеждения",
                kind="text",
                record_index=0,
                loc=Loc(line=1, col_start=1, col_end=21),
            ),
            TextUnit(
                index=1,
                text="СНИЛС 112-233-445 95",
                kind="text",
                record_index=1,
                loc=Loc(line=2, col_start=1, col_end=20),
            ),
        ]

        special = Detection(
            entity_type="special_kw",
            group="special",
            status="candidate",
            value="Политические убеждения",
            unit_index=0,
            loc=units[0].loc,
            validators=["special_keyword"],
        )
        snils = Detection(
            entity_type="snils",
            group="gov",
            status="confirmed",
            value="112-233-445 95",
            unit_index=1,
            loc=units[1].loc,
            validators=["snils_checksum_ok"],
        )

        result = confirm_detections([special, snils], units, context_lines=2, structured_context=0)
        self.assertEqual(result[0].status, "confirmed")

    def test_email_confirmed_by_contact_keyword(self) -> None:
        units = [
            TextUnit(
                index=0,
                text="Контактная почта: user@example.com",
                kind="text",
                record_index=0,
                loc=Loc(line=1, col_start=1, col_end=33),
            )
        ]
        det = Detection(
            entity_type="email",
            group="common",
            status="candidate",
            value="user@example.com",
            unit_index=0,
            loc=units[0].loc,
            validators=[],
        )

        result = confirm_detections([det], units, context_lines=2, structured_context=0)
        self.assertEqual(result[0].status, "confirmed")


if __name__ == "__main__":
    unittest.main()
