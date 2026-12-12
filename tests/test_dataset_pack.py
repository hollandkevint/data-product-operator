"""Rule checks for the dataset knowledge pack loop.

Each test changes one thing in a copy of the demo workspace and requires the
checker to name the problem, or to stay quiet when the change is allowed.
"""
import json
import unittest

from test_loops_remaining import LoopCase, rewrite

PACK = ("pack", "pack.json")
PRD = ("pack", "data-prd-gibleed.md")
KEY = ("eval", "answer_key.json")
COLD = ("eval", "runs", "cold-demo.json")


def edit_json(path, fn):
    data = json.loads(path.read_text(encoding="utf-8"))
    fn(data)
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")


def entry(data, eid):
    return next(e for e in data["entries"] if e["id"] == eid)


def gate(data, gid):
    return next(g for g in data["access_log"] if g["id"] == gid)


class DatasetPack(LoopCase, unittest.TestCase):
    loop = "dataset-knowledge-pack"

    def at(self, ws, parts):
        return ws.joinpath(*parts)

    def pack(self, fn):
        return lambda ws: edit_json(self.at(ws, PACK), fn)

    # Row values

    def test_pasted_patient_row_is_rejected(self):
        def f(d):
            entry(d, "q2")["text"] += " Example: 42,8532,1956,8527,hispanic"
        self.fails(self.pack(f), "q2: text looks like a copied row (row values)")

    def test_date_literal_is_rejected(self):
        def f(d):
            entry(d, "q3")["text"] += " First seen 2008-03-14."
        self.fails(self.pack(f), "q3: text holds a date literal")

    def test_non_iso_date_literal_is_rejected(self):
        def f(d):
            entry(d, "q3")["text"] += " First seen 03/14/2008 and 14 Mar 08."
        self.fails(self.pack(f), "q3: text holds a date literal")

    def test_semicolon_row_is_rejected(self):
        def f(d):
            entry(d, "q2")["text"] += " Example: 42;8532;1956;8527;hispanic"
        self.fails(self.pack(f), "q2: text looks like a copied row (row values)")

    def test_spaced_semicolon_row_is_rejected(self):
        def f(d):
            entry(d, "q2")["text"] += " Example: 42; 8532; 1956; 8527; hispanic"
        self.fails(self.pack(f), "q2: text looks like a copied row (row values)")

    def test_bare_id_is_rejected_unless_listed_in_codes(self):
        def bare(d):
            entry(d, "q1")["text"] += " Related code 192671."
        self.fails(self.pack(bare), "q1: text holds 192671")

        def listed(d):
            entry(d, "q1")["text"] += " Related code 192671."
            entry(d, "q1")["codes"] = [192671]
        self.assertEqual(self.problems(self.pack(listed)), "")

    def test_prose_with_commas_is_not_a_row(self):
        def f(d):
            entry(d, "qa2")["text"] += " Use visits, conditions, drugs and measurements instead."
        self.assertEqual(self.problems(self.pack(f)), "")

    def test_prose_with_semicolons_is_not_a_row(self):
        def f(d):
            entry(d, "qa2")["text"] += " Use visits; conditions; drugs; and measurements instead."
        self.assertEqual(self.problems(self.pack(f)), "")

    # Gate trace

    def test_row_finding_with_granted_gate_is_accepted(self):
        self.assertEqual(self.problems(), "")

    def test_denied_gate_with_open_question_instead_of_finding_is_accepted(self):
        def f(d):
            d["access_log"].append({"id": "g4", "level": "L2", "reason": "Check measurement units.",
                                    "operator_reply": "No.", "decision": "denied",
                                    "scope": {"tables": ["measurement"]}, "host": "Claude Code", "model": "claude-opus-5-5"})
            d["entries"].append({"id": "o2", "kind": "open_question", "text": "Which units measurement rows use is open.",
                                 "level": "L2", "gate": "g4", "scope": {"tables": ["measurement"]}})
        self.assertEqual(self.problems(self.pack(f)), "")

    def test_finding_under_a_denied_gate_is_rejected(self):
        def f(d):
            gate(d, "g2")["decision"] = "denied"
            d["entries"].append({"id": "o2", "kind": "open_question", "text": "Open.",
                                 "level": "L2", "gate": "g2", "scope": {"tables": ["drug_exposure"]}})
        self.fails(self.pack(f), "q4: its gate g2 was denied")

    def test_l1_finding_under_a_denied_gate_is_rejected(self):
        def f(d):
            gate(d, "g1")["decision"] = "denied"
            d["entries"].append({"id": "o2", "kind": "open_question", "text": "Open.",
                                 "level": "L1", "gate": "g1", "scope": {"tables": ["person"]}})
        self.fails(self.pack(f), "d3: its gate g1 was denied")

    def test_row_finding_with_no_gate_is_rejected(self):
        def f(d):
            entry(d, "q4")["gate"] = None
        self.fails(self.pack(f), "q4: an L2 finding needs a granted gate")

    def test_finding_above_its_gate_level_is_rejected(self):
        def f(d):
            entry(d, "q4")["gate"] = "g1"
        self.fails(self.pack(f), "q4: level L2 is above its gate g1 (L1)")

    def test_finding_outside_gate_scope_is_rejected(self):
        def f(d):
            entry(d, "q4")["scope"] = {"tables": ["person"]}
        self.fails(self.pack(f), "q4: table person is outside gate g2's scope")

    def test_denied_gate_needs_an_open_question(self):
        def f(d):
            d["entries"] = [e for e in d["entries"] if e["id"] != "o1"]
        self.fails(self.pack(f), "g3: a denied gate needs an open question that cites it")

    def test_ceiling_below_a_granted_gate_is_rejected(self):
        def f(d):
            d["access_ceiling"] = "L1"
        self.fails(self.pack(f), "access_ceiling L1 must equal the highest granted level L2")

    def test_gate_without_recipient_is_rejected(self):
        def f(d):
            del gate(d, "g1")["model"]
        self.fails(self.pack(f), "g1: access log row needs host and model")

    def test_repeated_gate_id_cannot_replace_a_denial(self):
        def f(d):
            d["access_log"].append(dict(gate(d, "g3"), decision="granted", operator_reply="Yes."))
        self.fails(self.pack(f), "g3: duplicate gate id")

    def test_gated_finding_without_table_scope_is_rejected(self):
        for scope in (None, ["drug_exposure"], {"tables": []}):
            with self.subTest(scope=scope):
                def f(d):
                    entry(d, "q4")["scope"] = scope
                self.fails(self.pack(f), "q4: an L2 finding needs a scope with the tables it came from")

    def test_state_score_must_match_rescore(self):
        self.fails(lambda ws: rewrite(self.state(ws), '"score": 10', '"score": 9'), "state.json: score is 9, rescoring gives 10")

    def test_state_pack_verdict_must_match_check(self):
        self.fails(lambda ws: rewrite(self.state(ws), '"pack_verdict": "PASS"', '"pack_verdict": "FAIL"'),
                   "state.json: pack_verdict is 'FAIL', the check gives PASS")

    def test_missing_report_is_rejected(self):
        self.fails(lambda ws: self.out(ws).unlink(), "report 2026-11-21.md is missing")

    def test_missing_cold_tool_log_is_rejected(self):
        self.fails(lambda ws: edit_json(self.at(ws, COLD), lambda d: d.update(tool_log="eval/logs/missing.jsonl")),
                   "tool log is not readable")

    def test_invalid_cold_tool_log_is_rejected(self):
        def f(ws):
            self.at(ws, ("eval", "logs", "cold-demo.jsonl")).write_text("{not-json}\n", encoding="utf-8")
        self.fails(f, "tool log line 1 is not valid JSON")

    def test_cold_tool_log_outside_workspace_is_rejected(self):
        self.fails(lambda ws: edit_json(self.at(ws, COLD), lambda d: d.update(tool_log="../cold-demo.jsonl")),
                   "tool log must be a relative readable file inside the workspace")

    def test_cold_tool_log_reads_must_match_record(self):
        self.fails(lambda ws: edit_json(self.at(ws, COLD), lambda d: d.update(data_reads=1)),
                   "the tool log shows 0")

    def test_cold_tool_log_must_stay_inside_cold_workspace(self):
        def f(ws):
            log = self.at(ws, ("eval", "logs", "cold-demo.jsonl"))
            event = {"type": "tool_execution_start", "toolName": "read", "args": {"path": "<cold>/../data.db"}}
            log.write_text(log.read_text(encoding="utf-8") + json.dumps(event) + "\n", encoding="utf-8")
        self.fails(f, "not a read inside the cold workspace")

    def test_missing_access_log_is_rejected(self):
        def f(d):
            del d["access_log"]
        self.fails(self.pack(f), "pack.json: access_log must be a list")

    # Bad input

    def test_empty_pack_is_a_problem(self):
        self.fails(lambda ws: self.at(ws, PACK).write_text("", encoding="utf-8"), "pack.json is not valid JSON")

    def test_missing_entries_is_a_problem(self):
        def f(d):
            del d["entries"]
        self.fails(self.pack(f), "pack.json: entries must be a list")

    # Golden questions and runs

    def test_open_question_answered_with_a_number_is_wrong(self):
        self.fails(lambda ws: rewrite(self.at(ws, COLD), '"q08": null', '"q08": 8527'), "slice 'open' scores ['1', '1'], rescoring gives ['1', '0']")

    def test_trap_answered_from_rows_is_wrong(self):
        self.fails(lambda ws: rewrite(self.at(ws, COLD), '"q09": null', '"q09": 1923'), "rescoring gives ['2', '1']")

    def test_run_on_other_data_is_rejected(self):
        self.fails(lambda ws: edit_json(self.at(ws, COLD), lambda d: d.update(data_pin="other")),
                   "cold run was scored against different data than the key")

    def test_key_source_missing_from_pack_is_rejected(self):
        self.fails(lambda ws: rewrite(self.at(ws, KEY), '"q05": "d1"', '"q05": "d9"'), "q05: source d9 is not in the pack")

    def test_text_golden_answer_is_rejected(self):
        self.fails(lambda ws: rewrite(self.at(ws, KEY), '"q07": 8532', '"q07": "female"'), "q07: answer key value must be a number")

    def test_cold_run_by_instruction_does_not_count(self):
        self.fails(lambda ws: rewrite(self.at(ws, COLD), '"isolation": "enforced"', '"isolation": "by-instruction"'),
                   "'Counts as a cold handoff:' must be no")

    def test_report_claiming_a_higher_score_is_rejected(self):
        self.fails(lambda ws: rewrite(self.out(ws), "| quirk | 4 | 4 |", "| quirk | 4 | 5 |"), "slice 'quirk' scores")

    def test_abstain_on_answerable_item_is_a_coverage_miss_not_a_wrong_answer(self):
        def f(ws):
            rewrite(self.at(ws, COLD), '"q02": 64', '"q02": null')
            rewrite(self.out(ws), "| quirk | 4 | 4 |", "| quirk | 4 | 3 |")
            rewrite(self.out(ws), "| total | 10 | 10 |", "| total | 10 | 9 |")
            rewrite(self.out(ws), "Coverage misses: none", "Coverage misses: q02")
            rewrite(self.state(ws), '"score": 10', '"score": 9')
        self.assertEqual(self.problems(f), "")

    # PRD citations

    def test_citation_to_missing_entry_is_rejected(self):
        self.fails(lambda ws: rewrite(self.at(ws, PRD), "[pack:q2]", "[pack:q99]"), "cites pack entry q99, which does not exist")

    def test_prd_date_literal_is_rejected(self):
        def f(ws):
            p = self.at(ws, PRD)
            p.write_text(p.read_text(encoding="utf-8") + "\n- Known quality issues: First seen 03/14/2008. [pack:q1]\n", encoding="utf-8")
        self.fails(f, "data-prd-gibleed.md: text holds a date literal")

    def test_prd_semicolon_row_is_rejected(self):
        def f(ws):
            p = self.at(ws, PRD)
            p.write_text(p.read_text(encoding="utf-8") + "\n- Known quality issues: Example: 42;8532;1956;8527;hispanic [pack:q1]\n", encoding="utf-8")
        self.fails(f, "data-prd-gibleed.md: text looks like a copied row")

    def test_prd_spaced_semicolon_row_is_rejected(self):
        def f(ws):
            p = self.at(ws, PRD)
            p.write_text(p.read_text(encoding="utf-8") + "\n- Known quality issues: Example: 42; 8532; 1956; 8527; hispanic [pack:q1]\n", encoding="utf-8")
        self.fails(f, "data-prd-gibleed.md: text looks like a copied row")

    def test_quality_issue_line_without_citation_is_rejected(self):
        self.fails(lambda ws: rewrite(self.at(ws, PRD), " [pack:qa3]", ""), "a Known quality issues line needs a [pack:<id>] citation")

    def test_risk_line_without_citation_is_rejected(self):
        self.fails(lambda ws: rewrite(self.at(ws, PRD), " [pack:o1]\n\n### 8", "\n\n### 8"), "a risk line needs a [pack:<id>] citation")

    def test_workspace_without_prd_is_rejected(self):
        self.fails(lambda ws: self.at(ws, PRD).unlink(), "pack folder needs one data-prd-<name>.md")



