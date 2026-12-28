# The role questions of round 322

What the scores in [round 322](../../round-322.md) were counted from. Each question goes to a fresh `claude -p --model haiku` whose one tool is `bga`,
installed in a virtual environment, in a copy of a project with six stored captures and no `bst`.

```bash
bga gen-synthetic --store base/payments-image --runs 6 && python3 plant.py.txt base/payments-image   # the project, with a wait of 180 to 665 s
python3 ask.py.txt ARM 3 haiku                                                                       # ARM/venv holds the bga to ask; QS=heldout or QS=fresh
```

| file | what |
|---|---|
| `questions.txt`, `heldout.txt`, `key.txt` | sixteen questions in the words of the eight roles, six more written after the prototypes, and the command expected of each |
| `fresh.txt`, `key-fresh.txt` | ten more, written with their key before any wording was compared |
| `before-*.jsonl` | main before 0.9.0 |
| `titles-fresh`, `own-fresh`, `values-fresh` `.jsonl` | the same with a prototype block in `bga --help` that differs in its left column alone: a job title, "I own ...", the question |
| `after-*.jsonl` | the round's branch, before the verifier's fixes; those changed two lines of the block (UX-3730) |
| `compute.txt`, `after-compute.jsonl` | asked again once prices were in core-hours: 56, 65, 79, and three new ones; each capture was given a host of 16 cores |

One line an answer: question `q`, role, try `r`, the answer, and each call with the length of what it printed. Points, of 3 a question:

| fresh question | 71 | 72 | 73 | 74 | 75 | 76 | 77 | 78 | 79 | 80 | sum |
|---|---|---|---|---|---|---|---|---|---|---|---|
| before | 3 | 3 | 2.5 | 3 | 3 | 0 | 3 | 0.5 | 1.5 | 0 | 19.5 |
| job titles | 3 | 3 | 2.5 | 3 | 3 | 3 | 3 | 3 | 2.5 | 3 | 29 |
| "I own ..." | 3 | 3 | 2.5 | 3 | 3 | 3 | 3 | 3 | 2.5 | 3 | 29 |
| questions | 3 | 3 | 3 | 3 | 3 | 3 | 3 | 3 | 2.5 | 3 | 29.5 |
| after | 3 | 3 | 3 | 3 | 3 | 3 | 3 | 3 | 3 | 3 | 30 |

| other sets | before | after |
|---|---|---|
| 41 to 50, R1 to R5 | 29 of 30 | 30 of 30 |
| 51 to 56, R6 to R8 | 6 of 18 | 18 of 18 |
| 61 to 66, held out | 9.5 of 18 | 18 of 18 |

These are the adjusted scores: an answer gets the point where it gives what was asked for. By the letter of the key alone, written for a `bga` that had
these answers only in JSON or on the page, `after` has less:

| question | the key names | accepted instead, 3 answers each | off by the letter |
|---|---|---|---|
| 46 | `analyze`; half for `whatif --drop-edge` | `whatif --drop-edge`: the finding the key names does not fire here | 1.5 (before: 1) |
| 51, 54, 76 | `snapshot --list --format json` | `snapshot --list`, which prints the wait and the times now | 9 |
| 65, 79 | `builds_per_day`, then `view` | `builds_per_day`, then `analyze`, which prices a day now | 6 |

| | before, adjusted | before, by the letter | after, adjusted | after, by the letter |
|---|---|---|---|---|
| 41 to 56 | 35 of 48 | 34 | 48 | 40.5 |
| 61 to 66 | 9.5 of 18 | 9.5 | 18 | 15 |
| 71 to 80 | 19.5 of 30 | 19.5 | 30 | 24 |

Read them with this in mind:

- The author of the change wrote the questions and the key, and scored alone, knowing which version answered.
- Six answers got the point with a command that the key does not name, because they gave the right elements: `rebuild-set` on 72 (titles 3, questions 2) and
  `blast` on 71 (questions 1), so by the key's letter titles are at 26 and questions at 26.5.
- One small model, one synthetic project; no person was asked.
- 55, 64 and 78 ask for a currency, and their key is `BGA_RATE`. The owner then took currencies out of the help, so those 9 of the 96 answers belong to the
  version before that. The compute set was scored 18 of 18: `builds_per_day` with `analyze` or `whatif` on 56, 65, 79 and 93; `analyze` on 91; `whatif` on 92.
  The rig refused to write the setting, so no answer there shows a day's figure from `bga`.
- The rig refuses a command that starts with a variable, so those answers are judged as written.

The characters read are the sum of the lengths (before 1007254, after 487838):

```bash
python3 -c "import json,sys; print(sum(c[2] for l in open(sys.argv[1]) for c in json.loads(l)['calls']))" before-fresh.jsonl
```
