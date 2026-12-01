# UX-1455: the broker's own sandbox-exit leak row stops the broker on its next tick

**Priority:** High | **Status:** 🟢 Done | **Depends on:** UX-854 | **Blocks:** — | **Found by:** UX-1454's random walk, 2026-11-30 | **Serves:** every `--plan` capture where a sandbox exits holding a token | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_sandbox_exit_leak_does_not_stop_the_broker.py`

## Motivation

`Broker.note_done` writes `{"event":"leaked","pid":null,...}` for tokens
a sandbox died holding. The next tick's wrapper audit parses every row
with `int(row["pid"])` and catches only `ValueError`/`KeyError`:

```text
{"event":"leaked","element":"a.bst","pid":null,"tokens":1,...}
tick raised TypeError int() argument must be a string, a bytes-like object or a real number, not 'NoneType'
```

In a capture that exception ends the broker's daemon thread: no grant
reaches any proxy for the rest of the run, and nothing says so.

## Decomposition

Input classes: a `pid: null` row; a wrapper row with a dead real pid
after it. Journey: `bga capture run --jobserver auto --plan
analyze.json` where one sandbox exits holding a token.

## Required Fix

`_outstanding_wrapper_holders` skips a row whose pid is not a number.

## Out of Scope

Who owns the `leaked` row shape: UX-1451 decides the audit's key.

## Acceptance Test

After a sandbox-exit leak, the next tick still grants, the running
thread is alive three intervals later, and a dead wrapper holder logged
after it is still refilled.

## Outcome

## Outcome (round 179, 2026-11-30) — 🟢 Done

**Premise:** held — the tick after a sandbox-exit leak raised, and the thread died.

### The gap, measured

```text
$ git stash -- tools/jobserver/pool.py
$ python3 -m pytest -q tests/unit/test_a_sandbox_exit_leak_does_not_stop_the_broker.py
3 failed
```

All three raise `TypeError` from `int(None)` on the broker's own row; the
thread case finds the thread dead after three intervals.

### After

```text
$ python3 -m pytest -q tests/unit/test_a_sandbox_exit_leak_does_not_stop_the_broker.py tests/unit/test_the_broker_grants_by_slack.py tests/unit/test_a_leaked_token_is_refilled.py
22 passed in 3.56s
```

### Mutations verified red and reverted (1)

| # | mutation | reddened |
|---|---|---|
| A1 | `TypeError` dropped from the skip | 3 of 3 |

The third case is the opposite direction: a dead wrapper holder logged
after the `null` row must still be refilled, so the skip cannot be
widened into skipping the read.

### Owner review of `0ced0dea` (2026-12-01)

Held: the exit refund and the audit paid one holder twice (B granted 5 of 3). `note_done` now writes a `closed`
row (`cause: sandbox_exit`, no tokens moved) for every outstanding holder of the element - by its row's
`element`, else the pid map for a host pid - so the audit never sees it again. Mutation: no `closed` rows -
2 of 5 red, `test_a_holder_its_sandbox_exit_paid_is_never_paid_again[row|pid_map]`.

### Deviation from the Required Fix

None.
