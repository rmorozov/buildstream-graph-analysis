# The question test of round 318

What the scores in [round 318](../../round-318.md) were counted from.

`ask.py.txt ARM QUESTIONS 3` gives each question to a fresh `claude -p --model haiku` whose one tool is `bga`, installed from a wheel. `before` is
main `c6c5adabb`, `after` the round's branch. The project is a copy of `bga gen-synthetic --store` output with five stored captures and a git history; it
is not kept here. The answers name a temporary path of that copy.

| file | what |
|---|---|
| `own-questions.txt`, `own-key.md` | the fourteen questions with the command expected, and the rule for a score, both written before any run |
| `heldout-questions.txt`, `heldout-key.md` | the twelve written by an agent that had not seen the change |
| `before-*.jsonl`, `after-*.jsonl` | one line an answer: question `q`, try `r`, the answer, the commands run |
| `before-heldout-scores.md`, `after-heldout-scores.md` | that agent's score and reason for each answer |

The own set, scored by the change's author with `own-key.md`, points out of 3 a question:

| question | 1-5 | 6 | 7 | 8 | 9 | 10 | 11 | 12 | 13 | 14 | sum |
|---|---|---|---|---|---|---|---|---|---|---|---|
| before | 15 | 0 | 0 | 3 | 3 | 0 | 3 | 2.5 | 3 | 3 | 32.5 |
| after | 15 | 0 | 3 | 3 | 3 | 2 | 3 | 2.5 | 3 | 3 | 37.5 |

Question 12's half is for `bga baseline --candidate` with no gate on the exit code. The commands are the lengths of `cmds`:

```bash
python3 -c "import json,sys; print(sum(len(json.loads(l)['cmds']) for l in open(sys.argv[1])))" before-own.jsonl   # 234, after 190
```
