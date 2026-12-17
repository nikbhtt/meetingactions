"""Extract action items from meeting transcripts."""
from .model import ActionItem, Utterance
from .transcript import parse_transcript
from .extract import extract_actions

__all__ = ["ActionItem", "Utterance", "parse_transcript", "extract_actions"]
__version__ = "0.1.0"
