# UX-1721: a sandbox's exit refund cannot attribute an untagged namespaced hold

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** `UX-1586` | **Found by:** the round-195 UX-1586 track, 2026-12-04 (seeds 390, 2540, 3443, 1312 and the `UX-1552` F1 schedule) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_the_pool_never_holds_more_than_its_ceiling.py` (`test_1721_*`), `tests/unit/test_a_wrapper_row_names_the_fifo_it_read.py`

## Motivation

A proxied sandbox's exit refund pays its untagged holders (`element` ""), but on a namespaced key no exit closes
them: `Broker._holder_element` cannot place an untagged hold in another pid namespace, so the hold stays
outstanding forever. `UX-1586` keeps such a final row from reading balanced; the books still name a paid hold.

```text
# f1final.py (F1 schedule, ceiling 4): the broker's final row, at the UX-1586 commit
{'event': 'final', 'source': 'broker', 'pool': 3, 'vault': 3, 'outstanding': 3, 'debt': 0, 'balanced': False, 'ceiling': 4}
$ python3 -m tests.jobserver_harness 0 6000 --release UX-1586    # at 3e82d87d: no final row past the ceiling
33 of 6000 red on it; seed 390 with no reused key: one sandbox's two untagged holders, vault 7 + outstanding 4 > 10
```

The round-195 draft closed, at an element's exit, the untagged holds on namespaced keys whose `inv` was one of its
sandboxes' (a decision row's shim pid; the harness's decision row needed `inv`, its shim pid being apart), bounded
by the next decision row taking that `inv`: round-195 scratchpad
`agent-a39bbd77ca645893d/broker.py.1586b`. It turned 25 of the 33 green and broke two, because `inv` is reused
across sandboxes:

```text
2540 Violation: a broker final row names 0 of a 5 shortfall   # b.bst's exit closed fallback h.bst's unpaid 5:
                                                                # h.bst reused inv 3007 and wrote no decision row
3443 Violation: books {...} sum to 7, pool 9                   # a.bst's exit closed it while its refund was
                                                                # deferred as `unclaimed`, not paid
1312 (still red under it): the same hold, behind a tail restart that voided the draft's bound
```

## Decomposition

surfaces: `BST_TRACE_INVOCATION` in `tools/native_trace/bwrap_shim.py`; `Broker._closed_tail` and the exit refund
in `tools/jobserver/broker.py`; the harness's sandbox model (`inv` apart from the decision row's pid)
guards: a sandbox's exit closes exactly the untagged holds its refund paid, never another sandbox's on a reused `inv`
gap: the invocation id is the shim's pid, reused across sandboxes, so no reader can tell whose untagged hold it is
track: judgement (a unique invocation per sandbox, or another way to own the hold)

## Decision

The architect's, round 202, 2026-12-05, on main 973fd4d6 (prototype /tmp/claude-0/arch-1663/proto).

```text
Route:     route two: each wrapper row names the FIFO it read. token.c writes `fifo` ("dev:ino" of the auth
           `token_check` trusted) on every `acquire` and `release`; the Broker maps its proxies by `_io._fd_identity`
           in `__init__`; `_closed_tail` assigns an untagged hold to the element whose proxy it drew from, at UX-1663's
           commit point. The refund pays per proxy, so the attribution is exact, needs no decision row (a truncate can
           lose it), survives `inv` reuse and needs no shim change. On one key, an untagged group closes only when
           every older `of ""` hold there drew from the same FIFO (the readers close oldest first).
           First reading the track pastes: a proxy FIFO's dev:ino inside a real bwrap sandbox (bind and fd auth)
           equals the host's `_fd_identity`; if not, fall back to route one.
Rejected:  `BST_TRACE_INVOCATION` as a nonce or pid+start (Plane 2 joins `inv=` to `invocation_id`; `_holder_is_gone`
           reads `inv` as the shim pid); a per-sandbox nonce env var (lost with the decision row after a truncate;
           costs shim, token.c, _common.sh, harness); the round-195 draft (`inv` reused: 2540; bound died: 1312).
