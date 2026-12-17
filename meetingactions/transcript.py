"""Parse meeting transcripts into speaker turns.

Supported inputs:
- WebVTT exports from Teams, Zoom and Google Meet (``<v Name>`` voice tags or
  ``Name: text`` cue lines),
- SRT files whose cue text starts with ``Name:``,
- plain text with one turn per line: ``Name: text`` or ``[00:01:02] Name: text``.

Consecutive cues from the same speaker are merged so that a sentence split
across cues is seen as one turn.
"""
from __future__ import annotations

import re
from pathlib import Path

from .model import Utterance

_TS = r"(\d{1,2}:)?\d{1,2}:\d{2}(?:[.,]\d{1,3})?"
_CUE_TIME = re.compile(rf"^\s*(?P<start>{_TS})\s*-->\s*{_TS}")
_VOICE = re.compile(r"^<v(?:\.[^ >]*)?\s+(?P<name>[^>]+)>(?P<text>.*?)(?:</v>)?$")
_SPEAKER = re.compile(
    r"^\s*(?:\[(?P<ts>[\d:.,]+)\]\s*)?(?P<name>[A-Z][\w .'-]{0,40}?)\s*:\s+(?P<text>\S.*)$"
)
_TAG = re.compile(r"</?[^>]+>")


def _norm_ts(ts: str | None) -> str:
    if not ts:
        return ""
    ts = re.split(r"[.,]", ts)[0]
    parts = ts.split(":")
    if len(parts) == 2:
        parts.insert(0, "0")
    return ":".join(p.zfill(2) for p in parts)


def _merge(turns: list[tuple[str, str, str]]) -> list[Utterance]:
    merged: list[list[str]] = []
    for speaker, text, start in turns:
        text = " ".join(text.split())
        if not text:
            continue
        if merged and merged[-1][0] == speaker:
            merged[-1][1] += " " + text
        else:
            merged.append([speaker, text, start])
    return [Utterance(s, t, ts, i) for i, (s, t, ts) in enumerate(merged)]


def _parse_cues(lines: list[str]) -> list[Utterance]:
    turns: list[tuple[str, str, str]] = []
    start = ""
    last_speaker = "Unknown"
    in_cue = False
    for raw in lines:
        line = raw.strip()
        m = _CUE_TIME.match(line)
        if m:
            start, in_cue = _norm_ts(m.group("start")), True
            continue
        if not line:
            in_cue = False
            continue
        if not in_cue:
            continue  # WEBVTT header, NOTE blocks, cue numbers
        v = _VOICE.match(line)
        if v:
            last_speaker = v.group("name").strip()
            turns.append((last_speaker, _TAG.sub("", v.group("text")), start))
            continue
        s = _SPEAKER.match(_TAG.sub("", line))
        if s:
            last_speaker = s.group("name").strip()
            turns.append((last_speaker, s.group("text"), start))
        else:
            turns.append((last_speaker, _TAG.sub("", line), start))
    return _merge(turns)


def _parse_plain(lines: list[str]) -> list[Utterance]:
    turns: list[tuple[str, str, str]] = []
    for raw in lines:
        if not raw.strip():
            continue
        s = _SPEAKER.match(raw)
        if s:
            turns.append((s.group("name").strip(), s.group("text"), _norm_ts(s.group("ts"))))
        elif turns:  # wrapped continuation line
            sp, tx, ts = turns[-1]
            turns[-1] = (sp, tx + " " + raw.strip(), ts)
    return _merge(turns)


def parse_transcript(text: str) -> list[Utterance]:
    lines = text.lstrip("\ufeff").splitlines()
    if any(_CUE_TIME.match(l) for l in lines[:50]):
        return _parse_cues(lines)
    return _parse_plain(lines)


def load_transcript(path: str | Path) -> list[Utterance]:
    return parse_transcript(Path(path).read_text(encoding="utf-8"))
