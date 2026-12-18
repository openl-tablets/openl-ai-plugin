# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added

- **`openl:feedback` (skill version 0.1.0, draft): one consented report of what went
  wrong in a session** (EPBDS-16918). Problems that make a task harder — the user undoes
  or corrects a change, clarifies the same item again, rejects a plan, a readback
  differs, a tool error repeats, or "done" had no verification — were lost when the
  session ended. The skill logs each event quietly with `scripts/feedback.py` (Python 3,
  standard library only) and, at the end of the task, offers one line only when
  something was logged; silence or "no" means nothing is kept. On "yes" it shows the
  redacted report (secrets, emails, ticket keys, home paths, URL queries and names from a
  local terms file are hidden) and the user chooses: with a Slack tool, **Send** to the
  feedback channel named in `AGENTS.md` (or one the user names), **Edit**, **Save
  locally** or **Discard**; without one, a local file in `openl-feedback/` and the text
  to paste. It never uses the client's own feedback or bug commands, transcripts or
  tickets, and a standing "no feedback offers" is honored. The script's unit tests run
  in `npm test` on macOS and Linux.
- **Session feedback is documented** (EPBDS-17488): the README's "Session feedback"
  section explains what is noted, the one offer, the choices and where each puts the
  report, the feedback channel line in `AGENTS.md`, redaction and how to turn it off;
  `docs/admin-setup.md` covers the channel, consent, what leaves the machine, the
  redaction terms file and `python3`; `docs/troubleshooting.md` covers a report that is
  not offered, posted or saved.

### Changed

- `openl:planning` loads `feedback` as a context item of every plan and `testing` in the
  test item, and its end-of-task offer is the feedback report, replacing the plan's own
  feedback list. `openl:model`, `openl:calculations`, `openl:decision-tables` (skill
  version 0.1.2) and `openl:trace-investigation` log the same events and, as the entry
  point, end with the feedback offer.
- **The change log is kept for every plan that writes to a workbook** (EPBDS-16918).
  A merge conflict, a local workbook refreshed from the repository, or a backport can
  replace the working state of any task, and only the log lets the agent reapply the
  changes instead of redoing them by hand. `openl:planning` (skill version 0.6.0) names
  the change log as a plan item before the first write and leaves it out only when the
  plan writes nothing or the user declines; `plan.md` records what was planned and is no
  longer treated as the log. The closing summary carries the `LOG_STATUS` line.
- **`openl:change-log-and-reapply` (skill version 0.2.0) writes and checks the log with
  a bundled script.** Agents wrote the change-set JSON by hand and often produced
  documents that failed the schema or could not be reapplied. `scripts/changeset.py`
  (Python 3, standard library only, no network) now owns the file format: `init`, `add`,
  `check`, `finish`, `status` and `reapplied`. Every operation is checked against the
  schema and the log contract before it is written, row and message chains are reduced,
  and a log is marked complete only when the check passes. Without Python the files are
  kept with validation `NOT_RUN`. Change set schema 1.7.0 adds table operations (create,
  copy as a new version, change properties, delete) and message operations, and an
  `execution.validation` record; 1.5.0 and 1.6.0 logs stay valid. Reapply runs `check`
  and `status` first, treats a folder without change sets as `INVALID_CHANGE_SET` instead
  of rebuilding it from another branch, and records refused narrow writes and
  layout-only changes. The script's unit tests run in `npm test` on macOS and Linux.
- `openl:testing` — no value is expected only with an empty `_res_` cell. `null`,
  `'null`, `=null` and `_EMPTY_` are compared as text or fail to compile, and a cell that
  does not compile is compared as empty, so the row passes without a real check. Test
  tables must compile before a green run is trusted, and a column of only empty expected
  cells is written together with its headers.

## [0.9.0] - 2026-11-27

### Added

- **Three rule-building skills: `model`, `calculations` and `decision-tables`.** Business
  analysts using the plugin on real projects found that the rules it generated worked but
  did not follow the conventions their teams use, so the output had to be reworked by
  hand. These skills carry those conventions, so the agent follows them without extra
  prompting (EPBDS-16693):
  - `calculations` builds and changes Spreadsheet tables. The entry point returns a
    `SpreadsheetResult` with the returned steps marked `*` rather than a new output
    datatype, values come from the project's lookups, and new tables follow the module's
    existing sheet layout.
  - `decision-tables` builds and changes decision tables. SmartRules and SmartLookup are
    the default; a result built from several values uses an external Returns table
    instead of SimpleRules with a `new ()` constructor. New tables go on the module's
    existing sheet, and an explicit instruction about the target sheet is always
    followed.
  - `model` builds and changes the input model on top of the project's existing
    datatypes and vocabularies, and adds a datatype only when no suitable one exists.
  - All three delete a sheet left empty after its last table is removed, check every
    reader before renaming or removing anything, and hand over to `planning` when a
    change grows beyond their own tables.

