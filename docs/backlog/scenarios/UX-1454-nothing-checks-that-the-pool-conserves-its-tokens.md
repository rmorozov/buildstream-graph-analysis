# UX-1454: nothing checks that the pool conserves its tokens, so a client returning more than it took grows the pool for the rest of the run

**Priority:** High | **Status:** 🟢 Done | **Depends on:** UX-849, UX-845 | **Blocks:** — | **Found by:** the jobserver corner-case inventory, 2026-11-30 (Ruslan's thread) | **Serves:** every `--plan` capture, and every inflation another defect causes | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_the_pool_never_holds_more_than_its_ceiling.py`

## Motivation

Vault + proxies + held = ceiling - 1 is the jobserver's one invariant,
and no code or guard reads it. `Broker.note_done` writes back whatever
it drains:

```text
granted {'a.bst': 3} global 0 proxy 3
after done global 6 (ceiling-1 = 3)
pool believed 3 actual readable 6
```

UX-1450 and UX-1451 each inflated the vault the same way, and nothing
said so.

## Decomposition

Input classes: an honest return; a surplus return at sandbox exit; a
vault above the controller's pool; tokens out with clients; a seeded
random walk of take, return, mint, crash, done and tick. Journey: `bga
capture run --jobserver auto --plan analyze.json`.

## Required Fix

`note_done` returns at most what it granted and logs the rest as a
`surplus` row. `PoolController` reads the vault after each tick and
names a reading above its pool once per growth, without absorbing it -
`test_a_stray_token_at_the_floor_is_left_untouched` holds that choice.

## Out of Scope

Absorbing a controller-side surplus, and the report line that would
show it (the stats proposal in the thread's scenario document).

## Acceptance Test

A client's three surplus tokens never reach the vault and one `surplus`
row names them; an honest return logs none; a controller writes one row
per growth and none for tokens out with clients; twenty seeded walks of
400 steps hold the sum after every step and end with every token home.

## Outcome

## Outcome (round 179, 2026-11-30) — 🟢 Done

**Premise:** held — three minted tokens took the vault from 3 to 6, silently.

### The gap, measured

```text
$ git stash -- tools/jobserver/pool.py
$ python3 -m pytest -q tests/unit/test_the_pool_never_holds_more_than_its_ceiling.py
24 failed in 0.32s
```

All twenty seeded walks end with the vault above `ceiling - 1`; the four
named cases fail on the minted tokens or on the counters that did not
exist.

### After

```text
$ python3 -m pytest -q tests/unit/test_the_pool_never_holds_more_than_its_ceiling.py <the seven pool, broker, leak, memory and ledger guards>
94 passed in 5.89s
```

### Mutations verified red and reverted (4)

| # | mutation | reddened |
|---|---|---|
| A1 | the old `pool.py` | 24 of 24 |
| A2 | `note_done` writes back the surplus too | 21: the surplus case and all 20 walks |
| A3 | `_note_surplus` reads no surplus | 1: one row per growth |
| A4 | `_note_surplus` forgets to subtract the pool | 2: tokens out with clients read as surplus |

UX-1455 was found by this guard's walk before it could pass: the first
sandbox-exit leak ended the broker on the next tick.

**Verifier hold, answered.** "Once per growth" is a new high-water mark.
The controller cannot see tokens clients hold, so a vault that inflates,
lends the extra out and inflates again reads the same height twice; its
`surplus` row is a lower bound on what was minted, never an exact count.
The broker's `surplus`, read at sandbox exit against `granted`, is exact.

### Deviation from the Required Fix

None.
