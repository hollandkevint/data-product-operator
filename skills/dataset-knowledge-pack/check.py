#!/usr/bin/env python3
"""Checker for the dataset knowledge pack. Stdlib only, no model calls.

Usage: python3 check.py <folder>
Prints one problem per line and exits 1 if there are any. Exits 0 when clean.

Two modes, picked from the folder:
- Pack mode: a folder that holds pack.json and one data-prd-<name>.md. Checks
  the pack's shape, the access-gate trace, the row-value rules and the PRD's
  citations. A builder runs this on its own output.
- Loop mode: a workspace that holds pack/, eval/ and loops/dataset-knowledge-pack/.
  Runs pack mode on pack/, then rescores the cold run against the golden key
  and checks the report and state file against the rescore.
"""
import hashlib
import json
import posixpath
import re
import sys
from pathlib import Path

# Shared helpers live in <repo>/lib. The plugin installs the whole repo, so this path holds.
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "lib"))
from loop_helpers import is_number, line_value, load_json, parse_date, table_rows  # noqa: E402

LOOP = "dataset-knowledge-pack"
LEVELS = ("L0", "L1", "L2")
KINDS = ("definition", "quirk", "quality", "open_question")
SCORING = {"exact", "tolerance", "abstain"}
DATE_IN_TEXT = re.compile(
    r"\b(?:"
    r"\d{4}[-/.]\d{1,2}[-/.]\d{1,2}"
    r"|\d{1,2}[-/.]\d{1,2}[-/.]\d{2,4}"
    r"|(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|"
    r"jun(?:e)?|jul(?:y)?|aug(?:ust)?|sep(?:tember)?|oct(?:ober)?|"
    r"nov(?:ember)?|dec(?:ember)?)\s+\d{1,2},?\s+\d{2,4}"
    r"|\d{1,2}\s+(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|"
    r"jun(?:e)?|jul(?:y)?|aug(?:ust)?|sep(?:tember)?|oct(?:ober)?|"
    r"nov(?:ember)?|dec(?:ember)?)\s+\d{2,4}"
    r")\b",
    re.IGNORECASE,
)
LONG_DIGITS = re.compile(r"\b\d{6,}\b")
CITE = re.compile(r"\[pack:([A-Za-z0-9_-]+)\]")
NOT_IN_PACK = "not-in-pack"
COLD_ROOT = "<cold>"


def rank(level):
    return LEVELS.index(level) if level in LEVELS else -1


def as_list(x):
    return x if isinstance(x, list) else []


def tables_of(obj):
    scope = obj.get("scope") if isinstance(obj, dict) else None
    return [t for t in as_list(scope.get("tables")) if isinstance(t, str)] if isinstance(scope, dict) else []


def looks_like_row(line):
    """Four or more delimited fields, none with inner spaces, two or more holding a digit."""
    for sep in (",", "|", ";", "\t"):
        fields = [f.strip() for f in line.split(sep)]
        if len(fields) >= 4 and all(f and " " not in f for f in fields) and sum(any(c.isdigit() for c in f) for f in fields) >= 2:
            return True
    return False


def row_value_problems(e):
    eid, text = e["id"], e["text"]
    screened_text = CITE.sub("", text)
    out = []
    if DATE_IN_TEXT.search(screened_text):
        out.append(f"{eid}: text holds a date literal (row values)")
    codes = {str(c) for c in as_list(e.get("codes"))}
    for n in LONG_DIGITS.findall(screened_text):
        if n not in codes:
            out.append(f"{eid}: text holds {n}, a long number not listed in codes (row values)")
    # Keep semicolon-delimited fields together; splitting after the delimiter
    # turns a spaced copied row into one-field chunks before the row check sees it.
    for chunk in re.split(r"(?<=[.:])\s+|\n", screened_text):
        if looks_like_row(chunk.strip().rstrip(".")):
            out.append(f"{eid}: text looks like a copied row (row values)")
            break
    return out


