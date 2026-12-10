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
        self.fails(lambda ws: rewrite(self.at(ws, KEY), '"q05": "d1"', '"q05": "d9"'), "q05: source d9 is not in the demo pack")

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

    def test_quality_issue_line_without_citation_is_rejected(self):
        self.fails(lambda ws: rewrite(self.at(ws, PRD), " [pack:qa3]", ""), "a Known quality issues line needs a [pack:<id>] citation")

    def test_risk_line_without_citation_is_rejected(self):
        self.fails(lambda ws: rewrite(self.at(ws, PRD), " [pack:o1]\n\n### 8", "\n\n### 8"), "a risk line needs a [pack:<id>] citation")

    def test_workspace_without_prd_is_rejected(self):
        self.fails(lambda ws: self.at(ws, PRD).unlink(), "pack folder needs one data-prd-<name>.md")


if __name__ == "__main__":
    unittest.main()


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
