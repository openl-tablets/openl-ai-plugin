#!/usr/bin/env python3
"""Write and check an OpenL change log (change set schema 1.7.0). Standard library only, no network.

The agent describes each applied change as one operation; this script owns the file format: the
phase files, order, ids, schemaVersion, metadata and execution record. Every operation is checked
against the bundled schema and the log contract before it is written, so a bad operation is
refused with a message instead of producing an invalid log.

    changeset.py init    --dir <working folder> --slug proj-1234-pro-tier --project "Sample Rules" \\
                         --repository design --path sample-rules [--ticket PROJ-1234] [--title "..."]
    changeset.py add     --log <log folder> --op op.json        # one operation, or a JSON array of them; '-' = stdin
    changeset.py check   --log <log folder> [--final] [--json]  # schema + contract checks of every file
    changeset.py finish  --log <log folder> --save-revision <rev> --tests "<total/passed/failed, revision>"
    changeset.py status  --log <log folder> [--json]            # files, digests, counts, validation (for reapply)
    changeset.py reapplied --log <log folder> --ids all|<id,id> --save-revision <rev> --tests "<...>" \
                         [--readback PASS] [--compile PASS]   # the evidence of the reapplied writes

Exit codes: 0 ok; 1 the log or the operation is invalid (nothing written); 2 wrong arguments or files.
"""
import argparse, datetime as dt, hashlib, json, os, re, shutil, sys, tempfile
from pathlib import Path

SCHEMA_VERSION = "1.7.0"
SKILL = Path(__file__).resolve().parents[1]
SCHEMA_FILE = SKILL / "assets" / "openl-change-set.schema.json"
LOCAL_SCHEMA = "openl-change-set.schema.json"
META = ".changeset.json"
PHASE = {"table": "structure", "column": "structure", "row": "data", "message": "data"}
TEST_META_FIELDS = ("_res_", "_error_")
NOT_INPUT = ("_res_", "_error_", "_description_", "_id_")
# A test-row value that points somewhere else instead of holding the value ("see revision ...", a commit id).
BY_REFERENCE = re.compile(r"(\b(see|as in|same as|copied from|from)\b.{0,40}\b(revision|rev|branch|commit)\b)|^[0-9a-f]{40}$", re.I)


class Fail(Exception):
    def __init__(self, errors, code=1):
        super().__init__("; ".join(errors)); self.errors, self.code = errors, code


def now():
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()


# ---------- minimal Draft 2020-12 validator for the keywords the bundled schema uses ----------
def _jeq(a, b):
    if isinstance(a, bool) or isinstance(b, bool):
        return isinstance(a, bool) and isinstance(b, bool) and a == b
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return a == b
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(_jeq(a[k], b[k]) for k in a)
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(_jeq(x, y) for x, y in zip(a, b))
    return type(a) == type(b) and a == b


def _is(t, v):
    return {"null": v is None, "boolean": isinstance(v, bool), "object": isinstance(v, dict),
            "array": isinstance(v, list), "string": isinstance(v, str),
            "number": isinstance(v, (int, float)) and not isinstance(v, bool),
            "integer": (isinstance(v, int) and not isinstance(v, bool)) or (isinstance(v, float) and v.is_integer())}[t]


