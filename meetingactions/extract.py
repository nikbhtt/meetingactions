"""Rule-based action item extraction.

Each sentence is checked for a commitment ("I'll send..."), a request
("Priya, can you..."), an assignment ("Rahul will...", "assign it to Meera")
or an explicit marker ("Action item: ..."). The owner is worked out from who
spoke, who was addressed and who answered, the due date from the sentence,
and the confidence from how strong the wording is. Meeting mechanics
("let me share my screen") and hedged or declined items are filtered or
scored down, and near-duplicates are merged.
"""
from __future__ import annotations

import re
from datetime import date

from .dates import find_due
from .model import ActionItem, Utterance

_SENT = re.compile(r"(?<=[.!?])\s+(?=[A-Z@\"'])")

_COMMIT = re.compile(
    r"\b(?:I'll|I will|I'm going to|I am going to|I can take care of|I'll take|I can take|"
    r"I'll make sure to|let me|I'll go ahead and|I'll try to|I need to|I have to|I'll get)\s+(?P<rest>.+)",
    re.I,
)
_TEAM = re.compile(
    r"\b(?:we'll|we will|we(?:\s+(?:also|still|really|definitely|then))?\s+(?:need to|should|have to|must|ought to))\s+(?P<rest>.+)",
    re.I,
)
_REQUEST = re.compile(
    r"\b(?:can you|could you|would you|can you please|could you please|please|"
    r"would you mind|I need you to|make sure you)\s+(?P<rest>.+)",
    re.I,
)
_ASSIGN = re.compile(r"\bassign(?:ed|ing)?\s+(?P<obj>[\w' -]{0,50}?)\s*to\s+@?(?P<name>[A-Z][a-z]+)\b", re.I)
_MARKER = re.compile(r"^\s*(?:action item|action|todo|to-do|next step|follow[- ]up)s?\s*[:\-]\s*(?P<rest>.+)", re.I)
_THIRD = re.compile(
    r"\b@?(?P<name>[A-Z][a-z]+)\s+(?:will|is going to|is gonna|to|can|should|owns|is on|takes)\s+(?P<rest>.+)"
)

_MECHANICS = re.compile(
    r"\b(?:share (?:my |the )?screen|stop sharing|be right back|brb|on mute|unmute|drop off|"
    r"hop off|let me (?:see|think|just|start|recap|summari[sz]e|repeat|know|ask you)|"
    r"keep (?:it|this) short|be quick|hand (?:it )?over|pass it (?:back )?to|take notes|"
    r"go back to (?:the|my) slide|next slide|let me pull (?:it|that) up|"
    r"(?:I'll|I will|let me) (?:start|kick (?:it|us|things) off|begin|wrap (?:it )?up|stop here))\b",
    re.I,
)
_NEGATION = re.compile(
    r"\b(?:won't|will not|can't|cannot|don't need to|no need to|not going to|shouldn't|"
    r"already (?:did|done|sent|fixed|shared)|didn't)\b",
    re.I,
)
_HEDGE = re.compile(r"\b(?:maybe|might|perhaps|probably|possibly|if we have time|at some point|someday|ideally|could think about)\b", re.I)
_YES = re.compile(r"^\s*(?:sure|yes|yeah|yep|ok|okay|will do|on it|absolutely|no problem|got it|done|definitely|I can|can do|happy to|of course|sounds good)\b", re.I)
_NO = re.compile(r"^\s*(?:no\b|nope|I can't|I cannot|not this week|I won't|I don't think I can|can't do)", re.I)
_VOCATIVE = re.compile(r"^\s*@?(?P<name>[A-Z][a-z]+)\s*[,:]\s*")
_TRAILING_ADDR = re.compile(r",\s*@?(?P<name>[A-Z][a-z]+)\s*[?.!]*\s*$")

