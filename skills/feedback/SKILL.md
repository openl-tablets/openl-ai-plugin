---
name: feedback
description: >
  Use when an OpenL skill's work goes wrong in this session: the user undoes or
  corrects a change, clarifies the same item again, rejects a plan, a readback
  differs, a tool error repeats, or "done" had no verification. Logs quietly; at
  task end offers one report for the team's feedback channel or a local file.
compatibility: "Requires python3. Posting to Slack uses the session's own Slack connection when it has one; otherwise the report is saved as a local file."
metadata:
  status: "draft"
  version: "0.1.0"
---

# OpenL Session Feedback

> **Status: Draft.**

## Rules (read first)

1. **Log quietly, offer once.** During the task, log each event with one
   command and keep working, with no message to the user. At the end of the
   task, offer the report in one line, only if something was logged. At most
   one offer and one report per task.
2. **Silence means no.** If the user ignores the offer or declines, do
   nothing: no report, no post, no file, no reminder later in the task.
3. **A standing "no" wins.** If the user's instructions or memory say not to
   offer feedback reports, do not log and never offer.
4. **Nothing leaves without the user's choice.** The report is posted to
   the [feedback channel](#feedback-channel) only with the session's own Slack
   tool and only after the user chose **Send** on the exact text shown; otherwise it is a local file
   the user chose to **Save**. Never call `SendFeedback`, `/feedback` or
   `/bug`, never attach the session transcript, never create Jira or GitHub
   tickets, never send it anywhere else.
5. **Facts, not guesses.** `requested` and `observed` hold what you saw. A
   cause goes in `--suspected-cause` and stays a hypothesis.
   `--attribution confirmed` only after a readback or test showed the change
   itself was wrong; a user saying so is not proof.
6. **No data.** Name the item (table, row key, plan step), never cell values,
   request payloads, client or project names, credentials or ticket keys.
   A feedback channel is read by many people. The script redacts what
   slips through; the user's review of the shown text is the last check.

## Feedback channel

The feedback channel is the Slack channel named on a `Feedback channel:`
line in the project's or the workspace's `AGENTS.md`, for example
`Feedback channel: #openl-feedback`. If no line names one, ask the user for
the channel when they choose **Send**. Never pick a channel yourself,
because a wrong channel shows the report to people it was not meant for.

## When to log

Log right after the event, from any OpenL skill. Check these on every write
and every user turn:

| Event | Category | Severity |
|---|---|---|
| The user undoes, reverts or restores something you changed | `wrong_result` | high |
| Readback after a write differs from the request (another row, shifted rows, lost merged cells, wrong place or shape) | `unexpected_result` | high |
| You reported "done" without a successful verification (readback, compile, tests) | `unexpected_result` | high |
| The user corrects you ("no, the other row", "I meant …") | `wrong_result` | medium |
| The user clarifies the same item a second time: log each repeat with the same `--item`; the script counts them | `clarification_loop` | medium |
| A plan or permission is rejected, or the plan is restated after approval | `plan_rework` | medium |
| The same tool call or error repeats after a retry | `tool_error` | medium |
| The user shows frustration with the result or the pace | `wrong_result` | medium |
| A step needs a manual action in OpenL Studio | `missing_capability` | low |
| The tool did what was asked, but the request was wrong (wrong rule, missing catalog case) | `skill_gap` | medium |

Do **not** log a validation error you fixed on the next call, or a question
the user answered once.

## How to log

Run the bundled script; do not read it. In Claude Code the path is
`${CLAUDE_SKILL_DIR}/scripts/feedback.py`; elsewhere it is
`scripts/feedback.py` in this skill's folder. Use `python3` (or `python`).

```bash
python3 <skill>/scripts/feedback.py log \
  --category wrong_result --severity high \
  --source skill:decision-tables@0.1.2 \
  --item "Discounts table, row Pro/CA" \
  --intent "raise the Pro tier discount in CA" \
  --requested "change the Pro/CA discount" \
  --observed "the Pro/NY row changed; user asked to undo"
```

| Option | Required | Value |
|---|---|---|
| `--category` | yes | one of the categories above |
| `--source` | yes | `skill:<name>@<metadata.version>` of the skill that was running, or `mcp` when the tool misbehaved |
| `--item` | yes | what it is about, the same text for repeats of the same thing |
| `--severity` | no | `low`, `medium` (default), `high` |
| `--intent`, `--requested`, `--observed`, `--tool`, `--suspected-cause` | no | short text, each cut at 400 characters |
| `--attribution` | no | `unverified` (default) or `confirmed` |

The log lives in the system temp folder for this session, never in the
user's folders, and you never read it during the task. If Python is not
available, keep the same fields in your own notes and build the report from
[references/report-template.md](references/report-template.md) by hand.

## At the end of the task

1. Run `feedback.py count`. If it prints `0`, say nothing about feedback.
2. Otherwise add one line to your final message:
   - **The session has a tool that can post a message to a Slack channel**
     (whatever its name): "While working on this I logged N problem(s). Show
     a feedback report for <feedback channel | your team's feedback
     channel>? It will be posted under your name."
   - **No such tool**: "While working on this I logged N problem(s). Save a
     feedback report? You can post it to your team's feedback channel."
3. Only on "yes": run `feedback.py report` and show its output in full.
   The user's next answer ("yes", "save it", "no") is about the report,
   never a project save or another task step.
   - **With Slack**, ask: **Send / Edit / Save locally / Discard**.
     - **Send** → run `feedback.py slack`. Post its top-level message to
       the [feedback channel](#feedback-channel), then its thread reply as a reply in that message's
       thread. On success run `feedback.py sent` and give the user the link
       to the post. If posting fails (no access to the channel, connector
       error), say so and offer Save; never try another way to send it.
   - **Without Slack**, ask: **Save / Edit / Discard**.
   - **Save** → `feedback.py save --dir <working folder>`. The working
     folder is the user's folder that outlives the session (their workspace
     or a connected folder), never the OpenL project and never output
     storage that disappears with the session. Report the saved path and any
     `.gitignore` note the script prints, and give the report text ready to
     paste into the team's feedback channel.
   - **Edit** → change the draft file the report printed (its path is on the
     last line), show it again, and ask again.
   - **Discard** → `feedback.py discard`.
   - **No working folder and no Slack** → show the report for copying and run
     `discard`.
4. Token usage is added by the script from the client's own session log
   (Claude Code, Codex); other clients show "not available". Do not estimate.

## References

- [references/report-template.md](references/report-template.md): report and Slack post layout (manual fallback).
- [references/redaction.md](references/redaction.md): what the script hides and where to list client names.