class Validator:
    def __init__(self, schema):
        self.root = schema

    def _ref(self, ref):
        if not ref.startswith("#/"):
            raise Fail([f"unsupported $ref {ref}"], 2)
        node = self.root
        for part in ref[2:].split("/"):
            node = node[part]
        return node

    def errors(self, inst, sch=None, path="$"):
        sch = self.root if sch is None else sch
        if sch is True: return []
        if sch is False: return [f"{path}: not allowed"]
        out = []
        if "$ref" in sch:
            out += self.errors(inst, self._ref(sch["$ref"]), path)
        if "type" in sch:
            ts = sch["type"] if isinstance(sch["type"], list) else [sch["type"]]
            if not any(_is(t, inst) for t in ts):
                return out + [f"{path}: expected {' or '.join(ts)}, got {json.dumps(inst)[:60]}"]
        if "const" in sch and not _jeq(inst, sch["const"]):
            out.append(f"{path}: must be {json.dumps(sch['const'])}")
        if "enum" in sch and not any(_jeq(inst, e) for e in sch["enum"]):
            out.append(f"{path}: must be one of {json.dumps(sch['enum'])}, got {json.dumps(inst)[:60]}")
        if isinstance(inst, str) and "minLength" in sch and len(inst) < sch["minLength"]:
            out.append(f"{path}: must not be empty")
        if _is("number", inst) and "minimum" in sch and inst < sch["minimum"]:
            out.append(f"{path}: must be >= {sch['minimum']}")
        if isinstance(inst, dict):
            for r in sch.get("required", []):
                if r not in inst: out.append(f"{path}: missing '{r}'")
            props = sch.get("properties", {})
            for k, v in inst.items():
                if k in props:
                    out += self.errors(v, props[k], f"{path}.{k}")
                elif "additionalProperties" in sch:
                    ap = sch["additionalProperties"]
                    if ap is False: out.append(f"{path}: unknown field '{k}'")
                    elif isinstance(ap, dict): out += self.errors(v, ap, f"{path}.{k}")
            if "minProperties" in sch and len(inst) < sch["minProperties"]:
                out.append(f"{path}: needs at least {sch['minProperties']} field(s)")
        if isinstance(inst, list):
            pre = sch.get("prefixItems", [])
            for i, (v, s) in enumerate(zip(inst, pre)):
                out += self.errors(v, s, f"{path}[{i}]")
            if "items" in sch:
                for i, v in enumerate(inst[len(pre):], start=len(pre)):
                    out += self.errors(v, sch["items"], f"{path}[{i}]")
            if "minItems" in sch and len(inst) < sch["minItems"]: out.append(f"{path}: needs at least {sch['minItems']} item(s)")
            if "maxItems" in sch and len(inst) > sch["maxItems"]: out.append(f"{path}: at most {sch['maxItems']} item(s)")
            if sch.get("uniqueItems") and any(_jeq(inst[i], inst[j]) for i in range(len(inst)) for j in range(i)):
                out.append(f"{path}: items must be unique")
        for s in sch.get("allOf", []):
            out += self.errors(inst, s, path)
        if "anyOf" in sch and not any(not self.errors(inst, s, path) for s in sch["anyOf"]):
            out.append(f"{path}: matches none of the allowed forms")
        if "oneOf" in sch:
            n = sum(1 for s in sch["oneOf"] if not self.errors(inst, s, path))
            if n != 1:
                # report the closest alternative so the message says what to fix
                best = min((self.errors(inst, s, path) for s in sch["oneOf"]), key=len)
                out += best if n == 0 else [f"{path}: matches {n} forms, expected exactly one"]
        if "not" in sch and not self.errors(inst, sch["not"], path):
            out.append(f"{path}: has a field or value this kind of operation does not allow")
        if "if" in sch and not self.errors(inst, sch["if"], path):
            if "then" in sch: out += self.errors(inst, sch["then"], path)
        elif "if" in sch and "else" in sch:
            out += self.errors(inst, sch["else"], path)
        return out


def load_schema():
    if not SCHEMA_FILE.is_file():
        raise Fail([f"bundled schema not found: {SCHEMA_FILE}"], 2)
    return json.loads(SCHEMA_FILE.read_text(encoding="utf-8"))


# ---------- files ----------
def read_json(p):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise Fail([f"file not found: {p}"], 2)
    except json.JSONDecodeError as e:
        raise Fail([f"{p}: not valid JSON ({e})"], 1)


def write_json(p, data):
    p = Path(p)
    fd, tmp = tempfile.mkstemp(dir=p.parent, prefix=".tmp-", suffix=".json")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False); f.write("\n")
    os.replace(tmp, p)