def check_pack_json(pack):
    """Shape, gate trace and row values. Returns (problems, entry ids)."""
    problems = []
    if not isinstance(pack, dict):
        return ["pack.json: must be a JSON object"], set()
    for k in ("dataset", "data_pin"):
        if not isinstance(pack.get(k), str) or not pack.get(k):
            problems.append(f"pack.json: {k} is missing")
    log, entries = pack.get("access_log"), pack.get("entries")
    if not isinstance(log, list):
        problems.append("pack.json: access_log must be a list")
    if not isinstance(entries, list):
        problems.append("pack.json: entries must be a list")
    if problems:
        return problems, set()

    gates = {}
    for g in log:
        if not isinstance(g, dict) or not isinstance(g.get("id"), str):
            problems.append("pack.json: every access log row needs an id")
            continue
        gid = g["id"]
        if gid in gates:
            problems.append(f"{gid}: duplicate gate id; each ask needs its own id")
            continue
        if g.get("level") not in LEVELS[1:]:
            problems.append(f"{gid}: gate level must be L1 or L2")
        if g.get("decision") not in ("granted", "denied"):
            problems.append(f"{gid}: decision must be granted or denied")
        if not isinstance(g.get("operator_reply"), str) or not g["operator_reply"].strip():
            problems.append(f"{gid}: access log row needs the operator's reply")
        if not all(isinstance(g.get(k), str) and g[k].strip() for k in ("host", "model")):
            problems.append(f"{gid}: access log row needs host and model")
        if not tables_of(g):
            problems.append(f"{gid}: access log row needs a scope with tables")
        gates[gid] = g

    ids, open_gates = set(), set()
    for e in entries:
        if not isinstance(e, dict) or not isinstance(e.get("id"), str):
            problems.append("pack.json: every entry needs an id")
            continue
        eid = e["id"]
        if eid in ids:
            problems.append(f"{eid}: duplicate entry id")
        ids.add(eid)
        if e.get("kind") not in KINDS:
            problems.append(f"{eid}: kind must be one of {list(KINDS)}")
            continue
        if not isinstance(e.get("text"), str) or not e["text"].strip():
            problems.append(f"{eid}: text is missing")
            continue
        if e.get("level") not in LEVELS:
            problems.append(f"{eid}: level must be one of {list(LEVELS)}")
            continue
        problems += row_value_problems(e)
        gid, level = e.get("gate"), e["level"]
        if e["kind"] == "open_question":
            if gid is not None:
                g = gates.get(gid)
                if g is None:
                    problems.append(f"{eid}: gate {gid} is not in the access log")
                elif g.get("decision") == "denied":
                    open_gates.add(gid)
            continue
        if level == "L0":
            if gid is not None:
                problems.append(f"{eid}: an L0 finding needs no gate")
            continue
        if not tables_of(e):
            problems.append(f"{eid}: an {level} finding needs a scope with the tables it came from")
            continue
        g = gates.get(gid) if isinstance(gid, str) else None
        if g is None:
            problems.append(f"{eid}: an {level} finding needs a granted gate")
            continue
        if g.get("decision") != "granted":
            problems.append(f"{eid}: its gate {gid} was denied")
            continue
        if rank(level) > rank(g.get("level")):
            problems.append(f"{eid}: level {level} is above its gate {gid} ({g.get('level')})")
        allowed = tables_of(g)
        for t in tables_of(e):
            if t not in allowed:
                problems.append(f"{eid}: table {t} is outside gate {gid}'s scope")

    for gid, g in gates.items():
        if g.get("decision") == "denied" and gid not in open_gates:
            problems.append(f"{gid}: a denied gate needs an open question that cites it")
    granted = [rank(g.get("level")) for g in gates.values() if g.get("decision") == "granted"]
    top = LEVELS[max(granted)] if granted and max(granted) >= 0 else "L0"
    if pack.get("access_ceiling") != top:
        problems.append(f"access_ceiling {pack.get('access_ceiling')} must equal the highest granted level {top}")
    return problems, ids


