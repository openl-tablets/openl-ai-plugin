"""Unit tests for scripts/feedback.py of feedback.

Cover the deterministic acceptance criteria of the skill. Every test runs the
script as a subprocess with its own TMPDIR, HOME and working folder, so no real
session log, transcript or user folder is touched.

    python3 -m unittest discover -s tests/skill-scripts/feedback -v
    FEEDBACK_SCRIPT=/path/to/feedback.py python3 -m unittest ...   # another copy
"""
import json
import os
import re
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
DEFAULT_SCRIPT = HERE.parents[2] / "skills" / "feedback" / "scripts" / "feedback.py"
SCRIPT = Path(os.environ.get("FEEDBACK_SCRIPT", DEFAULT_SCRIPT))
FIXTURES = HERE / "fixtures"


class Env:
    """An isolated run environment: temp dir, fake home, working folder."""

    def __init__(self, session="unit-test-session", client_env="CLAUDE_CODE_SESSION_ID"):
        self.root = Path(tempfile.mkdtemp(prefix="fb-test-"))
        self.tmp = self.root / "tmp"
        self.home = self.root / "home"
        self.work = self.root / "work"
        for d in (self.tmp, self.home, self.work):
            d.mkdir()
        self.env = {k: v for k, v in os.environ.items()
                    if k not in ("CLAUDE_CODE_SESSION_ID", "CODEX_THREAD_ID", "GEMINI_SESSION_ID",
                                 "CLAUDE_CONFIG_DIR", "CODEX_HOME", "OPENL_FEEDBACK_TERMS")}
        self.env.update({"TMPDIR": str(self.tmp), "TMP": str(self.tmp), "TEMP": str(self.tmp),
                         "HOME": str(self.home)})
        if client_env:
            self.env[client_env] = session

    def run(self, *args, check=True):
        r = subprocess.run([sys.executable, str(SCRIPT), *args], cwd=self.work, env=self.env,
                           capture_output=True, text=True, timeout=60)
        if check and r.returncode != 0:
            raise AssertionError(f"{args} exited {r.returncode}: {r.stderr}")
        return r

    def log(self, category="wrong_result", item="Rates row NY/Gold", **kw):
        args = ["log", "--category", category, "--source", kw.pop("source", "skill:planning@0.3.0"),
                "--item", item]
        for k, v in kw.items():
            args += [f"--{k.replace('_', '-')}", v]
        return self.run(*args)

    def temp_files(self):
        d = self.tmp / "openl-feedback"
        return sorted(p.name for p in d.iterdir()) if d.exists() else []

    def reports(self):
        d = self.work / "openl-feedback"
        return sorted(d.glob("*.md")) if d.exists() else []