def log_dir(arg):
    d = Path(arg)
    if not (d / META).is_file():
        raise Fail([f"{d} is not a change log folder started with `changeset.py init` (no {META})"], 2)
    return d


def phase_files(d):
    out = {}
    for f in sorted(d.glob("*.openl-changeset.json")):
        doc = read_json(f)
        ph = doc.get("metadata", {}).get("phase")
        out[ph or f.name] = (f, doc)
    return out


def new_doc(meta, phase):
    md = {"changeSetId": f"{meta['slug']}-{phase}", "title": f"{meta['title']} ({phase} phase)",
          "createdAt": now(), "phase": phase}
    if meta.get("ticket"): md["ticket"] = meta["ticket"]
    return {"$schema": f"./{LOCAL_SCHEMA}", "schemaVersion": SCHEMA_VERSION, "kind": "OpenLChangeSet",
            "metadata": md, "project": meta["project"], "operations": [],
            "execution": {"status": "in-progress", "history": [{"at": now(), "event": "logged", "detail": "log started"}]}}


# ---------- contract checks (beyond the schema) ----------
def target_key(op):
    return json.dumps([[t.get("workbook"), t.get("sheetName"), t.get("tableName")] for t in op.get("targets", [])])


def row_key(op, rec):
    fields = rec["before"]["fields"] if "before" in rec else rec["fields"]
    return target_key(op) + "|" + json.dumps([fields.get(k, {}).get("value") for k in rec["keyFields"]])


def is_test(op):
    return any((t.get("tableKind") or "").lower() == "test" for t in op.get("targets", []))


def contract_errors(op, where, all_ops):
    errs = []
    oid = op.get("id", "?")
    p = f"{where} operation '{oid}'"
    for rec_i, rec in enumerate(op.get("records", []) if op.get("elementType") == "row" else []):
        rp = f"{p} record {rec_i + 1}"
        states = [("before", rec["before"]), ("after", rec["after"])] if "before" in rec else [("fields", rec)]
        for label, st in states:
            fields = st.get("fields", {})
            missing = [k for k in rec.get("keyFields", []) if k not in fields]
            if missing:
                errs.append(f"{rp}: keyFields {missing} are not in {label}.fields")
            for name, fv in fields.items():
                v = fv.get("value") if isinstance(fv, dict) else None
                if isinstance(v, str) and BY_REFERENCE.search(v):
                    errs.append(f"{rp}: field '{name}' holds a reference ({v[:50]!r}), not the value; log the value itself")
            if is_test(op):
                names = list(fields)
                if not any(n.startswith(TEST_META_FIELDS) for n in names):
                    errs.append(f"{rp}: a Test-table row must carry its expected values (_res_... or _error_... fields; "
                                "an expected 'no value' is a field with value null)")
                if not any(not n.startswith(NOT_INPUT) for n in names):
                    errs.append(f"{rp}: a Test-table row must carry its inputs, not only expected values")
        if "before" in rec:
            b, a = rec["before"]["fields"], rec["after"]["fields"]
            if set(b) != set(a):
                errs.append(f"{rp}: before and after must have the same fields (complete snapshots); "
                            f"only in before: {sorted(set(b) - set(a))}, only in after: {sorted(set(a) - set(b))}")
            changed = [k for k in rec.get("keyFields", []) if k in b and k in a and not _jeq(b[k], a[k])]
            if changed:
                errs.append(f"{rp}: key field(s) {changed} change; log a remove under the old key and an add under the new key")
    ids = {o.get("id") for o in all_ops}
    for dep in op.get("dependsOn", []):
        if dep not in ids:
            errs.append(f"{p}: dependsOn '{dep}' is not an operation of this log")
    if op.get("elementType") == "row":
        created = {target_key(o): o["id"] for o in all_ops if o.get("elementType") == "table" and o.get("action") == "add"}
        tk = target_key(op)
        if tk in created and created[tk] not in op.get("dependsOn", []):
            errs.append(f"{p}: rows go into the table created by '{created[tk]}'; add it to dependsOn")
    return errs


