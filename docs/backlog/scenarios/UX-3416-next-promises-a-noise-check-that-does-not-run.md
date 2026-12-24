# UX-3416: `Next:` promises a check against the store's noise that does not run

**Priority:** Medium | **Status:** 🔴 Not Started | **Found by:** the repeat outsider walk, 2026-12-24, main 5baf534a9, examples/06 renamed (/mnt/project-files/agent-skills-walk-2026-12-24-repeat/) | **Serves:** R1 | **Topic:** cli | **Area:** bga | **Shape:** mechanical | **Reading:** container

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

- **Route:** where the store holds enough earlier runs for `--band-from-class` to accept, the step passes it and keeps the promise. Otherwise it says that two runs are judged on a fixed 1%, and that three or more runs of one build measure the noise.
- Where every timed element kept its key and the settings match (`nothing-rekeyed`), an improved or regressed verdict carries `_shift.undecided`'s sentence on the line under it, whatever the shift was.
- The kind and the exit code stay: comparing one project under two unrecorded settings is a real use.

**Corrected in the round, 2026-12-24:**

- The share line over an unchanged project no longer offers "a change that reaches them all" beside "not the project".
  Where one run built an element alone, it says that, and does not say "not the project".
- `Next:` after `compare` offers no `blast` where both runs built the same elements and no key moved (`bga/next_steps.py`).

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

Close measured, same pairs, and `_compare_step` over 2, 3 and 6 of the walk's runs:

```text
IMPROVED / REGRESSED, and under each: every timed element kept its cache key, so it is the machine or a setting, not the project
2, 3   bga compare @prev @last                    two runs are judged on a fixed 1%; three more runs of one build would measure the noise
6      bga compare @prev @last --band-from-class  judged against the noise of this store's earlier runs
```

Mutation (guard: 22 tests; the rows of the correction last run on those, the rest on the first 18):

| mutation | result |
|---|---|
| the old sentence | 7 failed |
| "a change that reaches them all" back over an unchanged project | 1 failed |
| `blast` offered where nothing was re-keyed | 1 failed |
| the added element not named in the share line | 1 failed |
| an added element counted as nothing re-keyed | 1 failed |
| re-keyed elements counted over the timed ones only | 1 failed |
| the unchanged-project line dropped | 2 failed |
| the band passed whatever the store holds | 7 failed |
| the newest but one counted as a member | 2 failed |
| an incomplete member taken | 1 failed |
| a member of another run mode taken | 1 failed |
| the host not read | 1 failed |
| an added element ignored by the unchanged line | 1 failed |

After the correction, pair `092707Z 092859Z`: `Next:` names `bga correlate` alone; it named `blast` of the largest grower before.

Deviation:

- "Enough" is five runs, not the three `--band-from-class` needs: the band excludes both runs compared, and the printed
  command has to pass as the store stands and after the next capture. An incomplete member also withholds the flag.
- The unchanged line is withheld where either run built an element alone: an added element keeps every other key, and
  `not the project` would be false.
- It follows `withheld == nothing-rekeyed`, so under `--discount-shift=always` or `never`, or across hosts, that mode's
  own line stands.
- `docs/guides/viewer.md` quotes the new sentence (outside the declared files).
- `UX-2905`'s fixtures copy one run, so no key moved; their grower now carries a new key (11 cases lost `blast` without it).
