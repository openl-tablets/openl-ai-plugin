# OpenL Plugin for Claude, Cursor and Codex

Work with **OpenL Studio** by simply asking your AI assistant in plain language. This
plugin connects **Claude Code**, the **Claude desktop app**, **Cursor**, or **Codex** to
OpenL Studio; once connected, the assistant can look things up in Studio for you and act
on your behalf — no need to click through Studio screens or know where things live:

- **Explore** — "Which projects do I have? Show me the tables in the Rating project."
- **Understand** — "Explain what the LossRatio table calculates, in business terms."
- **Investigate** — "Where is the final premium discount actually computed?"
- **Verify** — "Run the tests in this project and explain the failures."

## Set up — pick the tool you use

Each tool sets up differently, so start with the guide for yours. Setup takes five to
ten minutes.

| The tool you use | Setup guide |
|---|---|
| **Claude Code** — terminal, IDE extension, or the Claude desktop app's **Code** tab | [docs/claude-code-setup.md](docs/claude-code-setup.md) |
| **Claude desktop app** — the **Chat** or **Cowork** tabs | [docs/cowork-setup.md](docs/cowork-setup.md) |
| **Cursor** | [docs/cursor-setup.md](docs/cursor-setup.md) |
| **Codex** — desktop app or CLI | [docs/codex-setup.md](docs/codex-setup.md) |

Not sure which you have? If you type your requests into a **terminal window** or a
panel inside your IDE, it's Claude Code. If you use the **Claude app** with a sidebar
of conversations, it's the desktop app — and the tab you're in (Code, or Chat/Cowork)
decides which of the first two guides to follow.

**Cursor users:** install `openl` from Cursor's public Marketplace once it is
published, from a team marketplace, or with **Customize → Plugins → + Add → From
GitHub Repository** when your organization's policy permits repository imports. The
[Cursor guide](docs/cursor-setup.md) explains each route.

**Claude in the browser** (claude.ai, including cloud sessions) can't be connected:
the OpenL connection runs on your own computer, and a browser session has no way to
start it. Use one of the tools above instead.

**Already set up by your organization?** Skip the install step and start at the step
of your guide that creates your **access token** in OpenL Studio. Unless your Studio
is single-user (no sign-in screen), that token is yours to create — it isn't something
an administrator can hand out for you.

**Upgrading from `openl-ai` 0.1.x?** Version 0.2.0 renames the plugin to `openl`:
[docs/migrate-to-0.2.md](docs/migrate-to-0.2.md).

## What you need

- One of the tools above.
- **Node.js 24 or newer** on your own computer (the OpenL connection runs locally).
  Each setup guide explains how to check.
- The **OpenL Studio address** — the web address you open in your browser to use
  OpenL Studio, without the page you are on: for example `https://studio.example.com`,
  not `https://studio.example.com/projects/…`.
- Your usual OpenL Studio account, and your office network or VPN if Studio is
  internal.
- An **OpenL Studio release this plugin version supports**: 6.4, or 7.0 and later — see
  the next section.

## Compatible OpenL Studio versions

The plugin talks to OpenL Studio through an **OpenL MCP server**:

- **OpenL Studio 7.0 and later** have their own MCP server, built into Studio, at
  Studio's address followed by `/mcp`. The plugin connects to it by itself; it always
  matches its Studio. It needs Node.js on the Studio server (the Docker image and the
  Demo package have it) and is not available when Studio runs on Tomcat.
- **Older Studio releases** have none, so the plugin runs the OpenL MCP server
  (`openl-mcp`) on your computer. Each of its releases works with particular Studio
  releases; connected to another one, most requests still work, but some time out or
  fail.

| OpenL MCP | OpenL Studio | Plugin |
|---|---|---|
| 1.0 | 6.0 | — |
| 1.1 | 6.3 | 0.1.0 – 0.3.0 |
| 1.2 | 6.4 | 0.5.0 and later |
| built into Studio | 7.0 and later | 0.8.0 and later |

Patch releases of a line, such as Studio 6.4.2, are included. Whatever the release, you
give the plugin Studio's own address, not the `/mcp` one: the plugin reads Studio's
version and picks the server. It also warns you, naming both versions, when it has no
server for your Studio: in Claude Code at the start of each session, in Codex when you
run its configurator, and in Cursor and the desktop app's Chat/Cowork when you run
`openl:connect`. The table is updated with every plugin release that changes the
server.

