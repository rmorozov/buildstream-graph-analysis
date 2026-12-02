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

## Outcome

### The gap, measured

No build log was read: this machine has no `bst`, `bwrap` or `buildbox-run` (`which` prints nothing), and no committed
capture carries an invocation log, so the per-element sandbox count is not measured. The Decision fixes it regardless.

```text
$ python3 -m pytest -n 1 -q tests/unit/test_the_pool_never_holds_more_than_its_ceiling.py  # the new tests and harness
    # (rerun_proxied dropped, markers `<element>.done`) on fd65de889's pool.py
test_a_second_sandbox_of_one_element_is_drained                         assert (3 == 0)
test_concurrent_sandboxes_of_one_element_drain_its_proxy_once_both_exit assert (0 == 3)   # drained at the first exit
test_a_reused_shim_pid_re_arms_its_marker                               assert (3 == 0)
walk seeds 3 10 11                                                      surplus 4 > the 1 clients minted, ...
8 failed, 51 passed
$ many.py 0 500         # the same walk on fd65de889's pool.py
69 red of 500 (3 10 11 30 35 43 68 71 ...), "surplus 3 > the 0 clients minted"
```

### The close, measured

```text
$ python3 -m pytest -n 1 -q tests/unit/test_the_pool_never_holds_more_than_its_ceiling.py \
    tests/unit/test_an_exit_refund_the_vault_refused_is_a_debt_retried.py
74 passed
$ many.py 0 500         # walk(seed), proxied elements rerun, this pool.py
1 red of 500: seed 94 "a controller final row names 0 of a 6 shortfall" - red on 72a6d6d18 too
```

A reused shim pid re-arms its pair, but the first sandbox's marker is still in the directory, so the poll that reads
the second decision also lists that marker: the second sandbox reads as exited at once, granted nothing and never
stranded. Unlinking the marker would close it; the Decision rejected that.

### Mutations verified red and reverted (4)

Against the two files above (74 tests), `-n 1`, each file restored from a copy.

| # | mutation | red |
|---|---|---|
| M1 | `_done_seen` keyed by element only (add, test and re-arm) | 7: second sandbox, concurrent twin, pid reuse, walk seeds 3 and 10, site coverage, replay |
| M2 | `_exit_once` drains whether or not another sandbox is live | 1: the concurrent twin |
| M3 | a decision row no longer re-arms its (element, pid) | 1: the pid reuse |
| M4 | the shim writes `<element>.done` again | 1: `test_the_shims_marker_names_the_sandbox_the_broker_reads` |