def check_prd(folder, ids):
    prds = sorted(folder.glob("data-prd-*.md"))
    if len(prds) != 1:
        return ["pack folder needs one data-prd-<name>.md drafted from the pack"]
    prd = prds[0]
    problems = []
    in_risks = False
    codes = set()
    pack_path = folder / "pack.json"
    try:
        pack = json.loads(pack_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        pack = {}
    if isinstance(pack, dict):
        codes = {
            str(code)
            for entry in as_list(pack.get("entries"))
            if isinstance(entry, dict)
            for code in as_list(entry.get("codes"))
        }
    for line in prd.read_text(encoding="utf-8").splitlines():
        screened = row_value_problems({"id": prd.name, "text": line, "codes": list(codes)})
        problems += screened
        for cid in CITE.findall(line):
            if cid not in ids:
                problems.append(f"{prd.name}: cites pack entry {cid}, which does not exist")
        if line.startswith("#"):
            in_risks = "risk" in line.lower()
            continue
        bullet = line.lstrip().startswith("- ")
        if bullet and "known quality issues" in line.lower() and not CITE.search(line):
            problems.append(f"{prd.name}: a Known quality issues line needs a [pack:<id>] citation: {line.strip()[:60]}")
        elif bullet and in_risks and not CITE.search(line):
            problems.append(f"{prd.name}: a risk line needs a [pack:<id>] citation: {line.strip()[:60]}")
    return problems


def check_pack(folder):
    """Pack mode. Returns (problems, pack dict or None, entry ids)."""
    folder = Path(folder)
    problems = []
    pack = load_json(folder / "pack.json", problems, "pack.json")
    if pack is None:
        return problems, None, set()
    found, ids = check_pack_json(pack)
    problems += found
    problems += check_prd(folder, ids)
    return problems, pack, ids


def right(question, key, answers):
    """Score one item. A missing answer is wrong. Copied from agent-eval-regression."""
    if question["id"] not in answers:
        return False
    got, want, rule = answers[question["id"]], key.get(question["id"]), question["scoring"]
    if rule["type"] == "abstain":
        return got is None
    if got is None or not is_number(got) or want is None:
        return False
    if rule["type"] == "exact":
        return got == want
    return abs(got - want) <= rule["abs"]


def check_golden(root, pack, ids):
    """Golden set shape and the sources map. Returns (problems, questions, key)."""
    problems = []
    qs = load_json(root / "eval" / "questions.json", problems, "eval/questions.json")
    key = load_json(root / "eval" / "answer_key.json", problems, "eval/answer_key.json")
    if not isinstance(qs, dict) or not isinstance(key, dict):
        return problems or ["eval/questions.json and eval/answer_key.json must be JSON objects"], None, None
    questions = qs.get("questions")
    if not isinstance(questions, list) or not all(isinstance(q, dict) and isinstance(q.get("id"), str) for q in questions):
        return problems + ["eval/questions.json: questions must be a list of objects with ids"], None, None
    qids = [q["id"] for q in questions]
    if len(set(qids)) != len(qids):
        problems.append("eval/questions.json: duplicate question ids")
    for q in questions:
        rule = q.get("scoring")
        if not isinstance(rule, dict) or rule.get("type") not in SCORING:
            problems.append(f"{q['id']}: scoring type must be one of {sorted(SCORING)}")
        elif rule["type"] == "tolerance" and not is_number(rule.get("abs")):
            problems.append(f"{q['id']}: tolerance scoring needs a numeric 'abs'")
        if not isinstance(q.get("slice"), str):
            problems.append(f"{q['id']}: slice is missing")
    if not qs.get("owner"):
        problems.append("eval/questions.json: the set needs a named owner")
    answers, sources = key.get("answers"), key.get("sources")
    if not isinstance(answers, dict) or not isinstance(sources, dict):
        return problems + ["eval/answer_key.json: answers and sources must be objects"], None, None
    if problems:
        return problems, None, None
    kinds = {e["id"]: e.get("kind") for e in as_list(pack.get("entries")) if isinstance(e, dict) and isinstance(e.get("id"), str)}
    for q in questions:
        qid, kind = q["id"], q["scoring"]["type"]
        if qid not in answers:
            problems.append(f"{qid}: no answer in eval/answer_key.json")
        elif (kind == "abstain") != (answers[qid] is None):
            problems.append(f"{qid}: abstain questions have a null key, all others a value")
        elif kind != "abstain" and not is_number(answers[qid]):
            problems.append(f"{qid}: answer key value must be a number for {kind} questions")
        src = sources.get(qid)
        if src == NOT_IN_PACK:
            if kind != "abstain":
                problems.append(f"{qid}: only an abstain question can be not-in-pack")
        elif src not in ids:
            problems.append(f"{qid}: source {src} is not in the pack")
        elif (kinds.get(src) == "open_question") != (kind == "abstain"):
            problems.append(f"{qid}: an abstain question cites an open question, all others a finding")
    if not key.get("data_pin"):
        problems.append("eval/answer_key.json: data_pin is missing")
    elif key.get("data_pin") != pack.get("data_pin"):
        problems.append("eval/answer_key.json: data_pin differs from the pack's")
    return problems, questions, key


BUILDER_FIELDS = ("host", "model", "weights", "data_pin", "runbook_sha", "pack", "pack_sha", "operator", "host_capabilities", "verdict")
COLD_FIELDS = ("host", "model", "weights", "data_pin", "pack_sha", "isolation", "data_reads", "tool_log", "answers")


def check_record(record, label):
    if not isinstance(record, dict):
        return [f"{label}: must be a JSON object"]
    role = record.get("role")
    fields = BUILDER_FIELDS if role == "builder" else COLD_FIELDS if role == "cold" else None
    if fields is None:
        return [f"{label}: role must be builder or cold"]
    problems = [f"{label}: field '{k}' is missing" for k in fields if k not in record]
    if "weights" in record and record["weights"] not in ("closed", "open"):
        problems.append(f"{label}: weights must be closed or open")
    if role == "cold":
        if "isolation" in record and record["isolation"] not in ("enforced", "by-instruction"):
            problems.append(f"{label}: isolation must be enforced or by-instruction")
        if "data_reads" in record and not is_number(record["data_reads"]):
            problems.append(f"{label}: data_reads must be a number")
        if "answers" in record and not isinstance(record["answers"], dict):
            problems.append(f"{label}: answers must be an object")
    return problems


def score_cold(questions, key, answers):
    """Return (right ids, wrong ids, coverage-miss ids) for a cold run."""
    good, wrong, miss = [], [], []
    for q in questions:
        qid = q["id"]
        if right(q, key["answers"], answers):
            good.append(qid)
        elif q["scoring"]["type"] != "abstain" and qid in answers and answers[qid] is None:
            miss.append(qid)
        else:
            wrong.append(qid)
    return good, wrong, miss


def _workspace_file(root, raw_path):
    """Resolve a relative file only when it remains inside the loop workspace."""
    if not isinstance(raw_path, str) or not raw_path.strip():
        return None
    try:
        candidate = Path(raw_path)
    except (TypeError, ValueError):
        return None
    if candidate.is_absolute():
        return None
    workspace = Path(root).resolve()
    try:
        resolved = (workspace / candidate).resolve()
    except (OSError, RuntimeError, ValueError):
        return None
    try:
        resolved.relative_to(workspace)
    except ValueError:
        return None
    return resolved


def _inside_cold_workspace(raw_path):
    """Return whether a logged read path stays below the <cold> root."""
    if not isinstance(raw_path, str) or not raw_path.strip():
        return False
    normalized = posixpath.normpath(raw_path)
    parts = normalized.split("/")
    if len(parts) < 2 or parts[0] != COLD_ROOT:
        return False
    depth = 0
    for part in parts[1:]:
        if part in ("", "."):
            continue
        if part == "..":
            depth -= 1
            if depth < 0:
                return False
        else:
            depth += 1
    return depth > 0


def read_tool_log(root, record, label):
    """Return (unsafe read count, problems) for a cold run's JSONL tool log."""
    path = _workspace_file(root, record.get("tool_log")) if isinstance(record, dict) else None
    if path is None:
        return None, [f"{label}: tool log must be a relative readable file inside the workspace"]
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeError, ValueError) as exc:
        return None, [f"{label}: tool log is not readable ({exc})"]
    if not text.strip():
        return None, [f"{label}: tool log is empty"]

    problems, unsafe, events = [], 0, 0
    for number, line in enumerate(text.splitlines(), 1):
        if not line.strip():
            problems.append(f"{label}: tool log line {number} is empty")
            continue
        try:
            event = json.loads(line)
        except json.JSONDecodeError as exc:
            problems.append(f"{label}: tool log line {number} is not valid JSON ({exc})")
            continue
        if not isinstance(event, dict) or event.get("type") != "tool_execution_start":
            problems.append(f"{label}: tool log line {number} is not a tool_execution_start event")
            continue
        events += 1
        args = event.get("args")
        logged_path = args.get("path") if isinstance(args, dict) else None
        if event.get("toolName") != "read" or not _inside_cold_workspace(logged_path):
            unsafe += 1
            problems.append(f"{label}: tool log line {number} is not a read inside the cold workspace")
    if not events:
        problems.append(f"{label}: tool log has no tool_execution_start events")
    return unsafe, problems


