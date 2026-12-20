# UX-2413: lanes collide on six registers each of them appends to

**Priority:** High | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the workflow review of 2026-12-19 and its advisor pass (Ruslan's thread "Review agentic workflow cost and speed"; doc https://claude.ai/artifact/4Tzjvg2kazhEvMBWofGuou) | **Serves:** every lane that lands while another is open, and the steward | **Topic:** guards | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open

## Motivation

Re-running `git merge-tree --write-tree --name-only` on the catch-up merges of 2026-12-06 to 2026-12-19: 11 of 19
conflict, on 41 paths (by subject match); by first-parent the advisor counts 15 of 24, on 52 paths, 42 of them these six:

| path | conflicts (of 11) |
|---|---|
| `docs/backlog/scenarios/README.md` | 6 |
| `tests/quality_reference.json` | 5 |
| `docs/audits/round-register.md` | 5 |
| `docs/audits/directions-history.md` | 5 |
| `docs/audits/agent-runs.md` | 5 |
| `docs/audits/README.md` | 5 |

It was 40 of 47 paths on 2026-09-23 (`UX-997`). Each conflicted catch-up is a resolution plus one more CI cycle.

## Decomposition

surfaces: `tools/dev_close_task.py` (the index and the registers it derives), `tools/dev_track_cost.py --ledger`, `tools/dev_sizes.py`, the closer's brief, the six files above
guards: two branches each closing a round, merged in either order
gap: every lane appends to the same six files
track: judgement

## Required Fix

A lane writes only files of its own round (its task files, its round document, one runs fragment); the six registers
are derived from those, at merge or on main, never edited on a lane branch. The architect decides per register whether
it is derived in the tree or published to `records`.

## Out of Scope

Code conflicts; `tests/quality_baseline.json`; what each register is read for (ask before deleting one, `UX-1000`).

## Acceptance Test

Two scratch branches that each close a different round merge in both orders with no conflict and
`dev_close_task.py --check` clean; a lane-branch edit to a derived register reds a guard.
