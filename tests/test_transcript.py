from meetingactions.transcript import parse_transcript


def test_vtt_voice_tags_and_merging():
    vtt = """WEBVTT

1
00:00:01.000 --> 00:00:03.000
<v Asha Rao>I'll send the deck</v>

2
00:00:03.000 --> 00:00:05.000
<v Asha Rao>to the client by Friday.</v>

3
00:00:06.000 --> 00:00:07.000
<v Rahul>Sure.</v>
"""
    u = parse_transcript(vtt)
    assert [x.speaker for x in u] == ["Asha Rao", "Rahul"]
    assert u[0].text == "I'll send the deck to the client by Friday."
    assert u[0].start == "00:00:01" and u[1].index == 1


def test_zoom_style_cue_text_and_srt():
    srt = "1\n00:00:01,000 --> 00:00:02,000\nMeera Iyer: Can you check the logs?\n\n2\n00:00:03,500 --> 00:00:04,000\nVikram: Yes.\n"
    u = parse_transcript(srt)
    assert [(x.speaker, x.text, x.start) for x in u] == [
        ("Meera Iyer", "Can you check the logs?", "00:00:01"),
        ("Vikram", "Yes.", "00:00:03"),
    ]


def test_plain_text_with_timestamps_and_wrapped_lines():
    text = "[01:02] Sara: I'll pull the files\nand send them today.\nKaran: Thanks: that helps.\n"
    u = parse_transcript(text)
    assert u[0].speaker == "Sara" and u[0].start == "00:01:02"
    assert u[0].text.endswith("send them today.")
    assert u[1].text == "Thanks: that helps."


def test_empty_and_bom():
    assert parse_transcript("") == []
    assert parse_transcript("\ufeffAsha: Hello there")[0].speaker == "Asha"
