"""Small helpers for months written as 'YYYY-MM'."""
import calendar
import re
from datetime import date


def parse_month(text):
    """Accept '2025-03' or '2025-03-01' and return '2025-03'."""
    match = re.fullmatch(r"(\d{4})-(\d{2})(?:-(\d{2}))?", (text or "").strip())
    if not match:
        raise ValueError("Write the month like 2025-03.")
    year, month, day = int(match[1]), int(match[2]), int(match[3] or 1)
    try:
        date(year, month, day)
    except ValueError:
        raise ValueError(f"{text.strip()} is not a real date.") from None
    if not 2000 <= year <= 2100:
        raise ValueError("The year must be between 2000 and 2100.")
    return f"{year:04d}-{month:02d}"


def month_of(day):
    return f"{day.year:04d}-{day.month:02d}"


def first_day(month):
    return date(int(month[:4]), int(month[5:]), 1)


def shift(month, by):
    index = int(month[:4]) * 12 + int(month[5:]) - 1 + by
    return f"{index // 12:04d}-{index % 12 + 1:02d}"


def days_in(month):
    return calendar.monthrange(int(month[:4]), int(month[5:]))[1]


def month_name(month, short=False):
    names = calendar.month_abbr if short else calendar.month_name
    return f"{names[int(month[5:])]} {month[:4]}"