### Fixed

- **Claude Code: an unreachable Studio no longer holds up the session start for ten
  seconds.** When the Studio address exists but does not answer — an internal address
  with the VPN off — the `SessionStart` version check gave up after three seconds as
  intended, but the hook process stayed alive about seven seconds more on the connection
  attempt that an aborted `fetch()` leaves open, so Claude's first reply waited about ten
  seconds at every startup, resume and `/clear`. The hook now exits as soon as the check
  is done. An address that does not resolve, or a host that refuses the connection, was
  not affected.

## [0.8.0] - 2026-11-06

### Added

- **OpenL Studio 7.0 and later: the plugin uses Studio's own MCP server.** Studio 7.0
  serves an MCP server at `<studio>/mcp`, released with Studio. Claude Code, Codex and
  Cursor now start a launcher (`scripts/start-openl-mcp.mjs`; the Codex launcher shares
  it) that reads the Studio version without signing in and then:
  - for Studio 7.0 and later, bridges the client's stdio to `<studio>/mcp` over
    Streamable HTTP (`scripts/mcp-http-bridge.mjs`, no new dependencies). It speaks both
    protocol eras Studio serves: MCP 2026-07-28, which Claude Code tries first, with the
    `MCP-Protocol-Version`, `Mcp-Method` and `Mcp-Name` headers derived from each
    message, and the 2025 session protocol, where a session Studio closed after 30 idle
    minutes is reopened and the request retried. The PAT goes in
    `Authorization: Token …` and nowhere else; HTTP failures come back as JSON-RPC
    errors that say what to do (a refused PAT, or a Studio whose built-in server isn't
    running because Node.js is missing on its host);
  - for older Studio releases, or when the version can't be read, runs the pinned
    `openl-mcp@1.2.0` as before, with the same environment.

  Users keep entering Studio's own address; nothing changes in the settings. Chat/Cowork
  runs no plugin code, so `docs/cowork-setup.md` and `openl:connect` give a separate
  `mcp-remote` entry for Studio 7.0 that reads the PAT from the entry's environment.
- **OpenL Studio version check.** Each `openl-mcp` release works with particular
  OpenL Studio releases; against another Studio, most tools answer but some time out or
  fail (`openl-mcp` 1.2 with Studio 7.0: the agent-context and file-search tools time
  out), which looked like a broken plugin. The plugin reads Studio's version
  (`/rest/public/info/openl.json`, or `/web/public/info/openl.json` on Studio 6.x) and
  warns, naming both versions, when it has no server for that Studio:
  - **Claude Code:** a `SessionStart` hook, declared inline in
    `.claude-plugin/plugin.json`, runs the check at startup, resume and `/clear`. On a
    mismatch it shows the warning and tells Claude, so later tool timeouts are put down
    to the mismatch; otherwise, including for Studio 7.0+, it stays silent. It waits at
    most three seconds for Studio.
  - **Codex:** `configure-codex.mjs` prints the result after its Studio probe and warns
    on a mismatch without refusing the configuration.
  - **Every client:** `openl:connect` runs the check when a connection already answers,
    during each setup, and when some OpenL tools time out while others work, using the
    server's own version tool for the release actually running.
  - `node scripts/studio-compatibility.mjs --base-url <url>` runs the same check by
    hand.
- **Compatible OpenL Studio versions** in the README: OpenL MCP 1.0 → Studio 6.0,
  1.1 → 6.3, 1.2 → 6.4, and the server built into Studio 7.0 and later, with the plugin
  versions for each. The same rows are in `scripts/studio-compatibility.mjs` and
  `openl:connect`; `tests/studio-compatibility.test.mjs` keeps the three equal. The
  release checklist now includes updating the table.
- Troubleshooting entries for "some OpenL requests time out while others work" and
  "OpenL Studio does not serve its built-in MCP server" in `docs/troubleshooting.md`,
  and rows in the "If something doesn't work" table of every setup guide; the
  administrator guide lists Studio 6.4.x or 7.0 and later.

