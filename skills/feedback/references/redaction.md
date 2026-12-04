# Redaction

`feedback.py` redacts every free-text field when it is logged, and the whole
report again when it is saved or turned into Slack text (an edit may add new
text). The same rules apply to the file and to the Slack post.

| Replaced with | What |
|---|---|
| `[SECRET:aws]`, `[SECRET:github]`, `[SECRET:slack]`, `[SECRET:jwt]`, `[SECRET:private-key]`, `[SECRET:api-key]`, `[SECRET:token]` | Access keys, tokens, private keys, `password=…`-style assignments |
| `[EMAIL]` | Email addresses |
| `[TICKET]` | Ticket keys such as `ABC-123` (except `UTF-8`, `ISO-8859-1`, `SHA-256`, `PROJ-1234`) |
| `~` | Home folder paths (`/Users/<name>`, `/home/<name>`, `C:\Users\<name>`) |
| `?[QUERY]` | Query strings in URLs |
| `[CLIENT]` | Client and project names listed in `~/.config/openl-skills/feedback-terms.txt` or in the file named by `OPENL_FEEDBACK_TERMS` (one name per line, `#` for comments) |

Skill names, tool names, HTTP status codes and versions are kept. Automatic
redaction cannot catch everything, and a client may use the skill without a
names file, so never write client or project names into an event in the
first place. The user reviews the full text before it is saved or sent.
