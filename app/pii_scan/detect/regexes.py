from __future__ import annotations

import re

EMAIL_RE = re.compile(r"(?<![\w.+-])[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}(?![\w.-])")
PHONE_RE = re.compile(r"(?<!\d)(?:\+\d{1,3}[\s()\-]*)?(?:\d[\s()\-]*){10,14}(?!\d)")
SNILS_RE = re.compile(r"(?<!\d)\d{3}-?\d{3}-?\d{3}\s?\d{2}(?!\d)")
INN_RE = re.compile(r"(?<!\d)(?:\d{10}|\d{12})(?!\d)")
BANK_CARD_RE = re.compile(r"(?<!\d)(?:\d[\s\-]?){13,19}(?!\d)")
CVV_KEYED_RE = re.compile(r"(?:\bcvv2?\b|\bcvc2?\b)\D{0,6}(\d{3,4})", re.IGNORECASE)
BIK_KEYED_RE = re.compile(r"(?:\bбик\b|\bbik\b)\D{0,8}(\d{9})", re.IGNORECASE)
BANK_ACCOUNT_RE = re.compile(r"(?<!\d)\d{20}(?!\d)")
MRZ_RE = re.compile(r"\b[A-Z0-9<]{30,}\b")
DATE_RE = re.compile(r"\b(?:\d{2}[./-]\d{2}[./-]\d{4}|\d{4}[./-]\d{2}[./-]\d{2})\b")
PASSPORT_GENERIC_RE = re.compile(r"(?<!\d)(\d{2}\s*\d{2}\s*\d{6})(?!\d)")
PASSPORT_SERIES_RE = re.compile(r"(?:серия|series)\D{0,20}(\d{2}\s*\d{2}|\d{4})", re.IGNORECASE)
PASSPORT_NUMBER_RE = re.compile(r"(?:номер|number|no\.?|№)\D{0,20}(\d{6})", re.IGNORECASE)

PASSPORT_KEYWORDS = ["паспорт", "passport", "серия", "series", "номер", "number", "no", "№"]
PAYMENT_KEYWORDS_INLINE = ["карта", "card", "cvv", "cvc", "visa", "mastercard", "бик", "bik", "счет", "account"]


def normalize_spaces(value: str) -> str:
    return re.sub(r"\s+", " ", value).strip()


def extract_passport_rf(text: str) -> list[tuple[str, bool, list[str]]]:
    results: list[tuple[str, bool, list[str]]] = []
    lower = text.lower()

    series_match = PASSPORT_SERIES_RE.search(text)
    number_match = PASSPORT_NUMBER_RE.search(text)
    has_keywords = any(kw in lower for kw in PASSPORT_KEYWORDS)

    if series_match and number_match:
        series = re.sub(r"\D", "", series_match.group(1))
        number = re.sub(r"\D", "", number_match.group(1))
        if len(series) == 4 and len(number) == 6:
            results.append((f"{series} {number}", has_keywords, ["passport_series_number"]))

    for generic in PASSPORT_GENERIC_RE.finditer(text):
        digits = re.sub(r"\D", "", generic.group(1))
        if len(digits) == 10:
            value = f"{digits[:4]} {digits[4:]}"
            results.append((value, has_keywords, ["passport_generic_pattern"]))

    dedup: dict[str, tuple[str, bool, list[str]]] = {}
    for value, keyword_flag, validators in results:
        existing = dedup.get(value)
        if existing is None:
            dedup[value] = (value, keyword_flag, validators)
            continue
        dedup[value] = (
            value,
            existing[1] or keyword_flag,
            sorted(set(existing[2]) | set(validators)),
        )

    return list(dedup.values())


def likely_phone(value: str) -> bool:
    digits = re.sub(r"\D", "", value)
    return 10 <= len(digits) <= 15