class LoggingTest(unittest.TestCase):
    def test_rollback_is_logged_with_requested_and_observed(self):
        e = Env()
        e.log("wrong_result", requested="change NY/Gold rate", observed="CA/Gold changed; user asked to undo",
              severity="high")
        out = e.run("report").stdout
        self.assertIn("wrong_result", out)
        self.assertIn("Requested: change NY/Gold rate", out)
        self.assertIn("Observed: CA/Gold changed; user asked to undo", out)
        self.assertIn("Attribution: unverified", out)

    def test_repeated_clarification_merges_with_count(self):
        e = Env()
        e.log("clarification_loop", item="Plan item 3 scope")
        e.log("clarification_loop", item="  plan item 3 SCOPE ")
        self.assertEqual(e.run("count").stdout.strip(), "1")
        row = [l for l in e.run("report").stdout.splitlines() if l.startswith("| 1 |")][0]
        self.assertRegex(row, r"\| clarification_loop \| medium \| 2 \|")

    def test_merge_keeps_highest_severity_and_confirmed_attribution(self):
        e = Env()
        e.log("unexpected_result", item="row X", severity="low")
        e.log("unexpected_result", item="row X", severity="high", attribution="confirmed")
        out = e.run("report").stdout
        self.assertIn("| unexpected_result | high | 2 |", out)
        self.assertIn("Attribution: confirmed", out)

    def test_different_items_stay_separate(self):
        e = Env()
        e.log("wrong_result", item="row A")
        e.log("wrong_result", item="row B")
        e.log("tool_error", item="row A", source="mcp", tool="openl_update_table_row")
        self.assertEqual(e.run("count").stdout.strip(), "3")

    def test_invalid_category_is_rejected_and_nothing_logged(self):
        e = Env()
        r = e.run("log", "--category", "random", "--source", "mcp", "--item", "x", check=False)
        self.assertNotEqual(r.returncode, 0)
        self.assertEqual(e.run("count").stdout.strip(), "0")

    def test_long_field_is_truncated(self):
        e = Env()
        e.log(observed="x" * 5000)
        line = (e.tmp / "openl-feedback" / "unit-test-session.jsonl").read_text().splitlines()[0]
        self.assertLessEqual(len(json.loads(line)["observed"]), 400)

    def test_log_lives_in_temp_not_in_working_folder(self):
        e = Env()
        e.log()
        self.assertEqual(list(e.work.iterdir()), [])
        self.assertIn("unit-test-session.jsonl", e.temp_files())

    def test_report_shows_at_most_ten_items(self):
        e = Env()
        for i in range(12):
            e.log(item=f"row {i}")
        out = e.run("report").stdout
        self.assertIn("2 more item(s) not shown.", out)
        self.assertEqual(len([l for l in out.splitlines() if re.match(r"\| \d+ \|", l)]), 10)


class NoEventsTest(unittest.TestCase):
    def test_no_events_count_zero_and_no_draft(self):
        e = Env()
        self.assertEqual(e.run("count").stdout.strip(), "0")
        self.assertIn("No feedback events", e.run("report").stdout)
        self.assertEqual(e.temp_files(), [])


class SaveDiscardTest(unittest.TestCase):
    def test_save_creates_report_owner_only_and_cleans_temp(self):
        e = Env()
        e.log()
        e.run("report")
        out = e.run("save", "--dir", str(e.work)).stdout
        files = e.reports()
        self.assertEqual(len(files), 1)
        self.assertRegex(files[0].name, r"^\d{8}T\d{6}Z-[0-9a-f]{6}\.md$")
        self.assertIn(f"Saved: {files[0]}", out)
        if os.name == "posix":
            self.assertEqual(stat.S_IMODE(files[0].stat().st_mode), 0o600)
        self.assertEqual(e.temp_files(), [])

    def test_existing_report_is_never_overwritten(self):
        e = Env()
        for _ in range(3):
            e.log()
            e.run("report")
            e.run("save", "--dir", str(e.work))
        self.assertEqual(len(e.reports()), 3)

    def test_save_without_draft_writes_nothing(self):
        e = Env()
        e.log()
        r = e.run("save", "--dir", str(e.work), check=False)
        self.assertNotEqual(r.returncode, 0)
        self.assertEqual(e.reports(), [])

    def test_missing_working_folder_writes_nothing(self):
        e = Env()
        e.log()
        e.run("report")
        r = e.run("save", "--dir", str(e.root / "no-such-folder"), check=False)
        self.assertNotEqual(r.returncode, 0)
        self.assertFalse((e.root / "no-such-folder").exists())

    def test_discard_writes_nothing_and_cleans_temp(self):
        e = Env()
        e.log()
        e.run("report")
        e.run("discard")
        self.assertEqual(e.reports(), [])
        self.assertEqual(e.temp_files(), [])

    def test_edited_draft_is_redacted_again_on_save(self):
        e = Env()
        e.log()
        e.run("report")
        draft = e.tmp / "openl-feedback" / "unit-test-session.md"
        draft.write_text(draft.read_text() + "\nUser note: see ABC-77, mail a@b.com\n")
        e.run("save", "--dir", str(e.work))
        text = e.reports()[0].read_text()
        self.assertIn("see [TICKET], mail [EMAIL]", text)


