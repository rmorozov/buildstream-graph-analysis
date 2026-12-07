# UX-1822: a holder killed between the controller's stop audit and its final row reads live

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** `UX-1723` | **Found by:** round 202's UX-1723 verifiers (`ux1822_test_zz_verify_after_audit.py`, /mnt/project-files/round-202-filings/) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — not started; the Acceptance Test names the guard to write

## Motivation

`UX-1723` makes a final row unknown when the stop audit read nothing. A holder that takes a token, writes its
acquire and is killed after the stop audit's read but before `_write_final` counts the vault still reads balanced:

```text
# the verifier's test, case [PoolController._write_final], fault hook on actor.inside(where); 973fd4d6 and round 202 alike
Violation: a controller final row says balanced, vault 8, pool 9
```

The walk cannot reach it: the world is frozen from shutdown on (`step(world=False)`).

## Decomposition

surfaces: `PoolController.stop` and `_write_final` in `tools/jobserver/controller.py`
guards: the verifier's schedule as a unit test
gap: the final row's read is later than the audit that judged it
track: judgement - audit the final row's own read, or read the books unknown when a holder the audit judged live is gone at the final read

## Required Fix

A controller final row never reads balanced when a holder it books as outstanding died after the audit that judged it.

## Out of Scope

The broker's final row.

## Acceptance Test

The schedule as a unit test: balanced False or None, never True. Mutation: the final row trusts the stop audit's judgement again (red).
