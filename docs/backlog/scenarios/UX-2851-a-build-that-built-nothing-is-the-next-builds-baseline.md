# UX-2851: a build that built nothing is the next build's baseline and reads as a failed hook

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the outsider walk's round 5, 2026-12-23 (`/mnt/project-files/outsider-walk-2026-12-23/`) | **Serves:** R1, R3 | **Topic:** capture | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_run_that_built_nothing_is_no_baseline.py`

## Motivation

After a 2 s build with everything cached, the next real one is compared with it: "DIFFERENT WORK +9666.8%, 1.99 s →
194.36 s". Its changed list leads with elements of 0 to 1 s ("all.bst: appeared (0.00s)") and leaves out the 65 s
ones.

The cached run's own report says that Plane 2 recorded no process because of its flags or "a hook that failed to
attach". It never says that nothing was built, which the scheduler log holds, and its headline is "Neither the chain
nor the scheduler can be named".

## Decomposition

surfaces: the `@prev` choice in the snapshot's store, `bga/plane2.py`'s empty message, the headline, `compare`'s changed list
inputs: nothing built, one element built, a failed first element, a hook that really failed
journey: rebuild after a change
gap: the commonest build in a working day breaks the next one's comparison

## Required Fix

The snapshot compares with the last run that built something and names the one it skipped. A run with no build span
says "everything was cached". The changed list is ordered by time.

## Out of Scope

Pruning cached runs from the store.

## Acceptance Test

Build, build again, change one element, build: the third report's baseline is the first run. The cached run's report
does not mention the hook, and a run with build spans and no processes still does. Restoring the plain previous run
reddens it.

## Outcome (round 264, 2026-12-23)

The comparison after a build walks back past a run whose trace holds no BUILD task, as it does past an unfinished one, and
says which it skipped and why. `prune` keeps the run it walks back to. A run that built nothing says "Everything was
cached" in its headline and in the Plane 2 section; the hook is named only where something was built and no process seen.
An element only one run built sorts by its own time, in the list and in the "different work" line.

The three stored runs of the 300-element project (cold, nothing built, one element changed):

```text
_healthy_baseline([20261223T062136Z, 20261223T062757Z])
before  20261223T062757Z, the 2 s run with everything cached
after   Comparing against 20261223T062136Z rather than the previous snapshot: 20261223T062757Z built nothing,
        everything was cached (UX-2851).

python3 -m bga.cli analyze .bga/runs/20261223T062757Z/run
before  Neither the chain nor the scheduler can be named the constraint: this run did not record the durations ...
after   Everything was cached: this run built nothing, so there is no chain or schedule to judge.

python3 -m bga.cli compare .bga/runs/20261223T062757Z/run .bga/runs/20261223T062830Z/run, the changed list
before  all.bst: appeared (0.00s), m014.bst (0.00s), m033.bst (1.00s)
after   m191.bst: appeared (65.35s), m117.bst (58.85s), m177.bst (58.05s)
```

`python3 -m pytest -q -n0 tests/unit/test_a_run_that_built_nothing_is_no_baseline.py` prints `7 passed`; under each
mutation:

| mutation | output |
|---|---|
| the plain previous run is the baseline again | 3 failed, 4 passed |
| the cached run's report blames the hook | 1 failed, 6 passed |
| the headline does not say that everything was cached | 1 failed, 6 passed |
| the changed list is alphabetical | 1 failed, 6 passed |
| `prune` drops the run the next build compares with | 1 failed, 6 passed |

Deviation: a typed `@prev` still means the previous run. The graph a snapshot reuses may still come from a cached run.

After CI (`test_the_two_line_loop_on_a_real_build`): a run that itself built nothing was compared with the last real build
and refused as another kind of run. It goes against the run before it again (`_baseline_for`).