def chain_report(ops):
    """Groups with more than one mutation of the same row key or message (finish reduces them)."""
    seen = {}
    for op in ops:
        if op.get("elementType") == "row":
            for rec in op.get("records", []):
                seen.setdefault(row_key(op, rec), []).append(op["id"])
        elif op.get("elementType") == "message":
            for m in op.get("messages", []):
                seen.setdefault(f"msg|{m['bundle']}|{m['key']}", []).append(op["id"])
    return {k: v for k, v in seen.items() if len(v) > 1}


def check_docs(docs, final=False):
    v = Validator(load_schema())
    errs = []
    all_ops = [op for _, (f, d) in sorted(docs.items()) for op in d.get("operations", [])]
    for ph, (f, d) in sorted(docs.items()):
        errs += [f"{f.name}: {e}" for e in v.errors(d)]
        orders = [o.get("order") for o in d.get("operations", [])]
        if len(orders) != len(set(orders)):
            errs.append(f"{f.name}: order values must be unique")
        for op in d.get("operations", []):
            errs += contract_errors(op, f.name, all_ops)
        if final:
            for k, ids in chain_report(d.get("operations", [])).items():
                errs.append(f"{f.name}: more than one mutation of one row or message ({', '.join(ids)}); run finish to reduce them")
    ids = [o.get("id") for o in all_ops]
    dup = sorted({i for i in ids if ids.count(i) > 1})
    if dup:
        errs.append(f"operation ids must be unique across the log: {dup}")
    return errs


# ---------- row-chain normalization (references/row-chain-normalization.md) ----------
def _state(rec):
    s = {"fields": rec["fields"]}
    if "dimensionValues" in rec: s["dimensionValues"] = rec["dimensionValues"]
    return s


def _mut(op, rec):
    if op["action"] == "edit":
        return {"kind": "edit", "before": rec["before"], "after": rec["after"], "keyFields": rec["keyFields"]}
    return {"kind": op["action"], "state": _state(rec), "keyFields": rec["keyFields"]}


def _reduce(a, b, key):
    """Join two adjacent mutations of one key; None = net no-op; raise on a broken chain."""
    prior_b = b["before"] if b["kind"] == "edit" else (b["state"] if b["kind"] == "remove" else None)
    after_a = a["after"] if a["kind"] == "edit" else (a["state"] if a["kind"] == "add" else None)
    if a["kind"] == "remove" and b["kind"] == "add":
        if _jeq(a["state"], b["state"]): return None
        return {"kind": "edit", "before": a["state"], "after": b["state"], "keyFields": b["keyFields"]}
    if after_a is None or prior_b is None or not _jeq(after_a, prior_b):
        raise Fail([f"NON_CONTIGUOUS_ROW_HISTORY for {key}: a later mutation does not start from the state the earlier one left"])
    if a["kind"] == "add" and b["kind"] == "edit": return {"kind": "add", "state": b["after"], "keyFields": b["keyFields"]}
    if a["kind"] == "add" and b["kind"] == "remove": return None
    if a["kind"] == "edit" and b["kind"] == "edit": return {"kind": "edit", "before": a["before"], "after": b["after"], "keyFields": b["keyFields"]}
    if a["kind"] == "edit" and b["kind"] == "remove": return {"kind": "remove", "state": a["before"], "keyFields": b["keyFields"]}
    raise Fail([f"NON_CONTIGUOUS_ROW_HISTORY for {key}: {a['kind']} then {b['kind']}"])


def _record(m):
    if m["kind"] == "edit":
        return {"keyFields": m["keyFields"], "before": m["before"], "after": m["after"]}
    r = {"keyFields": m["keyFields"], "fields": m["state"]["fields"]}
    if "dimensionValues" in m["state"]: r["dimensionValues"] = m["state"]["dimensionValues"]
    return r


