# UX-1462: the report never says whether the pool balanced its books, so a minted or lost token reaches it as nothing

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** UX-1454 | **Blocks:** UX-1463 | **Found by:** the jobserver scenario doc, round two, 2026-12-01 | **Serves:** every `--jobserver` capture with a dynamic pool, and the reader asking whether its token figures can be trusted | **Topic:** capture | **Area:** tools | **Shape:** bounded | **Reading:** container

**Guard:** `tests/unit/test_the_report_says_whether_the_pool_balanced_its_books.py`

## Motivation

UX-1454 made the controller name a vault above its pool in the ledger,
and nothing carries it to the report. One minted token, base `980a560d`:

```text
$ python3 gap1462.py     # controller at ceiling 6, one `+` written by a client, stop
ledger rows: ['tick', 'tick', 'surplus']
vault 6 pool 5
jobserver_pool keys: ['capacity', 'ceiling', 'controller_stopped', 'leaks', 'memory', 'mode', 'moves', 'pool_max', 'pool_min', 'psi_present', 'seed', 'tokens_refilled']
conservation: <absent>
```

`leaks`/`tokens_refilled` sum every refill as one number; whether a
sandbox exit, a dead wrapper or a drain returned them is not read.

## Decomposition

Input classes: an honest run; a wrapper holder still out at stop; a
minted token; a token an unlogged client kept; a holder SIGKILLed
after the last audit tick; refills of every cause
plus a `surplus` row; a broker that lent tokens and stops after the
controller; a vault the broker finds inflated; a ledger with no
`final` row. Journey: `bga capture run --jobserver auto [--plan]`, then
`plane2.json`'s `jobserver_pool`.

## Required Fix