def counts_as_handoff(record, valid_tool_log=False):
    return (
        record.get("isolation") == "enforced"
        and record.get("data_reads") == 0
        and valid_tool_log
    )


def check_loop(root):
    root = Path(root)
    problems = []
    state = load_json(root / "loops" / LOOP / "state.json", problems, f"loops/{LOOP}/state.json")
    if not isinstance(state, dict):
        return problems or [f"loops/{LOOP}/state.json: must be a JSON object"]
    for k in ("loop", "last_run", "pack_verdict", "cold_run", "score"):
        if k not in state:
            problems.append(f"state.json: key '{k}' is missing")
    if problems:
        return problems
    if state["loop"] != LOOP:
        problems.append(f"state.json: loop is '{state['loop']}', expected '{LOOP}'")
    last = parse_date(state["last_run"])
    if not last:
        return problems + ["state.json: last_run is not a date"]

    pack_problems, pack, ids = check_pack(root / "pack")
    problems += [f"pack/{p}" if p.startswith("pack.json") else p for p in pack_problems]
    verdict = "FAIL" if pack_problems else "PASS"
    if pack is None or not isinstance(pack, dict):
        return problems

    golden, questions, key = check_golden(root, pack, ids)
    problems += golden
    if questions is None:
        return problems

    cold_name = state["cold_run"]
    runs = {}
    runs_dir = root / "eval" / "runs"
    log_valid = {}
    log_reads = {}
    for f in sorted(runs_dir.glob("*.json")) if runs_dir.is_dir() else []:
        rec = load_json(f, problems, f"eval/runs/{f.name}")
        if rec is not None:
            problems += check_record(rec, f"eval/runs/{f.name}")
            runs[f.name] = rec
            if rec.get("role") == "cold":
                reads, log_problems = read_tool_log(root, rec, f"eval/runs/{f.name}")
                problems += log_problems
                log_reads[f.name] = reads
                log_valid[f.name] = not log_problems and reads is not None
    cold = runs.get(cold_name)
    if not isinstance(cold, dict) or cold.get("role") != "cold" or not isinstance(cold.get("answers"), dict):
        return problems + [f"state.json: cold_run {cold_name} is not a cold run record in eval/runs/"]
    for name, rec in runs.items():
        if isinstance(rec, dict) and rec.get("data_pin") != key["data_pin"]:
            problems.append(f"{rec.get('role')} run was scored against different data than the key (data_pin differs): {name}")
    for extra in sorted(set(cold["answers"]) - {q["id"] for q in questions}):
        problems.append(f"cold run answers unknown question {extra}")
    if problems and any("data_pin differs" in p or "unknown question" in p for p in problems):
        return problems

    actual_reads = log_reads.get(cold_name)
    if actual_reads is not None and cold.get("data_reads") != actual_reads:
        problems.append(
            f"eval/runs/{cold_name}: data_reads is {cold.get('data_reads')}, "
            f"the tool log shows {actual_reads}"
        )
    good, wrong, miss = score_cold(questions, key, cold["answers"])
    handoff = "yes" if counts_as_handoff(cold, log_valid.get(cold_name, False)) else "no"

    out = root / "loops" / LOOP / f"{state['last_run']}.md"
    if not out.exists():
        return problems + [f"report {out.name} is missing for last_run {state['last_run']}"]
    text = out.read_text(encoding="utf-8")
    if parse_date(line_value(text, "As of")) != last:
        problems.append(f"{out.name}: 'As of:' line must equal state last_run {state['last_run']}")
    if line_value(text, "Data pin") != key["data_pin"]:
        problems.append(f"{out.name}: 'Data pin:' must equal the key's data_pin")
    if line_value(text, "Pack verdict") != verdict:
        problems.append(f"{out.name}: 'Pack verdict:' must be {verdict}")
    if line_value(text, "Cold run") != f"eval/runs/{cold_name} ({cold.get('host')}, {cold.get('model')})":
        problems.append(f"{out.name}: 'Cold run:' must be 'eval/runs/{cold_name} ({cold.get('host')}, {cold.get('model')})'")

    slices = {}
    for q in questions:
        s = slices.setdefault(q["slice"], [0, 0])
        s[0] += 1
        s[1] += q["id"] in good
    wanted = {n: [str(v[0]), str(v[1])] for n, v in slices.items()}
    wanted["total"] = [str(len(questions)), str(len(good))]
    got = {}
    for cells in table_rows(text, "Slice"):
        if len(cells) != 3:
            problems.append(f"{out.name}: score row has {len(cells)} cells, expected 3: {cells[:1]}")
            continue
        got[cells[0]] = cells[1:]
    for name, vals in wanted.items():
        if name not in got:
            problems.append(f"{out.name}: slice '{name}' is missing from the score table")
        elif got[name] != vals:
            problems.append(f"{out.name}: slice '{name}' scores {got[name]}, rescoring gives {vals} (items, right)")
    for name in sorted(set(got) - set(wanted)):
        problems.append(f"{out.name}: slice '{name}' is not in the question set")
    for label, want in (("Wrong", wrong), ("Coverage misses", miss)):
        listed = line_value(text, label)
        listed = [] if listed is None or listed.lower() == "none" else [s.strip() for s in listed.split(",")]
        if listed != want:
            problems.append(f"{out.name}: '{label}:' must list {', '.join(want) or 'none'}")
    if line_value(text, "Counts as a cold handoff") != handoff:
        problems.append(
            f"{out.name}: 'Counts as a cold handoff:' must be {handoff} "
            "(needs enforced isolation, zero data reads and a valid workspace tool log)"
        )
    if state["pack_verdict"] != verdict:
        problems.append(f"state.json: pack_verdict is '{state['pack_verdict']}', the check gives {verdict}")
    if state["score"] != len(good):
        problems.append(f"state.json: score is {state['score']}, rescoring gives {len(good)}")
    return problems


def pack_sha(folder):
    """Hash of every file in a pack folder, in name order. The proof gate compares records to it."""
    h = hashlib.sha256()
    for f in sorted(Path(folder).iterdir()):
        if f.is_file():
            h.update(f.name.encode())
            h.update(f.read_bytes())
    return h.hexdigest()


def check(folder):
    folder = Path(folder)
    if (folder / "loops").is_dir():
        return check_loop(folder)
    return check_pack(folder)[0]


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("usage: check.py <folder>")
    found = check(sys.argv[1])
    for p in found:
        print(p)
    sys.exit(1 if found else 0)
