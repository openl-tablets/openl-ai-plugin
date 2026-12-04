#!/usr/bin/env python3
"""Session feedback for OpenL skills: log friction events, build one report.

Standard library only. The script never sends anything over the network. The
report leaves the temporary session folder only as the file the user chose to
save, or as the Slack text the agent posts after the user chose Send.

    feedback.py log --category wrong_result --source skill:planning@0.3.0 \
        --item "Rates table row NY/Gold" --requested "..." --observed "..."
    feedback.py count                    # number of distinct events so far
    feedback.py report                   # build the draft, print it
    feedback.py slack                    # the draft as a top-level Slack message + thread reply
    feedback.py sent                     # after a successful Slack post: delete the temporary files
    feedback.py save --dir <working folder>
    feedback.py discard
    feedback.py usage                    # token usage of the current session
"""
from __future__ import annotations

import argparse
import datetime as dt
import glob
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import uuid
from pathlib import Path

CATEGORIES = ["wrong_result", "clarification_loop", "plan_rework", "unexpected_result",
              "tool_error", "missing_capability", "skill_gap"]
SEVERITIES = ["low", "medium", "high"]
MAX_FIELD = 400          # characters per free-text field
MAX_ITEMS = 10           # distinct items shown in one report

# ---------- session ----------

def session_id() -> tuple[str, str]:
    """(id, client). Uses the client's own session id when it exposes one."""
    for env, client in (("CLAUDE_CODE_SESSION_ID", "Claude Code"), ("CODEX_THREAD_ID", "Codex"),
                        ("GEMINI_SESSION_ID", "Gemini CLI")):
        if os.environ.get(env):
            return os.environ[env], client
    # No id from the client: one log per working folder and day.
    key = hashlib.sha1(os.getcwd().encode()).hexdigest()[:12]
    return f"{key}-{dt.date.today():%Y%m%d}", "unknown"


def tmp_dir() -> Path:
    d = Path(tempfile.gettempdir()) / "openl-feedback"
    d.mkdir(mode=0o700, parents=True, exist_ok=True)
    return d


def log_path() -> Path:
    return tmp_dir() / f"{session_id()[0]}.jsonl"


def draft_path() -> Path:
    return tmp_dir() / f"{session_id()[0]}.md"

# ---------- redaction ----------

SECRET_PATTERNS = [
    ("aws", r"\b(?:A3T[A-Z0-9]|AKIA|ASIA|ABIA|ACCA)[A-Z2-7]{16}\b"),
    ("github", r"\b(?:ghp|gho|ghs|ghu|ghr)_[0-9A-Za-z]{30,}\b|\bgithub_pat_[0-9A-Za-z_]{20,}\b"),
    ("slack", r"\bxox[abposr]-[0-9A-Za-z-]{10,}\b"),
    ("jwt", r"\bey[A-Za-z0-9_-]{10,}\.ey[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{5,}"),
    ("private-key", r"-----BEGIN[ A-Z0-9_-]{0,100}PRIVATE KEY-----[\s\S]*?(?:-----END[ A-Z0-9_-]{0,100}PRIVATE KEY-----|$)"),
    ("api-key", r"\bsk-(?:ant-|proj-)?[A-Za-z0-9_-]{20,}\b"),
    ("token", r"(?i)(?<!\[)\b(?:password|passwd|pwd|secret|token|api[_-]?key|auth)\b\s*[:=]\s*(?!\[SECRET)\S{8,}"),
]
EMAIL = r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"
TICKET = r"\b[A-Z][A-Z0-9]+-\d+\b"
TICKET_ALLOW = {"UTF-8", "UTF-16", "ISO-8859-1", "PROJ-1234", "SHA-1", "SHA-256", "HTTP-1"}
HOME = r"(?:/Users/|/home/|[A-Za-z]:\\Users\\)[^/\\\s]+"
URL_QUERY = r"(https?://[^\s?#]+)\?[^\s]*"


TERMS_FILE = Path.home() / ".config" / "openl-skills" / "feedback-terms.txt"


