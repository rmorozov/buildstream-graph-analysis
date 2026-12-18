# UX-1530: an element's second sandbox is never drained, because `_exit_once` accepts one `.done` per element

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** `UX-1510` | **Found by:** the round-182 UX-1510 review-fix harness | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_the_pool_never_holds_more_than_its_ceiling.py`

## Motivation

`_exit_once` accepts one `.done` per element, so a second sandbox for the same element is never drained. This is a
defect only if BuildStream runs two sandboxes for one element, which is unestablished.

## Decomposition

surfaces: `_exit_once` in the jobserver package
guards: none yet; the first step is a measurement
gap: whether BuildStream starts a second sandbox for one element is not known
track: judgement; the architect decides after the measurement

## Required Fix

First establish from a real build log whether an element ever gets two sandboxes. If it does, key `_exit_once` by
sandbox, not element. If not, record the measurement and close without a code change.

## Out of Scope

Anything else in the exit path.

## Acceptance Test

The measurement is pasted (the build log's sandbox count per element). If two sandboxes occur, a second `.done` is
drained. Mutation: key by element again (red).

## Decision

Architect, 2026-12-02. The measurement is not a precondition: the fix is keyed by sandbox whatever BuildStream does.

```text
Route:     the marker becomes `<element>.<shim pid>.done` (bwrap_shim.py `_element_proxy_paths`), the pid the decision
           row's; the Broker tracks live pids per element and drains the proxy only when that set is empty, because
           concurrent sandboxes of one element share a proxy; `_done_seen` is keyed (element, pid), a later decision
           with the same pair re-arms it (pid reuse); a legacy `<element>.done` reads as pid None
Rejected:  having the broker unlink a consumed marker
Files:     tools/jobserver/pool.py, tools/native_trace/bwrap_shim.py, tests/jobserver_harness.py (drop rerun_proxied),
           tests/unit/test_the_pool_never_holds_more_than_its_ceiling.py (the pin flips; a concurrent-twin case),
           docs/design/jobserver-protocol.md (the shim-files table; no version bump)
Mutation:  key `_done_seen` by element only
```

The verifier's hold on 6e27c8abf replaced the pid with a per-sandbox nonce and dropped the legacy marker (Outcome).

## Outcome

### The gap, measured

No build log was read: this machine has no `bst`, `bwrap` or `buildbox-run`, and no committed capture carries an
invocation log, so the per-element sandbox count is not measured. The Decision fixes it regardless.

```text
$ python3 -m pytest -n 1 -q tests/unit/test_the_pool_never_holds_more_than_its_ceiling.py  # on fd65de889's pool.py,
    # the new harness with `<element>.done` markers
second sandbox, concurrent twin: assert (3 == 0), assert (0 == 3); walk seeds 3 10 11 red; 8 failed, 51 passed
$ test_zz_attack.py -k "r1b or r1c or r2 or r2b or r3 or r4 or r5"   # the verifier's repros on 6e27c8abf
r1c: a reused shim pid's stale marker drains the live sandbox (`_repay refunded 3 ... lost 0`); r2: a lost
marker strands every later sandbox of the element; r3: a legacy marker then an unmarked exit unbalances the stop;
r4: `a.123` parses as pid 123; r5: `c/a.bst`'s marker sits in `px/c/`, never listed
$ sweep_tree.py <tree> 0 3000
72a6d6d18: 1 red (94)          6e27c8abf: 3 red (94 1133 1717)
```

### The close, measured

```text
$ python3 -m pytest -n 1 -q tests/unit/test_the_pool_never_holds_more_than_its_ceiling.py \
    tests/unit/test_an_exit_refund_the_vault_refused_is_a_debt_retried.py