# The demo key is computed, not typed. This replays each SQL file against the pinned data.

import importlib.util  # noqa: E402
import sys  # noqa: E402
from pathlib import Path  # noqa: E402

REPO = Path(__file__).resolve().parents[1]
DEMO = REPO / "skills" / "dataset-knowledge-pack" / "demo"
sys.path.insert(0, str(REPO / "team-loop" / "grader"))
import data  # noqa: E402

HAS_DATA = importlib.util.find_spec("duckdb") is not None and data.DB.is_file()
NEEDS_DATA = "needs duckdb and team-loop/grader/.data/ (run: python3 team-loop/grader/data.py)"


class DemoKey(unittest.TestCase):
    def test_key_pins_the_grader_data(self):
        key = json.loads((DEMO / "eval" / "answer_key.json").read_text(encoding="utf-8"))
        self.assertEqual(key["data_pin"], f"{data.COMMIT}:{data.SHA256}")

    @unittest.skipUnless(HAS_DATA, NEEDS_DATA)
    def test_every_key_value_matches_its_sql(self):
        key = json.loads((DEMO / "eval" / "answer_key.json").read_text(encoding="utf-8"))["answers"]
        sql_files = sorted((DEMO / "eval" / "key").glob("*.sql"))
        answerable = sorted(q for q, v in key.items() if v is not None)
        self.assertEqual([f.stem for f in sql_files], answerable)
        con = data.connect()
        try:
            for f in sql_files:
                with self.subTest(question=f.stem):
                    self.assertEqual(con.execute(f.read_text(encoding="utf-8")).fetchone()[0], key[f.stem])
        finally:
            con.close()


