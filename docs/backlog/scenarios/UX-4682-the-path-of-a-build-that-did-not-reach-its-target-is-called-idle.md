# UX-4682: the path of a build that did not reach its target is called idle

**Priority:** High | **Status:** 🟢 Done | **Depends on:** UX-4468 | **Found by:** walk seed 15, finding 7, 2027-01-01 | **Serves:** R1, R4 | **Topic:** analysis | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_the_critical_path_waits_for_what_the_build_waited_for.py`

**Raises:** `bga/analyzer.py`: the build is walked back from where its work ended.

## Motivation

A build of eight elements in which `app.bst` failed after 21 s of work, as `bga snapshot` told it:

```text
THIS BUILD DID NOT FINISH: zero execution was measured on the critical path ... a build that could not run
$ bga analyze RUN --format json     (the attribution, in us)
v0.11.0          execution_on_chain 21300000   idle 0
main 3292fb3d4   execution_on_chain 0          idle 21300000
```

The walk starts at the target. The target had a fetch and no build, and `UX-4468` rightly took away the edge into an element that did not run, so nothing led back to the work. A build stopped by a Ctrl-C read so in 0.11.0 too.

## Decomposition

surfaces: `bga/analyzer.py`
inputs: a build whose last element failed, one stopped before its target, a finished one, one whose target was pulled
track: judgement

## Required Fix

Where a target was neither built nor pulled, the walk starts at the builds that ran.

## Out of Scope

The critical path itself, which was right; a build of nothing but cached elements, which has no work to walk.

## Acceptance Test

A failed and a stopped build have their path's time as execution and no idle time; a finished build reads as before. Mutation: the new starts removed.

## Outcome (round 383, 2027-01-01)

**Premise:** held. Four builds of the walk's project, before and after, `execution_on_chain` and `idle` in seconds:

```text
failed at app.bst     0 / 21.3  ->  21.3 / 0          stopped     0 / 10.4  ->  10.4 / 0
```

The other two, both failed (2.8 and 4.55 s), go the same way, and a finished build of the same project keeps 11.55 / 0.
The attribution of the 45 captures of real projects at hand (rounds 303, 358 and 360) is the same on both trees.

On `bga gen-synthetic RUN --seed 1 --layers 20 --width 200`, 4,000 elements, two runs each, main first: `bga analyze` 9.65 and 9.79 s, then 9.51 and 9.46 s; `bga view --export` 11.38 and 11.17 s, then 11.49 and 11.57 s.

### Mutations verified red and reverted (3)

| # | mutation | reddened |
|---|---|---|
| M1 | no start but the targets | the failed and the stopped build, and the one whose path waited: 0 s of execution |
| M2 | the builds that ran are starts in every build | both finished builds: 60 s for 32 |
| M3 | a pulled target counts as not reached | the build whose target was pulled: 60 s for 32 |

### Deviation from the Required Fix

None.