88 passed
$ test_zz_attack.py, its marker names moved to nonces, r4 asserting no parse        # the same repros
7 passed: r1b/r1c granted 3 after the stale marker; r2/r2b drained; r3 balanced; r5 listed as `c/a.bst`
$ python3 -m tests.jobserver_harness 0 3000
2 red of 3000: 2211, 2573, both class H        # 3 before the second review fix: 2056 2873 (H), 2223 (S)
```

The shim draws a 64-bit nonce (`_resolve_kind_and_probe`), writes it in its decision row beside its pid, and names
its marker `<element, % and / escaped>.<nonce>.done` in the directory the broker lists. The broker keys a sandbox by
(element, nonce), parses only `[0-9a-f]{16}`, drains the shared proxy once none is live, and ends a sandbox whose
shim pid the audit's `_holder_is_gone` calls gone (probed before the decisions read) - a lost marker no longer
strands the element. Legacy `<element>.done` and the re-arm are gone; stop drains every lent proxy directly. The walk's
twins are real sandboxes with rows and markers, and a shim is killed before its marker at `FAULT_P`.

Red seeds, by class, against 72a6d6d18 (`python3 -m tests.jobserver_harness`, `fin.py` books at the failure):

- H, pre-existing: a dead host wrapper's (`('c', n)`) tokens neither refunded nor named at the final row - 94 on
  72a6d6d18 and 6e27c8abf, 1133 and 1717 on 6e27c8abf, 2211 and 2573 now. No sandbox or proxy is involved.
- S, fixed here: a sandbox of an element started and took tokens left in the shared proxy between the decisions
  read and a sibling's drain, which booked them a dead holder's and refunded them (2223: `_repay refunded 2 for
  ('E', 'b.bst'), which lost 0`). A drain now keeps what it found missing lent (`unclaimed`); a row for the element
  read later claims it (`claimed`), else after `_CLAIM_READS` (1) more good read with none live it is refunded, and
  stop refunds it all. K = 1: a shim writes its row before its sandbox runs, so any sibling that took tokens before
  the drain has a whole row on disk, which the first read opened after the drain returns. No decisions file: at once.
  Seed 2223 no longer replays it (the start-time reads moved the schedule; refund-at-once is 0 red of 3000), so the
  hand interleaving `test_a_sibling_that_takes_proxy_tokens_before_the_drain_owns_them` is its guard.

Shim liveness (`_shim_is_gone`) is `_holder_is_gone` plus `/proc/<pid>/stat` field 22 against the start time read
when the row was: a reused pid reads as gone. The holder audit keeps its own test. The harness gives every host pid
a start time, a reused one a later one.

### Mutations verified red and reverted (13)

Against the two files above (88 tests), `-n 1`, each file restored from a copy.

| # | mutation | red |
|---|---|---|
| M1 | `_exit_once` dedupes by element only | 4: second sandbox, concurrent twin, ten polls, site coverage |
| M2 | drain whether or not another sandbox is live | 1: the concurrent twin |
| M3 | the shim names its marker by its pid | 3: `test_the_shims_marker_names_the_sandbox_the_broker_reads` |
| M4 | the liveness drop removed | 2: `a_shim_gone_without_its_marker`, `unreadable_for_ten_polls` |
| M5 | the shim does not escape `/` and `%` | 2: the nested elements |
| M6 | the nonce parsed as `\w{16}` | 2: uppercase and Arabic-Indic digits |
| M7 | the decision row without its nonce | 3: the marker test, each element |
| M8 | every shim draws the same nonce | 1: `test_each_shim_draws_its_own_nonce` |
| M9 | walk twins write no decision row | 2: concurrent twin, `the_walk_exits_one_of_two_live` |
| M10 | refund the missing remainder at once | 2: the sibling interleaving, `refunded_after_one_read` |
| M11 | no start-time comparison | 1: `test_a_shim_pid_reused_before_the_probe_reads_as_gone` |
| M12 | a later row claims nothing | 1: the sibling interleaving |
| M13 | unclaimed never expires | 2: `refunded_after_one_read`, `a_failed_read_at_a_sandbox_exit_closes_its_holders` |

**Breaker, round 184.** The shim writes its own start time in its row: a pid reused before the read stayed live
(`test_a_shim_killed_before_its_row_is_read_is_an_exit_whoever_holds_its_pid`; start read at the read: 1 failed).
The walk checks every dead sandbox drained within 13 polls (`_UNREAD_POLLS` + 3), 0 red of 3000 unmutated; red of
3000: shim start time 46, shim death ends the sandbox 876, the row's start 19. Keep-missing-lent and glued rows: 0
(also at 10 polls), held by the sibling interleaving (3 failed) and the torn-row file (5 failed).