def normalize(ops):
    """Reduce repeated mutations of one row key (and of one message key) to the net mutation."""
    ops = sorted(ops, key=lambda o: o["order"])
    groups = {}
    for op in ops:
        if op.get("elementType") == "row":
            for i, rec in enumerate(op["records"]):
                groups.setdefault(row_key(op, rec), []).append((op["id"], i, _mut(op, rec)))
    by_id = {o["id"]: o for o in ops}
    drop = set()          # (op id, record index) replaced by the net mutation
    placed = {}           # op id -> {record index: new record} for in-place results
    extra = []            # new operations for results whose action differs from the op they started in
    for key, chain in groups.items():
        if len(chain) < 2: continue
        net = chain[0][2]
        for _, _, m in chain[1:]:
            net = _reduce(net, m, key) if net else m
        for oid, i, _ in chain: drop.add((oid, i))
        if net is None: continue
        first_id, first_i, _ = chain[0]
        if by_id[first_id]["action"] == net["kind"]:
            placed.setdefault(first_id, {})[first_i] = _record(net)
        else:
            last = by_id[chain[-1][0]]
            extra.append({**{k: v for k, v in last.items() if k not in ("records",)},
                          "id": f"{last['id']}-net", "action": net["kind"], "records": [_record(net)],
                          "order": last["order"] + 0.5})
    out = []
    for op in ops:
        if op.get("elementType") == "row":
            recs = []
            for i, rec in enumerate(op["records"]):
                if (op["id"], i) not in drop: recs.append(rec)
                elif i in placed.get(op["id"], {}): recs.append(placed[op["id"]][i])
            if not recs: continue
            op = {**op, "records": recs}
        out.append(op)
    out += extra
    # messages: add then edit of one key -> add with the last value; edit then edit -> first before, last value
    seen = {}
    for op in sorted(out, key=lambda o: o["order"]):
        if op.get("elementType") != "message": continue
        keep = []
        for m in op["messages"]:
            k = (m["bundle"], m["key"])
            if k in seen:
                first_op, first_m = seen[k]
                first_m["value"] = m["value"]  # add+edit -> add with the last text; edit+edit -> first before, last text
                continue
            seen[k] = (op, m); keep.append(m)
        op["messages"] = keep
    out = [o for o in out if not (o.get("elementType") == "message" and not o["messages"])]
    alive = {o["id"] for o in out}
    gone = {o["id"] for o in ops} - alive   # ids this reduction removed; other ids may live in the paired file
    for o in out:
        if "dependsOn" in o:
            deps = []
            for d in o["dependsOn"]:
                if d not in gone: deps.append(d)
                elif f"{d}-net" in alive: deps.append(f"{d}-net")
            o["dependsOn"] = deps
            if not o["dependsOn"]: del o["dependsOn"]
    for n, o in enumerate(sorted(out, key=lambda o: o["order"]), start=1):
        o["order"] = n
    return sorted(out, key=lambda o: o["order"])


# ---------- commands ----------
def cmd_init(a):
    base = Path(a.dir)
    if not base.is_dir():
        raise Fail([f"working folder not found: {base}"], 2)
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", a.slug):
        raise Fail(["--slug: letters, digits, '.', '_' and '-' only"], 2)
    d = base / "openl-change-log" / a.slug
    d.mkdir(parents=True, exist_ok=True)
    meta_p = d / META
    meta = {"slug": a.slug, "title": a.title or a.slug, "ticket": a.ticket,
            "project": {"name": a.project, "repository": a.repository, "path": a.path}}
    if meta_p.is_file():
        old = read_json(meta_p)
        if old.get("project", {}).get("name") != a.project:
            raise Fail([f"{d} already logs project '{old['project']['name']}', not '{a.project}'"], 2)
        print(f"Log already started: {d}")
    else:
        write_json(meta_p, meta)
        print(f"Log started: {d}")
    shutil.copyfile(SCHEMA_FILE, d / LOCAL_SCHEMA)
    print(f"Schema copy: {d / LOCAL_SCHEMA} (schemaVersion {SCHEMA_VERSION}). Save the approved plan as {d / 'plan.md'}.")
    return 0


