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
$ python3 gap1462.py   # after: ticks, surplus, final; vault 6 pool 5
conservation: {'balanced': False, 'ceiling': 6, 'pool': 5, 'vault': 6, 'lent': 0, 'holders': 0, 'outstanding': 0, 'surplus': 1}
```

### Mutations verified red and reverted (11)

| # | mutation | reddened |
|---|---|---|
| M1-M4 | holders, broker `lent` dropped from the sum; every `leaked` a wrapper audit; `surplus` a refill | 1 each |
| M5, M9 | the report reads the first `final` row; the final row writes `surplus: 0` | 1 each |
| M6, M7 | no last audit in `PoolController.stop()`, `Broker.stop()` | 1 each: the holder killed after it |
| M8 | the two leak causes swapped | 3 |
| M10, M11 | either `_write_final` re-parses the ledger, not `self._holders` | 1 each of 12 |

Verifier holds: M6-M9; the merge seam `5479ad5d` (a refused `leaked` row re-parsed), M10-M11.

### Deviation from the Required Fix

None.

### Review (2026-12-01)

F3: a refund the vault refused stayed in `granted` (balanced); now `debt`,
repaid every tick and at stop, balanced only at zero: 2 of 2 red on 30daecb5.
F6: reductions stream `iter_jsonl_rows`; 50,000 rows, 5 of 6 red (38.0 MiB),
then 0.02 MiB. Out of scope: `report_block`'s `jobserver_ledger` (UX-847), 56.4 MiB.

| finding | mutation | reddened |
|---|---|---|
| F3 | no retry in `tick`; `balanced` ignores `debt`; the refund left in `granted` too | 1; 1; 2 |
| F6 | finals over `list(...)`, books over `jsonl_rows`; `readlines()`; the first `final` | 1 each; 5; 1 |

### Review 2 (2026-12-01)

- G2 a cold tail read 17.3 MiB at 50,000 rows, 256 KiB reads 1.09 MiB (2 of 12 red on 8a03c24b);
  G3 a marker after the last poll scanned at stop (1 of 3); G4 the debt tagged by cause, a late
  landing `repaid`, never an incident (1 of 3); G5 owed before any I/O (2 of 2).
- Holds: 5 one marker one exit, `_done_lock`; 6 a landed count kept through EIO (vault 5);
  3 an unread proxy remainder `undrained`, re-read, never refunded (vault 3 + proxy 2); 2 stop
  exits every proxy still lent, `balanced` needs `lent` 0 (the broker case now (5, 0, 5)); 4 a
  `RuntimeError` past the catch isolates the seed order (green at 323da2a2: the code held).

| finding | mutation | reddened |
|---|---|---|
| G2 | `handle.read()`; a split row loses its head | 2 of 13; 1 |
| G3, G4 | marker scan after the final row; repayment as `leaked`; drain as `sandbox_exit` | 1 each |
| G5, hold 4 | seeded after the read; the `OSError` catch removed | 1, 4; 3 |
| holds 5, 6 | check-then-add unlocked; landed read as 0 | 1 of 6; 1 of 7 |
| holds 3, 2 | no re-read; `_repay` refunds `undrained`; no exit at stop; `vault + lent == pool` | 3; 2; 3; 1 |

### Review 3 (2026-12-01)

- H1, H2: a grant into a proxy, and a leak refund into one, dropped the landed
  count on EIO (vault 0 + proxy 1, granted 0; proxy 4 for 3 lent). `_put_tokens`
  now returns a `Put` (landed, error), never raises, and refuses truth; a broker's
  refused remainder is `unsent`, sent next tick, in `debt`. The guard's `SITES`
  table is every call site off the AST: 10 of 13 red on 197bfda6.
- H3: a poll thread past its join, mid-exit, and stop published vault 0, debt 0,
  balanced false. A thread outliving its join (either one) now leaves the final row
  `balanced: null`, `unknown` named, no counts, and stop touches nothing: 3 of 3 red at abf4b593.

| finding | mutation | reddened |
|---|---|---|
| H1, H2 | each site books `.owed`, drops `unsent`, or counts a refused `+`/grant | its own rows alone, 9 of 9 |
| H1, H2 | the error raised; `Put` truthy; `unsent` left out of `debt` | 11; 1; 1 |
| H3 | the broker counts a live thread, ignores an unknown controller, drains under it; the controller counts, audits | 1 each; 2; 1 |
| H3 | the report's `conservation` drops `unknown` | 1 |
