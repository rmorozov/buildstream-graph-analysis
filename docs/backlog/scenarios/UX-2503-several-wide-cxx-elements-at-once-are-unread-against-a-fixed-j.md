# UX-2503: several wide C++ elements at once are unread against a hand-picked `--max-jobs`

**Priority:** High | **Status:** 🟡 In Progress | **Depends on:** UX-2502 | **Found by:** Ruslan's `width` reading of 2026-12-22 | **Serves:** R4, R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** owner:an x86 16-core host

**Guard:** `tests/unit/test_the_giants_time_is_its_compile.py`

## Motivation

`UX-2502` read one wide element alone: plain `--max-jobs 32` ended 3.9 s ahead of a 32-slot pool, the giant's span equal.
A pool can only pay where the number of ready wide elements changes during the build, since a fixed `-j` multiplies by
it. `twogiants` is two equal C elements, where one hand-picked `-j` is right throughout.

## Decomposition

surfaces: `examples/14-two-giants/elements/uneven*.bst`, `graviton_arms.sh`, `tools/owner_reading.py`
input classes: `nproc` 1 (shares round to zero); four ready elements, then one
guards: five arms, the plain ones with their `--max-jobs`; four unequal elements with no edge between them
gap: the wall, CPU and memory of each arm

## Required Fix

An `uneven` leg: four C++ elements of 256, 128, 64 and 32 units, ready together at 4 builders. Arms: `--max-jobs` at a
quarter, half and all of `nproc` with no jobserver; `auto`; a fixed pool at half. Then the reading.

## Out of Scope

Changing the pool's default size; a server CPU.

## Acceptance Test

`test_uneven_sets_fixed_jobs_beside_the_pool` holds the arms and `test_the_uneven_elements_differ_in_length_and_are_ready_together`
the graph. Mutation: a plain arm without `--max-jobs`, a dynamic half pool, or an edge between two elements reddens one. The
five-arm table is pasted from the owner's run, with whether any fixed `-j` matches the pool.

## Outcome (round 240, 2026-12-22, in progress)

The leg is built. One repeat ran all five arms with BuildStream 2.8.2 on a loaded 4-core container, the elements cut to 12, 6,
3 and 2 units: a check that it runs, not a reading. Six mutations, each red: a plain arm without `--max-jobs`, a dynamic half
pool, the quarter unfloored, an edge between two elements, the leg's arms reordered, and the leg left on example 11.

Owed: the owner's run, `python3 tools/owner_reading.py --only uneven --out reading4.json`.
