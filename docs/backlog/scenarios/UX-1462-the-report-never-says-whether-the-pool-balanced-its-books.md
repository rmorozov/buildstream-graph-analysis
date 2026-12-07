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
| M1-M5, M9 | holders, broker `lent` out of the sum; every `leaked` a wrapper audit; `surplus` a refill; the first `final` read; `surplus: 0` | 1 each |
| M6-M8 | no last audit in either `stop()`; the two leak causes swapped | 1 each; 3 |
| M10, M11 | either `_write_final` re-parses the ledger, not `self._holders` | 1 each of 12 |

Verifier holds: M6-M9; the merge seam `5479ad5d` (a refused `leaked` row re-parsed), M10-M11.

### Deviation from the Required Fix

None.

### Reviews 1-5 (2026-12-01)

- F3 an unpaid exit refund is `debt`, retried, balanced only at zero (2 of 2 red on 30daecb5); F6 the
  reductions stream, 38.0 MiB to 0.02 at 50,000 rows (`report_block`'s own 56.4 MiB is UX-847's).
- G2 a cold tail 17.3 MiB to 1.09; G3 a late marker scanned at stop; G4 the debt tagged by cause, a
  late landing `repaid`; G5 owed before any I/O (2 of 12, 1 of 3, 1 of 3, 2 of 2 red on 8a03c24b).
- Holds: 5 `_done_lock`; 6 a landed count kept through EIO (vault 5); 3 an unread remainder
  `undrained`, re-read, never refunded (vault 3 + proxy 2); 2 stop exits every proxy still lent and
  `balanced` needs `lent` 0 (the broker case now (5, 0, 5)); 4 G5's layers isolated (green: it held).
- H1, H2: a `Put` returned, never raised, every call site booked (10 of 13 red); H3: a worker past its join
  leaves `balanced: null` with `unknown` and no counts (3 of 3). Holds: 1 the shim's give-back keeps the
  contract, a refusal a row (2 of 2); 2 a vault read booked `unsent` at once (5 of 5); 5 admission stop
  sends `unsent` home; 3 a verdict needs `surplus` 0 (2 of 2); 4 stop drains exited proxies, a late `+`
  surplus; 6 `SITES` counted, no alias; 7 a null verdict names its reason (2 of 2).
- K1 a verified-dead holder's refused refund is `debt`, not `outstanding` (was vault 0, outstanding 3,
  balanced; 2 of 2 red at 7410f3d1); K3 `PoolShutdown` stops admission, controller, broker (was final vault
  2, vault 3 after; 5 of 5 at a78b2917); K2 `close` hands each fd to the live pool threads (6 of 6 at cb4a35a5).
- Holds: 1 a zombie holder (`/proc/<pid>/stat` `Z`) is gone (was vault 0, outstanding 3, balanced); 3 a
  raising stop makes each later row unknown, the rest and `close` still run (3 of 3); 7 admission drains its
  proxies at stop (was vault 2, debt 0, balanced false): 6 of 6 red at 9e034814. 2 stop before any close, 4
  two holders, 5 the proxy branch's unpaid: green at 9e034814, by mutation. 6 the controller-outlived clause
  deleted: the broker reads its withheld row. 8 the K1 and K3 files leaked 7 fds over 8 tests, now 0.
  Hold 7 moves review 3's admission-stop test: its unread grant goes home too (vault 2 to 3).
- L2: a report step raising after stop (a `/dev/full` status path) left 5 pool FIFO fds open; one inner
  `finally` closes them and unlinks the FIFO around every report and copy step, the step's own error
  raised: 3 of 4 real `run_traced_build` runs red at 66071a30, and the AST pin.
- L1: an admission proxy read failing at stop was an empty FIFO (vault 2, debt 0, unknown none). A pool
  FIFO read is tried 3 times; failing past that at stop, and a vault `FIONREAD` failing at a final row,
  leave every later row `unknown`; a tick's vault drain ends, its tokens unread in the vault: 5 of 6 red
  at 66071a30. `_drain_proxy` already kept a failing read `undrained`; review 3's vault EIO now persists.
- L3: the clause review 4's hold 6 deleted is back - a controller past its join with its final row refused let the
  broker publish vault 3, `no controller final row`; now `unknown` outlived: 1 of 1 red at cf3b5266.
- Residual, out of scope: a caller can still read `.landed` and ignore `.unsent`.

| finding | mutation | reddened |
|---|---|---|
| F3, F6 | no retry; `debt` ignored; the refund left in `granted`; `readlines()`; the first `final` | 1; 1; 2; 5; 1 |
| G2-G5 | `handle.read()`; the scan after the final row; repayment as `leaked`; seeded after the read | 2 of 13; 1; 1; 1 |
| holds (F, G) | unlocked check; landed 0; no re-read; no exit at stop; `vault + lent == pool`; catch removed | 1; 1; 3; 3; 1; 3 |
| H1-H3 | a site books `.owed`; raised; truthy; a live thread counted, drained under, audited | own rows, 9 of 9; 11; 1; 1 each |
| holds (H) 1, 2, 5 | refusal read as landed, `+` inline; catch narrowed, read unbooked; no send-home | 1, 2; 2, 4; 1 each |
| holds (H) 3, 4, 6, 7 | `surplus` ignored; no stop drain; a second call, an alias; a reason dropped | 1 each |
| K1 | either auditor records no unpaid dead; the split ignores them; the broker's dead not owed | 1; 1; 2; 1 |
| K3 | admission stopped last; its unpaid not owed; its outliving not passed on, or ignored by either row | 4; 1; 2; 1; 1 |
| K2 | exit closes nothing; close ignores live threads; audit thread no holder; broker, admission, audit exit no hand-off; exited still live; tracer closes proxies, vault | 4; 4; 1; 1; 1; 1; 1; 1; 1 |
| holds (K) | zombie alive, `Z` unread; raise propagates, not passed on by admission, by the controller, reason dropped; no proxy drain, unbooked; close above stop; first holder closes; proxy unpaid; withheld row ignored | 1; 2; 3; 1; 1; 1; 2; 2; 1; 1; 1; 1 |
| L2 | teardown not a `finally`; the vault fd left out; `copy_out` out of the try | 4; 5; 1 |
| L1 | no retry; failure past it empty; admission's reason dropped, ignored; either final row, or the count, 0; a tick's drain raising | 2; 1; 1; 1; 1; 1; 2; 2 |
| L3 | not passed on in memory; the withheld row ignored (review 3's guard) | 1; 1 |