`tools/jobserver/pool.py`: `PoolController.stop()` and `Broker.stop()`
each append one `final` row - ceiling, pool, the vault's readable count,
`lent` (the broker's `sum(granted)`), outstanding wrapper holders,
refills by cause (`sandbox_exit`, `wrapper_audit`, `drain_back`),
surplus and `balanced`. The controller balances vault + outstanding
against its pool, or writes `null` when a broker owns the audit; the
broker reads the controller's row and balances vault + lent. Each
stop first runs one last leak audit - the controller's when it owns
the audit, the broker's own when it does - so a holder killed after
the last audit tick is refilled and counted under `wrapper_audit`.
`tools/jobserver/ledger.py` publishes the last `final` row as
`jobserver_pool.conservation` and its refills as
`jobserver_pool.leaks_by_cause`, both `null` with no row.

No schema version moves: `plane2/v3` bumps on a removed or renamed key
(rules.md, `test_output_schemas.py`), and these two are added inside a
block no schema enumerates.

## Out of Scope

The `AdmissionBroker` (opt-in, `BGA_ADMISSION=1`): its admission
proxies hold vault tokens the books do not count, so an admission run
can read unbalanced. A wrapper in an element with no proxy under a
broker draws from the vault and is not in `lent`. `analyze`'s
`jobserver` block: no key added there.

## Acceptance Test

The guard drives real FIFOs, counted: an honest run writes one row with
vault 5 = pool 5, balanced; a holder of 2 still out reads vault 3,
outstanding 2, balanced; a minted token and an unlogged client's token
each read unbalanced in `report_block`'s `jobserver_pool`, the minted
one with `surplus` 1; refills 3/6/4 by cause with a surplus row of 7
left out; a broker lending 3 reads
vault 2 + lent 3 = pool 5, balanced, and two `+` written after the
controller stopped read unbalanced; a holder of 2 SIGKILLed with no
audit tick before stop reads vault 5, outstanding 0 and `wrapper_audit`
2, under the controller and under the broker; no `final` row reads `null`.
Mutation: the controller's sum without `outstanding` reddens the holder
case. The reading is taken in the container, on the FIFOs the test opens.

## Outcome

## Outcome (round 180, 2026-12-01) — 🟢 Done

**Premise:** held — a minted token reached the report as nothing.

### The gap and the close, measured

```text
$ python3 -m pytest -q tests/unit/test_the_report_says_whether_the_pool_balanced_its_books.py
10 failed in 0.37s   # on 980a560d
10 passed in 0.42s   # after; 30 jobserver files then: 217 passed, 1 warning
$ python3 gap1462.py   # after
ledger rows: ['tick', 'tick', 'surplus', 'final']
vault 6 pool 5
conservation: {'balanced': False, 'ceiling': 6, 'pool': 5, 'vault': 6, 'lent': 0, 'holders': 0, 'outstanding': 0, 'surplus': 1}
```

### Mutations verified red and reverted (11)

| # | mutation | reddened |
|---|---|---|
| M1 | the controller balances `vault == pool`, holders dropped | 1 of 10: the holder still out |
| M2 | the broker balances `vault == pool`, `lent` dropped | 1: the broker's lent tokens |
| M3 | every `leaked` row is a wrapper audit | 1: refills by cause |
| M4 | `surplus` counted as a refill | 1: refills by cause |
| M5 | the report reads the first `final` row, not the last | 1: the broker case's report line |
| M6 | no `audit_leaks()` in `PoolController.stop()` | 1: the holder killed after the last audit |
| M7 | no `_audit_wrapper_leaks()` in `Broker.stop()` | 1: the broker's killed holder |
| M8 | the two leak causes swapped | 3: refills by cause, both killed holders |
| M9 | the final row writes `surplus: 0` | 1: the minted token |
| M10 | the controller's `_write_final` re-parses the ledger, not `self._holders` | 1 of 12: the refused `leaked` row, controller |
| M11 | the broker's `_write_final` re-parses the ledger | 1 of 12: the refused `leaked` row, broker |

**Verifier hold, answered.** A holder SIGKILLed after the last audit read
`balanced: True` at stop; M6 and M7 guard the last audit each stop runs.
The blind verifier's cause swap and `surplus: 0` stayed green; M8, M9 redden.

**Merge seam (round branch `5479ad5d`).** Each `_write_final` reads the
audit's settled `_HolderTail`: a refill whose `leaked` row hit ENOSPC
re-parsed as outstanding 2, `balanced: False`; now `12 passed in 0.22s`.

### Deviation from the Required Fix

None.

### Review (2026-12-01): a refused exit refund; a ledger read whole

F3 gap: `note_done` left what the vault refused in `granted`, never
retried: vault and proxy 0, `lent: 3`, `balanced: true`. Close: the rest
is `debt`, out of `lent`, repaid every broker tick and at stop (a
`leaked` row when tokens land); the final row carries `debt`, balanced
only at zero. `test_an_exit_refund_the_vault_refused_is_a_debt_retried.py`:
2 of 2 red on 30daecb5, 2 passed after.

F6 gap: `jsonl_rows` built a list for every reduction. Close:
`iter_jsonl_rows` streams the books, moves, leaks, `rss` holds and both
`final` rows (one pass for refills and the controller's row).
`test_reading_the_books_streams_the_ledger.py`, 50,000 rows: 5 of 6 red
on 30daecb5 (peak 38.0 MiB each), 6 passed after (0.02 MiB). Out of
scope: `report_block` still publishes the whole ledger as
`jobserver_ledger` (UX-847's contract) - the same 50,000 rows, 6.1 MB,
peak 56.4 MiB (`tracemalloc` around `report_block`, at 50047461).

```text
$ python3 -m pytest -q -n 2 $(grep -rlE "tools\.jobserver|jobserver\.pool|jobserver/pool|jobserver/ledger|PoolController|Broker\(|summarize_jobserver|report_block|_put_tokens|note_done" tests --include=*.py | sort)   # 38 files, at 50047461
330 passed, 2 skipped, 3 warnings in 17.35s   # the 2: no `bst` on PATH
```

It replaces "331 passed, 2 skipped", which no command reproduced (verifier: 318).

| finding | mutation | reddened |
|---|---|---|
| F3 | no retry in `Broker.tick` | 1 of 2 (vault 0 after the tick) |
| F3 | `balanced` ignores an unpaid `debt` | 1 (the unpaid case) |
| F3 | the refund left in `granted` as well | 2 |
| F6 | the finals' pass over `list(...)` | 1 of 6 (38.0 MiB) |
| F6 | the books over `jsonl_rows` | 1 |
| F6 | `iter_jsonl_rows` over `readlines()` | 5 |
| F6 | the books keep the first `final` row | 1 (the last-row case) |
