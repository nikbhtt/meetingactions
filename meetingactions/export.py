"""CSV, JSON, Markdown and iCalendar output."""
from __future__ import annotations

import csv
import hashlib
import io
import json
from datetime import datetime, timedelta, timezone

from .model import ActionItem

FIELDS = ["task", "owner", "due", "due_text", "confidence", "speaker", "timestamp", "quote", "reviewed_by"]


def to_csv(items: list[ActionItem]) -> str:
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=FIELDS, lineterminator="\n")
    w.writeheader()
    for it in items:
        w.writerow(it.as_row())
    return buf.getvalue()


def to_json(items: list[ActionItem]) -> str:
    return json.dumps([it.as_row() for it in items], indent=2, ensure_ascii=False)


def to_markdown(items: list[ActionItem], title: str = "Action items") -> str:
    lines = [f"# {title}", "", "| # | Task | Owner | Due | Confidence |", "|---|---|---|---|---|"]
    for n, it in enumerate(items, 1):
        due = it.due.strftime("%a %d %b") if it.due else "-"
        lines.append(f"| {n} | {it.task.replace('|', '/')} | {it.owner or 'unassigned'} | {due} | {it.confidence:.2f} |")
    unassigned = sum(1 for i in items if not i.owner)
    undated = sum(1 for i in items if not i.due)
    lines += ["", f"{len(items)} items, {unassigned} without an owner, {undated} without a due date."]
    return "\n".join(lines) + "\n"


def _escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\r\n", "\\n").replace("\n", "\\n")


def _fold(line: str) -> list[str]:
    """RFC 5545: lines longer than 75 octets are folded, without splitting a UTF-8 character."""
    out, cur = [], ""
    limit = 75
    for ch in line:
        if len((cur + ch).encode()) > limit:
            out.append(cur)
            cur, limit = " " + ch, 75
        else:
            cur += ch
    out.append(cur)
    return out


def to_ics(items: list[ActionItem], *, meeting: str = "Meeting", now: datetime | None = None, remind_hour: int = 9) -> str:
    """One all-day event per dated item, on its due date, with a reminder at remind_hour that morning.

    Items without a due date are skipped (they are still in the CSV). UIDs are
    stable hashes so re-importing the same meeting updates the events instead
    of duplicating them.
    """
    stamp = (now or datetime.now(timezone.utc)).strftime("%Y%m%dT%H%M%SZ")
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//nikbhtt//meetingactions 0.1//EN", "CALSCALE:GREGORIAN", "METHOD:PUBLISH"]
    for it in items:
        if not it.due:
            continue
        uid = hashlib.sha1(f"{meeting}|{it.task}|{it.owner}".encode()).hexdigest()[:20]
        summary = f"{it.task} ({it.owner})" if it.owner else it.task
        desc = f"From {meeting}. Said by {it.source.speaker}"
        desc += f" at {it.source.start}" if it.source.start else ""
        desc += f': "{it.source.text}"'
        lines += [
            "BEGIN:VEVENT",
            f"UID:{uid}@meetingactions",
            f"DTSTAMP:{stamp}",
            f"DTSTART;VALUE=DATE:{it.due:%Y%m%d}",
            f"DTEND;VALUE=DATE:{it.due + timedelta(days=1):%Y%m%d}",
            f"SUMMARY:{_escape(summary)}",
            f"DESCRIPTION:{_escape(desc)}",
            "TRANSP:TRANSPARENT",
            "BEGIN:VALARM",
            "ACTION:DISPLAY",
            f"DESCRIPTION:{_escape('Due today: ' + it.task)}",
            f"TRIGGER:PT{remind_hour}H",
            "END:VALARM",
            "END:VEVENT",
        ]
    lines.append("END:VCALENDAR")
    return "".join(f + "\r\n" for line in lines for f in _fold(line))
