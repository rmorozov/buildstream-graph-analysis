# UX-2696: bst-examples is the pull request's longest job

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** Ruslan's thread "Speed up our quality gate", 2026-12-22 | **Serves:** every lane's push-to-green cycle | **Topic:** guards | **Area:** tools | **Shape:** judgement | **Reading:** container

**Lows:** `process` · ours

**Guard:** `tests/unit/test_every_example_step_runs_on_one_runner.py`

**Raises:** `tools/dev_bst_examples_spread.py`: a run now has two spans, and the longer one is read.

## Motivation

After `UX-2690` and `UX-2693`, `bst-examples` is the critical path. Of its 15.4 min median, `11-serial-giant` takes 260 s,
`16-memory-bound-giant` 133 s and `06-macro-micro-optimization` 79 s; the other 22 steps take the rest in series.

## Decomposition

surfaces: `.github/workflows/ci.yml` (`bst-examples`), the guards that read its steps
inputs: the steps that read an earlier step's capture; the one artifact it uploads
gap: independent examples run in series
track: judgement

## Required Fix

Two or three runners take independent groups of examples. A step that reads another's capture stays beside it.

## Out of Scope

Which examples run.

## Decision

Two groups, by a condition on each step of the one job: the setup is written once, and a guard can evaluate every condition. `graphs` holds the examples 01 to 06, 12, 18, 19 and 20; `giants` holds 10, 11, 13 to 17 and the scenario lab.
Three groups would each repeat the 45 s of setup to end before `bst-tests`, which already takes as long as two.

## Acceptance Test

Every step runs in exactly one group; the job's wall is pasted before and after.

## Outcome (round 355, 2026-12-30)

Before, the median and the longest of 10 pull request runs of 28 and 29 December; after, run 52644965936 of this round's pull request (`ce081c552`):

```text
                        before            after
bst-examples            12.9 (18.1) min   -
bst-examples (graphs)   -                 5.8 min
bst-examples (giants)   -                 6.1 min
one runner on main      620-964s          -
```

Every step runs in exactly one group on a push to `main`, evaluated by the guard (`test_a_step_runs_on_exactly_one_runner`), and steps that name one example share a runner.

**The wall of the run did not shrink by as much**: GitHub gives this account 20 runners at once, two other pull requests were running, and `giants` waited 6.6 min for one (`UX-4360` has the times).

**Mutations**, each red:

```text
a step without its group      2   a misspelt group              2   a reader on the other runner  1
one artifact name for both    1   the notices on the other      1   a third runner no step names  1
the first runner read         1   a failed runner read          1
```

**Deviation:** `dev_bst_examples_spread.py` reads the longer of the two runners from now on. The stored range (620-964s) is of the one runner and stays until it is fetched again.
