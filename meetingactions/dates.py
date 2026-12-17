"""Find a due date in an English sentence, relative to the meeting date.

Handles: today / EOD / tonight, tomorrow, day after tomorrow, weekday names
("by Friday", "next Monday"), end of week / month, next week, "in 3 days",
"in two weeks", ISO dates and "20 Dec" / "Dec 20" / "20th December".
"by Friday" on a Friday means today; "next Friday" always means the
following week's Friday.
"""
from __future__ import annotations

import calendar
import re
from datetime import date, timedelta

WEEKDAYS = {name.lower(): i for i, name in enumerate(calendar.day_name)}
WEEKDAYS.update({name.lower(): i for i, name in enumerate(calendar.day_abbr)})
MONTHS = {name.lower(): i for i, name in enumerate(calendar.month_name) if name}
MONTHS.update({name.lower(): i for i, name in enumerate(calendar.month_abbr) if name})
MONTHS["sept"] = 9
NUMBERS = {"one": 1, "a": 1, "an": 1, "two": 2, "three": 3, "four": 4, "five": 5,
           "six": 6, "seven": 7, "ten": 10, "couple of": 2, "few": 3}

_MON = "|".join(sorted(MONTHS, key=len, reverse=True))
_DAY = "|".join(sorted(WEEKDAYS, key=len, reverse=True))
_NUM = r"\d+|" + "|".join(sorted(NUMBERS, key=len, reverse=True))

_PATTERNS: list[tuple[str, re.Pattern]] = [
    ("iso", re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b")),
    ("day_month", re.compile(rf"\b(\d{{1,2}})(?:st|nd|rd|th)?\s+(?:of\s+)?({_MON})\b", re.I)),
    ("month_day", re.compile(rf"\b({_MON})\.?\s+(\d{{1,2}})(?:st|nd|rd|th)?\b", re.I)),
    ("day_after", re.compile(r"\bday after tomorrow\b", re.I)),
    ("tomorrow", re.compile(r"\b(?:tomorrow|tmrw|tmr)\b", re.I)),
    ("today", re.compile(r"\b(?:today|tonight|eod|end of (?:the )?day|this evening|asap)\b", re.I)),
    ("in_n", re.compile(rf"\bin\s+(?:the\s+next\s+)?({_NUM})\s+(day|week|business day|working day)s?\b", re.I)),
    ("eow", re.compile(r"\b(?:end of (?:the |this )?week|eow|this week)\b", re.I)),
    ("eom", re.compile(r"\b(?:end of (?:the |this )?month|eom|month[- ]end)\b", re.I)),
    ("next_week", re.compile(r"\bnext week\b", re.I)),
    ("next_day", re.compile(rf"\bnext\s+({_DAY})\b", re.I)),
    ("this_day", re.compile(rf"\b(?:by|on|before|until|this|till|for)\s+({_DAY})\b", re.I)),
]


def _next_weekday(d: date, wd: int, *, allow_today: bool) -> date:
    delta = (wd - d.weekday()) % 7
    if delta == 0 and not allow_today:
        delta = 7
    return d + timedelta(days=delta)


def _add_business_days(d: date, n: int) -> date:
    while n > 0:
        d += timedelta(days=1)
        if d.weekday() < 5:
            n -= 1
    return d


def _year_for(meeting: date, month: int, day: int) -> date | None:
    try:
        cand = date(meeting.year, month, day)
    except ValueError:
        return None
    # A date more than two months in the past most likely means next year
    # ("by 5 Jan" said in December).
    if (meeting - cand).days > 60:
        try:
            cand = date(meeting.year + 1, month, day)
        except ValueError:
            return None
    return cand


def find_due(text: str, meeting: date) -> tuple[date | None, str]:
    """Return (due date, matched phrase). The earliest match in the text wins."""
    best: tuple[int, date, str] | None = None
    for kind, pat in _PATTERNS:
        for m in pat.finditer(text):
            d = _resolve(kind, m, meeting)
            if d is None:
                continue
            if best is None or m.start() < best[0]:
                best = (m.start(), d, m.group(0).strip())
            break
    if best is None:
        return None, ""
    return best[1], best[2]


def _num(s: str) -> int:
    s = s.lower()
    return int(s) if s.isdigit() else NUMBERS[s]


def _resolve(kind: str, m: re.Match, meeting: date) -> date | None:
    if kind == "iso":
        try:
            return date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        except ValueError:
            return None
    if kind == "day_month":
        return _year_for(meeting, MONTHS[m.group(2).lower()], int(m.group(1)))
    if kind == "month_day":
        return _year_for(meeting, MONTHS[m.group(1).lower()], int(m.group(2)))
    if kind == "today":
        return meeting
    if kind == "tomorrow":
        return meeting + timedelta(days=1)
    if kind == "day_after":
        return meeting + timedelta(days=2)
    if kind == "in_n":
        n, unit = _num(m.group(1)), m.group(2).lower()
        if unit == "week":
            return meeting + timedelta(weeks=n)
        if unit in ("business day", "working day"):
            return _add_business_days(meeting, n)
        return meeting + timedelta(days=n)
    if kind == "eow":
        return _next_weekday(meeting, 4, allow_today=True)  # Friday
    if kind == "eom":
        return date(meeting.year, meeting.month, calendar.monthrange(meeting.year, meeting.month)[1])
    if kind == "next_week":
        # Monday of next week is too early for "next week"; use its Friday.
        monday = meeting + timedelta(days=7 - meeting.weekday())
        return monday + timedelta(days=4)
    if kind == "next_day":
        wd = WEEKDAYS[m.group(1).lower()]
        this = _next_weekday(meeting, wd, allow_today=False)
        # "next Friday" said on a Wednesday means Friday of next week.
        return this + timedelta(days=7) if (this - meeting).days < 7 and this.isocalendar()[1] == meeting.isocalendar()[1] else this
    if kind == "this_day":
        return _next_weekday(meeting, WEEKDAYS[m.group(1).lower()], allow_today=True)
    return None
