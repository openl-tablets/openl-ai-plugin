# Report template

Used only when `feedback.py` cannot run; the script prints the same layout.

```markdown
# OpenL session feedback — <YYYY-MM-DD>

Client: <Claude Code | Codex | Cursor | Cowork | …>. Token usage: <numbers | not available in this client>.

| # | Category | Severity | Count | Source | Item |
|---|---|---|---|---|---|
| 1 | <category> | <low/medium/high> | <n> | <skill:name@version | mcp> | <item> |

## 1. <category> — <item>

- Goal: <intent>
- Requested: <requested>
- Observed: <observed>
- Tool: <tool>
- Attribution: <unverified | confirmed>
- Suspected cause (hypothesis): <cause>
```

Merge repeats of the same source, category and item into one row and raise
the count; keep the highest severity. Show at most 10 items, highest severity
first. Save as `openl-feedback/<YYYYMMDDTHHMMSSZ>-<6 random hex>.md` in the
user's working folder, never over an existing file.

## Slack post

Two messages in the feedback channel (the skill's Feedback channel section):

- **Top-level message**, one line:
  `[OpenL skills feedback] <skill:name@version, …> · <client> · <N> problem(s). Top: <category> — <item>`
- **Thread reply**: the report above.
