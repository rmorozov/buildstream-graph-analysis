# UX-2335: C3 cannot judge a pool whose clients are all plain make, because make writes no ledger rows

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** lane L's real-bst runs, 2026-12-19: C3 `unjudged` (no acquire rows) on every `auto` run of a make-only topology, `pass` on `patched` only through bst's scheduler rows | **Serves:** R4, R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** tests/unit/test_c3_judges_a_make_only_pool_from_the_vault.py

## Motivation

C3 pairs `acquire` rows with releases or refunds. Only bga's wrappers, relays and the patched scheduler write them; a
plain make reads tokens off the pool's pipe without a row. On the generated topologies (make only) every `auto` run's C3
is `unjudged`, so the lab's leak checker never judges the arm it was built to watch.

## Decomposition

surfaces: `tools/vcpu/checks.py` (`c3`), `tools/vcpu/topology.py` (a wrapped tool per element, or a relay)
guards: a make-only auto run either reads C3 from another plane (the vault at close against held tokens) or the topology carries a wrapped client
gap: the leak checker reads one plane that make never writes
track: judgement

## Required Fix

Decide: C3 reads the vault at close against the seed and moves (C1's reckoning) when no client wrote rows, or the
generator gives each element a wrapped link (`ld` under bga's wrapper) so rows exist.

## Out of Scope

The wrappers' own row format.

## Acceptance Test

A make-only `auto` run's C3 reads `pass` or `fail`, never `unjudged`, and a planted lost token reds it.

## Outcome (round 236, 2026-12-20) — 🟢 Done

**Premise:** held. On a make-only topology C3 had no row to pair, so every `auto` run read `unjudged`.

### The gap, measured

```text
round 230's sweep: 11 unjudged runs, every one C3 ("no acquire rows: a ledger with none cannot pair anything")
```

### After

```text
round 236's sweep, 36 pool-arm runs: C3 pass 30 (20 on the vault plane, 10 on rows) · unjudged 6 (all harness-refused)
$ pytest -q tests/unit/test_c3_judges_a_make_only_pool_from_the_vault.py
7 passed
```

With no acquire row C3 reads the vault at close against the seed plus the moves (`held_at_close`, C1's reckoning):
a token not home fails it as held by a client that writes no rows, one over the pool as minted.

### Mutations verified red and reverted (3)

| # | mutation | reddened |
|---|---|---|
| A1 | no acquire rows reads `unjudged` again | 6 of 7 |
| A2 | a held token ignored | 1 of 7 |
| A3 | `read_run` stops passing `vault_close` | 1 (`test_a_make_only_run_reads_c3_from_the_capture_s_vault_through_judge`) |

### Deviation from the Required Fix

The vault route, not a wrapped link per element: it needs no change to the topology, and C3 and C1 then fail
together on a lost token, each naming its own plane.
