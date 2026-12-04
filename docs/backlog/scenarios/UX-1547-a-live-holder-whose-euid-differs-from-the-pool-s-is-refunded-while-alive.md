# UX-1547: a live holder whose euid differs from the pool's is refunded while alive

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** `UX-1523` | **Found by:** the round-184 `UX-1523` part B opus verifier (HOLD) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `test_1523_a_live_holder_of_another_euid_is_refunded` (`tests/unit/test_the_pool_never_holds_more_than_its_ceiling.py`) — it passes on the refund this task rejects; the fix turns it red and rewrites it

## Motivation

The uid filter skips a holder whose euid is not the pool's, so its `/proc` entry is never read and its sandbox's pid 1
vouches for the namespace without it. The round-184 verifier found the `UX-1523` part B pin named the wrong mechanism
(non-dumpable keeps the directory uid; the real class is a differing euid), and the live holder is refunded anyway.
Measured:

```text
pytest tests/unit/test_the_pool_never_holds_more_than_its_ceiling.py::test_1523_a_live_holder_of_another_euid_is_refunded
1 passed   (run 2026-12-03; the test pins the refund as known, to be filed)
```

## Decomposition

surfaces: the holder filter in `tools/jobserver/pool.py`'s audit
guards: a live holder of another euid is not refunded
gap: the uid filter treats a foreign euid as absent
track: judgement

## Required Fix

Read a live holder's `/proc` entry whatever its euid, and refund only a holder that is dead.

## Out of Scope

The non-dumpable mechanism's rename; the sandbox zombie model.

## Acceptance Test

The named test, rewritten, expects no refund for a live holder of another euid. Mutation: restore the uid filter, and it
reddens.

## Outcome
