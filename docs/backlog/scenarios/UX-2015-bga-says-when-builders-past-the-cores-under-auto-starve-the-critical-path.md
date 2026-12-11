# UX-2015: bga says when builders past the cores, under auto, starve the critical path

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** Ruslan on the backlog overview thread, 2026-12-11 (decision D2 on `UX-2009`: warn now, design the grant order apart) | **Serves:** R5, R4 | **Topic:** analysis | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_builders_past_the_cores_under_a_pool_are_named.py`

## Motivation

`UX-2009` measured examples/13 on CodSpeed x64 (8 usable CPUs, 3 repeats): `off32` 45.72 s, `auto32` 50.62 s
(+10.7%). The pool grants in arrival order, so 24 narrow jobs take tokens the giant on the critical path needs, and
its effective width falls from 7.2 to 5.1. Nothing bga prints tells a reader that the configuration itself is the
cause: the builders line sizes the recommendation, never judges the run's own builders against the cores under
`--jobserver auto`.

## Decomposition

surfaces: `compute_agent_sizing` and the builders note (`bga/correlate.py`), the text and JSON report
guards: a run with builders > usable CPUs under auto and a critical-path element below its declared width; the same
run under off; builders <= CPUs under auto
gap: the run's own builders are never read against its cores when a pool shares them
track: judgement — which evidence names the starvation (the critical element's effective width against its
declared one, or its token waits)

## Required Fix

When a run used `--jobserver auto` with more builders than usable CPUs, and an element on the critical path ran
below its declared width, `bga correlate` and `bga analyze` say so in one line: the builders, the CPUs, the
critical element's effective and declared width, and the builders the sizing rule would use. An instrument only:
nothing changes the pool (`UX-2016` is the intervention).

## Out of Scope

The pool's grant order, `UX-2016`. Off runs, where make's own pools contend without bga's.

## Acceptance Test

The `mixed` leg's `auto32` capture (run 47990286182) yields the line, and `off32` and an `auto` capture at 8
builders do not. Mutation: drop the critical-path condition, and the 8-builder capture reds.

## Outcome (round 212, 2026-12-11) — 🟢 Done

Restores: `bga.correlate.builders_starve_chain` names a run whose builders exceed its usable CPUs (the lower of
`host_cpu_count` and `cpu_budget`) under a pool, when a critical-path element kept under 75% of its declared width
busy. `bga correlate` carries it as the element's `builders-starve-chain` recommendation (text and JSON);
`bga analyze` prints it under the builders block as `As run: ...`. Nothing changes the pool.

```text
$ (fixture: the UX-1359 chain, 32 builders, 2 CPUs, auto) bga analyze builders block
  As run: 32 builders on 2 usable CPUs under --jobserver auto: slow.bst on the critical path kept 1.5 of its
  declared 4 cores busy; this capture does not say why (UX-2016); the sizing rule would use 2 builders
```

UX-2009's x64 readings set the share: giant.bst 5.1 of 8 under auto32 (64%), 7.2 under off32 (90%).

| Mutation | Guard |
|---|---|
| drop the width condition | red: a giant at 7.2 of 8 names a line |
| drop `builders <= cpus` | red: auto at 8 builders on 8 CPUs names a line |

### Deviation from the Required Fix

The Acceptance Test's three captures (run 47990286182's artifacts) are not readable from a session (artifact
downloads are 403); the guard drives the rule on their readings instead.

Codex on #413: the line no longer names grant order as the cause, since UX-2016's Decision falsified it (an empty
pool, not arrival order); it states the reading and leaves the cause unread.
