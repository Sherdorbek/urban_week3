"""T3: parse the POS values. Every function raises ValueError for a value it can't accept."""

from __future__ import annotations

import datetime as dt
import re
from decimal import Decimal
from zoneinfo import ZoneInfo

TZ = ZoneInfo("Asia/Tashkent")

LOCAL_FORMATS = (
    (r"[0-9]{4}-[0-9]{2}-[0-9]{2} [0-9]{2}:[0-9]{2}:[0-9]{2}", "%Y-%m-%d %H:%M:%S"),
    (r"[0-9]{2}\.[0-9]{2}\.[0-9]{4} [0-9]{2}:[0-9]{2}:[0-9]{2}", "%d.%m.%Y %H:%M:%S"),
)

OFFSET_SHAPE = r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(Z|[+-][0-9]{2}:[0-9]{2})"


def parse_sold_at(text: str) -> dt.datetime:
    """'2026-12-05 14:40:47', '05.12.2026 14:40:47' (Tashkent), '2026-12-05T09:40:47Z',
    '2026-12-05T14:40:47+05:00'  ->  timezone-aware datetime in Asia/Tashkent."""

    for shape, fmt in LOCAL_FORMATS:
        if re.fullmatch(shape, text):
            return dt.datetime.strptime(text, fmt).replace(tzinfo=TZ)

    if re.fullmatch(OFFSET_SHAPE, text):
        return dt.datetime.fromisoformat(text).astimezone(TZ)

    raise ValueError(f"Unrecognized datetime format: {text!r}")


def business_date_of(ts: dt.datetime) -> dt.date:
    """The business day of a timestamp: it runs from 04:00 to 03:59:59 next day, Tashkent time."""
    return (ts.astimezone(TZ) - dt.timedelta(hours=4)).date()


def parse_decimal(text: str) -> Decimal:
    """'12500' -> 12500, '0,848' -> 0.848, '-2' -> -2. Anything else -> ValueError."""
    number = text.replace(",", ".")
    body = number.removeprefix("-")
    parts = body.split(".")

    if len(parts) > 2 or not all(p.isascii() and p.isdigit() for p in parts):
        raise ValueError(f"Couldn't convert text to number: {text!r}")
    return Decimal(number)


def parse_qty(text: str, unit: str) -> Decimal:
    """Not 0; a whole number when unit == 'pcs'. Negative = refund."""
    qty = parse_decimal(text)
    if qty == 0 or (qty % 1 != 0 and unit == "pcs"):
        raise ValueError(f"Invalid quantity : {text!r}")
    return qty


def parse_price(text: str) -> Decimal:
    """Greater than 0."""
    price = parse_decimal(text)
    if price <= 0:
        raise ValueError(f"Price must be positive : {text!r}")
    return price


def parse_discount(text: str) -> Decimal:
    """'' -> 0, '0.15' / '0,15' / '15%' -> 0.15. Must be >= 0 and < 1."""
    if text == "":
        return Decimal("0")
    is_p = text[-1] == '%'
    if is_p:
        text = text[:-1]
    d = parse_decimal(text) / (100**is_p)
    if d < 0 or d >= 1:
        raise ValueError(f"Discount must fall between 0 and 1 : {text!r}")
    return d
