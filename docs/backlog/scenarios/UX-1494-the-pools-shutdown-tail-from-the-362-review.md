# UX-1494: the pool's shutdown tail still reads a failed read as empty, leaks the vault fd on an early raise, and guards two teardown steps by AST alone

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** UX-1462 | **Found by:** the verifiers of #362's fifth review (2026-12-01) | **Serves:** every `--jobserver` capture, and the reader trusting its token figures | **Topic:** capture | **Area:** tools | **Shape:** bounded | **Reading:** container

**Guard:** none — open, no guard named yet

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
