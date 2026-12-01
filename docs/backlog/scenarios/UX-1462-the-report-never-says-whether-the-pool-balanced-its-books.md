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

### Reviews 1 and 2 (2026-12-01)

- F3 an unpaid exit refund is `debt`, retried, balanced only at zero (2 of 2 red on 30daecb5); F6 the
  reductions stream, 38.0 MiB to 0.02 at 50,000 rows (`report_block`'s own 56.4 MiB is UX-847's).
- G2 a cold tail 17.3 MiB to 1.09; G3 a late marker scanned at stop; G4 the debt tagged by cause, a
  late landing `repaid`; G5 owed before any I/O (2 of 12, 1 of 3, 1 of 3, 2 of 2 red on 8a03c24b).
- Holds: 5 `_done_lock`; 6 a landed count kept through EIO (vault 5); 3 an unread remainder
  `undrained`, re-read, never refunded (vault 3 + proxy 2); 2 stop exits every proxy still lent and
  `balanced` needs `lent` 0 (the broker case now (5, 0, 5)); 4 G5's layers isolated (green: it held).

| finding | mutation | reddened |
|---|---|---|
| F3, F6 | no retry; `debt` ignored; the refund left in `granted`; `readlines()`; the first `final` | 1; 1; 2; 5; 1 |
| G2-G5 | `handle.read()`; the scan after the final row; repayment as `leaked`; seeded after the read | 2 of 13; 1; 1; 1 |
| holds | unlocked check; landed 0; no re-read; no exit at stop; `vault + lent == pool`; catch removed | 1; 1; 3; 3; 1; 3 |

### Review 3 (2026-12-01)

- H1, H2: an EIO after one token dropped the landed count (grant: vault 0 + proxy 1, granted 0; refund:
  proxy 4 for 3). `_put_tokens` returns a `Put`, never raises; `SITES` drives every call site: 10 of 13 red.
- H3: stop past a live worker's join published vault 0, balanced false; now `balanced: null`, `unknown`
  named, no counts, nothing touched: 3 of 3 red at abf4b593.
- Hold 1: the shim's admission give-back suppressed a refused write. `_return_token` keeps the `Put`
  contract (a standalone copy cannot import it); a refusal is a row and a stderr line: 2 of 2 red at 295fc071.
- Hold 2: a vault read failing part-way, or a tick raising after its read, lost what was read (vault 3
  to 2). Each token read is `unsent` at once, handed out or sent home next tick or at stop: 5 of 5 red.
- Hold 5: `AdmissionBroker.stop` never sent `unsent` home (vault 0, `unsent` 2); it now does once stopped: 1 of 1 red.
- Hold 3: a byte minted into a proxy, drained as surplus, read pool 3, vault 3, surplus 1, balanced; both
  rows' verdicts now need `surplus` 0: 2 of 2 red at f7cb3b66.
- Hold 4: a holder releasing after its exit refund left a second copy in the orphan proxy, balanced. Stop
  drains every proxy; such a byte is surplus, not returned (the vault was paid): 1 of 1 red at d5b6f0eb.
- Hold 6: `SITES` deduplicated, so a second call in one function or an alias passed (13 of 13 green each
  at d8f6ab14). One row per call now, counted; any reference not a direct call, in any module, fails.
- Hold 7: a null verdict with no controller row, or a controller leaving it to a broker that never wrote,
  named no reason; both now do: 2 of 2 red at 2cf44adb.
- Residual, out of scope: a caller can still read `.landed` and ignore `.unsent`; the tracer closes fds under a worker past its join.

| finding | mutation | reddened |
|---|---|---|
| H1, H2 | each site books `.owed`, drops `unsent`, counts a refused `+`; raised; truthy; `unsent` out of `debt` | own rows, 9 of 9; 11; 1; 1 |
| H3 | broker counts a live thread, ignores an unknown controller, drains under it; controller counts, audits | 1; 1; 1; 2; 1 |
| hold 1 | a refusal read as landed; not recorded; the `+` written inline | 1; 1; 2 |
| hold 2 | the drain's catch narrowed to EAGAIN; a read not booked; no send-home in either broker's tick | 2; 4; 1; 1 |
| hold 5 | the admission stop's send-home removed | 1 |
| hold 3 | the controller's verdict ignores `surplus_max`; the broker's ignores `surplus` | 1; 1 |
| hold 4 | no drain of exited proxies at stop; only proxies still lent drained | 1; 1 |
| hold 6 | a second `_put_tokens` call in `_send_home`; an alias called beside it | 1; 1 |
| hold 7 | either row's reason dropped; any controller reason read as a live worker | 1; 1; 16 |
