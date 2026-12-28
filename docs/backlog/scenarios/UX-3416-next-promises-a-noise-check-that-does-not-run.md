# UX-3416: `Next:` promises a check against the store's noise that does not run

**Priority:** Medium | **Status:** 🟢 Done | **Found by:** the repeat outsider walk, 2026-12-24, main 5baf534a9, examples/06 renamed (/mnt/project-files/agent-skills-walk-2026-12-24-repeat/) | **Serves:** R1 | **Topic:** cli | **Area:** bga | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_the_compare_step_says_how_it_judges.py`

## Motivation

`snapshot` and `analyze` print `Whether it helped, judged against this store's noise` over `bga compare @prev @last`. That command reads no store:
with no `--baseline-run` it uses the fixed 1%. Two builds of one unchanged project then read as `IMPROVED (-1.6%)` and `REGRESSED (+4.5%)`
(`out/08`, `out/09`). `compute_band`'s own docstring measured a 1.8% standard deviation on this example.

## Decomposition

surfaces: `_compare_step` in `bga/findings.py`; the verdict text of `bga/compare.py`
inputs: a store with 2, 3 and 6 runs that pair; a declared build class and none; every timed element with the same key
journey: R1 follows `Next:` after a second build
gap: the sentence names a method the command does not use

## Required Fix

The step says what its command does, and a verdict over two runs of unchanged elements says that the project did not change.

## Decision

Files: bga/findings.py, bga/compare.py, bga/shift.py, docs/guides/cli.md, tests/unit/test_the_compare_step_says_how_it_judges.py
Guard: `tests/unit/test_the_compare_step_says_how_it_judges.py`
Mutation: the old sentence; the unchanged-project line dropped
Model: sonnet, high

- **Route:** the step is `bga compare @prev @last` in every store. Its sentence says what that reads: the elements that did
  not change where they can say, else the fixed 1%; and that runs of one unchanged build, as `--baseline-run`, measure noise.
- Where every element of either run is in both with the same key and the settings match (`nothing_rekeyed`), an improved or
  regressed verdict carries `_shift.undecided`'s sentence on the line under it, and `Next:` offers no `blast`.
- Where only the timed elements all kept their key, the line says an element was re-keyed, added or removed instead.
- The kind and the exit code stay: comparing one project under two unrecorded settings is a real use.

**Corrected in the round, 2026-12-24:** passing `--band-from-class` where a store held enough runs was wrong: earlier runs
are other versions of the project, not its noise, and the printed command could refuse after the next capture.

## Out of Scope

Changing the 1%. Reading a band from the store without being asked.

## Acceptance Test

With two runs the step names the fixed 1%; with enough it runs the band and the printed command exits without a refusal; two builds of one project print the unchanged-project line.

## Outcome

Gap measured, at `ddce7e31f`: `Next:` read `Whether it helped, judged against this store's noise` over `bga compare @prev @last`,
which reads no store. On the walk's runs, unchanged builds:

```text
092707Z 092820Z   IMPROVED  -1.6%    (nothing under the verdict)
092820Z 092859Z   REGRESSED +4.5%    (nothing under the verdict)
```

Close measured, same pairs, and the step over 2 and 5 runs:

```text
IMPROVED / REGRESSED, and under each: every timed element kept its cache key, so it is the machine or a setting, not the project
2, 5   Whether it helped, read against the elements that did not change where they can say, else a fixed 1% — run it in <project>.
       Three or more runs of one unchanged build, passed as --baseline-run, measure the noise.
           bga compare @prev @last
```

Pair `092707Z 092859Z`: `Next:` names `bga correlate` alone; it named `blast` of the largest grower before.

Mutation (guard: 14 cases, inside the 78 of `UX-3415`'s table):

| mutation | failed |
|---|---|
| the old sentence | 2 |
| `--band-from-class` back on the step | 2 |
| "not the project" read from the timed elements only | 3 |
| "a change that reaches them all" back over an unchanged project | 1 |
| `blast` offered where nothing was re-keyed | 1 |
| the changed-element reason not said | 2 |
| an added element counted as nothing re-keyed | 1 |
| the unchanged-project line dropped | 2 |

Deviation:

- The unchanged line follows `withheld == nothing-rekeyed`, so under `--discount-shift=always` or `never`, or across
  hosts, that mode's own line stands.
- `docs/guides/viewer.md` quotes the new sentence (outside the declared files).
- `UX-2905`'s fixtures copy one run, so no key moved; their grower now carries a new key (11 cases lost `blast` without it).
- The Acceptance's "with enough it runs the band" is withdrawn: the store's earlier runs are other versions of the project.
