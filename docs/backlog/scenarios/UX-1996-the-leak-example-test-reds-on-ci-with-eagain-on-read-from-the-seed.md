# UX-1996: `test_the_leak_example_refunds_only_the_dead_holder` reds on CI with EAGAIN on `os.read` from the seed

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the merge steward | **Serves:** R4 | **Topic:** guards | **Area:** unassigned | **Shape:** judgement | **Reading:** runner: test

**Guard:** `tests/unit/test_the_leak_example_refunds_only_the_dead_holder.py::test_a_take_waits_for_a_byte_the_pool_has_not_got_yet`

## Motivation

`test_the_leak_example_refunds_only_the_dead_holder` (the `audits_the_dead_holder[1]` case) reds on CI with EAGAIN on `os.read` from the seed, and goes green on re-run. Sightings: #368 (UX-1591), #398, and the steward's round on 2026-12-06.

## Required Fix

Reproduce under load. Then either make the test wait on the condition it asserts, or name the race in the task file. Never skip the test.

## Out of Scope

Other load-sensitive tests.

## Acceptance Test

20 runs under `stress -c 4` (or 4 parallel `pytest -n 4` runs) give 0 failures, and the fix's mutation reds it.

## Outcome (round 212, 2026-12-11) — 🟢 Done

**Premise:** held — `_Sandbox` read the seeded pool with one nonblocking `os.read`, so a moment with the pool empty
(a broker holding a grant, the seed not yet written) raised EAGAIN, and a re-run found it full.

Restores: the stub sandbox waits on the condition it needs, a byte in the pool (`_take`: select then read, 10 s),
and fails with the same EAGAIN only past that.

| Mutation | Guard |
|---|---|
| `_take` is the plain `os.read` again | red: `BlockingIOError: [Errno 11]` on a byte written 0.3 s late |

```text
$ 20 x `pytest -n4 tests/unit/test_the_leak_example_refunds_only_the_dead_holder.py`, four `while True` burners
runs passed 20 failed 0   (28 passed each, 10.0-11.2 s)
```

### Deviation from the Required Fix

The CI EAGAIN did not reproduce on this container under load before the fix either; the race is named (the
nonblocking read against a momentarily empty pool) and the guard drives it with a byte written 0.3 s late.
