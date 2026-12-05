# UX-1666: the adaptive borrow width test fails one in six whole-file runs

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the steward's integration of 381+382 and deep breaker on e685ac37 (`flaky.sh`, `loaded.sh`, /mnt/project-files/steward-breaker-2026-12-04/brkc3/) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_makes_own_width_is_a_ceiling_inside_the_pool.py::test_adaptive_borrows_past_n_under_an_idle_parent_and_a_fresh_green_gate_or_none`

## Motivation

`tests/unit/test_a_makes_own_width_is_a_ceiling_inside_the_pool.py::test_adaptive_borrows_*` failed with "2: adaptive
held -j2 with three idle tokens" in 1 of 2 and 1 of 6 whole-file `-n auto` runs on the merged tree, 0 of 5 on main;
0 of 20 alone on either tree, 0 of 10 with four CPU burners. The merged file has 228 cases against main's 166 (62 from
round 194). Suspect: concurrent xdist workers in the same file, not isolated.

## Decomposition

surfaces: `tests/unit/test_a_makes_own_width_is_a_ceiling_inside_the_pool.py`
guards: whole-file `-n auto`, alone, under CPU burners
gap: the asserted width depends on worker scheduling
track: judgement — isolate the starvation first

## Required Fix

The test reads the width it asserts from the run itself, not from a wall-time window another worker can starve.

## Out of Scope

The adaptive policy.

## Acceptance Test

20 whole-file `-n auto` runs: 0 fail. Mutation: the starvation reproduced deterministically reds the old test.

## Outcome

Round 198. Reproduced with the rows and the widths log in the message (`whole.sh`, scratch): 1 of 8 whole-file
`-n auto` runs, `[green]`. The relay had borrowed - its rows held all three parent tokens (top 3, `-j2`'s N-1 is 1)
- while the width peak stayed 2: make ran one job at a time, each job's `ld.lld` wrapper taking the token make
would have started a second job on as its own second thread.

```text
rows   acquire 59.935, 59.945, 59.956 (3 held) ... release 65.669
widths +2 .966 -2 .570, +2 .582 -2 1.187, ... one job at a time, width 2
```

The peak read a proxy for the claim. The borrow test now reads the relay's own books: the most tokens its rows
held at once is above N-1 (`_held_top`); the hold tests add that it stays at N-1.

After: 20 whole-file `-n auto` runs (`whole.sh`, two batches of 10), 228 passed each, 0 fail.

| Mutation | Guard |
|---|---|
| `relay_borrows` returns 0 | red: `[green]`, `[None]` |
| `relay_borrows` ignores the gate | red: `[red]`, `[stale]`, `[missing]` (the peak, then the top) |

Deviation: the Acceptance Test's deterministic starvation is not built; the failing run's own rows are the
witness that the old assertion read the width, not the borrow.