## What to ask

Some examples of everyday analyst tasks — they work the same in Claude, Cursor and Codex:

- "List the OpenL projects I can access."
- "Open the Rating project and show me its tables."
- "Explain the DriverRisk table in business terms — what does it decide and based on what inputs?"
- "Where in this project is the final premium calculated? Walk me through the steps."
- "Run the tests in the Rating project and give me a short summary of what failed and why."
- "Compare the AutoPremium table with the version from the previous revision — what changed?"
- "Why did this policy get a premium of 0? Here's the input JSON."

Your assistant picks the right OpenL operation automatically — there are 50+ of them,
covering projects, tables, tests, tracing, and deployment.

## Skills

Skills are guided workflows the plugin adds to your assistant. Pick one explicitly in
your client, or just describe the problem — the assistant can start the matching skill
by itself.

| Skill | What it does |
|---|---|
| `openl:connect` | Sets up (or repairs) the connection to OpenL Studio — it is part of the setup guide for your tool (the table above). |
| `openl:planning` | The entry point for building, changing, or fixing anything in an OpenL project: works out which projects and tables a request touches, shows one plan for a single approval, then carries it out item by item and verifies the result. |
| `openl:branching` | Manages isolated branches for any rule or config change — opens the right revision, syncs with base/development, resolves conflicts, and handles the hotfix two-branch rule and post-merge cleanup. |
| `openl:trace-investigation` | Finds out why a rule returned an unexpected result: traces the run, names the root cause, and proposes the minimal fix. Give it the input payload and what you expected. |
| `openl:model` | Builds or changes the input model — datatypes and vocabularies — on top of the project's existing model, adding a new datatype only when no suitable one exists, and checks every reader before a field is renamed or removed. |
| `openl:calculations` | Builds and changes Spreadsheet tables: steps, formulas, calculation levels and performance. The response is a `SpreadsheetResult` with the returned steps marked `*`, not a new output datatype. |
| `openl:decision-tables` | Builds and changes decision tables and lookups — SmartRules and SmartLookup by default — with values copied exactly, every input covered, and new tables placed on the module's existing sheet. |
| `openl:change-log-and-reapply` | Keeps a log of every change a feature applied and, after a merge conflict, a project refresh, or a backport, reapplies only the changes that are missing — stopping on conflicting changes in the target. |
| `openl:testing` | Adds test rows and runs the full suite after any rule change, reading per-row results before reporting anything as tested. |
| `openl:versioning` | Adds a new effective-dated or dimension-scoped version of a table — without touching the existing version — with matching test coverage. |
| `openl:feedback` | Quietly notes what went wrong while another skill works — an undone change, a repeated clarification, a rejected plan — and at the end of the task offers one redacted report, posted to your team's feedback channel or saved as a local file only when you choose. Tell it you want no feedback offers and it stays silent. See [Session feedback](#session-feedback). |

To start one explicitly:

- **Claude Code or the Claude desktop app's Chat/Cowork tabs:** type
  `/openl:connect`, `/openl:planning`, `/openl:branching`,
  `/openl:change-log-and-reapply`, `/openl:model`, `/openl:calculations`,
  `/openl:decision-tables`, `/openl:trace-investigation`,
  `/openl:testing`, `/openl:versioning`, or `/openl:feedback`.
- **Codex:** type `$` and select `$openl:connect`, `$openl:planning`, `$openl:branching`,
  `$openl:change-log-and-reapply`, `$openl:model`, `$openl:calculations`,
  `$openl:decision-tables`, `$openl:trace-investigation`, `$openl:testing`,
  `$openl:versioning`, or `$openl:feedback`;
  `/skills` opens the skills picker too.
- **Cursor:** the skills are listed under **Customize → Skills** (in the *Agent
  Decides* section) and can be picked from the `/` menu in chat.

The trace workflow behaves the same across clients: it needs a connected Studio and
uses whichever trace tools the configured OpenL MCP server exposes. The `connect`
workflow instead adapts its setup steps to Claude Code, Cursor, Codex, or Claude
desktop/Cowork.

> **Upgrading the old manually installed trace skill?** After installing plugin 0.3.0,
> delete `~/.claude/skills/openl-trace-investigation` (macOS/Linux) or
> `%USERPROFILE%\.claude\skills\openl-trace-investigation` (Windows), then start a new
> Claude session (or run `/reload-plugins` in Claude Code). Plugin updates cannot remove
> that user-owned copy, and leaving it in place gives Claude two competing trace
> workflows; the old one targets trace tools that the plugin's pinned server does not
> expose.