### Changed

- `.mcp.json` (Claude Code) and `.mcp.cursor.json` (Cursor) run
  `node <plugin>/scripts/start-openl-mcp.mjs` instead of `npx` directly. The launcher has
  not yet been run in a live Cursor; it is part of the release smoke test.
- `openl-mcp` is pinned in one place, `OPENL_MCP_VERSION` in
  `scripts/studio-compatibility.mjs`, instead of three; a test fails the build if a
  descriptor names a release of its own. The pin stays `openl-mcp@1.2.0`.
- The npx invocation and process-tree handling moved from the Codex launcher to
  `scripts/start-openl-mcp.mjs`, which all clients share.

## [0.7.2] - 2026-11-05

### Changed

- `openl:planning` (skill version 0.5.0) — requirements and reporting from an evaluation
  of real Offer configuration requests:
  - numbered requirements (R1…Rn) taken from any ticket format, each with its source and
    "derived" marked; test cases given by the user are requirements and keep their
    expected values; `SKILL.md` is split, with requirement rules in
    `references/requirements.md` and execution, the final run, the summary, the merge
    offer and feedback in `references/execution.md`;
  - the recommended option of every question is the most conservative one, and "keep as
    is" means a check only; a domain catalog is invoked as a skill, never read as a file;
  - open questions and the plan approval go through the client's question dialog with
    answer options when it has one, and stay as text in the plan otherwise; an approval
    is an explicit answer from the user or from an agent acting for them, never the
    agent's own scheduled wake-up or a background notification;
  - a local WebStudio (a file-system repository without branches) splits pending changes
    into this task's files, generated output and other files, so build output no longer
    blocks a save; a write that reports success but loses the table or changes other rows
    counts as failed, is rolled back and reported instead of being retried another way;
  - the closing summary starts with a requirement → change → test table, and the final
    full test run comes after the last save.
- `openl:testing` — new cases go into the existing test table for the rule, adding
  columns as needed; a date-versioned rule is tested in the same table with per-row
  runtime-context dates; a new table only when none fits; user-given cases are never
  adjusted; the reported run is the one after the last save; in a local WebStudio,
  generated files in the pending list are not treated as someone else's edit.
- `openl:trace-investigation` — steps describe Studio operations (start a trace, read
  the nodes, step, watch cells) instead of MCP tool names, so they read the same over
  any connection to OpenL Studio.

### Fixed

- `openl:connect` no longer sends Claude desktop app users to a terminal for the plugin's
  settings. The desktop app has them on the plugin's own page (**Customize → Plugins →
  openl**), and the skill now gives that route first, keeping `/plugin configure` for
  terminal sessions. It also notes that a plugin uploaded as a zip is `openl@inline`,
  which `/plugin configure openl@openl-ai-plugin` doesn't reach.
- `openl:connect` first checks whether an OpenL tool already answers, from this plugin or
  another connection such as a desktop extension, and stops there instead of adding a
  second connection to the same Studio that would give Claude every OpenL tool twice.
  On a 401 it takes a sign-out straight to the sign-out steps, and has a token from
  another connection replaced in that connection's settings instead of adding this one.
  In Chat and Cowork it says that the plugin's own server doesn't run there, so a prompt
  to configure it is expected and isn't fixed on the plugin's page.
- The OpenL Studio address is asked for as Studio's own address, without the page you
  are on, in the Claude and Cursor manifests, the setup guides, and `openl:connect`. An
  address copied from a page such as `…/projects/…` made every tool call fail; the skill
  now drops such a page path (or `/mcp`), confirms the shorter address, and has the user
  save it in the plugin's settings when the saved value was the wrong one.
- `docs/claude-code-setup.md` and `docs/cowork-setup.md` describe the plugin's page in
  the desktop app, and the Cowork guide says to skip the config entry when OpenL tools
  already work through another connection, and to fix that connection's token on a 401.

## [0.7.1] - 2026-10-13

### Changed

