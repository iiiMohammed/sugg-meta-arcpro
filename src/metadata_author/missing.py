# SPDX-License-Identifier: Apache-2.0
"""Decide which stored values stand for "no value", from the other values around them."""
import struct
from datetime import UTC, date, datetime, time

_SINGLE_LOW, _DOUBLE_LOW = -3.4028234663852886e38, -1.7976931348623157e308
_NEGATIVE = (-99, -999, -9999, -99999, -999999, -99.9, -999.9, -9999.9, -99.99, -999.99, -9999.99,
             -32768, -2147483648, _SINGLE_LOW, _DOUBLE_LOW)
# Whole numbers such as 999 and 9999 are left out: real counts, prices and codes reach them.
_POSITIVE = (999.9, 9999.9, 99.99, 999.99, 9999.99)
_ALWAYS = ("N/A", "n/a", "#N/A", "<Null>", "<null>", "NULL", "null", "NaN", "nan",
           # Not filled in, in French, Spanish and German
           "Non renseign\u00e9", "non renseign\u00e9", "Non renseign\u00e9e", "n.c.", "Sin datos", "sin datos", "Keine Angabe", "k. A.", "k.A.",
           # A lone sign, or what a web form writes for an empty field
           "-", "--", ".", "undefined")
# What a form or survey writes for an answer that nobody has. "Not available" is left out: a service can be that.
_PHRASES = ("no data", "not known", "unknown", "not recorded", "not specified", "not stated",
            # The same in Arabic: unknown, not specified and no data
            "\u063a\u064a\u0631 \u0645\u0639\u0631\u0648\u0641", "\u063a\u064a\u0631 \u0645\u062d\u062f\u062f",
            "\u0644\u0627 \u062a\u0648\u062c\u062f \u0628\u064a\u0627\u0646\u0627\u062a")
_ALWAYS += tuple({form for phrase in _PHRASES for form in (phrase, phrase.capitalize(), phrase.title(), phrase.upper())})
_TEXT_NUMBERS = ("-99", "-999", "-9999", "-99999", "-999.9", "-9999.0", "-999.0")
FIRST_DAYS = (date(1899, 12, 30), date(1900, 1, 1), date(1970, 1, 1))
_LAST_DAY = date(9999, 12, 31)
# Registers of land and addresses close a record that is still valid with one of these days.
_FAR_DAYS = (date(2999, 12, 31), date(3000, 1, 1))
_LAST_TIMES = (time(), time(23, 59, 59), time(23, 59, 59, 999000), time(23, 59, 59, 997000), time.max)


def single(value):
    """Return a number as single precision stores it."""
    return struct.unpack("f", struct.pack("f", value))[0] if abs(value) <= -_SINGLE_LOW else value


_SPELLING = {spelling: value for value in (*_NEGATIVE, *_POSITIVE) for spelling in (single(value), value)}
_SPELLING |= {value: value for value in (*_ALWAYS, *_TEXT_NUMBERS, "NA")}
_SPELLING |= {spelling: day for day in (*FIRST_DAYS, *_FAR_DAYS) for spelling in (day, datetime.combine(day, time()))}
_SPELLING |= {spelling: _LAST_DAY for spelling in (_LAST_DAY, *(datetime.combine(_LAST_DAY, t, zone)
                                                            for t in _LAST_TIMES for zone in (None, UTC)))}
CANDIDATES = frozenset(_SPELLING)


def canonical(value):
    """Return -999.9 for the nearest single-precision number and the day for a placeholder date."""
    return _SPELLING.get(value, value)


def judge(value, count, low, high, *, coordinate, money, minus, capitals, empty):
    """Return True for a marker, False for an ordinary value and None when only another column can tell.

    low and high are the extremes of the column without its candidates.
    """
    if isinstance(value, str):
        if value in _ALWAYS:
            return True
        if empty:
            return None
        # NA is also Namibia and North America, so a column of short codes keeps it.
        return not capitals if value == "NA" else not minus
    if isinstance(value, date):
        if value == _LAST_DAY or value in _FAR_DAYS:
            return True
        if count < 2:
            return False
        if empty:
            return None
        first = low.date() if isinstance(low, datetime) else low
        return first.year >= value.year + 10
    if coordinate and value > -100:
        return False
    if value > 0:
        if count < 2 or money:
            return False
        return None if empty else 0 <= low and high < value / 10
    if empty:
        return True if value <= -999 and count > 1 else None
    if value > -100:
        return (True if count > 1 else None) if low >= 0 else False
    return low > value / 2