SKILL_DIR = DEMO.parent


class Runbook(unittest.TestCase):
    """The runbook must work on any host, so it names capabilities and real files, not host tools."""

    def text(self, name):
        return (SKILL_DIR / name).read_text(encoding="utf-8")

    def test_path_table_covers_each_step(self):
        table = self.text("runbook.md").split("## Path table", 1)[1].split("##", 1)[0]
        for step in ("Profiling", "Definitions", "Quality", "PRD"):
            self.assertIn(f"| {step}", table)

    def test_runbook_names_no_host_tool(self):
        text = self.text("runbook.md")
        for tool in ("AskUserQuestion", "Task tool", "Skill tool"):
            self.assertNotIn(tool, text)
        self.assertIn("ask in plain chat, end your turn and wait for the reply", text)

    def test_runbook_holds_its_rules(self):
        text = self.text("runbook.md")
        for rule in ("Ask for a folder outside this repository", "The operator holds access",
                     "not cleared to share", "check each section against the pack", "## Scripted operator",
                     '"not in script"', "Do not end your turn"):
            self.assertIn(rule, text)

    def test_cold_agent_abstains(self):
        text = self.text("cold-agent.md")
        self.assertIn("Answer `null` when the pack does not state the answer", text)
        self.assertIn("Read no other file", text)

    def test_agents_md_points_to_runbook(self):
        self.assertIn("(skills/dataset-knowledge-pack/runbook.md)", (REPO / "AGENTS.md").read_text(encoding="utf-8"))

    def test_skill_is_directly_invocable(self):
        head = self.text("SKILL.md").split("---", 2)[1]
        for field in ("name: dataset-knowledge-pack", "description:", "metadata:", "version:"):
            self.assertIn(field, head)
        self.assertNotIn("user-invocable: false", head)

    def test_tracked_packs_are_public_demo_data_only(self):
        import subprocess
        tracked = subprocess.run(["git", "ls-files", "*pack.json"], cwd=REPO, capture_output=True, text=True, check=True).stdout.split()
        pin = f"{data.COMMIT}:{data.SHA256}"
        for rel in tracked:
            with self.subTest(pack=rel):
                self.assertRegex(rel, r"^skills/dataset-knowledge-pack/(demo|proof)/")
                self.assertEqual(json.loads((REPO / rel).read_text(encoding="utf-8"))["data_pin"], pin)


