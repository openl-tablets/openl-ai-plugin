"""Unit tests for scripts/changeset.py of change-log-and-reapply.

Every test runs the script as a subprocess in its own temporary working folder.
When the jsonschema package (4.18+) is importable, the tests also check that the
script's built-in validator agrees with it on the bundled schema.

    python3 -m unittest discover -s tests/skill-scripts/change-log-and-reapply -v
"""
import copy, json, os, subprocess, sys, tempfile, unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
SKILL = HERE.parents[2] / "skills" / "change-log-and-reapply"
SCRIPT = Path(os.environ.get("CHANGESET_SCRIPT", SKILL / "scripts" / "changeset.py"))
SCHEMA = json.loads((SKILL / "assets" / "openl-change-set.schema.json").read_text())
try:
    from jsonschema import Draft202012Validator
except Exception:
    Draft202012Validator = None

TEST_TARGET = {"workbook": "rules/Tests.xlsx", "sheetName": "Review Tests", "tableName": "ReviewDaysTest", "tableKind": "Test"}
RULE_TARGET = {"workbook": "rules/Rules.xlsx", "sheetName": "Review", "tableName": "ReviewDays", "tableKind": "Rules"}
OK = {"readback": "PASS", "compile": "PASS"}


def test_row(case="C1", tier="Pro", days=20):
    return {"keyFields": ["_description_"], "fields": {
        "_description_": {"value": case, "type": "string"}, "tier": {"value": tier, "type": "string"},
        "_res_": {"value": days, "type": "integer"}}}


def rule_row(tier="Pro", days=20):
    return {"keyFields": ["tier"], "fields": {"tier": {"value": tier, "type": "string"}, "days": {"value": days, "type": "integer"}}}


class Env:
    def __init__(self):
        self.root = Path(tempfile.mkdtemp(prefix="changeset-test-"))
        self.log = self.root / "openl-change-log" / "proj-1"

    def run(self, *args, op=None, check=True):
        if op is not None:
            f = self.root / "op.json"; f.write_text(json.dumps(op)); args = args + ("--op", str(f))
        r = subprocess.run([sys.executable, str(SCRIPT), *args], capture_output=True, text=True)
        if check and r.returncode != 0:
            raise AssertionError(f"{args} -> {r.returncode}\n{r.stdout}\n{r.stderr}")
        return r

    def init(self):
        return self.run("init", "--dir", str(self.root), "--slug", "proj-1", "--project", "Sample Rules",
                        "--repository", "design", "--path", "sample-rules", "--ticket", "PROJ-1")

    def add(self, op, check=True, *extra):
        return self.run("add", "--log", str(self.log), *extra, op=op, check=check)

    def doc(self, phase):
        return json.loads((self.log / f"proj-1.{phase}.openl-changeset.json").read_text())

    def files(self):
        return sorted(p.name for p in self.log.glob("*.openl-changeset.json"))


class InitTest(unittest.TestCase):
    def test_init_creates_folder_and_schema_copy_and_is_idempotent(self):
        e = Env(); out = e.init().stdout
        self.assertIn("Log started", out)
        self.assertTrue((e.log / "openl-change-set.schema.json").is_file())
        self.assertIn("Log already started", e.init().stdout)

    def test_init_refuses_another_project_in_the_same_folder(self):
        e = Env(); e.init()
        r = e.run("init", "--dir", str(e.root), "--slug", "proj-1", "--project", "Other", "--repository", "d", "--path", "p", check=False)
        self.assertEqual(r.returncode, 2)

    def test_add_without_init_fails(self):
        e = Env(); e.log.mkdir(parents=True)
        self.assertEqual(e.add({"action": "add", "elementType": "row"}, check=False).returncode, 2)