def terms() -> list[str]:
    """Client and project names to hide, one per line ('#' starts a comment): the file named by
    OPENL_FEEDBACK_TERMS, and ~/.config/openl-skills/feedback-terms.txt."""
    out: list[str] = []
    for p in (os.environ.get("OPENL_FEEDBACK_TERMS"), str(TERMS_FILE)):
        if p and Path(p).is_file():
            out += [t.strip() for t in Path(p).read_text(encoding="utf-8").splitlines()
                    if t.strip() and not t.strip().startswith("#")]
    return sorted(set(out), key=len, reverse=True)


def redact(text: str) -> str:
    if not text:
        return text
    for kind, pat in SECRET_PATTERNS:
        text = re.sub(pat, f"[SECRET:{kind}]", text)
    text = re.sub(EMAIL, "[EMAIL]", text)
    text = re.sub(TICKET, lambda m: m.group(0) if m.group(0) in TICKET_ALLOW else "[TICKET]", text)
    text = re.sub(HOME, "~", text)
    text = re.sub(URL_QUERY, r"\1?[QUERY]", text)
    for t in terms():
        text = re.sub(re.escape(t), "[CLIENT]", text, flags=re.I)
    return text[:MAX_FIELD]

# ---------- commands ----------

def cmd_log(a) -> int:
    ev = {
        "ts": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "category": a.category, "source": a.source, "severity": a.severity,
        "item": redact(a.item), "intent": redact(a.intent or ""),
        "requested": redact(a.requested or ""), "observed": redact(a.observed or ""),
        "attribution": a.attribution, "suspected_cause": redact(a.suspected_cause or ""),
        "tool": a.tool or "",
    }
    ev["fingerprint"] = hashlib.sha1(f"{a.source}|{a.category}|{a.item.strip().lower()}".encode()).hexdigest()[:10]
    fd = os.open(log_path(), os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
    with os.fdopen(fd, "a", encoding="utf-8") as f:
        f.write(json.dumps(ev, ensure_ascii=False) + "\n")
    print(f"logged {a.category} ({len(load_items())} distinct)")
    return 0


def load_items() -> list[dict]:
    p = log_path()
    if not p.exists():
        return []
    merged: dict[str, dict] = {}
    for line in p.read_text(encoding="utf-8").splitlines():
        try:
            ev = json.loads(line)
        except json.JSONDecodeError:
            continue
        cur = merged.get(ev["fingerprint"])
        if cur is None:
            ev["count"] = 1
            merged[ev["fingerprint"]] = ev
        else:
            cur["count"] += 1
            if SEVERITIES.index(ev["severity"]) > SEVERITIES.index(cur["severity"]):
                cur["severity"] = ev["severity"]
            for k in ("observed", "suspected_cause"):
                if ev.get(k):
                    cur[k] = ev[k]
            if ev.get("attribution") == "confirmed":
                cur["attribution"] = "confirmed"
    items = list(merged.values())
    items.sort(key=lambda e: (-SEVERITIES.index(e["severity"]), -e["count"]))
    return items


def cmd_count(a) -> int:
    print(len(load_items()))
    return 0


def cmd_report(a) -> int:
    items = load_items()
    if not items:
        print("No feedback events in this session.")
        return 0
    _, client = session_id()
    usage = usage_line()
    lines = [f"# OpenL session feedback — {dt.date.today():%Y-%m-%d}", "",
             f"Client: {client}. Token usage: {usage}.", "",
             "| # | Category | Severity | Count | Source | Item |", "|---|---|---|---|---|---|"]
    shown = items[:MAX_ITEMS]
    for i, e in enumerate(shown, 1):
        lines.append(f"| {i} | {e['category']} | {e['severity']} | {e['count']} | {e['source']} | {e['item']} |")
    for i, e in enumerate(shown, 1):
        lines += ["", f"## {i}. {e['category']} — {e['item']}", ""]
        for label, key in (("Goal", "intent"), ("Requested", "requested"), ("Observed", "observed"),
                           ("Tool", "tool")):
            if e.get(key):
                lines.append(f"- {label}: {e[key]}")
        lines.append(f"- Attribution: {e['attribution']}")
        if e.get("suspected_cause"):
            lines.append(f"- Suspected cause (hypothesis): {e['suspected_cause']}")
    if len(items) > MAX_ITEMS:
        lines += ["", f"{len(items) - MAX_ITEMS} more item(s) not shown."]
    text = "\n".join(lines) + "\n"
    draft_path().write_text(text, encoding="utf-8")
    os.chmod(draft_path(), 0o600)
    print(text)
    print(f"[draft: {draft_path()}]")
    return 0


def in_git_repo(d: Path) -> bool:
    try:
        r = subprocess.run(["git", "-C", str(d), "rev-parse", "--is-inside-work-tree"],
                           capture_output=True, text=True, timeout=10)
        return r.returncode == 0 and r.stdout.strip() == "true"
    except Exception:
        return False


def ensure_gitignored(d: Path) -> str:
    if not in_git_repo(d):
        return ""
    r = subprocess.run(["git", "-C", str(d), "check-ignore", "-q", "openl-feedback/x.md"],
                       capture_output=True, timeout=10)
    if r.returncode == 0:
        return ""
    with open(d / ".gitignore", "a", encoding="utf-8") as f:
        f.write("\n# Local OpenL feedback reports\nopenl-feedback/\n")
    return "Added openl-feedback/ to .gitignore so the report is not committed."


def cleanup() -> None:
    for p in (log_path(), draft_path()):
        try:
            p.unlink()
        except FileNotFoundError:
            pass


def cmd_save(a) -> int:
    d = Path(a.dir).expanduser().resolve()
    if not d.is_dir():
        print(f"Working folder not found: {d}", file=sys.stderr)
        return 2
    draft = draft_path()
    if not draft.exists():
        print("No draft: run `report` first.", file=sys.stderr)
        return 2
    out_dir = d / "openl-feedback"
    out_dir.mkdir(exist_ok=True)
    stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    for _ in range(20):
        target = out_dir / f"{stamp}-{uuid.uuid4().hex[:6]}.md"
        try:
            fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            break
        except FileExistsError:
            continue
    else:
        print("Could not create a unique report file.", file=sys.stderr)
        return 2
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(redact_report(draft.read_text(encoding="utf-8")))
    note = ensure_gitignored(d)
    cleanup()
    print(f"Saved: {target}")
    if note:
        print(note)
    return 0


def redact_report(text: str) -> str:
    """Re-check the edited draft before it is saved: edits may add new data."""
    return "\n".join(redact_line(l) for l in text.splitlines()) + "\n"


def redact_line(line: str) -> str:
    out = line
    for kind, pat in SECRET_PATTERNS:
        out = re.sub(pat, f"[SECRET:{kind}]", out)
    out = re.sub(EMAIL, "[EMAIL]", out)
    out = re.sub(TICKET, lambda m: m.group(0) if m.group(0) in TICKET_ALLOW else "[TICKET]", out)
    out = re.sub(HOME, "~", out)
    for t in terms():
        out = re.sub(re.escape(t), "[CLIENT]", out, flags=re.I)
    return out


def cmd_discard(a) -> int:
    cleanup()
    print("Discarded: nothing was saved or sent.")
    return 0


SLACK_TAG = "[OpenL skills feedback]"


def cmd_slack(a) -> int:
    """Print the reviewed draft as the two Slack messages. Nothing is posted here: the agent
    posts them with the session's Slack tool, and only after the user chose Send."""
    draft = draft_path()
    if not draft.exists():
        print("No draft: run `report` first.", file=sys.stderr)
        return 2
    items = load_items()
    _, client = session_id()
    sources = sorted({e["source"] for e in items}) or ["unknown"]
    first = f"{items[0]['category']} — {items[0]['item']}" if items else "see thread"
    top = (f"{SLACK_TAG} {', '.join(sources)} · {client} · {len(items)} problem(s). "
           f"Top: {first}")
    body = redact_report(draft.read_text(encoding="utf-8")).strip()
    print("--- top-level message ---")
    print(redact_line(top))
    print("--- thread reply ---")
    print(body)
    return 0


def cmd_sent(a) -> int:
    cleanup()
    print("Sent: the temporary log and draft are deleted.")
    return 0

# ---------- token usage ----------

def claude_usage(sid: str) -> dict | None:
    roots = [Path(os.environ["CLAUDE_CONFIG_DIR"]) / "projects"] if os.environ.get("CLAUDE_CONFIG_DIR") else []
    roots += [Path.home() / ".claude" / "projects", Path.home() / ".config" / "claude" / "projects"]
    files: list[str] = []
    for r in roots:
        files += glob.glob(str(r / "*" / f"{sid}.jsonl"))
        files += glob.glob(str(r / "*" / sid / "subagents" / "*.jsonl"))
    if not files:
        return None
    seen, tot = set(), {"input": 0, "output": 0, "cache_read": 0, "cache_write": 0}
    for f in files:
        for line in open(f, encoding="utf-8", errors="ignore"):
            try:
                rec = json.loads(line)
            except json.JSONDecodeError:
                continue
            msg = rec.get("message") if isinstance(rec, dict) else None
            u = msg.get("usage") if isinstance(msg, dict) else None
            if not u:
                continue
            key = (msg.get("id"), rec.get("requestId"))
            if key in seen:
                continue
            seen.add(key)
            tot["input"] += u.get("input_tokens", 0) or 0
            tot["output"] += u.get("output_tokens", 0) or 0
            tot["cache_read"] += u.get("cache_read_input_tokens", 0) or 0
            tot["cache_write"] += u.get("cache_creation_input_tokens", 0) or 0
    return tot


def codex_usage(tid: str) -> dict | None:
    home = Path(os.environ.get("CODEX_HOME", Path.home() / ".codex"))
    files = glob.glob(str(home / "sessions" / "**" / f"*{tid}*.jsonl"), recursive=True)
    if not files:
        return None
    last = None
    for line in open(sorted(files)[-1], encoding="utf-8", errors="ignore"):
        try:
            rec = json.loads(line)
        except json.JSONDecodeError:
            continue
        p = rec.get("payload") if isinstance(rec, dict) else None
        if isinstance(p, dict) and p.get("type") == "token_count" and isinstance(p.get("info"), dict):
            last = p["info"].get("total_token_usage") or last
    if not last:
        return None
    cached = last.get("cached_input_tokens", 0) or 0
    return {"input": (last.get("input_tokens", 0) or 0) - cached, "output": last.get("output_tokens", 0) or 0,
            "cache_read": cached, "reasoning": last.get("reasoning_output_tokens", 0) or 0}


def usage_line() -> str:
    sid, client = session_id()
    try:
        u = claude_usage(sid) if client == "Claude Code" else codex_usage(sid) if client == "Codex" else None
    except OSError:
        u = None
    if not u:
        return "not available in this client"
    parts = ", ".join(f"{k.replace('_', ' ')} {v:,}" for k, v in u.items() if v)
    return f"{parts} (up to the previous response)"


def cmd_usage(a) -> int:
    print(usage_line())
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    lg = sub.add_parser("log", help="record one friction event")
    lg.add_argument("--category", required=True, choices=CATEGORIES)
    lg.add_argument("--source", required=True, help="skill:<name>@<version> or mcp")
    lg.add_argument("--item", required=True, help="what it is about: table, row key, step (no data values)")
    lg.add_argument("--severity", default="medium", choices=SEVERITIES)
    lg.add_argument("--intent", help="the user's goal in a few words")
    lg.add_argument("--requested")
    lg.add_argument("--observed")
    lg.add_argument("--tool")
    lg.add_argument("--attribution", default="unverified", choices=["unverified", "confirmed"])
    lg.add_argument("--suspected-cause")
    lg.set_defaults(fn=cmd_log)
    sub.add_parser("count").set_defaults(fn=cmd_count)
    sub.add_parser("report").set_defaults(fn=cmd_report)
    sv = sub.add_parser("save")
    sv.add_argument("--dir", required=True, help="the user's working folder")
    sv.set_defaults(fn=cmd_save)
    sub.add_parser("discard").set_defaults(fn=cmd_discard)
    sub.add_parser("slack", help="print the draft as a Slack top-level message and thread reply").set_defaults(fn=cmd_slack)
    sub.add_parser("sent", help="after a successful Slack post: delete the temporary files").set_defaults(fn=cmd_sent)
    sub.add_parser("usage").set_defaults(fn=cmd_usage)
    a = ap.parse_args()
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
