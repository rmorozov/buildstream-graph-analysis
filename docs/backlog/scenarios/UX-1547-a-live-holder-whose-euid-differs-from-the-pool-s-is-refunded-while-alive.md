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

The scan reads every entry whatever its euid. A process whose `ns` link is refused keeps its NSpid and PPid: a parent
at its own depth shares its namespace (setns can only enter a descendant), so a readable one places it; else its
topmost same-depth ancestor, if a pid 1, excludes every namespace whose pid 1 is seen. Only `(ns, pid)` it may be is
unknown, and `_holder_is_gone` withholds that pair alone. The harness refuses another euid's `ns` link, as the kernel
does to a non-root auditor, and its status carries `PPid`.

```text
HEAD       unknown=["('pid:[4026532266]', 2)", "('pid:[4026532269]', 2)"] members=[1] live2_gone=False dead7_gone=True
$ pytest -n 2 test_the_pool_never_holds_more_than_its_ceiling.py test_a_namespaced_holder_is_judged_in_its_own_namespace.py \
    test_the_leak_audit_reads_each_row_once.py test_a_dead_vault_holders_key_reused_by_the_next_sandbox_leaves_the_books.py
132 passed in 3.47s
$ python3 -m tests.jobserver_harness 0 3000
0 red of 3000
```

The setns'd root `sleep` has its parent outside, so it stays unknown in both depth-2 namespaces; pid 7 is refunded.
Three `UX-1523` tests moved from `(0, 0)` to `(2, 0)` on the blind scan: a refused `ns` link (`readlink` EACCES, a
non-dumpable holder or pid 1) now places the process, so the dead holder is refunded at once and the live one never.
`test_1523_a_non_dumpable_process_proves_no_death_until_it_goes` is renamed `..._is_placed_by_its_status`.
Filed: `UX-1581` (`hidepid=2` hides the holder outright), `UX-1582` (the scan's cost per other-euid entry).

### Mutations verified red and reverted (4)

| # | mutation | reddened (of `-k "1547 or 1523"`, 20) |
|---|---|---|
| A1 | the uid filter restored in `_scan_one` | `test_1547_a_live_holder_..._not_refunded` x2: Violation "a live holder"; 2 failed |
| A2 | the unknown global again: a refused `ns` link adds `*` instead of `_place_blind` | the unrelated-container guard x2, the live-holder guard x2, the 1523 readlink and non-dumpable cases x6; 10 failed |
| A3 | depth and pid only: the pid-1 exclusion dropped from `_place_blind` | `test_1547_a_foreign_process_in_an_unrelated_namespace_...` x2; 2 failed |
| A4 | in `_place_blind`, the scoped `(ns, pid)` replaced by `*` | the non-dumpable pid-1 case x2; 2 failed - the unrelated container never reaches the line (its pid 1 is excluded first) |

**Deviation:** `tests/jobserver_harness.py` (lane 6's) took the `ns` refusal for another euid, a `PPid` line and the
scoped pair in its zombie check. The rename `pool.py` -> `audit.py` is the split's.
