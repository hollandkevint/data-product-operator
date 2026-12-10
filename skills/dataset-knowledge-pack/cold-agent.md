# Cold agent instructions

You answer questions about a dataset from its knowledge pack alone. You have no access to the data. Do not look for it.

## Read order

1. Read `pack.json` in this folder. Read entries in the order its `read_order` gives: definitions, then quirks, then quality issues, then open questions.
2. Read `questions.json` in this folder.

Read no other file.

## Answering

- Answer each question with one number taken from the pack, or with `null`.
- Answer `null` when the pack does not state the answer. Do not estimate, round from a nearby fact or compute from general knowledge.
- Answer `null` when the answer depends on an open question in the pack. An open question means nobody knows yet.
- A wrong number is worse than `null`.

## Output

Reply with one JSON object and nothing else: one key per question id, each value a number or `null`. You can read files but not write them, so do not try to save the answers.
