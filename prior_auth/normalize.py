"""Small helpers that make values from different documents comparable."""

from __future__ import annotations

import re
from datetime import date, datetime

_DATE_FORMATS = ("%Y-%m-%d", "%m/%d/%Y", "%B %d, %Y", "%b %d, %Y")


def parse_date(value: str | None) -> date | None:
    for fmt in _DATE_FORMATS:
        try:
            return datetime.strptime((value or "").strip(), fmt).date()
        except ValueError:
            continue
    return None


def iso_date(value: str | None) -> str | None:
    parsed = parse_date(value)
    return parsed.isoformat() if parsed else None


def display_name(value: str | None) -> str | None:
    """'JOHNSON, MARGARET A.' -> 'Margaret A. Johnson'."""
    if not value or not value.strip():
        return None
    name = " ".join(value.split())
    if "," in name:
        last, first = (part.strip() for part in name.split(",", 1))
        name = f"{first} {last}".strip()
    return name.title() if name.isupper() else name


def name_key(value: str | None) -> tuple[str, ...] | None:
    """Order-free key. Middle initials are ignored, since some documents omit them."""
    words = re.findall(r"[^\W\d_]+", (value or "").lower())
    return tuple(sorted(word for word in words if len(word) > 1)) or None


def mrn_key(value: str | None) -> str | None:
    return re.sub(r"[^0-9a-z]", "", (value or "").lower()) or None


def lung_rads_key(value: str | None) -> str | None:
    """'Category 4B' -> '4B'."""
    match = re.search(r"\b([0-4][ABX]?)\b", (value or "").upper())
    return match.group(1) if match else None


def age_on(born: date, day: date) -> int:
    return day.year - born.year - ((day.month, day.day) < (born.month, born.day))


def compact_number(value: float | None) -> int | float | None:
    """62.0 -> 62, 4.2 -> 4.2."""
    if value is None:
        return None
    return int(value) if float(value).is_integer() else value


def format_size(dimensions_mm: list[float]) -> str | None:
    if not dimensions_mm:
        return None
    return " x ".join(f"{value:g}" for value in dimensions_mm) + " mm"
