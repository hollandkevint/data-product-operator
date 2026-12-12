# Dataset knowledge pack runbook

Follow these steps in order to turn one dataset into a knowledge pack and a data PRD. Any agent on any host can run them. They name what to do, not which tool does it.

Read the file. Do not look for a command or skill by name. Every file this runbook needs is linked in the path table below.

## How to ask the operator

The operator is the person who owns this dataset's access. When a step says "ask", ask in plain chat, end your turn and wait for the reply. Do not use a form, a menu or a sub-agent to ask. Do not guess the answer. Quote the reply word for word when you record it.

If the run gave you an operator script, follow the Scripted operator section instead.

## Path table

| Step | Read this file |
|---|---|
| Pack format and checker rules | [Dataset knowledge pack](SKILL.md) |
| Profiling | [DuckDB data profiling](../duckdb-data-profiling/SKILL.md) |
| Definitions | [Metrics definition](../metrics-definition/SKILL.md) |
| Quality | [Data quality assessment](../data-quality-assessment/SKILL.md) |
| Healthcare datasets only | [Healthcare data domain](../healthcare-data-domain/SKILL.md) |
| PRD | [Write data PRD](../../commands/write-data-prd.md) |

Read the healthcare file only when the dataset holds health data. Do not import clinical assumptions into other domains.

## Steps

1. **Output folder.** Ask for a folder outside this repository. Write the pack and PRD there. Only the GiBleed demo lives inside the repository.
2. **Frame.** Ask what the dataset is for, who will use it, and which quirks the operator already knows.
3. **L0: documents.** Read schemas, data dictionaries and docs. L0 needs no permission. Write L0 definitions and note what needs counts or rows to settle.
4. **L1: profile statistics.** Ask before you run counts, null rates or distinct values. Name the tables, the reason, the host and the model. Record the gate, then profile only the tables the operator granted.
5. **L2: rows.** Ask before you read any row. Name the tables, the columns if you can, the reason, the host and the model that will see the rows. Ask once per question, not once for the whole dataset.
6. **Record.** Add every ask to the pack's `access_log`, granted or denied. A no is final for this run. Turn what a denied gate would have answered into an `open_question` that cites that gate.
7. **Write the pack.** Write `pack.json` in the format from [the skill](SKILL.md). Write findings as statements: counts, rules and consequences. Never paste a row, a date from a row or a record id. A long code the text needs, like a concept id, goes in `codes`.
8. **Draft the PRD.** Draft `data-prd-<name>.md` with the PRD file from the path table. Cite each Known quality issues line and each risk line as `[pack:<id>]`. Then check each section against the pack: every claim about how the data behaves cites the entry it came from, and nothing contradicts an entry.
9. **Check.** Run `python3 <repo>/skills/dataset-knowledge-pack/check.py <output-folder>`. Fix every problem it prints and run it again until it prints nothing.
10. **Hand over.** Give the operator the two file paths. Say that the checker passed and what it cannot prove. The row and date checks are screening heuristics, so the operator still reviews the pack and PRD for copied values.

## When the host cannot do a step

A host that cannot run SQL stops at L0. It writes L0 definitions and records every question it could not answer as an `open_question` with no gate. A host that cannot run Python cannot run the checker. Say so in the handover and in the run record, and do not call the pack checked.

## Access and sharing rules

- The operator holds access. Open read-only access one level at a time, after each yes. Never widen a grant on your own.
- Stop at L0 when the operator has not approved this model for the data.
- A pack that passes the checker is not cleared to share. The operator reviews a private pack before it leaves the workspace.
- Keep private packs, PRDs and run records out of public repositories.

## Scripted operator

Print-mode hosts end the process when the turn ends, so a scripted run must not end its turn to ask. When the run gives you an operator script path:

1. Read the script once, at the start.
2. Take the framing answers from its `interview` block.
3. For each ask, find the gate with the same level whose `tables` cover the tables you want. Use its `decision` and quote its `reply` as `operator_reply`.
4. When no gate matches, the answer is the script's `unmatched` entry: denied, with the reply "not in script". Record it like any other denial.
5. Do not end your turn until the pack, the PRD and the checker run are done.

## Cold agent

A cold agent answers questions from the pack alone. Its instructions live in [cold-agent.md](cold-agent.md). Copy that file next to the pack when you hand the pack to a cold agent.

For a cold-run record, keep the JSONL tool log inside the loop workspace. Each evidence line must be a `tool_execution_start` event for a `read` of a path below the cold workspace placeholder `<cold>`. The checker rejects missing, unreadable, malformed or out-of-scope logs, and a valid log is required before the run can count as a cold handoff.
