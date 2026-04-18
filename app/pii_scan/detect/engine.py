from __future__ import annotations

import re
from collections import defaultdict

from ..models import Detection, Loc, TextUnit
from ..ner.natasha_ru import extract_ru_entities, natasha_available
from .context_confirm import confirm_detections
from .keywords import EN_TRIGGER_KEYWORDS, RU_TRIGGER_KEYWORDS, detect_script_mode, has_biometric_keyword, has_special_keyword
from .regexes import (
    BANK_ACCOUNT_RE,
    BANK_CARD_RE,
    BIK_KEYED_RE,
    CVV_KEYED_RE,
    DATE_RE,
    EMAIL_RE,
    INN_RE,
    MRZ_RE,
    PHONE_RE,
    PAYMENT_KEYWORDS_INLINE,
    SNILS_RE,
    extract_passport_rf,
    likely_phone,
)
from .validators import digits_only, inn_check, luhn_check, snils_check

ENTITY_GROUP = {
    "fio": "common",
    "email": "common",
    "phone": "common",
    "dob": "common",
    "address": "common",
    "passport_rf": "gov",
    "snils": "gov",
    "inn": "gov",
    "mrz": "gov",
    "bank_card": "payment",
    "cvv": "payment",
    "bik": "payment",
    "bank_account": "payment",
    "biometric_kw": "biometric",
    "special_kw": "special",
}

RU_FIO_RE = re.compile(r"\b[А-ЯЁ][а-яё]+\s+[А-ЯЁ][а-яё]+(?:\s+[А-ЯЁ][а-яё]+)?\b")
EN_ADDRESS_HINT_RE = re.compile(r"\b\d{1,4}\s+[A-Za-z][A-Za-z\s.-]{2,}\b")


def _normalize_value(entity_type: str, value: str) -> str:
    if entity_type in {"phone", "snils", "inn", "bank_card", "cvv", "bik", "bank_account", "passport_rf"}:
        return digits_only(value)
    return value.strip().lower()


def _add_detection(buffer: dict[tuple, Detection], detection: Detection) -> None:
    key = (
        detection.entity_type,
        detection.unit_index,
        detection.loc.line,
        detection.loc.row,
        detection.loc.col,
        detection.loc.col_index,
        detection.loc.col_start,
        detection.loc.col_end,
        _normalize_value(detection.entity_type, detection.value),
    )
    existing = buffer.get(key)
    if existing is None:
        buffer[key] = detection
        return

    if existing.status == "candidate" and detection.status == "confirmed":
        existing.status = "confirmed"
    existing.validators = sorted(set(existing.validators) | set(detection.validators))


def _trigger_keywords_for_mode(mode: str) -> list[str]:
    if mode == "ru":
        return RU_TRIGGER_KEYWORDS
    if mode == "en":
        return EN_TRIGGER_KEYWORDS
    if mode == "mixed":
        return RU_TRIGGER_KEYWORDS + EN_TRIGGER_KEYWORDS
    return RU_TRIGGER_KEYWORDS + EN_TRIGGER_KEYWORDS