_ACTION_VERBS = {
    "send", "share", "update", "fix", "review", "write", "draft", "create", "set", "schedule",
    "book", "call", "email", "check", "confirm", "prepare", "finish", "deploy", "test", "follow",
    "reach", "ask", "add", "remove", "move", "migrate", "investigate", "look", "file", "raise",
    "submit", "approve", "sign", "order", "build", "publish", "circulate", "loop", "ping",
    "organise", "organize", "plan", "get", "run", "clean", "document", "upload", "merge",
    "close", "renew", "pay", "invoice", "onboard", "train", "collect", "compile", "finalize",
    "finalise", "coordinate", "talk", "sync", "chase", "escalate", "verify", "patch", "rotate",
    "audit", "benchmark", "pull", "do", "draw", "map", "label", "tag", "configure", "install", "release", "ship", "hire", "contact", "find",
}

_STRIP_LEAD = re.compile(r"^(?:also|just|then|quickly|probably|maybe|perhaps|definitely|go ahead and|make sure to|make sure that|try to|please|kindly)\s+", re.I)


def _sentences(text: str) -> list[str]:
    return [s.strip() for s in _SENT.split(text) if s.strip()]


def _name_index(utterances: list[Utterance]) -> dict[str, str]:
    """First name and full name (lower-case) -> speaker label."""
    idx: dict[str, str] = {}
    for u in utterances:
        if u.speaker == "Unknown":
            continue
        idx[u.speaker.lower()] = u.speaker
        idx.setdefault(u.speaker.split()[0].lower(), u.speaker)
    return idx


def _clean_task(rest: str, due_text: str) -> str:
    t = rest.strip()
    if due_text:
        t = re.sub(r"\s*(?:\b(?:by|before|on|until|till|for|no later than|latest by)\s+)?" + re.escape(due_text), "", t, flags=re.I)
    t = re.sub(r"[?.!]+$", "", t).strip()
    t = re.sub(r",?\s*(?:please|okay|ok|right|yeah)\s*$", "", t, flags=re.I)
    t = re.sub(r",\s*@?[A-Z][a-z]+$", "", t)  # trailing vocative ("..., Priya")
    for _ in range(3):
        t = _STRIP_LEAD.sub("", t)
    t = re.sub(r"\s+", " ", t).strip(" ,;:-")
    return t[:1].upper() + t[1:] if t else t


def _first_verb(task: str) -> str:
    w = re.findall(r"[A-Za-z]+", task.lower())
    return w[0] if w else ""


def _candidate(sentence: str, u: Utterance, names: dict[str, str]):
    """Return (rest, owner, base_confidence, kind) or None."""
    m = _MARKER.match(sentence)
    if m:
        rest = m.group("rest")
        owner = None
        t = re.match(r"@?(?P<name>[A-Z][a-z]+)\s+(?:to|will)\s+(?P<rest>.+)", rest)
        if t and t.group("name").lower() in names:
            owner, rest = names[t.group("name").lower()], t.group("rest")
        return rest, owner, 0.85, "marker"
    m = _ASSIGN.search(sentence)
    if m and m.group("name").lower() in names:
        return m.group("obj").strip() or "it", names[m.group("name").lower()], 0.8, "assign"
    m = _COMMIT.search(sentence)
    if m:
        return m.group("rest"), u.speaker, 0.7, "commit"
    m = _REQUEST.search(sentence)
    if m:
        owner = None
        v = _VOCATIVE.match(sentence) or _TRAILING_ADDR.search(sentence)
        if v and v.group("name").lower() in names:
            owner = names[v.group("name").lower()]
        return m.group("rest"), owner, 0.6, "request"
    m = _THIRD.search(sentence)
    if m and m.group("name").lower() in names and names[m.group("name").lower()] != u.speaker:
        return m.group("rest"), names[m.group("name").lower()], 0.65, "third"
    m = _TEAM.search(sentence)
    if m:
        return m.group("rest"), None, 0.45, "team"
    return None


def _jaccard(a: str, b: str) -> float:
    sa, sb = set(re.findall(r"\w+", a.lower())), set(re.findall(r"\w+", b.lower()))
    return len(sa & sb) / len(sa | sb) if sa and sb else 0.0


