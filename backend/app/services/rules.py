"""Rules that employees and salaries share. The checks add to `errors`, so that every
mistake is reported at once."""

import re
from datetime import date
from unicodedata import category, normalize

ISO_DATE = re.compile("[0-9]{4}-[0-9]{2}-[0-9]{2}")


def tidy(text: str) -> str:
    """Trimmed, and with one spelling for letters such as é that can be typed two ways.
    Names and searches both use it, so that they match."""
    return normalize("NFC", text.strip())


def _is_unwanted(character: str) -> bool:
    if character in "\u200c\u200d":  # invisible, but names in some scripts need them
        return False
    # Control and other invisible characters, broken ones, and line and paragraph
    # separators. \ufffd is what is left of a character that software could not read.
    return (
        category(character) in {"Cc", "Cf", "Cs", "Zl", "Zp"} or character == "\ufffd"
    )


def check_text(errors: dict[str, str], field: str, text: str, longest: int) -> str:
    text = tidy(text)
    if not any(map(str.isalnum, text)):
        errors[field] = f"Enter a {field}"
    elif len(text) > longest:
        errors[field] = f"Use at most {longest} characters"
    elif any(map(_is_unwanted, text)):
        errors[field] = "Remove the line breaks, invisible or unreadable characters"
    return text


def check_year_ahead(
    errors: dict[str, str], field: str, day: date, today: date
) -> None:
    # Compared in parts, because a year after 29 February is not a date.
    if (day.year - 1, day.month, day.day) > today.timetuple()[:3]:
        errors[field] = "Enter a date at most one year from today"
