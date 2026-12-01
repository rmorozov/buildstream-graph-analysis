# UX-1463: idle and starved are read from the controller's pool counter, so tokens out with clients read as idle

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** UX-1462 | **Blocks:** — | **Found by:** the jobserver scenario doc, round two, 2026-12-01 | **Serves:** every dynamic-pool capture, and the reader asking whether the pool or the graph bound the wall | **Topic:** capture | **Area:** tools | **Shape:** bounded | **Reading:** container

**Guard:** `tests/unit/test_idle_and_empty_vault_time_are_read_from_the_vault.py`

## Motivation

`compute_jobserver_shares` reads the tick row's `pool`, the count the
controller believes exists, not the tokens readable in the vault. Five
clients holding every token, cores below `capacity - 1`, base `980a560d`:

```text
$ python3 gap1463.py
tick pool: [5, 5, 5] vault readable: [0, 0, 0]
(tokens_idle_share, tokens_starved_share) = (1.0, 0.0)
```

Every tick reads idle while no token was there to take, and a share
of ticks carries no duration.

## Decomposition

Input classes: a full vault nobody reads; every token out with clients;
an interval whose ends differ (5 to 3, 3 to 0); the interval from the
last tick to stop; the report beside `conservation`; a ledger with no
`final` row. Journey: `bga
capture run --jobserver auto`, then `plane2.json`'s `jobserver_pool`.

## Required Fix

`tools/jobserver/pool.py`: `PoolController.tick()` and `_write_final()`
sample the vault's `FIONREAD` count (`_readable_tokens`) on the
controller's `clock`; per interval, idle adds `min(both ends) x dt`
token-seconds and `vault_empty_s` adds `dt` when both ends read zero.
The `final` row carries `idle_token_s`, `vault_empty_s` and `sampled_s`;
`tools/jobserver/ledger.py` publishes them as
`jobserver_pool.token_seconds`, `null` with no `final` row.

`vault_empty_s` is empty-vault seconds with demand unobserved: who
waits on an empty FIFO is not readable from `FIONREAD`, so a saturated
healthy build, every token held and nothing queued, reads fully empty.
It is an upper bound on starvation, never a measure of it, and seconds,
not token-seconds. `idle_token_s` stays a lower bound: an interval
whose ends differ counts only what both ends saw. No schema version
moves (UX-1462's reading: a key added inside an unenumerated block).

## Out of Scope

`analyze`'s `tokens_idle_share`/`tokens_starved_share` keep their
meaning; re-deriving them from these figures is a published-key change
of its own. Proxy FIFOs under a broker are not sampled.

## Acceptance Test

The guard scripts the clock in whole seconds, counted: a full vault of
5 over 3 s reads 15 idle token-seconds and 0 empty; 5 tokens out with
clients over 3 s read 0 idle and 3 empty while the row's `pool` is 5;
5, 3, 3, 0, 0, 0 reads 6 and 2 over 5 s; stop samples the 2 s since the
last tick; `report_block` carries `{0, 2, 4}` as `token_seconds`, and
`null`, not zeros, with no `final` row.
Mutation: idle read from `self.pool` reddens the clients case. The
reading is taken in the container, on the FIFO the test opens.

## Outcome

## Outcome (round 180, 2026-12-01) — 🟢 Done

**Premise:** held — three ticks with an empty vault read idle 1.0.

### The gap, measured

```text
$ python3 -m pytest -q tests/unit/test_idle_and_empty_vault_time_are_read_from_the_vault.py   # on 980a560d
6 failed in 0.32s
```

Four cases find no `final` row to read; the two report cases have no
`token_seconds`.

### After

```text
$ python3 -m pytest -q tests/unit/test_the_report_says_whether_the_pool_balanced_its_books.py tests/unit/test_idle_and_empty_vault_time_are_read_from_the_vault.py
16 passed in 0.31s
$ python3 -m pytest -q -n 2 $(grep -l "jobserver\.pool\|jobserver import\|tools.jobserver\|jobserver_ledger\|report_block" tests/unit/*.py)   # 30 files
217 passed, 1 warning in 18.00s
```

The touching selection (83 files): `1 failed, 3095 passed, 5 skipped`;
the one red is `test_every_task_file_has_a_row_in_the_table`, the
README row the session adds at the merge, so the commit ran with
`BGA_SKIP_SELECTOR=1`.

### Mutations verified red and reverted (6)

| # | mutation | reddened |
|---|---|---|
| N1 | idle reads `min(self.pool, self.pool)` | 3 of 6: the clients case, the mixed interval, the report |
| N2 | idle reads `max` of the two ends | 2: the mixed interval, the report |
| N3 | empty on either end at zero | 2: the mixed interval, the report |
| N4 | no sample at stop | 5: every case's sum includes the stop interval; the stop case is the one that names it |
| N5 | the report writes `vault_empty_s: 0.0` | 1: the report |
| N6 | no `final` row reads `{0, 0, 0}` | 1: no row reads `null` |

Reverted from the saved copy: `6 passed in 0.26s`.

**Verifier hold, answered.** `starved_s` named a waiting client the pool
cannot see; renamed `vault_empty_s` and described as an upper bound.

### Deviation from the Required Fix

No starved figure is published: demand on an empty vault is not
observable from the pool, so `vault_empty_s` stands in as its upper bound.