class AddTest(unittest.TestCase):
    def test_test_row_add_writes_a_valid_data_file(self):
        e = Env(); e.init()
        out = e.add({"action": "add", "elementType": "row", "target": TEST_TARGET, "records": [test_row()],
                     "purpose": "Prove the Pro tier review days.", "evidence": OK}).stdout
        self.assertIn("logged: add-row-reviewdaystest (order 1)", out)
        d = e.doc("data")
        self.assertEqual(d["schemaVersion"], "1.7.0")
        self.assertEqual(d["metadata"]["phase"], "data")
        self.assertEqual(d["operations"][0]["status"], "verified")
        self.assertEqual(d["execution"]["status"], "in-progress")
        self.assertIn("VALID", e.run("check", "--log", str(e.log)).stdout)

    def test_test_row_without_expected_values_is_refused_and_nothing_written(self):
        e = Env(); e.init()
        row = test_row(); del row["fields"]["_res_"]
        r = e.add({"action": "add", "elementType": "row", "target": TEST_TARGET, "records": [row], "purpose": "p"}, False)
        self.assertEqual(r.returncode, 1)
        self.assertIn("expected values", r.stderr)
        self.assertEqual(e.files(), [])

    def test_test_row_with_only_expected_values_is_refused(self):
        e = Env(); e.init()
        row = {"keyFields": ["_res_"], "fields": {"_res_": {"value": 1, "type": "integer"}}}
        r = e.add({"action": "add", "elementType": "row", "target": TEST_TARGET, "records": [row], "purpose": "p"}, False)
        self.assertIn("inputs", r.stderr)

    def test_no_value_expectation_is_a_null_field(self):
        e = Env(); e.init()
        row = test_row(); row["fields"]["_res_"] = {"value": None, "type": "null"}
        e.add({"action": "add", "elementType": "row", "target": TEST_TARGET, "records": [row], "purpose": "p", "evidence": OK})

    def test_value_by_reference_is_refused(self):
        e = Env(); e.init()
        row = test_row(); row["fields"]["tier"] = {"value": "see revision -980501131 on branch eval/x"}
        r = e.add({"action": "add", "elementType": "row", "target": TEST_TARGET, "records": [row], "purpose": "p"}, False)
        self.assertEqual(r.returncode, 1)
        self.assertIn("reference", r.stderr)

    def test_missing_purpose_is_refused_by_the_schema(self):
        e = Env(); e.init()
        r = e.add({"action": "add", "elementType": "row", "target": RULE_TARGET, "records": [rule_row()]}, False)
        self.assertIn("missing 'purpose'", r.stderr)

    def test_key_field_not_in_fields_is_refused(self):
        e = Env(); e.init()
        row = rule_row(); row["keyFields"] = ["plan"]
        r = e.add({"action": "add", "elementType": "row", "target": RULE_TARGET, "records": [row], "purpose": "p"}, False)
        self.assertIn("keyFields ['plan']", r.stderr)

    def test_key_changing_edit_is_refused(self):
        e = Env(); e.init()
        rec = {"keyFields": ["tier"], "before": {"fields": rule_row("Pro")["fields"]}, "after": {"fields": rule_row("Max")["fields"]}}
        r = e.add({"action": "edit", "elementType": "row", "target": RULE_TARGET, "records": [rec], "purpose": "p"}, False)
        self.assertIn("remove under the old key", r.stderr)

    def test_same_operation_twice_is_idempotent_and_other_content_needs_replace(self):
        e = Env(); e.init()
        op = {"id": "pro-days", "action": "add", "elementType": "row", "target": RULE_TARGET, "records": [rule_row()], "purpose": "p", "evidence": OK}
        e.add(op)
        self.assertIn("already logged", e.add(op).stdout)
        op2 = copy.deepcopy(op); op2["records"] = [rule_row(days=25)]
        self.assertEqual(e.add(op2, False).returncode, 1)
        e.add(op2, True, "--replace")
        self.assertEqual(e.doc("data")["operations"][0]["records"][0]["fields"]["days"]["value"], 25)

    def test_table_add_goes_to_structure_and_rows_must_depend_on_it(self):
        e = Env(); e.init()
        e.add({"id": "new-test-table", "action": "add", "elementType": "table", "target": TEST_TARGET,
               "table": {"rows": [["Test ReviewDays ReviewDaysTest", None, None], ["_description_", "tier", "_res_"], ["Case", "Tier", "Days"]],
                         "merges": [[0, 0, 1, 3]]}, "purpose": "Test table for review days.", "evidence": OK})
        row_op = {"action": "add", "elementType": "row", "target": TEST_TARGET, "records": [test_row()], "purpose": "p", "evidence": OK}
        r = e.add(row_op, False)
        self.assertIn("add it to dependsOn", r.stderr)
        e.add({**row_op, "dependsOn": ["new-test-table"]})
        self.assertEqual(e.files(), ["proj-1.data.openl-changeset.json", "proj-1.structure.openl-changeset.json"])
        self.assertEqual(e.doc("structure")["metadata"]["pairedFile"], "proj-1.data.openl-changeset.json")
        self.assertEqual(e.doc("data")["metadata"]["pairedFile"], "proj-1.structure.openl-changeset.json")
        e.run("finish", "--log", str(e.log), "--save-revision", "r", "--tests", "t")
        self.assertEqual(e.doc("data")["operations"][0]["dependsOn"], ["new-test-table"])
        self.assertEqual(e.doc("structure")["execution"]["status"], "complete")

    def test_message_edit_needs_before_and_add_must_not_have_it(self):
        e = Env(); e.init()
        r = e.add({"action": "edit", "elementType": "message", "messages": [{"bundle": "i18n/message.properties", "key": "k", "value": "v"}], "purpose": "p"}, False)
        self.assertEqual(r.returncode, 1)
        e.add({"action": "add", "elementType": "message", "messages": [{"bundle": "i18n/message.properties", "key": "k", "value": "v"}], "purpose": "p", "evidence": OK})

    def test_an_array_of_operations_is_all_or_nothing(self):
        e = Env(); e.init()
        good = {"action": "add", "elementType": "row", "target": RULE_TARGET, "records": [rule_row()], "purpose": "p"}
        bad = {"action": "add", "elementType": "row", "target": RULE_TARGET, "records": [rule_row("Max")]}
        self.assertEqual(e.add([good, bad], False).returncode, 1)
        self.assertEqual(e.files(), [])


