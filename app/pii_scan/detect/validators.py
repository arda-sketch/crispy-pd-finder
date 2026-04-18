from __future__ import annotations

import re


_DIGITS_RE = re.compile(r"\D+")


def digits_only(value: str) -> str:
    return _DIGITS_RE.sub("", value)


def luhn_check(card_number: str) -> bool:
    digits = digits_only(card_number)
    if not (13 <= len(digits) <= 19):
        return False
    total = 0
    reverse = digits[::-1]
    for idx, ch in enumerate(reverse):
        num = int(ch)
        if idx % 2 == 1:
            num *= 2
            if num > 9:
                num -= 9
        total += num
    return total % 10 == 0


def snils_check(snils: str) -> bool:
    digits = digits_only(snils)
    if len(digits) != 11:
        return False
    body = digits[:9]
    control = int(digits[9:])
    if body == body[0] * 9:
        return False

    weighted = sum(int(ch) * (9 - idx) for idx, ch in enumerate(body))
    if weighted < 100:
        expected = weighted
    elif weighted in {100, 101}:
        expected = 0
    else:
        expected = weighted % 101
        if expected == 100:
            expected = 0
    return expected == control


def inn_check(inn: str) -> bool:
    digits = digits_only(inn)
    if len(digits) == 10:
        coeff = [2, 4, 10, 3, 5, 9, 4, 6, 8]
        check = sum(int(digits[i]) * coeff[i] for i in range(9)) % 11 % 10
        return check == int(digits[9])
    if len(digits) == 12:
        coeff_11 = [7, 2, 4, 10, 3, 5, 9, 4, 6, 8]
        coeff_12 = [3, 7, 2, 4, 10, 3, 5, 9, 4, 6, 8]
        check_11 = sum(int(digits[i]) * coeff_11[i] for i in range(10)) % 11 % 10
        check_12 = sum(int(digits[i]) * coeff_12[i] for i in range(11)) % 11 % 10
        return check_11 == int(digits[10]) and check_12 == int(digits[11])
    return False