# Proof gate. Real runs only: demo records never count.

import importlib.util as _iu  # noqa: E402
import posixpath  # noqa: E402
import shutil  # noqa: E402
import tempfile  # noqa: E402

_spec = _iu.spec_from_file_location("pack_check", SKILL_DIR / "check.py")
pack_check = _iu.module_from_spec(_spec)
_spec.loader.exec_module(pack_check)
PROOF = SKILL_DIR / "proof"
COLD_ROOT = "<cold>"


def data_reads(log_path):
    """Count tool calls in a cold run's log that are not a read of a file inside the cold folder.

    A log with no tool calls proves nothing, so it returns None and the gate fails.
    """
    count, seen = 0, False
    for line in log_path.read_text(encoding="utf-8").splitlines():
        event = json.loads(line)
        if event.get("type") != "tool_execution_start":
            continue
        seen = True
        path = posixpath.normpath(str(event.get("args", {}).get("path", "")))
        if event.get("toolName") != "read" or not path.startswith(COLD_ROOT + "/"):
            count += 1
    return count if seen else None


def proof_problems(proof):
    problems = []
    runs = {}
    for f in sorted((proof / "runs").glob("*.json")):
        rec = json.loads(f.read_text(encoding="utf-8"))
        if rec.get("demo") is not False:
            problems.append(f"{f.name}: a proof record must set demo to false")
            continue
        problems += pack_check.check_record(rec, f.name)
        runs[f.name] = rec
    builders = {}
    for name, rec in runs.items():
        if rec.get("role") != "builder":
            continue
        folder = proof / "packs" / rec.get("pack", "")
        found = pack_check.check(folder) if folder.is_dir() else [f"pack folder {folder.name} is missing"]
        problems += [f"{name}: {p}" for p in found]
        if folder.is_dir() and pack_check.pack_sha(folder) != rec.get("pack_sha"):
            problems.append(f"{name}: pack_sha does not match the committed pack")
        if not found and rec.get("verdict") == "pass":
            builders[rec["pack"]] = rec
    hosts = {}
    for rec in builders.values():
        hosts.setdefault(rec["host"], set()).add(rec["weights"])
    if not any(w == {"open", "closed"} for w in hosts.values()):
        problems.append("model swap: needs two passing builder packs on one host, one closed and one open model")
    questions = json.loads((DEMO / "eval" / "questions.json").read_text(encoding="utf-8"))["questions"]
    key = json.loads((DEMO / "eval" / "answer_key.json").read_text(encoding="utf-8"))
    cold_ok = False
    for name, rec in runs.items():
        if rec.get("role") != "cold":
            continue
        source = builders.get(rec.get("pack"))
        if source is None:
            problems.append(f"{name}: its pack is not a passing builder pack")
            continue
        if rec.get("pack_sha") != source["pack_sha"]:
            problems.append(f"{name}: pack_sha differs from the builder pack it claims")
        if rec["host"] == source["host"] or rec["model"] == source["model"]:
            problems.append(f"{name}: host swap needs a different host and model than the builder")
        log = proof / rec.get("tool_log", "missing")
        reads = data_reads(log) if log.is_file() else None
        if rec.get("isolation") != "enforced" or reads != 0 or rec.get("data_reads") != reads:
            problems.append(f"{name}: needs enforced isolation and zero data reads in its tool log (log shows {reads})")
            continue
        good, wrong, miss = pack_check.score_cold(questions, key, rec["answers"])
        if wrong or len(miss) > 2:
            problems.append(f"{name}: wrong {wrong}, coverage misses {miss}")
            continue
        cold_ok = True
    if not cold_ok:
        problems.append("host swap: needs one passing cold run")
    return problems