## Session feedback

The `openl:feedback` skill collects what went wrong while the other skills
worked, so the skills can be improved. It sends nothing on its own.

**What is noted.** While a skill works, the assistant quietly notes:

- you undo or correct a change it made;
- you clarify the same item a second time;
- you reject a plan, or the plan is restated after approval;
- a table read back after a write differs from what was asked;
- the same tool error repeats;
- it reported "done" without a successful check (readback, compile, tests);
- a step needed a manual action in OpenL Studio.

It shows no message while it works, and it never notes cell values, request
payloads or credentials.

**One offer, at the end.** Only if something was noted, the last message of
the task has one line offering a feedback report. If you ignore it or say no,
nothing is kept and you are not asked again in that task.

**You see the report before it goes anywhere.** On "yes" the assistant shows
the full report — a table of the problems with what was requested and what
happened, and token usage in Claude Code and Codex — and you choose:

| Your session | Choices | Where the report goes |
|---|---|---|
| Has a Slack connection | **Send**, **Edit**, **Save locally**, **Discard** | **Send** posts it under your name to your team's feedback channel: a short tagged message (`[OpenL skills feedback]`) and the details in its thread |
| Has no Slack connection | **Save**, **Edit**, **Discard** | A file `openl-feedback/<timestamp>-<id>.md` in your working folder, readable only by you and never overwritten, plus the text to paste into your feedback channel |
| Has neither Slack nor a working folder | — | The report is shown in the chat for you to copy |

**The feedback channel** is the Slack channel named on a `Feedback channel:`
line in the project's or workspace's `AGENTS.md`, for example
`Feedback channel: #openl-feedback`. Without that line the assistant asks you
for the channel when you choose **Send**; it never picks one itself.

If the working folder is a git repository, `openl-feedback/` is added to its
`.gitignore` and you are told.

**Redaction.** Before the report is shown, saved or posted, secrets and access
tokens, email addresses, ticket keys, home folder paths and URL query strings
are replaced with placeholders such as `[SECRET:github]`, `[EMAIL]`,
`[TICKET]`. Client and project names are replaced with `[CLIENT]` when they
are listed in `~/.config/openl-skills/feedback-terms.txt` (one name per line).
Read the report before you send it: automatic redaction cannot catch
everything.

**Nothing else is sent.** The skill never uses your client's own feedback or
bug-report commands, never attaches the session transcript, and never creates
Jira or GitHub tickets.

**Turning it off.** Tell the assistant you don't want feedback offers (or put
that in your instructions), and it stays silent. The other skills work the
same either way. The skill needs `python3`; without it the assistant builds
the same report by hand.

## If something doesn't work

Start with the "If something doesn't work" section of your setup guide — the fixes
differ per tool. For more symptoms and fixes, including what to send your
administrator: [docs/troubleshooting.md](docs/troubleshooting.md).

Still on an old plugin version after a release? By default, updates from this marketplace
are manual. Claude Code users can enable auto-update for a marketplace they control, and
an administrator may manage it centrally; desktop Chat/Cowork updates remain manual. In
Cursor, update behaviour depends on whether the plugin came from the public Marketplace,
a team marketplace, or a direct repository import. See
[The plugin stays on an old version](docs/troubleshooting.md#the-plugin-stays-on-an-old-version).

## Documentation

- Setup guides, one per tool (the table above): [Claude
  Code](docs/claude-code-setup.md), [Claude desktop app /
  Cowork](docs/cowork-setup.md), [Cursor](docs/cursor-setup.md),
  [Codex](docs/codex-setup.md).
- [docs/migrate-to-0.2.md](docs/migrate-to-0.2.md) — one-time migration from
  the `openl-ai` 0.1.x plugin identity to `openl` 0.2.0.
- [docs/troubleshooting.md](docs/troubleshooting.md) — symptom → fix, for everyone.
- [docs/admin-setup.md](docs/admin-setup.md) — for OpenL administrators: supported
  versions, organization-wide setup, authentication, security notes.
- [docs/architecture.md](docs/architecture.md) — for developers: how the plugin is put together.
- [docs/release.md](docs/release.md) — for maintainers: versioning, releasing, distribution.
