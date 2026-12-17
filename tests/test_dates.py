from datetime import date

import pytest

from meetingactions.dates import find_due

from conftest import THU


@pytest.mark.parametrize("text,expected", [
    ("send it today", date(2026, 12, 17)),
    ("by EOD please", date(2026, 12, 17)),
    ("I'll do it tomorrow", date(2026, 12, 18)),
    ("day after tomorrow works", date(2026, 12, 19)),
    ("by Friday", date(2026, 12, 18)),
    ("by Thursday", date(2026, 12, 17)),          # said on Thursday: today
    ("before Monday", date(2026, 12, 21)),
    ("next Friday", date(2026, 12, 25)),          # not tomorrow
    ("next Monday", date(2026, 12, 21)),
    ("end of week", date(2026, 12, 18)),
    ("by end of month", date(2026, 12, 31)),
    ("next week", date(2026, 12, 25)),
    ("in two days", date(2026, 12, 19)),
    ("in 3 business days", date(2026, 12, 22)),
    ("in a week", date(2026, 12, 24)),
    ("on 2027-01-04", date(2027, 1, 4)),
    ("by 22 Dec", date(2026, 12, 22)),
    ("by 5th January", date(2027, 1, 5)),         # December meeting: next year
    ("Jan 15", date(2027, 1, 15)),
])
def test_relative_and_absolute_dates(text, expected):
    assert find_due(text, THU)[0] == expected


def test_no_date_and_invalid_date():
    assert find_due("update the dashboard", THU) == (None, "")
    assert find_due("by 31 Feb", THU)[0] is None


def test_earliest_phrase_wins():
    due, phrase = find_due("send the draft tomorrow and the final by Friday", THU)
    assert due == date(2026, 12, 18) and phrase == "tomorrow"