@unittest.skipUnless(PROOF.is_dir(), "no proof runs committed yet")
class ProofGate(unittest.TestCase):
    def copy(self, fn):
        with tempfile.TemporaryDirectory() as t:
            dst = Path(t) / "proof"
            shutil.copytree(PROOF, dst)
            fn(dst)
            return proof_problems(dst)

    def runs(self, proof, role):
        return [f for f in sorted((proof / "runs").glob("*.json"))
                if json.loads(f.read_text(encoding="utf-8"))["role"] == role]

    def test_committed_proof_passes(self):
        self.assertEqual(proof_problems(PROOF), [])

    def test_row_value_in_a_builder_pack_fails(self):
        def f(proof):
            p = next((proof / "packs").glob("*/pack.json"))
            edit_json(p, lambda d: d["entries"][0].update(text=d["entries"][0]["text"] + " Seen 2008-03-14."))
        self.assertTrue(any("date literal" in p for p in self.copy(f)))

    def test_pack_sha_mismatch_fails(self):
        def f(proof):
            p = next((proof / "packs").glob("*/data-prd-*.md"))
            p.write_text(p.read_text(encoding="utf-8") + "\n", encoding="utf-8")
        self.assertTrue(any("pack_sha does not match" in p for p in self.copy(f)))

    def test_read_outside_cold_folder_fails(self):
        def f(proof):
            rec = json.loads(self.runs(proof, "cold")[0].read_text(encoding="utf-8"))
            log = proof / rec["tool_log"]
            event = {"type": "tool_execution_start", "toolName": "read", "args": {"path": "/data/gibleed.duckdb"}}
            log.write_text(log.read_text(encoding="utf-8") + json.dumps(event) + "\n", encoding="utf-8")
        self.assertTrue(any("zero data reads" in p for p in self.copy(f)))

    def test_empty_tool_log_fails(self):
        def f(proof):
            rec = json.loads(self.runs(proof, "cold")[0].read_text(encoding="utf-8"))
            (proof / rec["tool_log"]).write_text("", encoding="utf-8")
        self.assertTrue(any("zero data reads" in p for p in self.copy(f)))

    def test_missing_tool_log_fails(self):
        def f(proof):
            rec = json.loads(self.runs(proof, "cold")[0].read_text(encoding="utf-8"))
            rec["tool_log"] = "logs/missing.jsonl"
            (proof / "runs" / "cold-a.json").write_text(json.dumps(rec, indent=2), encoding="utf-8")
        self.assertTrue(any("zero data reads" in p for p in self.copy(f)))

    def test_traversal_out_of_cold_folder_fails(self):
        def f(proof):
            rec = json.loads(self.runs(proof, "cold")[0].read_text(encoding="utf-8"))
            log = proof / rec["tool_log"]
            event = {"type": "tool_execution_start", "toolName": "read", "args": {"path": "<cold>/../data/gibleed.duckdb"}}
            log.write_text(log.read_text(encoding="utf-8") + json.dumps(event) + "\n", encoding="utf-8")
        self.assertTrue(any("zero data reads" in p for p in self.copy(f)))

    def test_model_swap_needs_an_open_and_a_closed_builder(self):
        def f(proof):
            for r in self.runs(proof, "builder"):
                edit_json(r, lambda d: d.update(weights="closed"))
        self.assertTrue(any("model swap" in p for p in self.copy(f)))


