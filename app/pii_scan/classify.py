from __future__ import annotations

from .models import CATEGORY_ORDER, GROUP_TO_CATEGORY


def resolve_uz(confirmed_by_group: dict[str, int]) -> str:
    common = confirmed_by_group.get("common", 0)
    gov = confirmed_by_group.get("gov", 0)
    payment = confirmed_by_group.get("payment", 0)
    biometric = confirmed_by_group.get("biometric", 0)
    special = confirmed_by_group.get("special", 0)

    if special > 0 or biometric > 0:
        return "УЗ-1"
    if (payment > 0 and gov > 0) or (payment + gov >= 5):
        return "УЗ-2"
    if payment > 0 or gov > 0 or common >= 5:
        return "УЗ-3"
    if common > 0:
        return "УЗ-4"
    return "нет признаков"


def categories_from_groups(confirmed_by_group: dict[str, int]) -> list[str]:
    categories: list[str] = []
    found = {
        GROUP_TO_CATEGORY[group]
        for group, count in confirmed_by_group.items()
        if count > 0 and group in GROUP_TO_CATEGORY
    }
    for category in CATEGORY_ORDER:
        if category in found:
            categories.append(category)
    return categories
