# UX-2502: what each further jobserver slot buys on a 16-core, 32-thread host is unmeasured

**Priority:** High | **Status:** 🟡 In Progress | **Depends on:** UX-2501 | **Found by:** Ruslan's second 16-core reading of 2026-12-22 | **Serves:** R4, R5 | **Topic:** capture | **Area:** tools | **Shape:** bounded | **Reading:** owner host

**Guard:** `tests/unit/test_the_giants_time_is_its_compile.py`

## Motivation

`heavy` on a Ryzen 9 5950X (`UX-1280`): auto ran 26.2 jobs against 7.6, 3.4 times the width, for 1.86 times the speed,
1.76 times the compiler CPU and 5.3 times the memory peak. The pool goes to `nproc` = 32 threads; whether 16 slots give
most of that for less is unread, and so is whether bst's own `--max-jobs 32` gives the same without a jobserver.

## Decomposition

surfaces: `graviton_arms.sh`, `tools/owner_reading.py`
input classes: `nproc` under four (a quarter rounds to zero); a host without SMT
guards: the leg asks for four fixed pools and one plain arm; the owner's reading carries it
gap: the wall, CPU and memory at each width

## Required Fix

A `width` leg on the C++ giant: a fixed pool at a quarter, half, three quarters and all of `nproc`, and `plain`, no
jobserver at `--max-jobs nproc`. Then the reading, and a verdict on the pool's default size.

## Out of Scope

Changing the pool's default size before the reading; a server CPU, which needs its own host.

## Acceptance Test

`test_width_sweeps_fixed_pools_beside_plain_make` holds the five arms. Mutation: `plain` without `--max-jobs`, a pool
left dynamic, or a quarter unfloored reddens it. The table of five arms is pasted from the owner's run.

## Outcome (round 240, 2026-12-22, in progress)

The leg is built: `quarter`, `half`, `most`, `full` (fixed pools) and `plain`. Six mutations, each red: `plain` without
`--max-jobs`, a dynamic pool, the quarter unfloored, C units, the leg unnamed in the owner's reading, and `full` named `all`,
which `overhead`'s spine check claims and stops the leg on.

One repeat with BuildStream 2.8.2 on this 4-core container, the giant cut to 8 units (a check that it runs, not a reading):
pools of 1, 2, 3, 4 gave peaks 2, 2, 3, 4 and walls 76.9, 45.9, 36.5, 30.8 s; `plain` peak 4, 27.6 s.

Owed: the owner's run, `python3 tools/owner_reading.py --only width --out reading3.json`.
