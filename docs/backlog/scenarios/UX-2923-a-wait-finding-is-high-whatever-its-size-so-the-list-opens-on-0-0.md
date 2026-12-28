# UX-2923: a wait finding is High whatever its size, so the list opens on 0.0%

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the `bga view` design review, round 266, 2026-12-23 (`/mnt/project-files/view-ui-review/round-266/`) | **Serves:** R1 | **Topic:** analysis | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_size_decides_what_is_shown_first.py`

## Motivation

The first finding of L is "High 0.0% of wall-clock time is the biggest wait category, under 1%", of F "High 0.1%", and
of D "High 2.2% of wall-clock time is resource wait (4.7 min)". On F it stands above the 38.2 min joint saving. F also
opens with "High 2 builders: graph binds — below the 4 configured", whose step saves no time.

F, L, D: freedesktop-sdk captures 50603910266, 47211049173, 46757126385; S: `bga gen-synthetic --store --seed 1 --layers 40
--width 60 --workload binaries`; N: the 300-element project, 4 builders x 4 jobs on 4 cores. Page code: PR 470 at `8eaa1ca87`.

## Decomposition

surfaces: the `execution-bound`, `wait-category` and `capacity-recommendation` severities in `bga/findings.py`
inputs: a wait share of 0%, 2% and 90%; fewer builders advised at no change in wall
journey: reading the findings
gap: severity is set by the kind of finding and not by its size

## Required Fix

Severity follows what the finding is worth on this run. An absence of waiting is a note under the finding it
supports.

## Out of Scope

The order of the hero (`UX-2848`).

## Acceptance Test

On the chain-bound pages no High finding opens with a share under 5%, and on the core-bound one the 87.2% wait stays
High; restoring the constant severity reddens it.

## Outcome (round 268, 2026-12-23)

Before is `8eaa1ca87`, after is this commit; read in the browser and in `bga analyze`.

```text
first finding   before                                        after
L               High "0.0% of wall-clock is the biggest wait"  High "100.0% of the 2 h 19 min critical path is 2 elements"
F               High "0.1%"                                    High "93.7% of the 54.0 min critical path is 4 elements"
D               High "2.2% ... resource wait"                  High "63.3% of the 3 h 27 min critical path is 4 elements"
N               High "87.2% ... resource wait"                 the same
```

Fewer builders that the graph binds is Info; it is High where more of them contend. The two lines, 15 and 5, are chosen, not measured.

`python -m pytest -q tests/unit/test_size_decides_what_is_shown_first.py` prints `14 passed`; under each mutation:

| mutation | first red |
|---|---|
| `execution-bound` High again | `test_a_wait_under_five_percent_is_a_note[0.0]` |
| every wait High | the same, [0.022] |
| a graph-bound recommendation High | `test_fewer_builders_is_high_only_where_more_of_them_contend` |
