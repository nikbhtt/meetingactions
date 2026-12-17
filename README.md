# meetingactions

**Turn a meeting transcript into a list of action items, with an owner, a due date and calendar reminders.**

Teams, Zoom and Google Meet all export transcripts, but nobody reads a 40-minute transcript afterwards. Tasks get lost when "Meera, can you update the dashboard before Monday?" and "Sure, will do" sit four minutes apart in a wall of text. Summaries written by an LLM alone are hard to trust: they can invent owners or drop a task someone clearly accepted.

`meetingactions` reads the transcript and lists every task that was agreed. For each one it gives:

- **the task**, rewritten as a short instruction ("Send the revised quote to Northwind"),
- **the owner**: the speaker for "I'll...", the person addressed for "Meera, can you...", whoever said "Yes, I can take that" after "We need to...", and the new person when a task is reassigned,
- **the due date**, resolved against the meeting date ("by Friday", "next Monday", "in two days", "end of month", "15 Jan"),
- **a confidence score** with its reasons, plus the original quote and timestamp so anyone can check it.

It ignores meeting chatter such as "let me share my screen", negations like "no need to resend it", plain questions, and hedged ideas ("maybe at some point"). It also merges duplicates. The output is a Markdown table, CSV or JSON, plus an `.ics` file that puts each dated task in Outlook or Google Calendar with a reminder on the morning it is due.

The rules run offline with no dependencies. You can optionally send only the **borderline** items to an LLM for a second opinion. Its JSON reply is validated before it is used: an owner who wasn't in the meeting, an unknown item id or a malformed reply is ignored, and the rule-based result stands.

## Quick start

```bash
pip install .
meetingactions examples/weekly-sync-2026-12-17.vtt --ics actions.ics
```

```
| # | Task                                                   | Owner        | Due        | Confidence |
|---|--------------------------------------------------------|--------------|------------|------------|
| 1 | Send the revised quote to Northwind                    | Vikram Sethi | Fri 18 Dec | 0.95       |
| 2 | Update the churn dashboard with the November numbers   | Meera Iyer   | Mon 21 Dec | 0.99       |
| 3 | Fix the login timeout bug that support keeps flagging  | Rahul Das    | -          | 0.75       |
| 4 | Share the Q1 hiring plan with finance                  | Meera Iyer   | Sat 19 Dec | 0.99       |
| 5 | Review the vendor security questionnaire               | Vikram Sethi | Fri 18 Dec | 0.80       |
| 6 | Book the offsite venue                                 | Asha Rao     | Fri 15 Jan | 0.95       |

6 items, 0 without an owner, 1 without a due date.
```

The example meeting is made up and includes the usual traps. Rahul declines the questionnaire and it is reassigned to Vikram. The login bug is raised as "we need to" and Rahul volunteers. "Maybe we could look at DuckDB at some point" is left out, and so are "I already sent the checklist, so no need to resend it" and "Let me share my screen".

## Usage

```
meetingactions TRANSCRIPT [--date YYYY-MM-DD] [--format md|csv|json] [--out FILE]
                          [--ics FILE] [--min-confidence 0.5] [--review none|stub|llm]
```

| Input | Detected by |
|---|---|
| WebVTT from Teams / Zoom / Meet (`<v Name>` tags or `Name: text` cues) | `-->` cue timings |
| SRT with `Name:` at the start of each cue | `-->` cue timings |
| Plain text, one `Name: text` or `[00:01:02] Name: text` per line | otherwise |

The meeting date is read from the file name (`weekly-sync-2026-12-17.vtt`) or given with `--date`. Relative dates are resolved from it.

**Exit codes:** `0` means every item has an owner and a due date. `1` means some items are missing one, which is a useful signal for a scheduled job that emails the organiser. `2` means the input was bad or empty.

### LLM review (optional)

```bash
export MEETINGACTIONS_LLM_URL=https://api.openai.com/v1/chat/completions
export MEETINGACTIONS_LLM_KEY=...
export MEETINGACTIONS_LLM_MODEL=gpt-4o-mini
meetingactions call.vtt --review llm
```

Only items scored between 0.40 and 0.75 are sent, together with the lines around them, so most meetings cost one small request or none. Any OpenAI-compatible endpoint works, including a local one such as Ollama or vLLM. `--review stub` uses a deterministic offline reviewer for demos and tests.

### Scoring

| Signal | Effect |
|---|---|
| Explicit marker (`Action item: Meera to ...`) | base 0.85 |
| Reassignment (`assign it to Vikram`) | moves the earlier item, base 0.80 |
| First-person commitment (`I'll`, `let me`, `I can take`) | base 0.70 |
| Third-person (`Rahul will ...`) | base 0.65 |
| Request (`can you`, `please`) | base 0.60 |
| Team need (`we need to`, `we should`) | base 0.45 |
| Starts with a concrete verb (send, fix, review...) | +0.10 (or -0.15 if not, for commitments) |
| Due date found | +0.10 |
| Next speaker confirms ("Sure", "Will do") | +0.15, and they become the owner if none was named |
| Next speaker declines ("No, I can't") | -0.40 |
| Hedge (maybe, probably, at some point) | -0.20 |

## How it works

```
meetingactions/
  transcript.py  VTT / SRT / text parser, merges consecutive cues by speaker
  dates.py       relative and absolute due-date resolution
  extract.py     sentence rules, owner resolution, scoring, reassignment, de-duplication
  review.py      optional LLM review of borderline items, with strict validation
  export.py      Markdown, CSV, JSON and RFC 5545 iCalendar (escaping, 75-octet folding, stable UIDs)
  cli.py
```

## Development

```bash
pip install -e ".[dev]"
pytest -q
```

There are 40 tests covering transcript formats, 19 date phrases, owner resolution, declines and reassignment, de-duplication, LLM reply validation, iCalendar folding and escaping, and the CLI exit codes. CI runs them on Python 3.10 and 3.12.

## Limits

- English only, and tuned for business meetings.
- Speaker labels must be in the transcript. Audio with no diarisation can't be assigned to people.
- "Next Friday" follows the common reading of Friday of next week. Check the date column when it matters.

MIT licensed.
