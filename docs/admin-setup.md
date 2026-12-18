# Administrator Setup — OpenL Plugin

This guide is for OpenL Studio administrators and IT staff who roll the plugin out to
analysts. It covers supported versions, organization-wide installation, how
authentication works for each Studio deployment type, and the security model. End
users only need the setup guide for their tool —
[claude-code-setup.md](claude-code-setup.md), [cowork-setup.md](cowork-setup.md),
[codex-setup.md](codex-setup.md), or [cursor-setup.md](cursor-setup.md), all linked from
the [README](../README.md); when they hit problems, point them to
[troubleshooting.md](troubleshooting.md).

Version 0.2.0 renames the installed plugin identity from `openl-ai` to `openl`.
Claude Code 2.1.193+ automatically migrates editable installations through the
marketplace rename map. Older and centrally managed installations need the
[migration procedure](migrate-to-0.2.md).

> **Scope.** The repository supports **Claude Code** (terminal / IDE), **Codex**
> (desktop / CLI), and **Cursor** with native manifests and a Personal Access Token
> (PAT). Codex uses its bundled configurator because it has no Claude-style
> `userConfig` substitution; see [codex-setup.md](codex-setup.md). Cursor substitutes
> no `userConfig` values either, but has its own per-user plugin **variables**, which
> the plugin declares and Cursor prompts for. The current implementation submits those
> values as part of the user-scoped plugin configuration, so this is not a local-only
> settings-file flow; see
> [Rolling out to Cursor users](#rolling-out-to-cursor-users). The Claude **desktop app**
> (including Cowork sessions) does not support plugin settings, so the plugin cannot
> deliver the PAT there — on that surface the OpenL server is added through the
> desktop app's own config file instead: see [cowork-setup.md](cowork-setup.md)
> (analyst-facing) and [Rolling out to Claude desktop / Cowork users](#rolling-out-to-claude-desktop--cowork-users)
> below. A cloud **remote MCP connector** (the `openl-studio-mcp` server's
> embedded-OAuth mode) exists as well, but requires an MCP endpoint reachable from
> Anthropic's cloud — not an option for VPN-only deployments.

## Supported versions

| Component | Requirement | Why |
|---|---|---|
| **Claude Code** | **2.1.119 or later; 2.1.193+ recommended for a 0.1.x upgrade** | The plugin's settings dialog uses `manifest.userConfig`, introduced in Claude Code 2.1.83; 2.1.119 fixed optional blank settings, and 2.1.193 added automatic plugin rename migration. |
| **Codex** | A desktop/CLI build with `codex plugin marketplace` and `codex plugin add` (verified with `codex-cli 0.145.0-alpha.30` and `0.146.0-alpha.3.1`) | Codex installs the same marketplace but reads its own native `.codex-plugin` manifest and bundled launcher; older preview builds without `plugin add` are not supported. |
| **Cursor** | A build whose **Customize** page manages plugins (re-verified on Cursor **3.19.7**) | Cursor reads its own `.cursor-plugin` manifest and prompts for the plugin's declared variables. Direct repository and local-development imports also depend on organization policy — see [Rolling out to Cursor users](#rolling-out-to-cursor-users). |
| **Node.js** | **24 or later, on every user's machine** | Every client starts the plugin's Node launcher locally. For OpenL Studio 7.0+ it connects to Studio's own MCP server; for older releases it runs the [`openl-mcp`](https://www.npmjs.com/package/openl-mcp) npm package (`engines: node >= 24`) via `npx`, and Cowork runs `openl-mcp` or `mcp-remote` via `npx` itself. This applies **even when the organization pre-installs the plugin**. A first `npx` launch downloads the package from the npm registry (cached afterwards). |
| **OpenL Studio** | **6.4.x**, or **7.0 and later** with its built-in MCP server running; reachable from user machines | Studio 7.0+ serves its own MCP server, which the plugin uses; for 6.4 the plugin runs `openl-mcp` 1.2 locally. See [Compatible OpenL Studio versions](../README.md#compatible-openl-studio-versions) and [Studio address](#studio-address) below. |

For a Studio older than 7.0 the plugin runs its pinned `openl-mcp@1.2.0` (Claude Code,
Codex and Cursor alike). A blank token setting has been treated as absent, rather than
sent as an empty credential, since `1.1.0`. The separate desktop /
Cowork setup uses the current npm release by default; administrators can pin it for a
controlled rollout as described below.

**Which MCP server serves which Studio.** At every start the plugin reads Studio's
version without signing in (`/rest/public/info/openl.json` on Studio 7.0 and later,
`/web/public/info/openl.json` on 6.x) and picks the server:

- **OpenL Studio 7.0 and later** serve their own MCP server at `<Studio address>/mcp`,
  released with Studio and always matching it. The plugin connects to it over HTTP with
  the user's PAT (`Authorization: Token …`), or without credentials on a single-user
  Studio. The server runs only when Node.js is installed on the Studio host — the
  Studio Docker image and the Demo package include it; a WAR deployment on Jetty needs
  it installed; it is not available on Tomcat — and while `mcp.enabled` is not set to
  `false`. Users keep entering Studio's own address, not the `/mcp` one.
- **Older Studio releases** get the `openl-mcp` release pinned in the plugin, run on the
  user's machine. Each `openl-mcp` release line supports a particular Studio release
  line, listed in the [compatibility table](../README.md#compatible-openl-studio-versions).
  Against another Studio release most tools still answer, but some time out or fail,
  which users tend to report as a broken plugin.

So upgrading Studio from 6.4 to 7.0 needs no plugin change beyond 0.8.0. For a Studio
the plugin has no server for (for example 6.3 with this release), it warns with both
versions: Claude Code at the start of each session, the Codex configurator when it runs,
and `openl:connect` in every client. A Cowork configuration is managed by hand and must
follow the same table: see [cowork-setup.md](cowork-setup.md#the-entry-for-openl-studio-70-and-later)
for the Studio 7.0 entry.

## Installing for the organization

Users can always self-install with the two commands from
[claude-code-setup.md](claude-code-setup.md). For a managed
rollout you have three options:

1. **Pre-provision via settings** — add the marketplace and enable the plugin in a
   settings file you distribute (user, project, or managed settings):

   ```json
   {
     "extraKnownMarketplaces": {
       "openl-ai-plugin": {
         "source": { "source": "github", "repo": "openl-tablets/openl-ai-plugin" },
         "autoUpdate": true
       }
     },
     "enabledPlugins": { "openl@openl-ai-plugin": true }
   }
   ```

   To lock down which marketplaces users may add, use `strictKnownMarketplaces` in
   managed settings.

   **`autoUpdate` is what makes deployed installations follow new releases.** Claude
   Code refreshes a marketplace on startup by default only for the marketplaces
   Anthropic ships; for a third-party one like this, without the flag nothing happens
   until a user runs `/plugin marketplace update openl-ai-plugin`, and an installation
   can sit on an old version indefinitely. Omit it (or set `false`) when releases must
   pass your own validation first — then plan to push updates yourself. Three caveats:
   the setting scope that defines `autoUpdate` becomes its owner, so declaring it in
   managed settings also takes the per-marketplace **Enable auto-update** toggle in
   `/plugin` away from users (in an editable scope they can flip it themselves, and will
   if you don't); an update applies to the next session, not the running one; and the
   flag has no effect inside the Claude **desktop app**, which starts its bundled Claude
   Code with the auto-updater switched off (checked through Claude Code 2.1.222).

2. **Scripted install** — the CLI works headlessly and can pre-fill the Studio address:

   ```bash
   claude plugin marketplace add openl-tablets/openl-ai-plugin
   claude plugin install openl@openl-ai-plugin \
     --config studio_base_url=https://studio.example.com
   ```

   Do not pre-fill `studio_token` this way on shared machines — it is a per-user
   secret each analyst adds themselves.

3. **Private marketplace / offline** — host a fork or a private marketplace repo
   internally; see [release.md](release.md#6-enterprise--private-distribution).

Pre-filling `studio_base_url` is what makes the analyst experience truly two-step:
install → `/openl:connect` (which guides them through adding their token).

### Migrating a managed 0.1.x deployment

Claude Code cannot edit managed or other read-only settings. When rolling out 0.2.0,
refresh the marketplace and replace `openl-ai@openl-ai-plugin` with
`openl@openl-ai-plugin` in `enabledPlugins` and in any `pluginConfigs` key you
manage. Preserve the existing configuration values. The marketplace rename map
keeps the plugin loadable while policy rolls out, but users see a recurring rename
notice until the managed keys are updated.

Editable user, project, and local settings migrate automatically on Claude Code
2.1.193+. See [migrate-to-0.2.md](migrate-to-0.2.md) for older clients and PAT
rotation precautions.

### Rolling out to Codex

Install from the same marketplace with:

```bash
codex plugin marketplace add openl-tablets/openl-ai-plugin
codex plugin add openl@openl-ai-plugin
```

Do not distribute a shared PAT. Each analyst runs the bundled
`scripts/configure-codex.mjs` from the installed plugin's `source.path` in a normal
terminal and enters their own token with echo disabled. The resulting config lives
outside the plugin cache: `~/.config/openl-ai/codex.json` by default on macOS/Linux
(`$XDG_CONFIG_HOME/openl-ai/codex.json` when set), or
`%APPDATA%\openl-ai\codex.json` on Windows. POSIX uses `0700/0600`;
Windows relies on the user profile ACLs. The PAT is plaintext in that file.

### Rolling out to Cursor users

Use a **team marketplace** for the controlled internal rollout. Individual users can
also install a reviewed public-Marketplace release, and Cursor 3.19.7 exposes
**Customize → Plugins → + Add → From GitHub Repository** when organization policy
permits direct imports. Those personal routes do not replace an administered rollout
for a private or not-yet-published release. Team marketplaces require a Teams plan
(one marketplace) or Enterprise (unlimited); on Enterprise, only admins can add them.

1. Open the Cursor **Dashboard → Plugins**.
2. Under **Team Marketplaces**, choose **Add Marketplace → Import from Repo** and
   point it at `openl-tablets/openl-ai-plugin`. Cursor reads
   `.cursor-plugin/marketplace.json` from the repository root and registers the single
   `openl` plugin it lists.
3. Review the plugin under **Add to Marketplace**, then set **Marketplace Access** and
   the plugin's **installation mode**: *Default Off* (users opt in), *Default On*
   (installed unless a user opts out), or *Required* (always installed).
4. Decide how updates arrive: enable **Auto Refresh** (needs the Cursor GitHub App on
   the repository; re-indexes at most once every 10 minutes on pushes to the tracked
   branch), or refresh the marketplace manually after each plugin release. An import
   created with *Import from Repo* re-reads the whole manifest on refresh.

Cursor admin settings under **Dashboard → Settings → Security & Identity →
Marketplace and Plugins** decide what else is possible. The labels vary slightly by
build; both controls below were observed switched **off** on a live install:

- **Community/third-party plugin imports** — when disabled, Cursor refuses direct
  repository imports and may log
  `Third-party plugin imports are disabled by team admin settings`. Use a reviewed
  public plugin or an approved team marketplace in that case.
- **Allow Local Plugin Imports** (off by default on Enterprise) — when disabled, a
  plugin dropped into `~/.cursor/plugins/local` is ignored. This only affects local
  development of the plugin itself, not the rollout.

Do not distribute a shared PAT. Each analyst fills in their own under **Customize →
Plugins → openl → Configure**; the plugin declares the two variable names and never
carries a value. The current Cursor implementation submits user-scoped plugin
variables as part of the user's plugin configuration and hands them to the local
server at start-up; unlike the Claude Code and Codex paths, this is not a local-only
settings-file flow. The Studio-side controls are unchanged — the token is named,
individually revocable, and scoped to that one user.

### Plugin settings reference

Settings are prompted at enable time and editable later with
`/plugin configure openl@openl-ai-plugin` — in an interactive Claude Code session
started from a terminal; the dialog does not open in the desktop app's chat or Code
tab, and the desktop app ships without the `claude` CLI, which users install
separately. Values can also be pre-filled headlessly with
`claude plugin install … --config` (see above — both store values via the same path).
Each is injected into the MCP server process environment — the model itself never
receives them directly.

| Setting | Required | Injected as | Purpose |
|---|---|---|---|
| `studio_base_url` | yes | `OPENL_BASE_URL` | The OpenL Studio address, e.g. `https://studio.example.com`. |
| `studio_token` | no | `OPENL_PERSONAL_ACCESS_TOKEN` | The user's Personal Access Token (PAT), created in Studio. Required for multi-user Studio; left blank for single-user Studio. Marked `sensitive` — masked and stored in secure storage. |

The table above is Claude Code's settings dialog. Cursor asks for the same two values
under its own names — `OPENL_STUDIO_URL` (required) and `OPENL_STUDIO_TOKEN` (optional,
masked because the name ends in `TOKEN`) — and injects them into the same
`OPENL_BASE_URL` / `OPENL_PERSONAL_ACCESS_TOKEN` environment variables. Codex takes both
through its configurator instead.

## Studio address

- Use the exact URL analysts open in the browser (scheme + host + optional context
  path), e.g. `https://studio.example.com`. The plugin calls Studio's REST API under
  `<address>/rest/**`.
- Studio must be reachable **from each user's machine** (VPN or office network if
  Studio is internal). Calls use the exact `http://` or `https://` Studio address;
  there is no relay. Local copies may use HTTP. A PAT sent over HTTP is not encrypted
  in transit, so prefer HTTPS outside local development.

## How authentication works per deployment type

The plugin authenticates to Studio with a Personal Access Token (PAT) supplied in the
`studio_token` setting. Multi-user Studio requires an explicit PAT; single-user Studio
connects anonymously. There is no browser or CLI sign-in run from Claude Code.

| Studio user mode | What analysts should do | Your setup work |
|---|---|---|
| **Single-user** (`user.mode=single`) | Nothing — no sign-in exists. `/openl:connect` detects this and says so. | None. |
| **Multi-user** (`user.mode=multi`, Active Directory, OAuth2/OIDC, SAML — any IdP) | Sign in to Studio in the browser, create a PAT (**User → Personal Access Tokens**), and paste it into the plugin's token setting. | Tell users where to create tokens. No IdP changes are needed — the PAT works regardless of how Studio authenticates users. |

PAT issuance requires a multi-user Studio: `GET <address>/rest/settings` (public)
reports `supportedFeatures.personalAccessToken` and `userMode` (`null` for
single-user). The `/openl:connect` skill probes this endpoint to pick the right
guidance automatically.

## Access token (PAT)

Works with any multi-user Studio and any identity provider, with no IdP changes:

1. The user signs in to OpenL Studio in the browser (through whatever sign-in the
   organization uses — the PAT step is the same afterwards).
2. **User → Personal Access Tokens → create token** (name it e.g. "Claude Code").
3. The user pastes the token into the plugin's **Personal Access Token** setting
   (`/plugin configure openl@openl-ai-plugin`). The field is masked.

PATs are user-scoped, have an expiry date, and are individually revocable in Studio —
treat expiry/revocation as your lever for offboarding. When a PAT expires, tools start
failing with 401; the fix is a new token.

## Rolling out to Claude desktop / Cowork users

Analysts who work in the Claude **desktop app** (Cowork) can't use the plugin's
settings dialog. Instead, each user's `claude_desktop_config.json` gets an `openl`
entry under `mcpServers` — the analyst-facing walkthrough is
[cowork-setup.md](cowork-setup.md). What administrators should know:

- **Same requirements**: Node.js 24+ on the user's machine, Studio reachable from it
  (VPN), a user-created PAT. The server runs locally on the user's machine — exactly
  the same `openl-mcp` package the plugin uses; there is no extra infrastructure.
- **Pre-provisioning**: the file is plain JSON at
  `~/Library/Application Support/Claude/claude_desktop_config.json` (macOS) /
  `%APPDATA%\Claude\claude_desktop_config.json` (Windows). You can distribute the
  entry with the Studio address pre-filled via MDM/scripts, leaving only the token
  placeholder for the user. Merge into the existing `mcpServers` object — don't
  overwrite other entries.
- **Version policy**: the analyst guide uses
  `npx -y --prefer-online -p openl-mcp openl-mcp`, so the desktop app checks for a
  new server release when it starts. For a controlled rollout, distribute an exact
  package spec instead, for example
  `npx -y -p openl-mcp@1.2.0 openl-mcp`; pinned installations update only when you
  change that version in the managed config. For OpenL Studio 7.0 and later the entry
  uses `mcp-remote` to reach Studio's own server instead; see
  [cowork-setup.md](cowork-setup.md#the-entry-for-openl-studio-70-and-later). The plugin
  for Claude Code, Codex and Cursor chooses and pins its server independently.
- **Token storage caveat**: in this file the PAT is stored **in plain text** (there is
  no masked field, unlike the Claude Code plugin). The file lives in the user's
  profile with their ACLs. Set expectations accordingly: short-ish token TTLs and
  revocation in Studio (**User → Personal Access Tokens**) are the controls.
- **Works only in the desktop app** (local sessions). Claude in the browser and
  mobile cannot run local servers.
- **The plugin itself is still useful there — for its skills.** Users install it via
  **Customize → Plugins** (add `openl-tablets/openl-ai-plugin` as a marketplace);
  its skills (e.g. `/openl:connect`) load in Chat/Cowork sessions, while the
  plugin's own settings dialog does not exist there — the connection stays with the
  `claude_desktop_config.json` entry.
- **Plugin updates on this surface are manual, and on a separate track.** The app
  matches the installed plugin against an **account-scoped copy** of the marketplace
  that Claude synced from GitHub — not against the repository itself — and enables
  **Update** only when that copy holds a different version. A published release is
  therefore invisible until the marketplace is refreshed from **Customize → Plugins**
  (or removed and re-added). Put that step into release communications; `autoUpdate` in
  Claude Code settings does not cover it. Expect **Update** to stay permanently
  inactive for the pre-0.2.0 `openl-ai` name, which has to be replaced by `openl` —
  see [cowork-setup.md](cowork-setup.md#keeping-openl-up-to-date) and
  [migrate-to-0.2.md](migrate-to-0.2.md#claude-desktop-app--cowork).
- **Logs** for support cases: `~/Library/Logs/Claude/mcp-server-openl.log` (macOS) /
  `%APPDATA%\Claude\logs\mcp-server-openl.log` (Windows).

## Security requirements and properties

- **Secrets stay out of the model's context.** The token setting is `sensitive`:
  masked in the UI, injected only into the MCP server's environment. Instruct users to
  never paste tokens into the chat itself.
- **Storage.** The sensitive token is stored in the OS keychain on macOS, or in a
  protected credentials file (`~/.claude/.credentials.json`) on platforms without a
  keychain. Non-sensitive settings live in the user's Claude Code `settings.json`
  under `pluginConfigs`. Codex instead stores the PAT as plaintext in its
  platform-specific `openl-ai/codex.json` with the filesystem protections described
  above. Cowork stores it as plaintext in `claude_desktop_config.json`.
- **Authentication modes.** Multi-user Studio uses the explicit PAT setting;
  single-user Studio connects anonymously. A blank/whitespace token is treated as
  absent from `openl-mcp@1.1.0` onward, so the plugin does not send an empty
  credential. Compatibility note: the pinned `openl-mcp@1.2.0` removed the fallback to
  a PAT cached by an older direct CLI sign-in; `1.1.0` still falls back to it when the
  explicit setting is absent, which matters for a desktop/Cowork config held on that
  version. The plugin never creates or manages that cache, and it is not a supported
  plugin authentication mode.
- **Revocation.** The credential is a normal Studio PAT, visible in the user's token
  list in Studio — named, time-limited, revocable. Deleting it there is the sign-out
  operation and invalidates it everywhere. For machines that used direct CLI sign-in
  in the past, revoke any additional PATs created for Claude or OpenL MCP as well.
  Remove the obsolete value from the client configuration afterwards. No CLI
  operation is part of this flow.
- **Network.** All calls are direct from the user's machine to Studio using the
  configured HTTP or HTTPS scheme. HTTP does not encrypt a PAT in transit. `npx`
  also contacts the npm registry on the first Claude Code plugin launch and whenever
  the default desktop/Cowork configuration checks for an updated package.

## Session feedback

The `feedback` skill lets analysts send a report of what went wrong in a
session to their team's feedback channel, or save it as a local file. What
the user sees is described in the README, section
[Session feedback](../README.md#session-feedback).

- **The channel.** Put a `Feedback channel: #<channel>` line in the
  `AGENTS.md` of the OpenL projects or of the workspace your analysts use.
  Without it the assistant asks the user for a channel at **Send**.
- **Consent.** Nothing is posted or saved without the user's choice on the
  exact text shown. A post uses the user's own Slack connection in their
  client; the plugin has no Slack credentials of its own.
- **What leaves the machine.** Only the report the user chose to send: the
  problems noted (skill name and version, category, the item such as a table
  or plan step, what was requested and what happened) and token usage. No
  cell values, request payloads, transcripts or credentials. Nothing goes to
  the AI vendor, Jira or GitHub.
- **Client and project names.** To have them redacted, give users a file
  `~/.config/openl-skills/feedback-terms.txt` with one name per line (`#`
  starts a comment), or set `OPENL_FEEDBACK_TERMS` to the path of a shared
  file in the same format. Secrets, emails, ticket keys, home paths and URL
  queries are redacted without configuration.
- **Requirements.** `python3` (standard library only) for the bundled script.
  Without it the assistant builds the report by hand, with the same consent
  steps. The script keeps its session log in the system temp folder and
  deletes it after Send, Save or Discard.
- **The client's own feedback.** Claude Code and Codex have their own feedback
  and bug-report features that send data to their vendor. The skill never
  uses them; whether users may use them is a client setting you manage
  separately.

## What to tell your analysts

A rollout note can be as short as:

> Claude Code can now work with OpenL Studio. In Claude Code, run
> `/openl:connect`; Claude will help you create a Personal Access Token in Studio
> and add it to the plugin. Then start a new Claude session and ask: "List the OpenL
> projects I can access."
> When a rule returns something unexpected, run `/openl:trace-investigation` (or just
> describe the problem and paste the input) — it traces the run and reports the root
> cause with a proposed fix; it never changes a project without your confirmation.
> If anything fails, see the plugin's troubleshooting page, or send me the error text
> (never send your access token).
