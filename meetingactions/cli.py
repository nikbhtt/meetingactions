"""Command line: meetingactions TRANSCRIPT [options]

Exit codes: 0 all items have an owner and a due date, 1 some items are
missing an owner or due date (useful to nudge the organiser), 2 bad input.
"""
from __future__ import annotations

import argparse
import re
import sys
from datetime import date
from pathlib import Path

from .export import to_csv, to_ics, to_json, to_markdown
from .extract import extract_actions
from .review import OpenAICompatibleReviewer, StubReviewer, review
from .transcript import load_transcript


def _meeting_date(arg: str | None, path: Path) -> date:
    if arg:
        return date.fromisoformat(arg)
    m = re.search(r"(\d{4}-\d{2}-\d{2})", path.name)
    return date.fromisoformat(m.group(1)) if m else date.today()


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="meetingactions", description="Turn a meeting transcript into action items.")
    p.add_argument("transcript", help=".vtt, .srt or .txt transcript")
    p.add_argument("--date", help="meeting date YYYY-MM-DD (default: from the file name, else today)")
    p.add_argument("--format", choices=["md", "csv", "json"], default="md")
    p.add_argument("--out", help="write the report here instead of stdout")
    p.add_argument("--ics", help="also write dated items as calendar reminders to this .ics file")
    p.add_argument("--min-confidence", type=float, default=0.5)
    p.add_argument("--review", choices=["none", "stub", "llm"], default="none",
                   help="send borderline items to a reviewer; llm uses MEETINGACTIONS_LLM_URL/KEY/MODEL")
    a = p.parse_args(argv)

    path = Path(a.transcript)
    try:
        utts = load_transcript(path)
        meeting = _meeting_date(a.date, path)
    except (OSError, UnicodeDecodeError, ValueError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    if not utts:
        print("error: no speaker turns found in the transcript", file=sys.stderr)
        return 2

    floor = min(a.min_confidence, 0.4) if a.review != "none" else a.min_confidence
    items = extract_actions(utts, meeting, min_confidence=floor)
    if a.review != "none":
        reviewer = StubReviewer() if a.review == "stub" else OpenAICompatibleReviewer()
        items, stats = review(items, utts, reviewer)
        print(f"review: {stats['sent']} sent, {stats['kept']} kept, {stats['dropped']} dropped, {stats['ignored']} ignored", file=sys.stderr)
        items = [i for i in items if i.confidence >= a.min_confidence]

    title = f"Action items: {path.stem} ({meeting:%d %b %Y})"
    report = {"md": lambda: to_markdown(items, title), "csv": lambda: to_csv(items), "json": lambda: to_json(items)}[a.format]()
    if a.out:
        Path(a.out).write_text(report, encoding="utf-8")
    else:
        sys.stdout.write(report)
    if a.ics:
        Path(a.ics).write_text(to_ics(items, meeting=path.stem), encoding="utf-8", newline="")
    return 1 if any(not i.owner or not i.due for i in items) else 0
