from __future__ import annotations

RU_TRIGGER_KEYWORDS = [
    "фио",
    "паспорт",
    "серия",
    "номер",
    "адрес",
    "проживает",
    "дата рождения",
    "родил",
    "тел",
    "телефон",
    "почта",
    "снилс",
    "инн",
    "полис",
    "карта",
]

EN_TRIGGER_KEYWORDS = [
    "name",
    "address",
    "passport",
    "series",
    "number",
    "phone",
    "email",
    "date of birth",
    "born",
]

KEYWORD_GROUPS = {
    "passport": {
        "ru": ["паспорт", "серия", "номер", "код подразделения", "выдан"],
        "en": ["passport", "series", "number", "issued"],
    },
    "contact": {
        "ru": ["тел", "телефон", "моб", "почта", "e-mail", "email"],
        "en": ["phone", "mobile", "email", "e-mail"],
    },
    "address": {
        "ru": ["адрес", "ул", "улица", "дом", "кв", "город", "индекс"],
        "en": ["address", "street", "st", "ave", "city", "zip", "postal", "house"],
    },
    "dob": {
        "ru": ["дата рождения", "родил", "родилась"],
        "en": ["date of birth", "born"],
    },
    "payment": {
        "ru": ["карта", "номер карты", "cvv", "cvc", "visa", "mastercard", "счет", "бик"],
        "en": ["card", "card number", "cvv", "cvc", "visa", "mastercard", "account", "bik"],
    },
    "fio": {
        "ru": ["фио", "заявитель", "подпись"],
        "en": ["full name", "applicant", "signature"],
    },
}

SPECIAL_KEYWORDS = [
    "состояние здоровья",
    "диагноз",
    "болезнь",
    "религи",
    "политическ",
    "национальност",
    "расов",
    "health condition",
    "diagnosis",
    "religious",
    "political",
    "ethnicity",
    "racial",
]

BIOMETRIC_KEYWORDS = [
    "отпечат",
    "радуж",
    "голос",
    "биометр",
    "face id",
    "fingerprint",
    "iris",
    "voice sample",
    "biometric",
]

ADDRESS_COMPLETENESS_RU = ["дом", "д.", "кв", "квартира", "индекс"]
ADDRESS_COMPLETENESS_EN = ["zip", "postal", "house", "apt", "apartment"]


def detect_script_mode(texts: list[str], sample_size: int = 200) -> str:
    sample = "\n".join(texts[:sample_size])
    if not sample:
        return "other"

    cyr = sum(1 for ch in sample if "а" <= ch.lower() <= "я" or ch.lower() == "ё")
    lat = sum(1 for ch in sample if "a" <= ch.lower() <= "z")
    total_alpha = cyr + lat
    if total_alpha == 0:
        return "other"

    cyr_ratio = cyr / total_alpha
    lat_ratio = lat / total_alpha

    ru_like = cyr_ratio >= 0.2
    en_like = lat_ratio >= 0.2

    if ru_like and en_like:
        return "mixed"
    if ru_like:
        return "ru"
    if en_like:
        return "en"
    return "other"


def keyword_groups_for_line(line_lower: str) -> set[str]:
    groups: set[str] = set()
    for group, langs in KEYWORD_GROUPS.items():
        words = langs["ru"] + langs["en"]
        if any(word in line_lower for word in words):
            groups.add(group)
    return groups


def has_special_keyword(line_lower: str) -> bool:
    return any(kw in line_lower for kw in SPECIAL_KEYWORDS)


def has_biometric_keyword(line_lower: str) -> bool:
    return any(kw in line_lower for kw in BIOMETRIC_KEYWORDS)
