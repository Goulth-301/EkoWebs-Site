"""Masks emails, card numbers and long digit strings before text goes to the AI or is stored."""
import re

EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
DIGITS = re.compile(r"(?<![\w-])\+?\d[\d\s().-]{7,}\d(?!\w)")
DATE = re.compile(r"\d{4}-\d{1,2}-\d{1,2}|\d{1,2}[./-]\d{1,2}[./-]\d{2,4}")


def _luhn(digits: str) -> bool:
    total = 0
    for index, char in enumerate(reversed(digits)):
        value = int(char)
        if index % 2 == 1:
            value = value * 2 - 9 if value * 2 > 9 else value * 2
        total += value
    return total % 10 == 0


def _replace_digits(match: re.Match) -> str:
    text = match.group()
    if DATE.fullmatch(text.strip()):
        return text
    digits = re.sub(r"\D", "", text)
    if 13 <= len(digits) <= 19 and _luhn(digits):
        return "[card number]"
    if len(digits) >= 9:
        return "[number]"
    return text


def mask(text: str) -> str:
    return DIGITS.sub(_replace_digits, EMAIL.sub("[email]", text))
