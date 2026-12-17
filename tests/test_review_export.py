import json
from datetime import datetime, timezone

from meetingactions import extract_actions
from meetingactions.cli import main
from meetingactions.export import to_csv, to_ics
from meetingactions.review import StubReviewer, review
from meetingactions.transcript import parse_transcript

from conftest import THU

TEXT = ("Asha: We need to update the pricing page.\n"
        "Rahul: Hmm, interesting.\n"
        "Asha: We need to plan the roadmap offsite.\n"
        "Meera: Hmm.\n")


class FakeLLM:
    name = "llm"

    def __init__(self, reply):
        self.reply, self.prompts = reply, []

    def complete(self, prompt):
        self.prompts.append(prompt)
        return self.reply


def test_review_sends_only_borderline_items_and_validates_reply():
    utts = parse_transcript(TEXT)
    items = extract_actions(utts, THU)
    assert all(0.4 <= i.confidence < 0.75 for i in items)
    reply = json.dumps({"items": [
        {"id": 0, "keep": True, "task": "Update the pricing page copy", "owner": "Rahul"},
        {"id": 1, "keep": False},
        {"id": 7, "keep": True},                      # unknown id
        {"id": 0, "keep": False},                     # duplicate id
    ]})
    llm = FakeLLM(reply)
    out, stats = review(items, utts, llm)
    assert len(llm.prompts) == 1 and "Participants: Asha, Meera, Rahul" in llm.prompts[0]
    assert [i.task for i in out] == ["Update the pricing page copy"]
    assert out[0].reviewed_by == "llm"
    assert stats == {"sent": 2, "kept": 1, "dropped": 1, "ignored": 2}


def test_review_rejects_unknown_owner_and_survives_bad_json():
    utts = parse_transcript(TEXT)
    items = extract_actions(utts, THU)
    out, _ = review(items, utts, FakeLLM('{"items": [{"id": 0, "keep": true, "owner": "Mallory"}]}'))
    assert out[0].owner is None and out[0].reviewed_by == "llm"
    before = [(i.task, i.owner, i.confidence) for i in extract_actions(utts, THU)]
    out, stats = review(extract_actions(utts, THU), utts, FakeLLM("not json"))
    assert [(i.task, i.owner, i.confidence) for i in out] == before and stats["ignored"] == 2


def test_stub_reviewer_is_deterministic():
    utts = parse_transcript(TEXT)
    out, stats = review(extract_actions(utts, THU), utts, StubReviewer())
    assert [i.task for i in out] == ["Update the pricing page"] and stats["dropped"] == 1


def test_csv_and_ics_output():
    items = extract_actions(parse_transcript(
        "Asha: I'll send the très long quarterly business review deck, with appendix; charts too, to the board by Friday.\n"
        "Rahul: Please check the logs.\nMeera: Sure.\n"), THU)
    csv_text = to_csv(items)
    assert csv_text.splitlines()[0].startswith("task,owner,due")
    ics = to_ics(items, meeting="sync", now=datetime(2026, 12, 17, tzinfo=timezone.utc))
    assert ics.count("BEGIN:VEVENT") == 1                    # undated item skipped
    assert "DTSTART;VALUE=DATE:20261218\r\n" in ics and "TRIGGER:PT9H" in ics
    assert "\\, with appendix\\; charts" in ics.replace("\r\n ", "")
    assert all(len(line.encode()) <= 75 for line in ics.split("\r\n"))
    assert to_ics(items, meeting="sync", now=datetime(2026, 12, 17, tzinfo=timezone.utc)) == ics  # stable UIDs


def test_cli_exit_codes_and_files(tmp_path, examples, capsys):
    ics = tmp_path / "a.ics"
    out = tmp_path / "a.json"
    code = main([str(examples / "weekly-sync-2026-12-17.vtt"), "--format", "json", "--out", str(out), "--ics", str(ics)])
    assert code == 1                                         # one item has no due date
    assert len(json.loads(out.read_text())) == 6
    assert ics.read_bytes().count(b"BEGIN:VEVENT") == 5
    assert main([str(examples / "client-call-2026-12-15.txt")]) == 0
    assert "Write the reconciliation script" in capsys.readouterr().out
    empty = tmp_path / "e.txt"
    empty.write_text("no speakers here")
    assert main([str(empty)]) == 2
    assert main([str(tmp_path / "missing.vtt")]) == 2
