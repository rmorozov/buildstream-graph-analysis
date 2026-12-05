# UX-1494: the pool's shutdown tail still reads a failed read as empty, leaks the vault fd on an early raise, and guards two teardown steps by AST alone

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** UX-1462 | **Found by:** the verifiers of #362's fifth review (2026-12-01) | **Serves:** every `--jobserver` capture, and the reader trusting its token figures | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** test_a_fifo_read_that_fails_is_never_an_empty_fifo.py, test_the_pool_never_holds_more_than_its_ceiling.py

## Motivation

Ruslan's fifth review of #362 closed at L1..L3 by the owner's decision of
2026-12-01 18:27Z: later findings are filed, not fixed in that pull request.
The two verifiers on `c4aff0d0` found no regression and these residuals:

1. `_readable_tokens` returns 0 when FIONREAD fails, so `_sample_vault` counts
   an unreadable vault as empty (`vault_empty_s` grows) and `_note_surplus`
   stays silent. The final rows already use `_count_tokens` (None, unknown).
2. A raise between `open_jobserver` and the teardown `try` in
   `run_traced_build` leaks the vault fd: `create_jobserver_proxies` raising
   EMFILE left fd 11 open (scratch probe, at `c4aff0d0` and `66071a30`).
3. `close_jobserver` raising inside the teardown `finally` replaces the
   step's original error.
4. The FIFO unlink and `copy_out`'s place inside the teardown are held only
   by the AST pin in `test_a_live_worker_keeps_its_fds.py`; removing either
   keeps every runtime test green.
5. `Broker._drain_proxy` has no retry on a transient EIO, unlike
   `_read_tokens`: one EIO at stop leaves the token as debt, unbalanced.
6. A controller that stopped cleanly but whose final row was refused gives a
   broker row with vault 3, debt 0 and `balanced: null`, reason "no
   controller final row". That is honest, but the counts it prints are not
   from a definitive snapshot.

## Decomposition

Input classes: an EIO FIONREAD in a tick; a raise between `open_jobserver`
and the teardown `try`; a raising `close_jobserver` behind a raising step; a
real run with the unlink or `copy_out` moved; a one-shot EIO in
`_drain_proxy` at stop; a controller whose final append is refused after a
clean stop. Journey: `bga capture run --jobserver auto`, then `plane2.json`'s
`jobserver_pool`.

## Decision

The architect's, round 202, 2026-12-05, on main 973fd4d6.

```text
Landed:    none of items 1, 5, 6. controller.py `_sample_vault`/`_note_surplus` and broker `_sample_proxies` still read
           `_readable_tokens` (0 on OSError); `_drain_proxy` is a bare `os.read`; item 6's broker row is unchanged.
Route:     the tick samplers read `_count_tokens` and add no time over an interval whose start or end was uncounted;
           `_readable_tokens` raises instead of returning 0 (tests probe it); `_withdraw_over_width` and
           `_handle_underload` keep today's reading as `_count_tokens(fd) or 0`; `_drain_proxy` reads through
           `_read_tokens`. Item 6 closes with no code: the vault is read only after every writer joined, and the one
           unknown, the pool, is what `balanced: null` and `_NO_POOL` already say.
Rejected:  null counts for item 6 (hides a definitive read); deleting `_readable_tokens` (60 test call sites);
           a new `vault_uncounted` hold cause (schema); an AST pin (the raise already makes misuse harmless).
Files:     tools/jobserver/_io.py, controller.py (`_sample_vault`, `_note_surplus`, `_withdraw_over_width`,
           `_handle_underload`), broker.py (`_drain_proxy`, `_sample_proxies`);
           tests/unit/test_a_fifo_read_that_fails_is_never_an_empty_fifo.py; the ceiling walk's `_SITES`.
Guard:     a tick whose vault FIONREAD raises EIO adds no `vault_empty_s`/`sampled_s` either side and no `surplus` row;
           a one-shot EIO on a proxy read at stop leaves debt 0 and `balanced: true`.
Mutation:  `_sample_vault` reads `_count_tokens(fd) or 0`; `_drain_proxy` back to bare `os.read`; `_readable_tokens`
           returns 0 again. Each red.
Class:     product (R4)
Invariant: at a clean stop vault + lent + debt + outstanding = pool; a read failing once adds no debt and no empty
           time. The ceiling walk gains: a stop whose `_drain_proxy` met a one-shot EIO owes no `undrained` token.
```

## Required Fix

`tools/jobserver/pool.py` and `tools/bst_native_build_tracer.py`: the tick-time
samplers take `_count_tokens` and skip an uncountable tick; the vault fd is
owned by the teardown from `open_jobserver` on; teardown errors are chained
behind the original; `_drain_proxy` reads through `_read_tokens`; item 6
publishes null counts.

**Split (2026-12-02):** items 2, 3 and 4 moved to `UX-1511`, whose `Pool` context manager rewrites that teardown; this row keeps items 1, 5 and 6 (pool.py internals).

## Out of Scope

