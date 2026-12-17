"""Optional LLM review of borderline items.

Only items whose rule confidence falls in a middle band are sent, together
with the surrounding transcript lines, so most meetings cost one small call
or none. The reply must be JSON that passes validation: an unknown id, an
owner who was not in the meeting or a malformed reply is ignored and the rule
result stands. ``StubReviewer`` is deterministic and used in tests and demos;
``OpenAICompatibleReviewer`` talks to any chat-completions endpoint with the
standard library only.
"""
from __future__ import annotations

import json
import os
import re
import urllib.request
from typing import Protocol

from .model import ActionItem, Utterance

PROMPT = """You review candidate action items extracted from a meeting transcript.
For each candidate decide if it is a real task someone agreed to do.
Reply with JSON only: {"items": [{"id": <int>, "keep": <bool>, "task": <short imperative string>, "owner": <participant name or null>}]}
Participants: %s

Candidates:
%s

Transcript context:
%s
"""


class Reviewer(Protocol):
    name: str

    def complete(self, prompt: str) -> str: ...


class StubReviewer:
    """Keeps a candidate when its task starts with a concrete verb. Offline and deterministic."""

    name = "stub"
    VERBS = ("send", "share", "update", "fix", "review", "write", "draft", "book", "schedule", "check", "confirm", "prepare", "email", "call", "follow")

    def complete(self, prompt: str) -> str:
        block = prompt.split("Candidates:\n", 1)[1].split("\n\nTranscript context:", 1)[0]
        out = []
        for line in block.splitlines():
            m = re.match(r"\[(\d+)\] (.*?) \| owner=", line)
            if m:
                out.append({"id": int(m.group(1)), "keep": m.group(2).lower().startswith(self.VERBS)})
        return json.dumps({"items": out})


class OpenAICompatibleReviewer:
    name = "llm"

    def __init__(self, url: str | None = None, key: str | None = None, model: str | None = None, timeout: float = 30):
        self.url = url or os.environ["MEETINGACTIONS_LLM_URL"]
        self.key = key or os.environ.get("MEETINGACTIONS_LLM_KEY", "")
        self.model = model or os.environ.get("MEETINGACTIONS_LLM_MODEL", "gpt-4o-mini")
        self.timeout = timeout

    def complete(self, prompt: str) -> str:
        body = json.dumps({
            "model": self.model,
            "temperature": 0,
            "response_format": {"type": "json_object"},
            "messages": [{"role": "user", "content": prompt}],
        }).encode()
        req = urllib.request.Request(self.url, body, {"Content-Type": "application/json", "Authorization": f"Bearer {self.key}"})
        with urllib.request.urlopen(req, timeout=self.timeout) as r:
            return json.load(r)["choices"][0]["message"]["content"]


def _context(utts: list[Utterance], items: list[ActionItem], window: int = 1) -> str:
    keep: set[int] = set()
    for it in items:
        keep.update(range(it.source.index - window, it.source.index + window + 1))
    return "\n".join(f"{u.speaker}: {u.text}" for u in utts if u.index in keep)


def review(items: list[ActionItem], utts: list[Utterance], reviewer: Reviewer, *, low: float = 0.4, high: float = 0.75) -> tuple[list[ActionItem], dict]:
    band = [i for i in items if low <= i.confidence < high]
    stats = {"sent": len(band), "kept": 0, "dropped": 0, "ignored": 0}
    if not band:
        return items, stats
    participants = sorted({u.speaker for u in utts})
    lines = "\n".join(f"[{n}] {it.task} | owner={it.owner or 'unknown'} | quote={it.source.text!r}" for n, it in enumerate(band))
    try:
        data = json.loads(reviewer.complete(PROMPT % (", ".join(participants), lines, _context(utts, band))))
        answers = data["items"] if isinstance(data, dict) else None
        if not isinstance(answers, list):
            raise ValueError("no items list")
    except Exception:
        stats["ignored"] = len(band)
        return items, stats
    drop: set[int] = set()
    seen: set[int] = set()
    for a in answers:
        if not isinstance(a, dict) or not isinstance(a.get("id"), int) or not 0 <= a["id"] < len(band) or a["id"] in seen or not isinstance(a.get("keep"), bool):
            stats["ignored"] += 1
            continue
        seen.add(a["id"])
        it = band[a["id"]]
        it.reviewed_by = reviewer.name
        if not a["keep"]:
            drop.add(id(it))
            stats["dropped"] += 1
            continue
        stats["kept"] += 1
        it.confidence = round(min(0.95, it.confidence + 0.15), 2)
        if isinstance(a.get("task"), str) and 2 <= len(a["task"].split()) <= 25:
            it.task = a["task"].strip()
        if isinstance(a.get("owner"), str) and a["owner"] in participants:
            it.owner = a["owner"]
    return [i for i in items if id(i) not in drop], stats