- `openl:trace-investigation` is split into a lean `SKILL.md` and two references, with no
  guidance removed. Server-version-specific trace steps — the `openl-mcp@1.1.0` tree trace
  (Path A), the `1.2.0` interactive debugger (Path B), and "When a trace won't start" — move
  to `references/trace-tools.md`; the per-issue analysis (error, null, wrong calculation,
  input that doesn't match the UI, wrong rule match), the cross-project dependency pattern,
  and the upstream-mapping fix move to `references/root-cause-catalog.md`. `SKILL.md` keeps
  the output order, audience rules, root-cause taxonomy, workflow phases, save rules, and
  the "never" list, and links each reference at the phase that needs it (386 → 217 lines).
  Its description is now a folded block with the same trigger phrases, and the 401 hint
  names the `connect` skill instead of linking into its folder.
- The change-log schema's `$id` is
  `https://openl-tablets.example/schemas/openl-change-set/1.6.0.schema.json` instead of the
  `openl-studio.local` placeholder, and carries the schema version so a 1.6.0 document is
  never confused with a 1.5.0 one. Validation is unchanged — the skill always validates against the bundled
  file.

## [0.7.0] - 2026-10-07

### Added

- `openl:planning` skill — the entry point for building, changing, or fixing anything in
  an OpenL project of any domain. It decides which projects to open, runs research or
  diagnosis first when needed, chooses the deployment path (a remote task branch with an
  optional merge, or a local WebStudio without branches), embeds the ordered change plan
  of an installed domain catalog skill — or plans from the project itself when none is
  installed — and asks for a single approval. It then tracks execution item by item,
  delegates branches, tests, versions, and root cause to `branching`, `testing`,
  `versioning`, and `trace-investigation`, and closes with a verified summary.
- `openl:change-log-and-reapply` skill — keeps a schema-validated log of every change a
  feature applied (`assets/openl-change-set.schema.json`) and, after a merge conflict, a
  project refresh, replaced local state, or a backport, reapplies only the missing
  changes through a read-only preflight. It blocks on conflicting or similar changes in
  the target instead of replaying row positions. `planning` starts the log only on its
  documented triggers.

### Changed

- `openl:branching`, `openl:testing`, and `openl:versioning` are updated to the current
  OpenL skill set: under an approved plan they defer approval, change tracking, and the
  test run to `planning`; `branching` takes an explicit operation (`start`, `sync`,
  `merge`, `hotfix`, `delete`) and does not apply to a local WebStudio; `testing` runs the suite on the saved revision
  and classifies failures; `versioning` covers module versions and shared, unversioned
  modules.
- The plugin now ships seven shared skills; the README, `docs/architecture.md`,
  `docs/cursor-setup.md`, and the release checklist list them.

## [0.6.1] - 2026-09-22

### Changed

- The product is written **OpenL Plugin** everywhere it is named for a human: the
  `README.md` and `docs/troubleshooting.md` titles no longer call it "OpenL AI plugin",
  the `admin-setup.md`, `architecture.md` and `release.md` titles use the product name
  instead of the `openl` manifest id, and the Cowork setup and migration guides
  capitalise it consistently. The Codex manifest's `interface.displayName` is
  **OpenL Plugin** rather than "OpenL Studio", which is the server it connects to.
- The Codex configurator and launcher say "OpenL Plugin" in their `--help` text, their
  success message, and their startup-failure line.
- Identifiers are untouched: the `openl-ai-plugin` repository and marketplace, the
  `openl` plugin name, the legacy `openl-ai` name kept for the rename map and the Codex
  MCP server key, the `OPENL_*` environment variables, and the literal **Openl ai** label
  the desktop app renders for a 0.1.x installation all keep their existing spelling.

## [0.6.0] - 2026-09-04

### Added

- **Cursor support.** Cursor now installs the same plugin — the same `skills/` directory
  and the same pinned `openl-mcp` server — through its own manifest,
  `.cursor-plugin/plugin.json`, alongside a `.cursor-plugin/marketplace.json` that
  mirrors the Claude marketplace entry. Cursor's own plugin loader prefers
  `.cursor-plugin/plugin.json` over `.claude-plugin/plugin.json`, so a Cursor install
  now takes the Cursor path deliberately instead of falling through to the Claude
  manifest.
- `.mcp.cursor.json` — the Cursor MCP descriptor. Cursor discovers `.mcp.json` before
  `mcp.json`, so without an override it reused Claude Code's descriptor and inherited its
  `${user_config.*}` placeholders, which Cursor does not substitute: the server received
  `OPENL_BASE_URL=${user_config.studio_base_url}` verbatim and exited immediately
  (`MCP error -32000: Connection closed`) — the one part of the plugin that was actually
  broken in Cursor. The Cursor manifest's `mcpServers` field
  overrides discovery and points at this descriptor, which uses Cursor's own plugin
  variables — `${OPENL_STUDIO_URL}` and `${OPENL_STUDIO_TOKEN:-}` — declared in the
  manifest's `variables` schema. Cursor prompts for both at install time and keeps them
  editable under **Customize → Plugins → openl → Configure**, so a Cursor user never
  edits a JSON file. The token's `:-` default matters: an unconfigured variable with no
  default survives substitution as the literal `${OPENL_STUDIO_TOKEN}` and would reach
  Studio as a bogus credential, while the empty-string default is what
  `openl-mcp` >= 1.1.0 already treats as "no token" for single-user Studio.
- [docs/cursor-setup.md](docs/cursor-setup.md) — setup guide for Cursor: how the plugin
  reaches Cursor (public Marketplace, team marketplace, or direct GitHub import when
  policy permits it), where the connection values are configured, and how update
  behaviour differs between those delivery routes.
- The `connect` skill gained a **Cursor setup** branch, and its client-selection step now
  distinguishes Cursor from Claude Code, Codex, and Claude desktop/Cowork.
- `tests/cursor-clean-project.test.mjs` models Cursor's observed manifest precedence
  and variable substitution against an otherwise empty project. It guards the packaged
  no-manual-JSON contract while the release checklist separately requires a real Cursor
  application smoke test. It also pins the process-environment precedence: a same-name
  variable exported in the shell that launched Cursor outranks the value entered under
  **Configure**, which is why the descriptor uses plugin-scoped variable names instead of
  the ones the server itself reads.
- `docs/architecture.md` records that transport enforcement differs per client: only the
  Codex configurator can refuse a PAT over non-loopback HTTP (with an `--allow-insecure`
  opt-in), while Claude Code and Cursor warn without blocking, because on those paths the
  address goes from the client's own dialog straight to the server. Closing that gap is a
  cross-client change, not part of Cursor delivery.

### Changed

- `.mcp.json`, the Claude Code descriptor, is deliberately untouched: Cursor support adds
  files rather than changing the path Claude Code already uses.
- Plugin descriptions across the manifests, the README, `docs/architecture.md`,
  `docs/admin-setup.md`, and `docs/troubleshooting.md` now cover Cursor as a supported
  client. `docs/architecture.md` separates the official contract, live Cursor 3.19.7
  evidence, loader implementation details and the still-required 0.6.0 end-to-end
  release smoke. The live UI confirms that all five shared skills already load without
  `.cursorrules`; it also reproduces the old Claude-placeholder MCP failure that this
  release fixes.

## [0.5.0] - 2026-08-24

### Added

- `openl:branching`, `openl:testing`, and `openl:versioning` skills,
  adapted from existing OpenL skills and renamed to match this plugin's bare-verb naming (alongside
  `connect` and `trace-investigation`). `branching` teaches isolated task branches,
  correct revision handling, deliberate base/development syncing with dependents tested
  before finalizing, the hotfix two-branch rule, and post-merge cleanup. `testing`
  teaches the pre-test sequence, reading per-row results instead of trusting the summary
  count, and never modifying an existing test row without named approval. `versioning`
  teaches OpenL's table-versioning model — adding a new `properties`-row version,
  runtime context, and testing both the old and new date ranges — without touching a
  prior version in place. All three ship from `skills/` with no manifest change, picked
  up by Claude Code and Codex the same way `connect` and `trace-investigation` are.