def extract_actions(utterances: list[Utterance], meeting_date: date, *, min_confidence: float = 0.0) -> list[ActionItem]:
    names = _name_index(utterances)
    items: list[ActionItem] = []
    for pos, u in enumerate(utterances):
        nxt = utterances[pos + 1] if pos + 1 < len(utterances) else None
        for sentence in _sentences(u.text):
            if _MECHANICS.search(sentence):
                continue
            cand = _candidate(sentence, u, names)
            if not cand:
                continue
            rest, owner, conf, kind = cand
            reasons = [kind]
            if _NEGATION.search(sentence):
                continue
            if kind == "assign" and _reassign(items, rest, owner, u):
                continue
            if sentence.rstrip().endswith("?") and kind not in ("request", "marker"):
                continue  # "Will we ship on Friday?" is a question, not a commitment
            due, due_text = find_due(sentence, meeting_date)
            task = _clean_task(rest, due_text)
            if len(task.split()) < 2:
                continue
            verb = _first_verb(task)
            if kind == "commit" and verb not in _ACTION_VERBS and _attach_followup(items, u, due, due_text):
                continue
            if verb in _ACTION_VERBS:
                conf += 0.1
                reasons.append("action verb")
            elif kind in ("commit", "team", "third"):
                conf -= 0.15
                reasons.append("no action verb")
            if _HEDGE.search(sentence):
                conf -= 0.2
                reasons.append("hedged")
            if due:
                conf += 0.1
                reasons.append("due date")
            # The reply decides a lot: "Sure, will do" confirms, "No" declines.
            if nxt and nxt.speaker != u.speaker and kind in ("request", "team", "third", "marker", "assign"):
                if _YES.match(nxt.text):
                    if owner is None:
                        owner = nxt.speaker
                    if owner == nxt.speaker:
                        conf += 0.15
                        reasons.append("confirmed by owner")
                elif _NO.match(nxt.text) and (owner is None or owner == nxt.speaker):
                    conf -= 0.4
                    reasons.append("declined")
            if owner:
                conf += 0.05
            conf = round(max(0.0, min(conf, 0.99)), 2)
            items.append(ActionItem(task, owner, due, conf, u, due_text, reasons))
    items = _dedupe(items)
    return [i for i in items if i.confidence >= min_confidence]


def _reassign(items: list[ActionItem], obj: str, owner: str, u: Utterance) -> bool:
    """"Assign it / the review to Vikram": move a recent item instead of creating a new one."""
    pronoun = obj.lower() in ("it", "this", "that", "")
    obj_words = set(re.findall(r"[a-z]{4,}", obj.lower())) - {"this", "that", "then"}
    for it in reversed(items):
        if u.index - it.source.index > 3:
            break
        if pronoun or obj_words & set(re.findall(r"[a-z]{4,}", it.task.lower())):
            it.owner = owner
            it.confidence = round(min(0.99, max(it.confidence, 0.6) + 0.2), 2)
            it.reasons.append(f"reassigned by {u.speaker}")
            return True
    return False


def _attach_followup(items: list[ActionItem], u: Utterance, due, due_text: str) -> bool:
    """"Yes, I'll have a first version ready by 22 Dec" after a request: add the date to that request."""
    for it in reversed(items):
        if it.source.index == u.index - 1 and it.owner == u.speaker:
            if due and not it.due:
                it.due, it.due_text = due, due_text
                it.confidence = round(min(0.99, it.confidence + 0.05), 2)
            it.reasons.append("owner gave timeline")
            return True
        if it.source.index < u.index - 1:
            break
    return False


def _dedupe(items: list[ActionItem]) -> list[ActionItem]:
    kept: list[ActionItem] = []
    for it in items:
        for k in kept:
            if (k.owner == it.owner or k.owner is None or it.owner is None) and _jaccard(k.task, it.task) >= 0.6:
                k.owner = k.owner or it.owner
                k.due = k.due or it.due
                k.due_text = k.due_text or it.due_text
                k.confidence = max(k.confidence, it.confidence)
                k.reasons.append("merged duplicate")
                break
        else:
            kept.append(it)
    return kept