def _read_ops(arg):
    text = sys.stdin.read() if arg == "-" else Path(arg).read_text(encoding="utf-8")
    try:
        data = json.loads(text)
    except json.JSONDecodeError as e:
        raise Fail([f"--op is not valid JSON: {e}"], 2)
    return data if isinstance(data, list) else [data]


def cmd_add(a):
    d = log_dir(a.log)
    meta = read_json(d / META)
    docs = phase_files(d)
    ops = _read_ops(a.op)
    new = {ph: (f, json.loads(json.dumps(doc))) for ph, (f, doc) in docs.items()}
    logged = []
    for op in ops:
        if not isinstance(op, dict):
            raise Fail(["each operation must be a JSON object"], 2)
        et = op.get("elementType")
        if et not in PHASE:
            raise Fail([f"elementType must be one of {sorted(PHASE)}, got {et!r}"], 1)
        ph = PHASE[et]
        if ph not in new:
            f = d / f"{meta['slug']}.{ph}.openl-changeset.json"
            new[ph] = (f, new_doc(meta, ph))
        f, doc = new[ph]
        op = dict(op)
        if "target" in op and "targets" not in op: op["targets"] = [op.pop("target")]
        tname = (op.get("targets") or [{}])[0].get("tableName") or (op.get("messages") or [{}])[0].get("key", "msg")
        all_ids = {o["id"] for _, (_, dd) in new.items() for o in dd["operations"]}
        if not op.get("id"):
            base = re.sub(r"[^A-Za-z0-9]+", "-", f"{op.get('action')}-{et}-{tname}").strip("-").lower()
            n, oid = 1, base
            while oid in all_ids: n += 1; oid = f"{base}-{n}"
            op["id"] = oid
        ev = op.get("evidence") or {}
        op.setdefault("status", "verified" if ev.get("readback") == "PASS" and ev.get("compile") == "PASS" else "applied")
        op.setdefault("evidence", {"readback": "NOT_RUN", "compile": "NOT_RUN"})
        existing = next((o for o in doc["operations"] if o["id"] == op["id"]), None)
        if existing is not None:
            cmp = {k: v for k, v in existing.items() if k not in ("order",)}
            if _jeq({k: v for k, v in op.items() if k != "order"}, cmp):
                logged.append((op["id"], existing["order"], f, "already logged")); continue
            if not a.replace:
                raise Fail([f"operation id '{op['id']}' is already logged with other content; use another id, or --replace"], 1)
            doc["operations"] = [o for o in doc["operations"] if o["id"] != op["id"]]
            op["order"] = existing["order"]
        else:
            op["order"] = max([o["order"] for o in doc["operations"]] or [0]) + 1
        doc["operations"].append(op)
        doc["operations"].sort(key=lambda o: o["order"])
        doc["execution"]["status"] = "in-progress"
        logged.append((op["id"], op["order"], f, "logged"))
    if "structure" in new and "data" in new:
        new["structure"][1]["metadata"]["pairedFile"] = new["data"][0].name
        new["data"][1]["metadata"]["pairedFile"] = new["structure"][0].name
    errs = check_docs({ph: v for ph, v in new.items()})
    if errs:
        raise Fail(["nothing was written:"] + errs, 1)
    for ph, (f, doc) in new.items():
        write_json(f, doc)
    for oid, order, f, what in logged:
        print(f"{what}: {oid} (order {order}) -> {f.name}")
    return 0


