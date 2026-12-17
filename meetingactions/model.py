from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date


@dataclass(frozen=True)
class Utterance:
    speaker: str
    text: str
    start: str = ""  # "HH:MM:SS" when the transcript has timestamps
    index: int = 0


@dataclass
class ActionItem:
    task: str
    owner: str | None
    due: date | None
    confidence: float
    source: Utterance
    due_text: str = ""
    reasons: list[str] = field(default_factory=list)
    reviewed_by: str = "rules"

    def as_row(self) -> dict:
        return {
            "task": self.task,
            "owner": self.owner or "",
            "due": self.due.isoformat() if self.due else "",
            "due_text": self.due_text,
            "confidence": f"{self.confidence:.2f}",
            "speaker": self.source.speaker,
            "timestamp": self.source.start,
            "quote": self.source.text,
            "reviewed_by": self.reviewed_by,
        }
