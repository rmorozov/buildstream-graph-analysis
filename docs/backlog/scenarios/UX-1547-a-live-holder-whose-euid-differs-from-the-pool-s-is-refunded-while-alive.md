# UX-1547: a live holder whose euid differs from the pool's is refunded while alive

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** `UX-1523` | **Found by:** the round-184 `UX-1523` part B opus verifier (HOLD) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `test_1547_a_live_holder_of_another_euid_is_not_refunded` (`tests/unit/test_the_pool_never_holds_more_than_its_ceiling.py`)

## Motivation

The uid filter skips a holder whose euid is not the pool's, so its `/proc` entry is never read and its sandbox's pid 1
vouches for the namespace without it. The round-184 verifier found the `UX-1523` part B pin named the wrong mechanism
(non-dumpable keeps the directory uid; the real class is a differing euid), and the live holder is refunded anyway.
Measured:

```text
pytest tests/unit/test_the_pool_never_holds_more_than_its_ceiling.py::test_1523_a_live_holder_of_another_euid_is_refunded
1 passed   (run 2026-12-03; the test pins the refund as known, to be filed)
```

That test is now `test_1547_a_live_holder_of_another_euid_is_not_refunded`, rewritten to expect no refund.

## Decomposition

surfaces: the holder filter in `tools/jobserver/pool.py`'s audit
guards: a live holder of another euid is not refunded
gap: the uid filter treats a foreign euid as absent
track: judgement

## Required Fix

Read a live holder's `/proc` entry whatever its euid, and refund only a holder that is dead.

## Out of Scope

The non-dumpable mechanism's rename; the sandbox zombie model.

## Acceptance Test

The named test, rewritten, expects no refund for a live holder of another euid. Mutation: restore the uid filter, and it
reddens.

## Outcome

## Outcome (round 185, 2026-12-04) — 🟢 Done

**Premise:** held — the uid filter skipped the live holder's entry and pid 1 vouched for the namespace without it.

### The gap, measured

Real kernel (`kernel_case.py`, scratch): auditor `setpriv --reuid=65534`; sandbox `unshare -U -r -p -f sleep` as
65534; a root `nsenter -t <inner> -p sleep` in it (inner pid 2, live); a root `unshare -p -f --mount-proc sleep`
beside it; pid 7 dead. `_holder_is_gone(pid, inv, pidns)` read from each tree:

```text
096c0fd03  unknown=[]   members=[1]  live2_gone=True   dead7_gone=True     # the live root holder refunded
845046e2e  unknown=['*'] members=[1] live2_gone=False  dead7_gone=False    # verifier HOLD: '*' for every namespace
```

At `845046e2e` any refused `ns` link read `*`, and `*` withheld every namespaced refund on the host while an
unrelated container of another euid ran, with no row naming the withheld tokens.

### After

The scan reads every entry whatever its euid, its start (`stat` field 22) first. A process whose `ns` link is refused
keeps its NSpid and PPid: a parent at its own depth shares its namespace (setns enters only a descendant), so a
readable one places it, if that parent started no later than it and reads the same start again after the child's
entry (a pid reused on either side of the two reads fails one or the other; no start, no inference). Else its
topmost same-depth ancestor, if a pid 1, excludes every namespace whose pid 1 is seen. Only the `(ns, pid)` pairs it
may be are unknown, and `_holder_is_gone` withholds those alone. The harness refuses another euid's `ns` link, as
the kernel does to a non-root auditor; its status carries `PPid`, a sandbox process's `stat` its start.

```text
HEAD  pidns=pid:[4026532266] unknown=["('pid:[4026532266]', 2)"] members=[1] live2_gone=False dead7_gone=True
$ pytest -n 2 test_the_pool_never_holds_more_than_its_ceiling.py test_a_namespaced_holder_is_judged_in_its_own_namespace.py \
    test_the_leak_audit_reads_each_row_once.py test_a_dead_vault_holders_key_reused_by_the_next_sandbox_leaves_the_books.py
139 passed in 5.76s
$ python3 -m tests.jobserver_harness 0 3000
0 red of 3000
```

The setns'd root `sleep` has its parent outside, so it stays unknown in the sandbox's namespace; pid 7 is refunded.
Three `UX-1523` tests moved from `(0, 0)` to `(2, 0)` on the blind scan: a refused `ns` link (`readlink` EACCES, a
non-dumpable holder or pid 1) now places the process, so the dead holder is refunded at once and the live one never.
`test_1523_a_non_dumpable_process_proves_no_death_until_it_goes` is renamed `..._is_placed_by_its_status`.
Filed: `UX-1581` (`hidepid=2` hides the holder outright), `UX-1582` (the scan's cost; it also notes the safe-direction
delay of a blind sandbox pid 1 beside a root container). Start ticks are 10 ms: a pid reused within one tick passes.

### Mutations verified red and reverted (9, of `-k "1547 or 1523"`, 27 tests)

| # | mutation | reddened |
|---|---|---|
| A1 | the uid filter restored in `_scan_one` | live-holder, setns, both parent-reused guards; 7 failed |
| A2 | the unknown global: a refused `ns` link adds `*` instead of `_place_blind` | 15 failed, every placement guard |
| A3 | the pid-1 exclusion dropped | the unrelated-container guard x2; 2 failed |
| A4 | in `_place_blind`, the scoped `(ns, pid)` replaced by `*` | the non-dumpable pid-1 case x2, setns and parent-reused guards; 5 failed |
| M1 | `_place_blind` adds nothing to unknown | setns and both parent-reused guards; 5 failed |
| M2 | the parent-depth check dropped | `..._one_namespace_deeper_vouches_for_nothing_above` x2; 2 failed |
| M3 | `_holder_is_gone` drops the `(pidns, pid)` check | setns and parent-reused guards; 4 failed |
| S | the start check dropped (`if False:`) | both pid-reuse guards; 3 failed |
| S2 | only the parent's second start read dropped | `..._a_parent_read_before_its_pid_is_reused_places_nothing`; 1 failed |

**Deviation:** `tests/jobserver_harness.py` (lane 6's) took the `ns` refusal for another euid, `PPid`, a test's
`parents` map, a sandbox process's `stat` and start, and the scoped pair in its zombie check. `audit.py` grows
318 -> ~350 lines (the size gate, adopted at close); `_start_time`'s path names its `proc`, so
`test_a_file_the_sandbox_replaced_in_the_bind_freezes_no_reader.py`'s KERNEL row is renamed to match. The rename `pool.py` -> `audit.py` is the split's.