### Changed

- The bundled MCP server pin moves from `openl-mcp@1.1.0` to **`openl-mcp@1.2.0`** in both
  places that carry it — `.mcp.json` (Claude Code) and `OPENL_MCP_VERSION` in
  `scripts/start-openl-mcp-codex.mjs` (Codex). The plugin's connection contract is
  unchanged (`OPENL_BASE_URL` + `OPENL_PERSONAL_ACCESS_TOKEN`, blank token treated as
  absent), but the server's tool surface is not: `1.2.0` **removes** the tree-trace tools
  (`openl_get_trace_nodes`, `openl_get_trace_node_details`, `openl_get_trace_parameter`,
  `openl_export_trace`, `openl_cancel_trace`) in favour of an interactive debugger
  (`openl_step_trace`, `openl_resume_trace`, `openl_stop_trace`,
  `openl_inspect_trace_frame`, `openl_set_trace_breakpoints`, `openl_get_trace_value`,
  `openl_expand_trace_tree`, `openl_watch_trace_cells`), and adds branch-merge tools
  (`openl_check_project_merge`, `openl_merge_project_branches`,
  `openl_get_merge_conflicts`, `openl_read_merge_conflict_file`,
  `openl_cancel_merge_conflicts`, `openl_list_project_branches`,
  `openl_delete_project_branch`) plus `openl_run_table`, `openl_get_table_dependencies`,
  `openl_list_project_modules`, `openl_list_module_sheets`,
  `openl_list_table_property_definitions`, `openl_copy_table`, `openl_delete_project`, and
  `openl_get_version`. The `trace-investigation` skill already branches on the tool
  surface, so its debugger path (Path B) is now the pinned one and the tree path applies
  only to a desktop/Cowork configuration still held on `1.1.0`.
