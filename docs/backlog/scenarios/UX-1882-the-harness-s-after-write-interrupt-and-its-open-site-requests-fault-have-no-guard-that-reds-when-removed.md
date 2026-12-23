# UX-1882: the harness's after-write interrupt and its open-site requests fault have no guard that reds when removed

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** `UX-1644` | **Found by:** the round-205 verifier on 1c0bbf9e8 | **Serves:** R5 | **Topic:** guards | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

`UX-1644` added an `interrupt-after` placement at read and write sites and `requests.jsonl` as a file-fault target,
reached two ways: a world step between reads, and the admission broker's own open. Two of those four placements
survive their removal:

```text
# round-205 verifier, seeds 0-999 at 1c0bbf9e8
after-interrupt sites landed: reads _read_tokens 63, _drain_proxy 19; writes 0 of 12 write-site interrupts
mutation: _write's after-interrupt `finally` -> pass           196 passed (survives)
mutation: the open-site requests fault `< FILE_P` -> `< 0`     175 passed (survives; the world step alone lands it)
```

Forced at every non-`_send_home` stop-thread write over seeds 0-599, 48 after-writes landed and all were green, so no
defect hides there today; nothing would say if the placement stopped landing.

`UX-2611` removed `requests.jsonl` with the admission broker, so the second mutation has nothing left to survive in; the
after-write placement is what remains.

## Decomposition

surfaces: `tests/jobserver_harness.py`, `tests/unit/test_the_pool_never_holds_more_than_its_ceiling.py`
guards: the reach test counts each placement by its own key
gap: one landed-count key covers two placements
track: bounded

## Required Fix

Count `stop interrupt after` per call (`read`, `write`), and have the reach test assert each lands over the tier's seeds; raise the write odds if the tier lands none.

## Out of Scope

What a landed after-write finds (file it as its own row).

## Acceptance Test

The first survivor mutation above reds the reach test.
