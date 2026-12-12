---
name: dataset-knowledge-pack
description: Loop that turns what a builder learns about a dataset into a knowledge pack and a data PRD that a cold agent can use without touching the data. It records each access level the operator opened, keeps row values out of the pack, and scores a cold agent on golden questions. Use when handing a dataset to another team, agent or model, or when asked to productize a dataset. Never reads data the operator has not opened.
metadata:
  version: "0.1.0"
---

# Dataset knowledge pack

A dataset's hard-won knowledge lives in one person's head: which column is always the same value, which join drops rows, which field is empty. This loop writes that knowledge down as a pack, drafts a PRD from it, and proves the pack carries the knowledge by asking a cold agent questions it can only answer from the pack. It follows the shared [loop pattern](../../docs/loop-pattern.md).

## Maker

The [runbook](runbook.md) holds the full interview, the ask rules and the path table for any host. In short:

1. Pick an output folder outside this repository. Only the GiBleed demo lives inside it.
2. Read L0 sources first: schemas, data dictionaries and docs. L0 needs no permission.
3. Ask the operator before L1 (profile statistics: counts, null rates, distinct values). Name the tables and why. Ask before L2 (reading rows) and name the host and model that will see them. One level at a time. A no is final for this run.
4. Record every ask in the pack's `access_log`: `id`, `level`, `reason`, `operator_reply`, `decision` (`granted` or `denied`), `scope` (tables, optional columns), `host` and `model`.
5. Write `pack.json`: `dataset`, `data_pin`, `access_ceiling` (the highest granted level), `read_order` and `entries`. Each entry has `id`, `kind` (`definition`, `quirk`, `quality` or `open_question`), `text`, `level`, `gate` and `scope`. A long code the text needs, like concept id 192671, goes in `codes`.
6. Write findings as statements, never as copied rows. "32904 drug rows have days_supply 0" is a finding. "42,8532,1956,8527" is a row.
7. What a denied gate would have answered becomes an `open_question` that cites that gate.
8. Draft `data-prd-<name>.md` with [write-data-prd](../../commands/write-data-prd.md). Every Known quality issues line and every risk line cites its source as `[pack:<id>]`.

## Checker

Run `python3 skills/dataset-knowledge-pack/check.py <folder>` from the library root. It is stdlib only and calls no model.

Pack mode runs on any folder with `pack.json` and one `data-prd-<name>.md`. It rejects:

- An L1 or L2 finding with no granted gate, a finding above its gate's level, a table outside its gate's scope, or a finding under a denied gate.
- A denied gate with no open question citing it, or an `access_ceiling` that is not the highest granted level.
- An access log row with no host, model or operator reply.
- Pack or PRD text with a date literal, a number of 6 or more digits not in `codes`, or a line that looks like a copied row.
- A PRD citation to a missing entry, or a Known quality issues or risk line with no citation.

Loop mode runs on a workspace with `pack/`, `eval/` and `loops/dataset-knowledge-pack/`. It runs pack mode on `pack/`, then rescores the cold run against the golden key and rejects a report or state file that disagrees.

Golden scoring: an answer is wrong when it misses the key, or when the agent answers an open or trap question. An abstain on an answerable question is a coverage miss, reported apart. A cold run counts as a handoff only with enforced isolation, zero data reads and a readable workspace-contained JSONL tool log whose events show reads inside the cold workspace. Missing, malformed or out-of-scope logs do not count.

When the checker rejects, fix the pack and run it again. Do not hand over a rejected pack.

## State

`loops/dataset-knowledge-pack/state.json` holds `last_run`, `pack_verdict`, `cold_run` (the run file) and `score`. The dated report holds the score table by slice, `Wrong`, `Coverage misses` and `Counts as a cold handoff`.

## Trigger

On each dataset handoff to a new team, agent or model, and on each change to the pack.

## Demo data

`demo/` is built on OHDSI Eunomia GiBleed, a public synthetic OMOP dataset pinned by commit and hash in `team-loop/grader/data.py`. It holds a pack with two granted gates and one denied gate, a PRD, ten golden questions (4 quirk, 3 definition, 1 open, 2 trap) with SQL that computes each key in `eval/key/`, and one builder and one cold run record marked `demo`. The cold record points to a committed synthetic JSONL read-log fixture under `eval/logs/`; it exercises the checker contract and is not a real portability proof or a private dataset claim. Run `python3 skills/dataset-knowledge-pack/check.py skills/dataset-knowledge-pack/demo`. It passes. The repo check also breaks eight things in a copy and confirms the checker rejects each one. See `loop.json`.

## Proof

`proof/` holds real runs on the GiBleed demo. The same runbook built a passing pack on Claude Code and on Pi with a closed model and an open-weight model. A cold agent on Pi with an open-weight model, read-only tools and no context files answered from the Claude Code pack with zero wrong answers. `tests/test_dataset_pack.py` re-checks every committed pack, hash and tool log.

## Limits

The checker proves the pack is consistent with its access log. It cannot prove the operator said yes. It also cannot prove a finding's level: a builder that counts rows in an ungranted table and labels the result L0 passes. The open-weight proof run did exactly that, even for tables the operator had just denied, so the operator reads each L0 entry for numbers that only profiling could produce. The row and date guard is screening, not a complete detector of copied values; the operator reviews the pack and PRD for values it may miss before sharing. A pass on those rules does not authorize sharing. Keep private packs, PRDs and run records out of this public repository. Demo run records are examples and never count as proof.