- `openl-mcp@1.2.0` also drops the server's legacy fallback to a PAT cached by a past
  direct CLI sign-in, and no longer reads `OPENL_CONFIG_DIR`. The Codex launcher still
  isolates that directory per start as a guard for older or user-managed servers.
  Documentation updated accordingly (`docs/architecture.md`, `docs/admin-setup.md`,
  `docs/cowork-setup.md`, `docs/troubleshooting.md`, `docs/release.md`).

## [0.3.0] - 2026-08-07

### Added

- `openl:trace-investigation` skill, moved into the plugin from the `openl-mcp`
  repository (where per-user copying into `~/.claude/skills/` was the only delivery
  path). It investigates why a rule produced an unexpected result — root cause first,
  then the minimal fix, then trace evidence — with audience-aware depth and a root-cause
  taxonomy. Because a skill ships with the plugin while the tools come from the
  configured server, its trace phase checks the tool surface and follows one of two
  paths: the tree-trace tools of the pinned `openl-mcp@1.1.0`
  (`openl_start_trace` → `openl_get_trace_nodes` → `openl_get_trace_node_details`,
  lazy values via `openl_get_trace_parameter`), or the interactive debugger of a newer
  server (`openl_step_trace`, `openl_watch_trace_cells`, `openl_inspect_trace_frame`,
  profiling hotspots, `@N` breakpoints). Both Claude Code and Codex pick the skill up
  from `skills/` with no manifest change. The skill treats a trace as evidence that can
  carry personal data (a full text export is opt-in, not the default), treats the
  profiling overview as a top-N sample rather than proof, and never saves a project
  without checking what else is pending in its working copy.
- Update guidance for every surface, documenting that releases do not reach installations
  by themselves: a "Keeping OpenL up to date" section in the Claude desktop app / Cowork
  guide (why the plugin's **Update** button stays greyed out until the marketplace is
  refreshed, and why it never activates for the pre-0.2.0 `openl-ai` name), a matching
  "The plugin stays on an old version" section in the troubleshooting guide — including
  the per-marketplace auto-update toggle users can flip themselves — explicit
  desktop/Cowork replacement steps in the 0.2.0 migration guide, the `autoUpdate`
  marketplace flag with its scope and desktop-app limits in the administrator guide, and
  release-communication notes in the release guide.

### Changed

- Users who previously copied the standalone `openl-trace-investigation` skill into
  `~/.claude/skills/` must remove that old directory after installing 0.3.0 (on Windows,
  `%USERPROFILE%\.claude\skills\openl-trace-investigation`). Plugin updates cannot
  remove user-owned skills; keeping both copies leaves two matching implicit workflows,
  and the old one targets debugger tools that `openl-mcp@1.1.0` does not expose.
- Documentation: the README no longer walks through the Claude Code setup inline.
  It now starts with a "pick the tool you use" table linking to one guide per tool,
  so users of the Claude desktop app don't follow Claude Code steps by mistake. The
  Claude Code steps moved to the new `docs/claude-code-setup.md`.
- Every analyst-facing place that asks for a `/plugin …` command now states up front
  that it runs only in a terminal Claude Code session — open a terminal and run
  `claude` first (`docs/claude-code-setup.md`, `docs/troubleshooting.md`,
  `docs/migrate-to-0.2.md`, the connect skill, including its sign-out and rotation
  flow). `docs/admin-setup.md` states the same constraint in its settings reference.