New jobserver behaviour; the `.landed`-without-`.unsent` caller residual
(UX-1462's Outcome).

## Acceptance Test

One runtime guard per item, each red on `c4aff0d0`: an EIO FIONREAD in a
tick, an EMFILE from `create_jobserver_proxies` counted in `/proc/self/fd`,
a raising `close_jobserver` behind a raising status write, a real run with
the unlink or `copy_out` mutated, a one-shot EIO in `_drain_proxy` at stop.

## Outcome (round 202, 2026-12-05) — 🟢 Done

**Premise:** held for item 1; item 5 held for a burst, falsified for one EIO (main's re-reads absorb it); item 6
falsified: its counts are a definitive snapshot.

### The gap, measured

The new guards on main's `_io.py`, `controller.py`, `broker.py` (`973fd4d6`), the rest of this tree:

```text
$ python3 -m pytest -q tests/unit/test_a_fifo_read_that_fails_is_never_an_empty_fifo.py \
    tests/unit/test_the_pool_never_holds_more_than_its_ceiling.py -k "cannot_be_counted or failing_in_a_burst"
E   assert (2.0, 0.0, 0.0, 0) == (0, 0, 0, 0)          # full vault: sampled_s 2 over an EIO tick
E   assert (2.0, 2.0, 0.0, 0) == (0, 0, 0, 0)          # empty vault: vault_empty_s 2 as well
E   AssertionError: assert {'a.bst': 2.0} == {'a.bst': 0}   # proxy_empty_s 2 over an EIO broker tick
E   Failed: DID NOT RAISE OSError                      # _readable_tokens reads 0
E   AssertionError: assert (2, {'a.bst':...ined': 3}}, 0) == (3, {}, 3)        # tick: 3 undrained
E   AssertionError: assert (3 == 3 and ('broker', 3, False) == ('broker', 0, True)   # stop: debt 3
6 failed, 181 deselected in 0.70s
```

Item 1: an uncounted tick read as 0 adds 2 s either side, for the vault and a proxy. Item 5: a burst of
`_READ_TRIES` (3) EIOs on a proxy leaves 3 `undrained`, owed in the final row. One EIO did not, on main: the
drain is re-read by `_settle` in the same tick and by `stop()`'s drain of every proxy and its `_settle`.
Item 6: `test_a_clean_stop_whose_controller_row_is_refused_counts_the_vault_and_withholds_only_the_verdict`
(the ceiling file) - both workers stop cleanly, the controller's final append refused `ENOSPC` - is green on
main and after: one row, `("broker", 3, 0, 0, None, _NO_POOL)` for source, vault, lent, debt, balanced,
unknown, with the real vault 3. The broker counts the vault only when it and every peer stopped (`reason`
empty), so 3 is a read after every writer joined; the pool is the one unknown, and the row says so.

### After

```text
$ python3 -m pytest -n 2 -q tests/unit/test_a_fifo_read_that_fails_is_never_an_empty_fifo.py \
    tests/unit/test_the_pool_never_holds_more_than_its_ceiling.py \
    tests/unit/test_each_review_reproduction_replays_under_the_harness.py \
    tests/unit/test_an_exit_refund_the_vault_refused_is_a_debt_retried.py
220 passed in 8.53s
$ python3 -m pytest -n 2 -q $(python3 tools/dev_touching.py --base 973fd4d6 --list)     # 101 files
9 failed, 4042 passed, 4 skipped in 536.15s
```

Of the 9: 7 read `tests/touch_map.json`/`flake_ledger.json`, ignored records absent from the worktree
(copied in: their 4 files, 106 passed). 2 were `test_a_proxy_read_failing_mid_drain_refunds_only_what_it_read`,
which pinned one EIO as leaving 2 in the proxy; its failure now outlasts `_READ_TRIES` (`_raising_once(times=)`).
The two harness schedules that ran to `read` in `_drain_proxy` now run to the proxy fd's read.

### Mutations verified red and reverted (7)

| # | mutation | reddened |
|---|---|---|
| A1 | `_sample_vault` reads `_count_tokens(self.fd) or 0` | 2 failed, 8 passed (both `held` params) |
| A2 | `_drain_proxy` back to bare `os.read` (`except BlockingIOError: break`) | 2 failed (the burst at a tick, at stop) |
| A3 | `_readable_tokens` returns 0 on `OSError` again | 1 failed, 9 passed (DID NOT RAISE) |
| A4 | `_note_surplus` drops its uncounted branch (`surplus = readable - self.pool`) | 2 failed, 8 passed (`TypeError`) |
| A5 | `_sample_proxies` reads `_count_tokens(...) or 0` | 1 failed, 9 passed (`{'a.bst': 2.0}`) |
| A6 | item 6's null counts: the broker reads no vault when the controller row has no `pool` | 1 failed (vault None) |
| A7 | `balanced` computed without a pool (`if cut or erased`) | 1 failed (`False`, not `None`) |

The surplus clause does not tell `(readable or 0) - self.pool` from the fix: 0 minus the pool is never a
surplus, so an uncounted vault was already silent (9 passed). A4 is the crash it holds.

### Deviation from the Required Fix

Item 5's guard is a burst of `_READ_TRIES` EIOs, not one: one EIO is green on main (A2's one-shot form, 2 passed).
Item 6 publishes no null counts: the vault is read after every writer stopped; nulling it hides that read (A6).