def cmd_check(a):
    d = log_dir(a.log)
    docs = phase_files(d)
    if not docs:
        errs = ["no change-set file: nothing was logged (a log folder with only plan.md cannot be reapplied)"]
    else:
        errs = check_docs(docs, final=a.final)
    if a.json:
        print(json.dumps({"valid": not errs, "errors": errs}, indent=2))
    else:
        print("VALID" if not errs else "INVALID\n" + "\n".join(f"- {e}" for e in errs))
    return 0 if not errs else 1


def cmd_finish(a):
    d = log_dir(a.log)
    docs = phase_files(d)
    if not docs:
        raise Fail(["no change-set file to finish: nothing was logged"], 1)
    new = {}
    for ph, (f, doc) in docs.items():
        doc = json.loads(json.dumps(doc))
        doc["operations"] = normalize(doc["operations"])
        new[ph] = (f, doc)
    errs = check_docs(new, final=True)
    status = "complete" if not errs else "failed"
    for ph, (f, doc) in new.items():
        ex = doc.setdefault("execution", {})
        ex.update({"status": status, "saveRevision": a.save_revision, "tests": a.tests,
                   "validation": "PASS" if not errs else "FAIL"})
        ex.setdefault("history", []).append({"at": now(), "event": "logged" if not errs else "failed",
                                             "detail": "finished" if not errs else f"{len(errs)} validation error(s)"})
        if not doc["operations"]:
            continue
        write_json(f, doc)
    for ph, (f, doc) in new.items():
        if not doc["operations"] and f.exists():
            f.unlink()  # a phase whose mutations all cancelled out; never keep an empty phase file
    _print_status(d, errs)
    return 0 if not errs else 1


def _status(d, errs=None):
    docs = phase_files(d)
    if errs is None:
        errs = check_docs(docs, final=True) if docs else ["no change-set file"]
    files = []
    for ph, (f, doc) in sorted(docs.items()):
        ops = doc.get("operations", [])
        files.append({"file": f.name, "phase": ph, "schemaVersion": doc.get("schemaVersion"),
                      "sha256": hashlib.sha256(f.read_bytes()).hexdigest(),
                      "operations": len(ops),
                      "add": sum(o.get("action") == "add" for o in ops), "edit": sum(o.get("action") == "edit" for o in ops),
                      "remove": sum(o.get("action") == "remove" for o in ops),
                      "execution": doc.get("execution", {}).get("status")})
    v = Validator(load_schema())
    schema_ok = all(not v.errors(doc) for _, (f, doc) in docs.items()) if docs else False
    return {"location": str(d), "files": files, "validation": "PASS" if not errs else "FAIL",
            "schema": "PASS" if schema_ok else "FAIL", "errors": errs}


def _print_status(d, errs=None):
    s = _status(d, errs)
    by = {x["phase"]: x for x in s["files"]}
    n = lambda k: sum(x[k] for x in s["files"])
    print("LOG_STATUS: " + ("COMPLETE" if s["validation"] == "PASS" and s["files"] and all(x["execution"] in ("complete", "reapplied") for x in s["files"])
                            else ("FAIL" if s["validation"] == "FAIL" else "IN_PROGRESS")))
    print(f"LOCATION: {s['location']}")
    print(f"STRUCTURE_FILE: {by['structure']['file'] if 'structure' in by else 'NOT_WRITTEN'}")
    print(f"DATA_FILE: {by['data']['file'] if 'data' in by else 'NOT_WRITTEN'}")
    print(f"OPERATIONS: {n('add')} add, {n('edit')} edit, {n('remove')} remove")
    print(f"VALIDATION: schema {s['schema']}, semantic {s['validation'] if s['schema'] == 'PASS' else 'NOT_RUN'} (changeset.py)")
    print("OPEN_ITEMS: " + ("none" if not s["errors"] else "; ".join(s["errors"][:10])))


def cmd_status(a):
    d = log_dir(a.log)
    if a.json:
        print(json.dumps(_status(d), indent=2))
    else:
        _print_status(d)
        for x in _status(d)["files"]:
            print(f"  {x['file']}: {x['operations']} operation(s), schema {x['schemaVersion']}, sha256 {x['sha256']}")
    return 0