class SlackTest(unittest.TestCase):
    def test_slack_prints_tagged_top_message_and_thread_reply(self):
        e = Env()
        e.log("wrong_result", item="Rates row NY/Gold", severity="high")
        e.log("tool_error", item="update row", source="mcp")
        e.run("report")
        out = e.run("slack").stdout
        top, thread = out.split("--- thread reply ---")
        self.assertIn("--- top-level message ---", top)
        self.assertIn("[OpenL skills feedback]", top)
        self.assertIn("2 problem(s)", top)
        self.assertIn("skill:planning@0.3.0", top)
        self.assertIn("| 1 | wrong_result | high |", thread)
        self.assertEqual(e.reports(), [])  # nothing written to the working folder

    def test_slack_text_is_redacted_again(self):
        e = Env()
        e.log()
        e.run("report")
        draft = e.tmp / "openl-feedback" / "unit-test-session.md"
        draft.write_text(draft.read_text() + "\nnote: ABC-12 from x@y.com\n")
        thread = e.run("slack").stdout.split("--- thread reply ---")[1]
        self.assertIn("note: [TICKET] from [EMAIL]", thread)

    def test_slack_without_draft_fails(self):
        e = Env()
        e.log()
        r = e.run("slack", check=False)
        self.assertNotEqual(r.returncode, 0)

    def test_sent_deletes_temporary_files(self):
        e = Env()
        e.log()
        e.run("report")
        e.run("slack")
        e.run("sent")
        self.assertEqual(e.temp_files(), [])
        self.assertEqual(e.reports(), [])


class GitTest(unittest.TestCase):
    def setUp(self):
        if subprocess.run(["git", "--version"], capture_output=True).returncode != 0:
            self.skipTest("git not installed")

    def test_git_repo_gets_gitignore_entry_once(self):
        e = Env()
        subprocess.run(["git", "init", "-q", str(e.work)], check=True)
        for _ in range(2):
            e.log()
            e.run("report")
            out = e.run("save", "--dir", str(e.work)).stdout
        gi = (e.work / ".gitignore").read_text()
        self.assertEqual(gi.count("openl-feedback/"), 1)
        self.assertNotIn(".gitignore", out)  # second save: already ignored, no notice

    def test_plain_folder_gets_no_gitignore(self):
        e = Env()
        e.log()
        e.run("report")
        e.run("save", "--dir", str(e.work))
        self.assertFalse((e.work / ".gitignore").exists())


