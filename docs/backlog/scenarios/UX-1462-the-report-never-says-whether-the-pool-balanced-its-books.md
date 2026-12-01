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

- G2: a cold tail read the whole backlog at stop (17.3 MiB at 50,000 rows);
  `_HolderTail` reads 256 KiB at a time: 2 of 12 red on 8a03c24b, 1.09 MiB.
- G3: a `.done` marker after the last poll was never read; `Broker.stop()` scans first: 1 of 3 red.
- G4: a delayed drain read as two leaks. The debt is tagged by cause; a late
  landing is a `repaid` row, never an incident: 1 of 3 red (`sandbox_exit` 3).
- G5: `note_done` owes all it lent before any I/O: 2 of 2 red on 8a03c24b.
- Hold 5: two scans of one marker exited twice; `_done_lock`: red at 51f12ac3.
- Hold 6: a write landing 1 then EIO paid it again (vault 5); `_put_tokens`
  attaches `landed` to the error: red at 37bfa140.
- Hold 3: EIO on a proxy's second read repaid all 3 with 2 still in it (5
  physical, balanced). The unread part is `undrained`, re-read each tick and
  at stop, never refunded: 2 of 2 red at 315794bc (vault 3, proxy 2).
- Hold 2: no `.done` marker at all read vault 0, `lent` 3, balanced. Stop
  exits every proxy still lent; `balanced` needs `lent` 0: 3 of 3 red at
  9df764c7. The UX-1462 broker case now reads (5, 0, 5); M2's broker half is `not lent`.
- Hold 4: G5's layers alone. A `RuntimeError` past the catch isolates the seed
  order; hold 3's direct `note_done` the catch. Green at 323da2a2: the code held.

| finding | mutation | reddened |
|---|---|---|
| G2 | the tail reads `handle.read()`; a split row loses its head | 2 of 13 (17.3 MiB); 1 |
| G3 | the marker scan after the final row, or none | 1; 1 |
| G4 | repayment as `leaked`; drain owed as `sandbox_exit`; `repaid` unread | 1 each |
| G5 | seeded after the read with errors raised; remainder dropped | 1; 3 |
| hold 5 | the `.done` check-then-add without its lock | 1 of 6 (two exits) |
| hold 6 | `landed` attached as 0; `_landed` reads 0 | 1; 1 of 7 |
| hold 3 | a failing read ends the drain clean; no re-read; `_repay` refunds `undrained` | 2; 3; 2 |
| hold 2 | no exit at stop; `vault + lent == pool`; a failing read ends the drain clean | 3; 1; 3 |
| hold 4 | seeded after the read (catch kept); the `OSError` catch removed (seed kept) | 4, the raise among them; 3, not it |