class FinishTest(unittest.TestCase):
    def test_add_then_edit_is_one_add_with_the_final_state(self):
        e = Env(); e.init()
        e.add({"id": "a", "action": "add", "elementType": "row", "target": RULE_TARGET, "records": [rule_row(days=20)], "purpose": "p", "evidence": OK})
        e.add({"id": "b", "action": "edit", "elementType": "row", "target": RULE_TARGET, "purpose": "correction", "evidence": OK,
               "records": [{"keyFields": ["tier"], "before": {"fields": rule_row(days=20)["fields"]}, "after": {"fields": rule_row(days=30)["fields"]}}]})
        self.assertEqual(e.run("check", "--log", str(e.log), "--final", check=False).returncode, 1)
        out = e.run("finish", "--log", str(e.log), "--save-revision", "abc123", "--tests", "12/12 passed").stdout
        self.assertIn("LOG_STATUS: COMPLETE", out)
        d = e.doc("data")
        self.assertEqual(len(d["operations"]), 1)
        self.assertEqual(d["operations"][0]["action"], "add")
        self.assertEqual(d["operations"][0]["records"][0]["fields"]["days"]["value"], 30)
        self.assertEqual(d["execution"]["status"], "complete")
        self.assertEqual(d["execution"]["validation"], "PASS")
        self.assertEqual(d["execution"]["saveRevision"], "abc123")

    def test_add_then_remove_cancels_out_and_leaves_no_empty_file(self):
        e = Env(); e.init()
        e.add({"id": "a", "action": "add", "elementType": "row", "target": RULE_TARGET, "records": [rule_row()], "purpose": "p", "evidence": OK})
        e.add({"id": "b", "action": "remove", "elementType": "row", "target": RULE_TARGET, "records": [rule_row()], "purpose": "undo", "evidence": OK})
        e.run("finish", "--log", str(e.log), "--save-revision", "r", "--tests", "t", check=False)
        self.assertEqual(e.files(), [])

    def test_edit_then_remove_becomes_remove_of_the_original(self):
        e = Env(); e.init()
        e.add({"id": "a", "action": "edit", "elementType": "row", "target": RULE_TARGET, "purpose": "p", "evidence": OK,
               "records": [{"keyFields": ["tier"], "before": {"fields": rule_row(days=20)["fields"]}, "after": {"fields": rule_row(days=30)["fields"]}}]})
        e.add({"id": "b", "action": "remove", "elementType": "row", "target": RULE_TARGET, "records": [rule_row(days=30)], "purpose": "p", "evidence": OK})
        e.run("finish", "--log", str(e.log), "--save-revision", "r", "--tests", "t")
        ops = e.doc("data")["operations"]
        self.assertEqual([o["action"] for o in ops], ["remove"])
        self.assertEqual(ops[0]["records"][0]["fields"]["days"]["value"], 20)

    def test_broken_chain_fails(self):
        e = Env(); e.init()
        e.add({"id": "a", "action": "add", "elementType": "row", "target": RULE_TARGET, "records": [rule_row(days=20)], "purpose": "p", "evidence": OK})
        e.add({"id": "b", "action": "edit", "elementType": "row", "target": RULE_TARGET, "purpose": "p", "evidence": OK,
               "records": [{"keyFields": ["tier"], "before": {"fields": rule_row(days=25)["fields"]}, "after": {"fields": rule_row(days=30)["fields"]}}]})
        r = e.run("finish", "--log", str(e.log), "--save-revision", "r", "--tests", "t", check=False)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("NON_CONTIGUOUS_ROW_HISTORY", r.stderr)

    def test_message_add_then_edit_is_one_add(self):
        e = Env(); e.init()
        m = {"bundle": "i18n/message.properties", "key": "plan_Pro"}
        e.add({"id": "m1", "action": "add", "elementType": "message", "messages": [{**m, "value": "Pro"}], "purpose": "p", "evidence": OK})
        e.add({"id": "m2", "action": "edit", "elementType": "message", "messages": [{**m, "value": "Pro plan", "before": "Pro"}], "purpose": "p", "evidence": OK})
        e.run("finish", "--log", str(e.log), "--save-revision", "r", "--tests", "t")
        ops = e.doc("data")["operations"]
        self.assertEqual(len(ops), 1)
        self.assertEqual(ops[0]["messages"][0]["value"], "Pro plan")