Files:     tools/jobserver/client/token.c; tools/jobserver/audit.py (hold carries `fifo`); tools/jobserver/broker.py
           (`__init__` proxy map, `_holder_element`/`_closed_tail`); tests/jobserver_harness.py (`Harness._row` adds
           `fifo`, `kept_out` drops UX-1721, `readers_check`'s ceiling term allows max(0, minted - broker.surplus));
           tests/unit/test_the_pool_never_holds_more_than_its_ceiling.py (flip the test_1721 pins, rebuild the two
           tests built on a paid-but-open hold); tests/unit/test_each_review_reproduction_replays_under_the_harness.py;
           tests/unit/test_a_wrapper_row_names_the_fifo_it_read.py (new); docs/design/jobserver-protocol.md.
Guard:     test_1721 pins flipped: F1 and seed 390 final rows read outstanding 0; `python3 -m tests.jobserver_harness
           0 6000` with UX-1721 out of `kept_out`; the real bga-token's `fifo` equals `_fd_identity` of its FIFO.
Mutation:  drop the `fifo` lookup in `_closed_tail`: the flipped pins read outstanding 3 and 1 (red). Keying by the
           shim pid cannot be expressed: the harness's `inv` is not the decision row's pid.
Class:     product. Schema: `ledger.jsonl` acquire/release gain `fifo`; the protocol's Versioning rule keeps Version 5
           for an added field; decisions.jsonl and plane2.json unchanged.
Invariant: an exit closes exactly the holds that drew from the proxy its refund paid; UX-1663's walk.
Split:     second commit of the UX-1663 track.
```

## Required Fix

A proxied sandbox's untagged holds close when its exit refund lands as `sandbox_exit`, and no other's. Route one:
an invocation id unique per sandbox (shim pid + start, or the decision row's nonce), carried on the acquire rows and
the decision row, the close only once the refund lands (not while `unclaimed`). Route two: anything better.

## Out of Scope

`balanced`, which `UX-1586` already keeps False past the ceiling; a tagged hold (`UX-1552`).

## Acceptance Test

`test_1721_an_exit_paid_untagged_hold_stays_outstanding` flips to assert the F1 schedule's and seed 390's final row
reads outstanding 0; `UX-1721` leaves `kept_out` and `python3 -m tests.jobserver_harness 0 6000` reds only at rows
still open. Mutation: the close keyed by the shim pid alone again (seed 2540 red).

## Outcome (round 202, 2026-12-05) — 🟢 Done

**Premise:** held — no exit closed an untagged namespaced hold its refund paid; a proxy FIFO's `dev:ino` names
the sandbox exactly, inside `bwrap` as on the host.

### The gap, measured

```text
$ python3 -I fifo_probe.py <tree> bga-token      # bubblewrap 0.9.0 (apt), ext4 scratch, --unshare-pid/user
host _fd_identity: 65024:690448
bind auth (fifo:/tmp/sbx/proxies/a.bst.fifo): verdict trusted | fifo 65024:690448
fd auth (4,5, inherited through bwrap):       verdict trusted | fifo 65024:690448
$ python3 -m tests.jobserver_harness 0 6000 --release UX-1721      # main 973fd4d6
28 red of 6000      # each "a broker|controller final row: vault + outstanding 11..14 > ceiling 10"
```

The two pins (`F1`, seed 390) read `vault + outstanding 6 > ceiling 4` at main; `kept_out` held UX-1721.

### After

```text
$ nice -n 10 python3 -m tests.jobserver_harness 0 2000      # head, kept_out empty (after UX-1663's review fold)
0 red of 2000
$ python3 -m tests.jobserver_harness S S+1
0 red of 1 <- 4235
0 red of 1 <- 7362
0 red of 1 <- 10808
0 red of 1 <- 1271
0 red of 1 <- 4516
```

`token.c` names the FIFO its vault opened (`fifo`, `dev:ino`) on each `acquire` and `release`; the hold carries it;
the Broker maps its proxies by `_fd_identity` and, at UX-1663's commit point, closes a key's untagged holds in
runs of one owner oldest first, stopping at the first owner not exiting, so every reader closes the same ones.
The pins read `('broker', pool 3, vault 3, outstanding 0)` and `readers_check` passes.
UX-1663's proxy counts sum the tail's acquire and release rows by `(element, fifo)`, an untagged row by the
FIFO it read (`Broker._of`).
The audit's deferred-hold skip reads an untagged group's owner by its FIFO too (`_fifo_owner`; the breaker's
`defer_double.py`: vault 5 of pool 4 before, 4 after; its refund's destination is unchanged).

### Mutations verified red and reverted (5)

| # | mutation | reddened |
|---|---|---|
| A1 | `_owner` drops the `fifo` lookup | both flipped pins, the fifo-order test (2 cases), `test_359_973`: 5 failed, 2 passed |
| A2 | untagged runs closed behind another sandbox's (no `takewhile`) | `..._never_behind_another_sandboxs[a.bst]`: 1 failed, 5 passed |
| A3 | `token.c` sets no `g_fifo` | `test_a_wrapper_row_names_the_fifo_it_read.py`: 4 failed (host and bwrap, fifo and fd auth) |
| A4 | `_of` reads the row's element alone, not its FIFO | `..._a_mint_inside_an_unclaimed_window_stays_surplus[untagged-by-its-fifo-*]`: 2 failed, 27 passed |
| A5 | the audit's skip ignores the FIFO (`owner = element`) | `test_1721_an_audit_skips_a_deferred_hold_it_attributes_by_its_fifo[untagged]`: 1 failed, 31 passed |

Changed existing tests, each red under its row's mutation: the UX-1586 pair rebuilt on a wrapper that names no
`fifo` (`balanced` without `not over`: 3 failed, 1 passed; the walk's balanced check dropped: 1 failed);
`test_a_group_read_before_a_relay_release_shrank_its_hold_closes_nothing` (hold tuple gains `fifo`; F4's `drop` by
`seq` alone: 1 failed); `test_359_973` (final `(3, 3, 0, True)`; namespaced pid map trusted: 1 failed). The pin
`test_1721_an_exit_paid_untagged_hold_stays_outstanding` is renamed `..._closes_with_its_exit`. The bwrap cases
skip on a host without a runnable `bwrap` (CI; the reason declared in `tests/conftest.py`). The torn-row tests'
`_frame_len` counts the new `fifo` field (a row accepted short in `token.c`: 2 failed, 3 passed - the two shell-glue
cases guard UX-1512 review 3's newline, which that mutation does not reach).

### Deviation from the Required Fix

Route two, no `inv` change; the Acceptance mutation (shim pid alone) cannot be expressed - A1 replaces it.