def detect_entities(
    units: list[TextUnit],
    context_lines: int,
    structured_context: int,
) -> list[Detection]:
    if not units:
        return []

    all_texts = [u.text for u in units]
    script_mode = detect_script_mode(all_texts)
    trigger_keywords = _trigger_keywords_for_mode(script_mode)

    detections: dict[tuple, Detection] = {}
    trigger_indices: set[int] = set()

    for unit in units:
        text = unit.text
        lower = text.lower()
        if not text.strip():
            continue

        if any(k in lower for k in trigger_keywords):
            trigger_indices.add(unit.index)

        for match in EMAIL_RE.finditer(text):
            value = match.group(0)
            _add_detection(
                detections,
                Detection("email", "common", "candidate", value, unit.index, unit.loc, []),
            )
            trigger_indices.add(unit.index)

        for match in PHONE_RE.finditer(text):
            value = match.group(0)
            if not likely_phone(value):
                continue
            _add_detection(
                detections,
                Detection("phone", "common", "candidate", value, unit.index, unit.loc, []),
            )
            trigger_indices.add(unit.index)

        for match in SNILS_RE.finditer(text):
            value = match.group(0)
            valid = snils_check(value)
            status = "confirmed" if valid else "candidate"
            validators = ["snils_checksum_ok"] if valid else ["snils_checksum_fail"]
            _add_detection(
                detections,
                Detection("snils", "gov", status, value, unit.index, unit.loc, validators),
            )
            trigger_indices.add(unit.index)

        for match in INN_RE.finditer(text):
            value = match.group(0)
            valid = inn_check(value)
            status = "confirmed" if valid else "candidate"
            validators = ["inn_checksum_ok"] if valid else ["inn_checksum_fail"]
            _add_detection(
                detections,
                Detection("inn", "gov", status, value, unit.index, unit.loc, validators),
            )
            trigger_indices.add(unit.index)

        for match in BANK_CARD_RE.finditer(text):
            value = match.group(0)
            if len(digits_only(value)) < 13:
                continue
            if luhn_check(value):
                _add_detection(
                    detections,
                    Detection("bank_card", "payment", "candidate", value, unit.index, unit.loc, ["luhn_ok"]),
                )
                trigger_indices.add(unit.index)

        for match in CVV_KEYED_RE.finditer(text):
            value = match.group(1)
            _add_detection(
                detections,
                Detection("cvv", "payment", "candidate", value, unit.index, unit.loc, ["cvv_keyed"]),
            )
            trigger_indices.add(unit.index)

        for match in BIK_KEYED_RE.finditer(text):
            value = match.group(1)
            _add_detection(
                detections,
                Detection("bik", "payment", "candidate", value, unit.index, unit.loc, ["bik_keyed"]),
            )
            trigger_indices.add(unit.index)

        for match in BANK_ACCOUNT_RE.finditer(text):
            value = match.group(0)
            _add_detection(
                detections,
                Detection("bank_account", "payment", "candidate", value, unit.index, unit.loc, ["bank_account_pattern"]),
            )
            if any(k in lower for k in PAYMENT_KEYWORDS_INLINE):
                trigger_indices.add(unit.index)

        for match in MRZ_RE.finditer(text):
            value = match.group(0)
            if "<" not in value:
                continue
            _add_detection(
                detections,
                Detection("mrz", "gov", "confirmed", value, unit.index, unit.loc, ["mrz_pattern"]),
            )
            trigger_indices.add(unit.index)

        for value, has_keywords, validators in extract_passport_rf(text):
            if has_keywords:
                validators = validators + ["passport_keywords_present"]
            _add_detection(
                detections,
                Detection("passport_rf", "gov", "candidate", value, unit.index, unit.loc, validators),
            )
            trigger_indices.add(unit.index)

        if has_special_keyword(lower):
            _add_detection(
                detections,
                Detection("special_kw", "special", "candidate", text[:256], unit.index, unit.loc, ["special_keyword"]),
            )
            trigger_indices.add(unit.index)

        if has_biometric_keyword(lower):
            _add_detection(
                detections,
                Detection("biometric_kw", "biometric", "candidate", text[:256], unit.index, unit.loc, ["biometric_keyword"]),
            )
            trigger_indices.add(unit.index)

        if DATE_RE.search(text):
            _add_detection(
                detections,
                Detection("dob", "common", "candidate", DATE_RE.search(text).group(0), unit.index, unit.loc, ["date_pattern"]),
            )

        if RU_FIO_RE.search(text):
            name_val = RU_FIO_RE.search(text).group(0)
            _add_detection(
                detections,
                Detection("fio", "common", "candidate", name_val, unit.index, unit.loc, ["fio_pattern_ru"]),
            )

        if "address" in lower or "адрес" in lower or EN_ADDRESS_HINT_RE.search(text):
            _add_detection(
                detections,
                Detection("address", "common", "candidate", text[:256], unit.index, unit.loc, ["address_hint"]),
            )

    if script_mode in {"ru", "mixed"} and natasha_available():
        ner_hits = extract_ru_entities(all_texts, trigger_indices, context_lines)
        for hit in ner_hits:
            src = units[hit.unit_index].loc
            loc = Loc(
                line=src.line,
                col_start=hit.start + 1,
                col_end=hit.end,
                page=src.page,
                row=src.row,
                col=src.col,
                col_index=src.col_index,
                sheet=src.sheet,
                frame_ts_sec=src.frame_ts_sec,
            )
            group = ENTITY_GROUP[hit.entity_type]
            status = "candidate"
            if hit.entity_type == "dob" and "dob_hint" in hit.validators:
                status = "confirmed"
            _add_detection(
                detections,
                Detection(
                    hit.entity_type,
                    group,
                    status,
                    hit.value,
                    hit.unit_index,
                    loc,
                    hit.validators,
                ),
            )

    merged = list(detections.values())
    confirmed = confirm_detections(merged, units, context_lines, structured_context)

    return confirmed


def summarize_confirmed_by_group(detections: list[Detection]) -> dict[str, int]:
    counts: dict[str, int] = defaultdict(int)
    for det in detections:
        if det.status == "confirmed":
            counts[det.group] += 1
    return dict(counts)