class CheckStatusReapplyTest(unittest.TestCase):
    def test_folder_with_only_plan_is_invalid(self):
        e = Env(); e.init(); (e.log / "plan.md").write_text("plan")
        r = e.run("check", "--log", str(e.log), check=False)
        self.assertEqual(r.returncode, 1)
        self.assertIn("nothing was logged", r.stdout)

    def test_hand_edited_invalid_file_is_reported(self):
        e = Env(); e.init()
        e.add({"action": "add", "elementType": "row", "target": RULE_TARGET, "records": [rule_row()], "purpose": "p", "evidence": OK})
        p = e.log / "proj-1.data.openl-changeset.json"
        d = json.loads(p.read_text()); d["operations"][0]["elementType"] = "cell"; p.write_text(json.dumps(d))
        r = e.run("check", "--log", str(e.log), "--json", check=False)
        self.assertFalse(json.loads(r.stdout)["valid"])

    def test_status_gives_digests_and_reapplied_marks_operations(self):
        e = Env(); e.init()
        e.add({"id": "a", "action": "add", "elementType": "row", "target": RULE_TARGET, "records": [rule_row()], "purpose": "p", "evidence": OK})
        e.run("finish", "--log", str(e.log), "--save-revision", "r1", "--tests", "t")
        s = json.loads(e.run("status", "--log", str(e.log), "--json").stdout)
        self.assertEqual(len(s["files"][0]["sha256"]), 64)
        self.assertEqual(s["validation"], "PASS")
        e.run("reapplied", "--log", str(e.log), "--ids", "all", "--save-revision", "r2", "--tests", "5/5")
        d = e.doc("data")
        self.assertEqual(d["operations"][0]["status"], "reapplied")
        self.assertEqual(d["execution"]["status"], "reapplied")
        self.assertEqual(d["execution"]["history"][-1]["event"], "reapplied")
        self.assertEqual(d["operations"][0]["evidence"]["note"], "reapplied on r2")
        self.assertIn("LOG_STATUS: COMPLETE", e.run("status", "--log", str(e.log)).stdout)
        self.assertEqual(e.run("reapplied", "--log", str(e.log), "--ids", "nope", "--save-revision", "r", "--tests", "t", check=False).returncode, 1)


@unittest.skipIf(Draft202012Validator is None, "jsonschema 4.18+ not installed")
class AgreesWithJsonschemaTest(unittest.TestCase):
    def setUp(self):
        sys.path.insert(0, str(SCRIPT.parent))
        import changeset
        self.ours = changeset.Validator(SCHEMA)
        self.ref = Draft202012Validator(SCHEMA)

    def same(self, doc):
        a, b = not self.ours.errors(doc), not list(self.ref.iter_errors(doc))
        self.assertEqual(a, b, f"built-in valid={a}, jsonschema valid={b}: {self.ours.errors(doc)[:3]}")
        return a

    def test_examples_and_mutations_agree(self):
        docs = [json.loads(p.read_text()) for p in (SKILL / "references").glob("example.*.openl-changeset.json")]
        self.assertTrue(docs)
        for doc in docs:
            self.assertTrue(self.same(doc))
            muts = []
            m = copy.deepcopy(doc); m["schemaVersion"] = "2.0"; muts.append(m)
            m = copy.deepcopy(doc); del m["operations"][0]["purpose"]; muts.append(m)
            m = copy.deepcopy(doc); m["operations"][0]["elementType"] = "cell"; muts.append(m)
            m = copy.deepcopy(doc); m["operations"][0]["extra"] = 1; muts.append(m)
            m = copy.deepcopy(doc); m["operations"][0]["order"] = 0; muts.append(m)
            m = copy.deepcopy(doc); m["metadata"]["phase"] = "data" if doc["metadata"]["phase"] == "structure" else "structure"; muts.append(m)
            m = copy.deepcopy(doc); m["schemaVersion"] = "1.6.0"; muts.append(m)
            for x in muts:
                self.same(x)


class NoNetworkTest(unittest.TestCase):
    def test_script_has_no_network_or_third_party_imports(self):
        src = SCRIPT.read_text()
        for banned in ("urllib", "http.client", "requests", "socket", "import jsonschema", "subprocess"):
            self.assertNotIn(banned, src)


if __name__ == "__main__":
    unittest.main()
