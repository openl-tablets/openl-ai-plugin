# Change Log Contract

## Contents

- What the log is, where it lives
- Evidence before and after every write
- Writes the tool refused, layout-only changes
- Writing the log with `scripts/changeset.py`
- Delta classification and semantic keys
- Generated order fields
- Values and dimensions
- Ordering, phases, and the logging sequence
- Artifact set and validation

## What the log is

The change log is a declarative replay artifact: what a person recognizes in
the OpenL table, plus enough previous state for pessimistic conflict
detection. It is not an MCP transcript, a native project export, or a
spreadsheet diff. It holds **only applied changes**; the approved plan, which
lists every planned change, is saved beside it as `plan.md`.

Location: the user's working folder — a folder that outlives the session and
that a later session can open (the local workspace or a folder the user
connected). With several candidates, use the one the task's files come from,
or ask once. Never place the log inside the OpenL project: it would be saved
and merged with the rules.

```text
openl-change-log/<ticket-or-slug>/
├── plan.md                                  # approved plan snapshot, updated with item status
├── .changeset.json                          # project and slug, written by `changeset.py init`
├── openl-change-set.schema.json             # copy of this skill's asset
├── <slug>.structure.openl-changeset.json    # table and column operations, only if any
└── <slug>.data.openl-changeset.json         # row and message operations, only if any
```

If no such folder is writable, keep the log in the session, say at the start
that it lives only in this session and cannot be resumed elsewhere, and deliver
the validated files to the user at the end. Never describe a session-only log
as resumable. Report the log's location in the plan and in the final summary.

## Evidence

Start logging **before the first write**. For every write, keep the smallest
operation-scoped evidence, read through OpenL MCP immediately before and
immediately after it:

| Operation | Before write | After write |
|---|---|---|
| Add row | Semantic selector and a key-scoped read proving zero matching rows | Complete added row and a read proving exactly one match |
| Edit row | Complete affected row and a read proving exactly one match | Complete row after the edit, same key, exactly one match |
| Remove row | Complete affected row and a read proving exactly one match | Key-scoped read proving zero matches |
| Add or remove column | Header and column definition proving prior absence or presence | Header and column definition proving the resulting state |
| Add table (new or a copy as a new version) | A read by workbook, sheet and table name — and, for a version, the properties that tell versions apart — proving no such table; for a copy, the source table | The new table's header rows, merges and properties; the source table unchanged |
| Edit table properties | Complete properties of exactly one table | Complete properties after the change |
| Remove table | Complete table: every row, merges, properties | A read proving the table is gone |
| Add or edit message | The bundle read for the key: absent (add) or its current text (edit) | The key's text read back from the bundle |

For a dimensioned row, also keep the merged header bands needed to rebuild its
dimension tuples (`dimension-normalization.md`).
Prefer key-scoped and affected-row reads; a whole-table read is a fallback only
when a narrower read cannot prove presence, absence, uniqueness, or the header
mapping. Never use a workbook or project export as evidence.

Acceptable previous-state sources, in order: the operation-scoped reads above;
an OpenL MCP comparison between a named base revision and the editing
revision; before/after snapshots the user supplied with a named source.
Conversation memory, tests, or a current-state-only export are not evidence.

If logging started late: an addition can still be logged when absence in the
base is proven; an edit or removal cannot. Report `NEEDS_BASE_STATE` with the
affected tables.

## Delta classification

- **Add** — absent before, present after. Rows carry the complete semantic
  `fields` and, when dimensioned, `dimensionValues`. Columns carry label and
  expression. A table carries `table`: the rows it was created with, header
  rows included, its merges and properties; a copy also names its source in
  `copyOf`. Rows added to a new table afterwards are row operations that
  `dependsOn` the table. A message carries bundle, key and text.
- **Edit** — rows (complete `before` and `after` snapshots, never only the
  changed fields), a table's properties (`propertiesBefore` and
  `propertiesAfter`, complete), or a message (`before` and `value`). Any other
  change to a table's header is a column operation.
- **Remove** — present before, absent after. Keep the complete removed state;
  for a table, every row.

Schema 1.7.0 adds the table and message operations; write new logs as
1.7.0 (logs in 1.5.0 and 1.6.0 still reapply). Every operation also
records, in schema 1.6.0 and later: `purpose` (one business
sentence), `dependsOn` (ids that must apply first), `status`, and `evidence`
(readback, compile, and focused test counts only if focused tests ran for
that operation). Write `status: verified` only after readback and compilation
passed. The final full-suite result — per-row detail, total/passed/failed, and
the revision tested — goes in `execution.tests` and `execution.saveRevision`.

