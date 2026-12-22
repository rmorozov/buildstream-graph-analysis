# UX-2610: the patched memory gate counts each build twice

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** `UX-2211`'s design (round 245, 2026-12-22) | **Serves:** R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

`MemoryGate` sizes the memory a pool may use as `per_job x (pool + live + 1 + reserve)`, `live` the running sandboxes,
each with an implicit slot no token names. Under `--bst-patch jobserver` each build's token *is* that slot (one build
rides bst's free one), so the pool's jobs are `pool + 1` whatever `live` reads. A real `PoolController`, 8 live builds
on 8 cores, 1 GiB a job, 12 GiB in all, pool 7 (`maink.py`, in `UX-2211`'s `### Reproduce`):

```text
patched  withhold(7) -> rss_over  1 GiB x 17 > 12 GiB     over(7) -> True
truth    8 jobs run; the next one and the reserve make 10 GiB, which fits
```

So a patched build on a host with less than about 2 GiB a core for a 1 GiB job is held, and `rss_over_width` withdraws
tokens that fit.

## Decomposition

surfaces: `tools/jobserver/memory.py` (`withhold`, `over`), `tools/jobserver/controller.py` (names the mode)
guards: `tests/unit/test_the_pool_withholds_for_measured_rss_with_no_plan.py`
gap: the gate has one implicit-slot rule for two pools that count differently
track: `UX-2211`'s Decision names the parameter (`implicit`: `live` stock, 1 patched, 0 admission)

## Required Fix

The gate takes its implicit count: `live` in a stock run, 1 under the patch.

## Out of Scope

Admission's 0 (`UX-2211`).

## Acceptance Test

The case above holds nothing at pool 7 patched, still holds stock; mutation: `live` under the patch reds it (container).

## Outcome
