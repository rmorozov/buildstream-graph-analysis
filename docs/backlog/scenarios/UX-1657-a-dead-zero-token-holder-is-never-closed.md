# UX-1657: a dead zero-token holder is never closed

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the steward's breaker pass on the integrated round, 2026-12-04 (`realaudit.py`, /mnt/project-files/steward-breaker-2026-12-04/) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — not started; the Acceptance Test names the guard to write

## Motivation

A `bga-token` whose budget expired writes `acquire tokens:0`; SIGKILLed then, it has no release row.
`_put_tokens(fd, 0).landed == 0` hits `if not landed: continue` (`tools/jobserver/controller.py:405`,
`broker.py:374`, `388`), so the hold stays open, is re-tested every pass and counted in every final row's `holders`.
`realaudit.py` (compiled `token.c`, ~60 SIGKILLs over 6 s): 8 of 8 final rows read `holders` 14-29 with
`outstanding 0`. Conservation held in all 8.

## Decomposition

surfaces: the dead-holder loops in `tools/jobserver/controller.py:405` and `broker.py:374`, `388`
guards: a SIGKILLed client whose last row is `acquire tokens:0`
gap: `landed == 0` skips the close, so the hold is re-tested forever
track: judgement — whether a `closed` row with zero tokens is a refund the audit counts

## Required Fix

Close a dead holder that owes zero tokens with a `closed` row instead of skipping it.

## Out of Scope

Holders that owe tokens, which the refund path already closes.

## Acceptance Test

A unit test: a dead pid with `acquire tokens:0` leaves `holders` 0 after one audit pass. Mutation: restore the
`continue` (red).

## Outcome (round 193, 2026-12-04) — 🟢 Done

**Premise:** held — a dead `acquire tokens:0` holder stays outstanding after an audit pass.

### The gap, measured

```text
$ python3 -m pytest -q tests/unit/test_a_dead_zero_token_holder_is_closed.py   # on main 02686548f's controller.py
E   AssertionError: assert {(27299, '', ...oken', 0, '')} == {}
E     {(27299, '', ''): ('bga-token', 0, '')}
```

`_put_tokens(fd, 0).landed == 0` reached `if not landed: continue`, so the hold was never closed.

### After

```text
$ python3 -m pytest -q tests/unit/test_a_dead_zero_token_holder_is_closed.py
1 passed in 0.18s
```

`audit.py::_closed_empty` closes the hold with `{"event": "closed", "tokens": 0, "cause": "dead_holder"}` in
`PoolController.audit_leaks` and `Broker._audit_wrapper_leaks`, before any write. It is not a `leaked` row, so
`leaks`, `tokens_refilled` and `_refills_by_cause` count nothing for it. The audit reads `closed` rows the same way
it reads a sandbox exit's rows. A second pass writes no second row.

### Mutations verified red and reverted (2)

| # | mutation | reddened |
|---|---|---|
| A1 | the controller's `if not tokens:` branch skipped (`if False:`) | `...after_one_pass[controller]`, 1 |
| A2 | the broker's `if not tokens:` branch skipped (`if False:`) | `...after_one_pass[broker]`, 1 |

The row's own mutation, "restore the `continue`", is an equivalent mutant: a 0-token refund lands 0 and meets the
old `if not landed: continue`. The blind verifier found that the broker's copy had no guard and the walk never
reached it, so the guard is now parametrized over both auditors.

### Deviation from the Required Fix

None.