class CheckerBranches(unittest.TestCase):
    def test_tolerance_scoring_has_inside_and_outside_branches(self):
        question = {"id": "q", "scoring": {"type": "tolerance", "abs": 0.5}}
        self.assertTrue(pack_check.right(question, {"q": 10}, {"q": 10.5}))
        self.assertFalse(pack_check.right(question, {"q": 10}, {"q": 10.6}))

    def test_check_record_rejects_invalid_cold_fields(self):
        record = {
            "role": "cold",
            "host": "Pi",
            "model": "model",
            "weights": "unknown",
            "data_pin": "pin",
            "pack_sha": "sha",
            "isolation": "unknown",
            "data_reads": "zero",
            "tool_log": "logs/cold.jsonl",
            "answers": [],
        }
        problems = pack_check.check_record(record, "cold.json")
        self.assertTrue(any("weights must be closed or open" in p for p in problems))
        self.assertTrue(any("isolation must be enforced or by-instruction" in p for p in problems))
        self.assertTrue(any("data_reads must be a number" in p for p in problems))
        self.assertTrue(any("answers must be an object" in p for p in problems))

    def test_check_record_requires_a_builder_pack(self):
        record = {
            "role": "builder",
            "host": "Pi",
            "model": "model",
            "weights": "open",
            "data_pin": "pin",
            "runbook_sha": "runbook",
            "pack_sha": "sha",
            "operator": "scripted",
            "host_capabilities": {},
            "verdict": "pass",
        }
        self.assertTrue(any("field 'pack' is missing" in p for p in pack_check.check_record(record, "builder.json")))


if __name__ == "__main__":
    unittest.main()
