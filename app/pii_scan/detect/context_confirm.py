from __future__ import annotations

from collections import defaultdict

from ..models import Detection, TextUnit
from .keywords import ADDRESS_COMPLETENESS_EN, ADDRESS_COMPLETENESS_RU, keyword_groups_for_line

STRONG_TYPES = {"passport_rf", "snils", "inn", "mrz", "bank_card", "bik", "bank_account"}
HUMAN_ID_TYPES = {"fio", "address", "dob"}
PAYMENT_TYPES = {"bank_card", "cvv", "bik", "bank_account"}


def _context_indices(
    target_idx: int,
    units: list[TextUnit],
    context_lines: int,
    structured_context: int,
) -> list[int]:
    target = units[target_idx]
    if target.kind == "structured":
        return [
            i
            for i, unit in enumerate(units)
            if unit.kind == "structured"
            and abs(unit.record_index - target.record_index) <= structured_context
        ]
    return [
        i for i, _ in enumerate(units) if abs(i - target_idx) <= context_lines
    ]


def confirm_detections(
    detections: list[Detection],
    units: list[TextUnit],
    context_lines: int,
    structured_context: int,
) -> list[Detection]:
    if not detections:
        return detections

    keywords_by_unit = [keyword_groups_for_line(unit.text.lower()) for unit in units]

    for _ in range(4):
        changed = False
        confirmed_by_unit: dict[int, set[str]] = defaultdict(set)
        for det in detections:
            if det.status == "confirmed":
                confirmed_by_unit[det.unit_index].add(det.entity_type)

        for det in detections:
            if det.status == "confirmed":
                continue

            idxs = _context_indices(det.unit_index, units, context_lines, structured_context)
            context_keywords = set()
            context_confirmed = set()
            for idx in idxs:
                context_keywords.update(keywords_by_unit[idx])
                context_confirmed.update(confirmed_by_unit.get(idx, set()))

            line_lower = units[det.unit_index].text.lower()
            strong_present = any(t in STRONG_TYPES for t in context_confirmed)
            human_confirmed = any(t in HUMAN_ID_TYPES for t in context_confirmed)
            payment_kw = "payment" in context_keywords
            passport_kw = "passport" in context_keywords
            contact_kw = "contact" in context_keywords
            fio_kw = "fio" in context_keywords
            dob_kw = "dob" in context_keywords

            should_confirm = False

            if det.entity_type == "passport_rf":
                has_series_number = any(v in {"passport_series_number", "passport_generic_pattern"} for v in det.validators)
                should_confirm = has_series_number and passport_kw
            elif det.entity_type == "bank_card":
                should_confirm = "luhn_ok" in det.validators and payment_kw
            elif det.entity_type == "cvv":
                should_confirm = payment_kw or "bank_card" in context_confirmed
            elif det.entity_type in {"bik", "bank_account"}:
                should_confirm = payment_kw or any(t in PAYMENT_TYPES for t in context_confirmed)
            elif det.entity_type in {"email", "phone"}:
                should_confirm = strong_present or human_confirmed or contact_kw
            elif det.entity_type == "fio":
                should_confirm = strong_present or any(
                    t in {"email", "phone", "address", "dob"} for t in context_confirmed
                ) or fio_kw
            elif det.entity_type == "address":
                has_fullness = any(k in line_lower for k in ADDRESS_COMPLETENESS_RU + ADDRESS_COMPLETENESS_EN)
                should_confirm = has_fullness or strong_present or "fio" in context_confirmed
            elif det.entity_type == "dob":
                should_confirm = dob_kw or strong_present or "fio" in context_confirmed
            elif det.entity_type in {"special_kw", "biometric_kw"}:
                should_confirm = strong_present or human_confirmed

            if should_confirm:
                det.status = "confirmed"
                det.context_hits = sorted(context_keywords)
                det.near_entity_types = sorted(context_confirmed)
                changed = True

        if not changed:
            break

    return detections