## Semantic keys

`keyFields` names the stable business fields whose values, taken from the row
state, find exactly one logical row. It holds names, never values.

Source of the key, in order:

1. The **semantic-key catalog of the domain**, owned by the domain catalog
   skill, when one is installed. Copy the listed names exactly, in catalog
   order.
2. A project-specific key documented in the project's guidance.
3. Otherwise the smallest stable, user-visible set of fields proven unique by
   the evidence.

Never use generated UUIDs, MCP row or table ids, row numbers, cell addresses,
or positional indexes. A change of a key field's value is a remove under the
old key followed by an add under the new key. If no compliant key is unique,
return `FAIL` with `AMBIGUOUS_SEMANTIC_KEY`.

## Generated order fields

Some tables expose a numbered column that only reflects physical order (for
example `Rule` or a test table's `_id_`). The catalog is the only source that
says which table has one. Exclude it from `keyFields`, `fields`,
`before.fields`, and `after.fields`. Reapplication derives it from the live
table for adds; edits and removals never change it.

## Values and dimensions

- Store values as JSON string, number, boolean, or null exactly as the table
  exposes them. No objects, arrays, or MCP wrappers; only a table's `rows`
  may hold an array, for a list cell as the table read shows it.
- The optional `type` is only the JSON literal kind. Formatted text stays a
  string without `type`. A collection such as `AK, AL, AR` stays a string.
- For dimensioned tables, ordinary fields go in `fields`; value-column data
  goes in `dimensionValues` under complete tuples. A confirmed blank header
  is `""` and means wildcard; `null` or an omitted dimension is invalid.
  Details: `dimension-normalization.md`.

## Ordering, phases, and sequence

Give each operation a positive, unique `order` in dependency order — for
example vocabulary registration before the Product Specific Attribute, a
table before the columns and rows that go into it, and a result column
before rows that fill it. Table and column operations go to the structure
file, row and message operations to the data file
(`phase-contract.md`); structure always comes first.

Logging sequence:

1. Log structure evidence and apply structure changes — tables, then
   columns; verify the new layout.
2. Take row `before` evidence against the verified post-structure layout.
3. Apply and verify row changes.
4. Reduce repeated mutations of the same key
   (`row-chain-normalization.md`).
5. Log each verified operation right after its readback, with
   `changeset.py add` — never at the end from memory; at the end run
   `changeset.py finish`, which reduces, checks and marks the files.

Do not log row snapshots against a layout that a later structure change will
alter. If that order cannot be proven, return `NEEDS_BASE_STATE`.

## Refused writes and layout-only changes

- **A narrow write refused without a change** (a merged cell covered, a
  range of only empty cells refused as "entirely empty"): write the whole
  column with its header, the cells one by one, or the whole table read
  just before; then read back the complete table and confirm every other
  row, header and merge is unchanged. Record the refusal and the way used in
  `evidence.writeFallback`. The logged operation stays the semantic change,
  never "table replaced".
- **A layout-only change** the write caused (a title merge widened to the
  table width): record it in `evidence.layoutChanges`; it is not a data
  change and not an operation of its own. A changed value, header text or
  extra row is never layout-only.

## Writing the log with `scripts/changeset.py`

The script owns the file format: the phase files, `order`, ids,
`schemaVersion`, metadata, `pairedFile` and `execution`. You describe each
applied change as one operation. Python 3, standard library only; run it
from this skill's folder (`${CLAUDE_SKILL_DIR}` in Claude Code) and do not
read it.

```bash
python3 scripts/changeset.py init --dir <working folder> --slug <ticket-or-slug> \
  --project "<project>" --repository <repository id> --path <project path> [--ticket <key>]
python3 scripts/changeset.py add --log <working folder>/openl-change-log/<slug> --op op.json
python3 scripts/changeset.py finish --log <log folder> --save-revision <rev> --tests "<total/passed/failed on rev>"
python3 scripts/changeset.py check --log <log folder> [--final]   # any time; reapply runs it first
python3 scripts/changeset.py status --log <log folder>            # files, sha256, counts, validation
```

`add` takes one operation or a JSON array of them (all or nothing). It
checks the operation against the schema and the rules below and writes
nothing when it fails, printing what to fix. The same id with the same
content is "already logged"; other content under that id needs `--replace`.
`status` and `evidence` default from the evidence you give (`verified` only
when readback and compile are `PASS`). Operation shapes:

```json
{"action": "add", "elementType": "table", "id": "reset-test-table",
 "target": {"workbook": "rules/Tests.xlsx", "sheetName": "Plan Behavior Tests", "tableName": "BehaviorResetValue", "tableKind": "Test"},
 "table": {"rows": [["Test Behavior BehaviorResetValue", null, null], ["_description_", "filters[0].attributeName", "_res_[0].attributeName"], ["Case", "Attribute", "Expected attribute"]],
           "merges": [[0, 0, 1, 3]]},
 "purpose": "Reset behavior has no Test table yet.", "evidence": {"readback": "PASS", "compile": "PASS"}}

{"action": "add", "elementType": "row", "dependsOn": ["reset-test-table"],
 "target": {"workbook": "rules/Tests.xlsx", "sheetName": "Plan Behavior Tests", "tableName": "BehaviorResetValue", "tableKind": "Test"},
 "records": [{"keyFields": ["_description_"], "fields": {
   "_description_": {"value": "MD reset on situs change", "type": "string"},
   "filters[0].attributeName": {"value": "isExclusion", "type": "string"},
   "_res_[0].attributeName": {"value": "isExclusion", "type": "string"},
   "_res_[1].attributeName": {"value": null, "type": "null"}}}],
 "purpose": "Prove the Maryland reset.", "evidence": {"readback": "PASS", "compile": "PASS"}}

{"action": "add", "elementType": "message",
 "messages": [{"bundle": "i18n/message.properties", "key": "Time Period+PolicyYear", "value": "Policy Year"}],
 "purpose": "Label of the new code.", "evidence": {"readback": "PASS", "compile": "NOT_RUN"}}

{"action": "edit", "elementType": "row", "target": {"workbook": "rules/Rules.xlsx", "sheetName": "Review", "tableName": "ReviewDays", "tableKind": "Rules"},
 "records": [{"keyFields": ["tier"], "before": {"fields": {"tier": {"value": "Pro"}, "days": {"value": 20, "type": "integer"}}},
                                     "after":  {"fields": {"tier": {"value": "Pro"}, "days": {"value": 30, "type": "integer"}}}}],
 "purpose": "The user corrected the Pro review days.", "evidence": {"readback": "PASS", "compile": "PASS"}}
```

A Test-table row carries its inputs and its expected values (an expected
"no value" is a field with value `null`), never a pointer such as "see
revision …". A correction of a logged row is its own `edit` operation;
`finish` reduces the chain. Rows that go into a table the log creates list
that table operation in `dependsOn`.

**Without Python** (no `python3` on the machine): write the files by hand
in the same shape as the examples in `references/`, set
`execution.validation: NOT_RUN`, keep them, and say in the report that the
log was not checked. Never withhold or delete a log because it could not be
checked.

## Artifact set and validation

Write `schemaVersion: "1.7.0"` and `$schema: "./openl-change-set.schema.json"`
(the script does). Never write an empty phase file or a file mixing phases.

Intermediate appends must parse and carry `execution.status: in-progress`.
At the end (`changeset.py finish`), every file must:

- parse as JSON and pass the bundled schema (the script's checker covers
  every keyword the schema uses);
- have positive, unique `order` values and a non-empty `purpose` on every
  operation;
- give every target `workbook`, `sheetName`, and `tableName`, and every
  message its `bundle` and `key`;
- use duplicate-free `keyFields` that exist in the row state and, for a
  cataloged target, equal the catalog entry;
- contain no generated order field in keys or snapshots;
- have complete `before`/`after` for edits, complete state for removes, and
  every written field for adds, test rows included (inputs and expected
  values), not only the key;
- have complete, unique dimension tuples;
- contain no live ids, coordinates, ranges, or MCP wrappers;
- hold at most one effective mutation per target and derived key.

A file that fails a check is never marked `verified`, `complete` or
`execution.validation: PASS`: `finish` marks it `failed` and lists what to
fix. Report what `finish` or `status` prints:

```text
LOG_STATUS: COMPLETE | IN_PROGRESS | NEEDS_BASE_STATE | FAIL
LOCATION: <folder or delivered-as-download>
STRUCTURE_FILE: <path | NOT_WRITTEN>
DATA_FILE: <path | NOT_WRITTEN>
OPERATIONS: <n> add, <n> edit, <n> remove
VALIDATION: schema <PASS|FAIL|NOT_RUN>, semantic <PASS|FAIL|NOT_RUN>
OPEN_ITEMS: <none | blockers>
```