class RedactionTest(unittest.TestCase):
    def logged(self, text, terms=None):
        e = Env()
        if terms:
            f = e.root / "terms.txt"
            f.write_text("# clients\n" + "\n".join(terms) + "\n")
            e.env["OPENL_FEEDBACK_TERMS"] = str(f)
        e.log(observed=text)
        line = (e.tmp / "openl-feedback" / "unit-test-session.jsonl").read_text().splitlines()[0]
        return json.loads(line)["observed"]

    def test_ticket_email_and_tokens(self):
        out = self.logged("ABCD-440301 by john.doe@acme.com token=abcd1234efgh "
                          "AKIAABCDEFGHIJKLMNOP ghp_" + "a" * 36)
        self.assertNotIn("ABCD", out)
        self.assertNotIn("acme.com", out)
        self.assertNotIn("abcd1234efgh", out)
        self.assertIn("[TICKET]", out)
        self.assertIn("[EMAIL]", out)
        self.assertIn("[SECRET:aws]", out)
        self.assertIn("[SECRET:github]", out)

    def test_jwt_private_key_and_vendor_keys(self):
        jwt = "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0NTY3ODkw.abcdefghijk"
        out = self.logged(f"{jwt} sk-ant-api03-{'x' * 30} -----BEGIN RSA PRIVATE KEY-----abc-----END RSA PRIVATE KEY-----")
        for s in ("[SECRET:jwt]", "[SECRET:api-key]", "[SECRET:private-key]"):
            self.assertIn(s, out)

    def test_home_paths_and_url_queries(self):
        out = self.logged("/Users/jdoe/a.xlsx C:\\Users\\jdoe\\b https://studio.example.com/api?token=1&x=2")
        self.assertNotIn("jdoe", out)
        self.assertIn("https://studio.example.com/api?[QUERY]", out)

    def test_client_names_from_terms_file(self):
        out = self.logged("Rates for Acme Insurance and ACME INSURANCE", terms=["Acme Insurance"])
        self.assertEqual(out.count("[CLIENT]"), 2)

    def test_client_names_from_home_terms_file(self):
        e = Env()
        f = e.home / ".config" / "openl-skills" / "feedback-terms.txt"
        f.parent.mkdir(parents=True)
        f.write_text("Acme Insurance\n")
        e.log(observed="rates for Acme Insurance")
        line = (e.tmp / "openl-feedback" / "unit-test-session.jsonl").read_text().splitlines()[0]
        self.assertIn("[CLIENT]", json.loads(line)["observed"])

    def test_useful_tokens_are_kept(self):
        out = self.logged("openl_update_table_row returned HTTP 500 for UTF-8 file, skill planning@0.3.0, PROJ-1234")
        for keep in ("openl_update_table_row", "HTTP 500", "UTF-8", "planning@0.3.0", "PROJ-1234"):
            self.assertIn(keep, out)


class UsageTest(unittest.TestCase):
    def test_claude_code_dedupes_and_includes_subagents(self):
        e = Env(session="sid1")
        proj = e.home / ".claude" / "projects" / "-w-proj"
        (proj / "sid1" / "subagents").mkdir(parents=True)
        (proj / "sid1.jsonl").write_text((FIXTURES / "claude-session.jsonl").read_text())
        (proj / "sid1" / "subagents" / "agent-a.jsonl").write_text(
            (FIXTURES / "claude-subagent.jsonl").read_text())
        self.assertEqual(e.run("usage").stdout.strip(),
                         "input 117, output 28, cache read 3,000, cache write 50 (up to the previous response)")

    def test_codex_uses_last_cumulative_total_and_subtracts_cache(self):
        e = Env(session="tid42", client_env="CODEX_THREAD_ID")
        d = e.home / ".codex" / "sessions" / "2026" / "10" / "16"
        d.mkdir(parents=True)
        (d / "rollout-2026-10-16T10-00-00-tid42.jsonl").write_text((FIXTURES / "codex-rollout.jsonl").read_text())
        self.assertEqual(e.run("usage").stdout.strip(),
                         "input 300, output 70, cache read 600, reasoning 20 (up to the previous response)")

    def test_other_session_is_not_counted(self):
        e = Env(session="sid-other")
        proj = e.home / ".claude" / "projects" / "-w-proj"
        proj.mkdir(parents=True)
        (proj / "sid1.jsonl").write_text((FIXTURES / "claude-session.jsonl").read_text())
        self.assertEqual(e.run("usage").stdout.strip(), "not available in this client")

    def test_client_without_session_id_reports_not_available(self):
        e = Env(client_env=None)
        self.assertEqual(e.run("usage").stdout.strip(), "not available in this client")
        e.log()
        self.assertIn("Token usage: not available in this client.", e.run("report").stdout)


class NothingLeavesTheMachineTest(unittest.TestCase):
    def test_script_has_no_network_or_vendor_feedback_calls(self):
        src = SCRIPT.read_text()
        for banned in ("urllib", "http.client", "requests", "socket", "SendFeedback", "/bug"):
            self.assertNotIn(banned, src, f"script must not use {banned}")


if __name__ == "__main__":
    unittest.main()