- The Claude Code guide now covers what the previous README left implicit: the
  desktop app ships without the `claude` CLI (installed separately), the headless
  `claude plugin install` needs `--config studio_base_url=…` because it doesn't open
  the settings dialog, `/plugin configure` can't rewrite managed settings, and saved
  settings apply only to sessions on the same computer — SSH sessions need their own
  install, cloud and WSL sessions can't use the plugin at all.
- The README no longer implies a personal access token is always required;
  single-user Studio connects without one.

## [0.2.0] - 2026-07-30

### Added

- Codex support: a native `.codex-plugin/plugin.json`, path-based `.mcp.codex.json`
  descriptor, bundled configurator (`scripts/configure-codex.mjs`), and launcher
  (`scripts/start-openl-mcp-codex.mjs`). The configurator stores the Studio address
  and Personal Access Token in a private user config file with no `--token` argument
  and echo-off entry; the launcher injects them into an isolated `openl-mcp` process.
  Loopback HTTP remains supported for local Studio copies, including PAT
  authentication, with an unencrypted-transport warning. Non-loopback HTTP requires
  an explicit `--allow-insecure` / `OPENL_AI_ALLOW_INSECURE=1` opt-in. Analyst guide
  in `docs/codex-setup.md`.
- A `node --test` suite and cross-platform GitHub Actions workflow covering
  manifests, config safety, HTTP policy, launcher isolation, safe terminal cleanup,
  Windows config replacement, and MCP pin parity.

### Changed

- **Plugin identity:** renamed `openl-ai` to `openl`; skills now use the
  `/openl:<skill>` namespace. The marketplace carries an append-only `renames` map,
  so Claude Code 2.1.193+ automatically migrates editable installations and their
  settings. Older and centrally managed installations use the fallback in the
  [migration guide](docs/migrate-to-0.2.md).
- The connect skill and documentation now distinguish Codex, Claude Code, and Claude desktop/Cowork setup paths.
- Codex now loads its MCP server through a manifest path instead of an inline object,
  matching the native Codex plugin packaging contract while leaving the established
  Claude Code `.mcp.json` contract unchanged.
- Hidden PAT entry restores the previous terminal mode on completion, cancellation,
  termination signals, input/output closure, and stream errors.
- The Codex launcher removes inherited OpenL credential variables
  case-insensitively before starting the MCP server, including on Windows.
- On handled shutdown signals, the Codex launcher terminates the complete MCP
  process tree (a POSIX process group or Windows `taskkill /T`) so a descendant
  cannot remain running with the PAT in its environment.

## [0.1.0] - 2026-07-21

First release: the plugin pins `openl-mcp@1.1.0` and authenticates with a Personal Access Token.

### Added

- Initial plugin scaffold: `.claude-plugin/plugin.json` (`userConfig` for the Studio base URL and a Personal Access Token) plus a root `.mcp.json` that bundles the `openl-mcp` MCP server pinned to `openl-mcp@1.1.0` (run via `npx`, server key `tools`) with the config injected into its env; and `.claude-plugin/marketplace.json` so the plugin installs with `/plugin install openl-ai@openl-ai-plugin`. (The MCP server is declared in a bare root `.mcp.json` — the one form observed to register across all Claude Code versions we tested; newer Claude Code also accepts inline `plugin.json` declarations. See `docs/architecture.md`.)
- `/openl-ai:connect` skill — guided setup that detects single- vs multi-user Studio (via the public `/rest/settings` probe) and walks the user through creating a Personal Access Token in Studio (**User → Personal Access Tokens**) and pasting it into the masked plugin setting. No browser sign-in is run from Claude Code; the token works with any Studio identity provider and on every surface, including remote/VM setups.
- The Claude desktop / Cowork setup follows the current `openl-mcp` npm release by default, with an exact-version option for administrators who need reproducible, controlled upgrades. Signing out is handled by revoking all applicable Personal Access Tokens in Studio, with no CLI operation.
- Documentation, split by audience: analyst-focused `README.md` (5-minute setup), `docs/cowork-setup.md` (step-by-step setup for the Claude desktop app / Cowork, where plugin settings are unavailable — the OpenL server is added via `claude_desktop_config.json` instead), `docs/admin-setup.md` (organization rollout, authentication per deployment type, desktop/Cowork rollout, security), `docs/troubleshooting.md` (symptom → fix), plus the developer architecture overview and the maintainer release/distribution guide under `docs/`.
