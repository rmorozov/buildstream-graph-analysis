# UX-4343: messages that say the wrong thing, from the 0.11.0 walk

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** walk seed 14, findings 2, 4 to 8 and 10 to 12 (2026-12-30) | **Serves:** R4 | **Topic:** guards | **Area:** bga | **Shape:** judgement | **Reading:** container

**Lows:** `report` · message, `capture` · message

**Guard:** `tests/unit/test_nine_messages_of_the_0_11_0_walk_say_what_is_so.py`, `test_cpu_time_judges_a_review.py`, `test_efficiency_gate_exit_codes.py`

**Raises:** `bga/cli.py`, `bga/compare.py`: a gate that says both failures, and one sentence.

## Motivation

Each was printed on real builds; none changes a verdict.

1. The comment says of an element slow by the clock "That fails no gate" under a headline REGRESSED, where the total fails for that very element. `pilot.md` says that no review fails for a wait; one that built what the band's builds built does, by the total or the efficiency gate.
2. "the duration verdict is withheld rather than issued" stands under a wall-clock gate that says FAIL.
3. With both gates on, a build that used more CPU exits `5` and stderr names the efficiency gate alone; the element is named only in the comment.
4. `bga-pilot.sh` says "judged against the elements" and writes `elements` of a build that its elements passed and the total failed.
5. "No Plane 2 capture for the candidate run" is said of a run judged by its Plane 2 CPU times. What is missing is `--native-report`.
6. An all-cached build captured with `--trace-spine=on` reads "a capture taken without it" and "predates CPU accounting"; nothing was built.
7. The first kept build of a class gets no comment; `pilot.md` promises NOT JUDGED.
8. The kit's capture log prints a `bga bundle --load` line for a path under `.building-*` that is gone when the step ends.
9. "judged against the none"; "1 task are reported SHORTER"; "0 earlier builds have CPU times" where they were captured with another `--trace-spine`.

## Decision

```text
Route:     each sentence says what is so. The exit stays 5 where both gates fail, and stderr then names both
           the kit writes `band` in `verdicts.tsv` where the total failed and the elements did not: a word that every version of `pilot-results` knows
Rejected:  exit 4 before 5: a pipeline may read 5 today
```

## Required Fix

Each says what is so.

## Out of Scope

Which gate is judged first.

## Acceptance Test

A guard for each line, red on today's words.

## Outcome (round 367, 2026-12-30)

```text
1  "...: it used no more CPU time to match ... No gate fails for that alone, though one on the total or the efficiency can"; `pilot.md` says the same
2  "... withheld ...; a gate by `--band-from-class` can fail all the same, where a faster build did the same work."
3  exit 5 as before; stderr has "Regression gate FAILED" beside "Efficiency gate FAILED"
4  "verdict exit 4 (judged by its total)", and `band` in the file
5  gone since `UX-4381` ("this comparison was given no record of the files that the candidate opened"); it had no guard, and has one now
6  "no process was recorded, so there is nothing to say of one."
7  the first kept build of a class gets a comment, NOT JUDGED and why. `verdicts.tsv` gets no line for it, as before
8  "kept .../review/default/20261230T222547Z.bga-bundle.tar.gz", and no line with a path that is gone
9  "not judged"; "1 task is reported SHORTER"; "0 earlier builds have CPU times read as this one's were, with the ptrace spine or without it, 10 are needed"
```

The kit ran 13 real builds of a small project: 7, 8 and 9 read as above.

**Mutations**, each old wording or rule put back alone: 12 of 12 red (1, 2, 3, 4, 5, 6 twice, 7, 8, 9 three times).

**Deviation:** none.
