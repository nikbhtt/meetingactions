from meetingactions import extract_actions
from meetingactions.transcript import load_transcript, parse_transcript

from conftest import THU


def run(text, **kw):
    return extract_actions(parse_transcript(text), THU, **kw)


def by_task(items, word):
    return next(i for i in items if word.lower() in i.task.lower())


def test_first_person_commitment_owner_is_speaker():
    [it] = run("Vikram: I'll send the revised quote to Northwind by Friday.")
    assert it.task == "Send the revised quote to Northwind"
    assert it.owner == "Vikram" and str(it.due) == "2026-12-18"
    assert it.confidence >= 0.9


def test_request_owner_is_addressee_and_confirmation_raises_confidence():
    items = run("Asha: Meera, can you update the dashboard before Monday?\nMeera: Sure, will do.\n")
    [it] = items
    assert it.owner == "Meera" and "confirmed by owner" in it.reasons
    unconfirmed = run("Asha: Meera, can you update the dashboard before Monday?\nRahul: Next topic.\n")[0]
    assert unconfirmed.confidence < it.confidence


def test_team_need_gets_owner_from_who_volunteers():
    [it] = run("Asha: We also need to fix the login timeout bug.\nRahul: Yes, I can take that.\n")
    assert it.owner == "Rahul" and it.due is None


def test_declined_then_reassigned():
    text = ("Asha: Rahul, could you review the vendor questionnaire tomorrow?\n"
            "Rahul: No, I can't this week.\n"
            "Asha: OK, assign the questionnaire review to Vikram then.\n"
            "Vikram: Hi all.\n")
    [it] = run(text)
    assert it.owner == "Vikram" and any("reassigned" in r for r in it.reasons)


def test_meeting_mechanics_negations_and_questions_are_ignored():
    text = ("Asha: Let me share my screen. I'll be quick.\n"
            "Meera: I already sent the checklist, so no need to resend it.\n"
            "Rahul: Will we ship on Friday?\n"
            "Vikram: I won't be able to join tomorrow.\n")
    assert run(text) == []


def test_hedged_items_fall_below_default_threshold():
    items = run("Sara: We should probably document the fee rules somewhere.")
    assert items and items[0].confidence < 0.5
    assert items[0].task == "Document the fee rules somewhere"
    assert run("Sara: We should probably document the fee rules somewhere.", min_confidence=0.5) == []


def test_explicit_action_item_marker_with_owner():
    [it] = run("Vikram: Action item: Meera to share the hiring plan with finance in two days.\nMeera: Hello.\n")
    assert it.owner == "Meera" and str(it.due) == "2026-12-19"
    assert it.task == "Share the hiring plan with finance"


def test_followup_timeline_merges_into_request():
    text = ("Karan: Nikhil, can you write the reconciliation script?\n"
            "Nikhil: Yes, I'll have a first version ready by 22 Dec.\n")
    [it] = run(text)
    assert it.owner == "Nikhil" and str(it.due) == "2026-12-22"


def test_duplicates_are_merged():
    text = ("Asha: Rahul will fix the export bug.\n"
            "Rahul: Yes. I'll fix the export bug by Monday.\n")
    [it] = run(text)
    assert it.owner == "Rahul" and str(it.due) == "2026-12-21"


def test_full_example_meeting(examples):
    items = extract_actions(load_transcript(examples / "weekly-sync-2026-12-17.vtt"), THU, min_confidence=0.5)
    got = {(i.owner, i.task.split()[0]) for i in items}
    assert got == {
        ("Vikram Sethi", "Send"), ("Meera Iyer", "Update"), ("Rahul Das", "Fix"),
        ("Meera Iyer", "Share"), ("Vikram Sethi", "Review"), ("Asha Rao", "Book"),
    }
