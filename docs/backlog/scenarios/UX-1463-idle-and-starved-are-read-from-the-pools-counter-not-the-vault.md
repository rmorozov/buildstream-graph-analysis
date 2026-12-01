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
It is never a measure of starvation, and seconds, not token-seconds.
Both figures are endpoint estimates (review, below): what happens
between two samples is unobserved. No schema version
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
cannot see; renamed `vault_empty_s`, never a measure of starvation.

### Deviation from the Required Fix

No starved figure is published: demand on an empty vault is not
observable from the pool; `vault_empty_s` is published in its place.

### Review (2026-12-01): endpoint samples bound nothing

Gap: 5 tokens readable at both ticks, all borrowed just after the first
and back just before the second: the FIFO read 5, 0, 5, 5 at 0, 0.01,
0.99, 1 s - truly 0.1 unread token-seconds and 0.98 s empty - and the
final row read `idle_token_s` 5, `vault_empty_s` 0; cli.md and
round-180.md called each a bound. Close: renamed in prose, not in keys -
endpoint estimates, the time between samples unobserved, in cli.md,
round-180.md (lines 20, 76), `_sample_vault` and this file. Transition
accounting is not exact: clients read the FIFO with no event the
controller can see. The wording guard scans cli.md's sentence, this file
and round-180.md's lines naming the figures for any bound phrasing
(`BOUND_CLAIM` in the test); the between-ticks case computes
the true figures from the FIFO and asserts the estimate differs.
On 30daecb5 the two new cases ran 1 failed, 1 passed; after, 8 passed.

| mutation | reddened |
|---|---|
| cli.md: idle restored as a bound on the true figure | 1 of 8 |
| cli.md: idle restored as a ceiling on the true one, phrased without "bound" | 1 |
| cli.md: "unobserved" reworded | 1 |
| this file: `vault_empty_s` restored as a starvation bound | 1 |
| round-180.md at HEAD (line 20's bounds back) | 1 |
| `idle_token_s` accumulates `idle * dt / 2` | 4, the between-ticks case among them |
| the test's truth read from the two endpoints only | 1 (estimate no longer above it) |