def cmd_reapplied(a):
    d = log_dir(a.log)
    docs = phase_files(d)
    want = None if a.ids == "all" else set(a.ids.split(","))
    found = set()
    for ph, (f, doc) in docs.items():
        for op in doc["operations"]:
            if want is None or op["id"] in want:
                op["status"] = "reapplied"; found.add(op["id"])
                ev = dict(op.get("evidence") or {})
                ev.update({"readback": a.readback, "compile": a.compile})
                ev["note"] = f"reapplied on {a.save_revision}" + (f"; {ev['note']}" if ev.get("note") and "reapplied on" not in ev["note"] else "")
                op["evidence"] = ev
        ex = doc.setdefault("execution", {})
        ex.update({"status": "reapplied", "saveRevision": a.save_revision, "tests": a.tests, "validation": "PASS"})
        ex.setdefault("history", []).append({"at": now(), "event": "reapplied", "detail": a.detail or "reapplied"})
    if want and want - found:
        raise Fail([f"unknown operation id(s): {sorted(want - found)}"], 1)
    errs = check_docs(docs)
    if errs:
        raise Fail(["nothing was written:"] + errs, 1)
    for ph, (f, doc) in docs.items():
        write_json(f, doc)
    print(f"reapplied: {len(found)} operation(s); execution.status reapplied, saveRevision {a.save_revision}")
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0], formatter_class=argparse.RawDescriptionHelpFormatter,
                                 epilog=__doc__.split("\n\n", 2)[2])
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("init", help="start the log folder in the working folder")
    p.add_argument("--dir", required=True); p.add_argument("--slug", required=True); p.add_argument("--project", required=True)
    p.add_argument("--repository", required=True); p.add_argument("--path", required=True)
    p.add_argument("--ticket"); p.add_argument("--title"); p.set_defaults(fn=cmd_init)
    p = sub.add_parser("add", help="log one applied operation (or a JSON array of them)")
    p.add_argument("--log", required=True); p.add_argument("--op", required=True, help="JSON file, or - for stdin")
    p.add_argument("--replace", action="store_true", help="replace an operation logged under the same id")
    p.set_defaults(fn=cmd_add)
    p = sub.add_parser("check", help="check every file against the schema and the log contract")
    p.add_argument("--log", required=True); p.add_argument("--final", action="store_true", help="also require one mutation per key")
    p.add_argument("--json", action="store_true"); p.set_defaults(fn=cmd_check)
    p = sub.add_parser("finish", help="reduce row chains, check, and mark the log complete")
    p.add_argument("--log", required=True); p.add_argument("--save-revision", required=True); p.add_argument("--tests", required=True)
    p.set_defaults(fn=cmd_finish)
    p = sub.add_parser("status", help="files, digests, counts and validation, for reapply")
    p.add_argument("--log", required=True); p.add_argument("--json", action="store_true"); p.set_defaults(fn=cmd_status)
    p = sub.add_parser("reapplied", help="after a reapplication: mark operations and record the revision")
    p.add_argument("--log", required=True); p.add_argument("--ids", required=True); p.add_argument("--save-revision", required=True)
    p.add_argument("--tests", required=True); p.add_argument("--detail")
    p.add_argument("--readback", choices=["PASS", "FAIL", "NOT_RUN"], default="PASS", help="readback of the reapplied writes")
    p.add_argument("--compile", choices=["PASS", "FAIL", "NOT_RUN"], default="PASS", help="compile state after them")
    p.set_defaults(fn=cmd_reapplied)
    a = ap.parse_args(argv)
    try:
        return a.fn(a)
    except Fail as e:
        print("Error: " + "\n".join(e.errors), file=sys.stderr)
        return e.code


if __name__ == "__main__":
    sys.exit(main())
