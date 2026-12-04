# UX-1581: under `hidepid=2` a live holder of another euid is refunded

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** `UX-1547` | **Found by:** the round-185 opus verifier of `UX-1547` at `845046e2e`, 2026-12-04 | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_the_pool_never_holds_more_than_its_ceiling.py` (`test_1581_under_hidepid_a_hidden_live_holder_is_not_refunded`, `test_1581_the_proc_mounts_last_entry_decides_and_an_unread_one_hides`); the kernel case: `tests/unit/test_a_namespaced_holder_is_judged_in_its_own_namespace.py` (`test_1581_a_root_holder_hidepid_hides_is_not_refunded`)

## Motivation

On a `/proc` mounted `hidepid=2`, another euid's process is not listed at all, so `UX-1547`'s scoped unknown never
sees it: the sandbox's pid 1, ours, vouches for the namespace and a live root holder in it is judged gone. Measured
by the verifier in `unshare -m` with `mount -t proc -o hidepid=2 proc /proc`:

```text
unknown=[] members[ns]=[1] gone=True        # the holder alive
```

## Decomposition

surfaces: `_pid_namespace_members` in `tools/jobserver/audit.py`
guards: a live holder hidden by `hidepid` is not refunded
gap: the scan cannot tell a hidden process from an absent one
track: judgement (read the mount's `hidepid`, or count the namespace's processes another way)

## Required Fix

A scan of a `/proc` that hides other users' processes vouches for no namespace those processes could be in.

## Out of Scope

The scan's cost (`UX-1582`).

## Acceptance Test

A `/proc` mounted `hidepid=2` (or the harness's model of one) with a live root holder in the sandbox: no refund.
Mutation: the hidepid check removed (red).

## Outcome

## Outcome (round 195, 2026-12-04) — 🟢 Done

**Premise:** held — under `hidepid=2` the root holder is not listed, the sandbox's pid 1 vouches alone, and the live
holder is refunded.

### The gap, measured

Real kernel (`kernel_case.py`, scratch): a 65534 `unshare -U -r -p -f sleep`; a root `nsenter -t <init> -p sleep`
in it (inner pid 2, live); the auditor `setpriv --reuid=65534` in an `unshare -m` whose `/proc` is
`mount -t proc -o <opts>`; `_holder_is_gone(pid, inv, pidns)` read from `02686548f`'s `audit.py`:

```text
-- hidepid=2
base unknown=[] members=[1] live2_gone=True dead7_gone=True      # the live root holder refunded
```

### After

`_pid_namespace_members` reads `{proc}/self/mountinfo` once: the last entry whose mount point is `realpath(proc)`,
its super options' `hidepid`. Anything but `0`/`off` adds `*` to `unknown`, unless `CapEff` (from the one
`{proc}/self/status` read, which now also gives the depth) has bit 19, or - for hidepid 1 and 2 only - `gid=` is
the auditor's fsgid or a supplementary group (the kernel's `has_pid_permissions`: `ptraceable` checks ptrace
alone). Unreadable, or no entry: `*`. The harness models the mount (`mount`, `hidden`, the auditor's `me` fields).

```text
-- hidepid=2
work unknown=['*'] members=[1] live2_gone=False dead7_gone=False
-- hidepid=0
work unknown=["('pid:[4026532264]', 2)", "('pid:[4026532266]', 2)"] members=[1] live2_gone=False dead7_gone=True
$ pytest -n 2 test_the_pool_never_holds_more_than_its_ceiling.py test_a_namespaced_holder_is_judged_in_its_own_namespace.py \
    -k "1581 or 1547 or 1523 or syscall_site"
48 passed in 3.79s
```

`*` withholds every namespaced refund on such a host until the sandbox's invocation exits (the safe direction).

### Mutations verified red and reverted (8, of `-k 1581`, 20 tests)

| # | mutation | reddened |
|---|---|---|
| M1 | the hidepid check removed (`unknown` starts empty) | hidden x2, ptraceable x2, the kernel `hidepid=2` case; 5 failed |
| M2 | the CapEff bit ignored | `cap-sys-ptrace` x2; 2 failed |
| M3 | the `gid=` exemption removed | `gid-group` x2, `gid-fsgid` x2; 4 failed |
| M4 | `ptraceable` exempted by `gid=` | `ptraceable-gid-exempts-nothing` x2; 2 failed |
| M5 | the first matching entry decides, not the last | `last-hides`, `last-shows`, the kernel `hidepid=2` case; 3 failed |
| M6 | an unreadable mountinfo shows | `unreadable`; 1 failed |
| M7 | no matching entry shows | `no-entry`, `empty`; 2 failed |
| M8 | the mount point's octal escapes not decoded | `shown`, `last-shows` (a `my proc` path); 2 failed |

**Deviation:** the session's decision let `gid=` exempt every hidepid; the kernel exempts only 1 and 2, so
`ptraceable` with the auditor's gid still adds `*`. `_nspid` now parses a dict `_status_fields` reads (the
self status gives depth, fsgid, groups and CapEff in one read; the `_SITES` and `NOT_THE_BIND` rows renamed);
`tests/jobserver_harness.py` (lane 6's) took `mount`, `hidden` and the self status's `me` fields, walk() untouched;
`tests/conftest.py` declares the kernel case's skip reason. CAP_SYS_PTRACE is read in the auditor's own user
namespace; one below the holders' would trust a listing that still hides them - unmeasured.
