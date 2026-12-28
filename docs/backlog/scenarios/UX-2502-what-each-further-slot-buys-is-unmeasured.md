# UX-2502: what each further jobserver slot buys on a 16-core, 32-thread host is unmeasured

**Priority:** High | **Status:** 🟢 Done | **Depends on:** UX-2501 | **Found by:** Ruslan's second 16-core reading of 2026-12-22 | **Serves:** R4, R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** owner:an x86 16-core host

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

## Outcome (round 240, 2026-12-22)

The leg is built: `quarter`, `half`, `most`, `full` (fixed pools) and `plain`. Six mutations, each red: `plain` without
`--max-jobs`, a dynamic pool, the quarter unfloored, C units, the leg unnamed in the owner's reading, and `full` named `all`,
which `overhead`'s spine check claims and stops the leg on.

One repeat with BuildStream 2.8.2 on this 4-core container, the giant cut to 8 units (a check that it runs, not a reading):
pools of 1, 2, 3, 4 gave peaks 2, 2, 3, 4 and walls 76.9, 45.9, 36.5, 30.8 s; `plain` peak 4, 27.6 s.

The owner's run (`reading3.json`, 13:20-13:43Z, Ryzen 9 5950X, 16 cores and 32 threads, three interleaved repeats), medians:

```text
arm        slots   wall s (range)         host cpu s   cc1plus s   mem peak MB   giant s   mean width
quarter        8   139.0 (137.3-139.4)         1089         916          1712     125.2          7.6
half          16    85.8 (85.6-87.2)           1197        1027          4341      72.8         14.8
most          24    81.3 (80.9-86.1)           1602        1402          4861      68.2         21.5
full          32    77.9 (76.9-81.8)           1865        1677          7367      64.9         28.6
plain         32    74.0 (73.7-74.6)           1841        1675          7049      64.0         29.2
```

- 8 -> 16: -38% wall, +10% CPU. 16 -> 32: -9% wall, +56% CPU, +70% memory. The CPU for the same units jumps only past
  the core count, so two threads sharing a core are most of it here; `UX-1280`'s doubt does not hold for this workload.
- `plain` ends 3.9 s before `full` with the same giant span: the jobserver's fixed cost, not its scheduling.

Verdict: the pool keeps `nproc`. The last 16 slots still cut the wall 9%, and one desktop CPU does not set a default for
servers; the guide names `--jobserver N` at the core count for a shared agent. Unread: several wide C++ elements at once,
where `plain` oversubscribes, and a server CPU.
