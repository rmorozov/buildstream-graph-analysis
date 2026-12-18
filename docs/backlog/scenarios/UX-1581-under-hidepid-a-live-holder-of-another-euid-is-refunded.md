# UX-1581: under `hidepid=2` a live holder of another euid is refunded

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** `UX-1547` | **Found by:** the round-185 opus verifier of `UX-1547` at `845046e2e`, 2026-12-04 | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_the_pool_never_holds_more_than_its_ceiling.py` (`test_1581_under_hidepid_a_hidden_live_holder_is_not_refunded`, `test_1581_the_mount_found_by_its_id_decides_and_an_unread_one_hides`); the kernel case: `tests/unit/test_a_namespaced_holder_is_judged_in_its_own_namespace.py` (`test_1581_a_root_holder_hidepid_hides_is_not_refunded`)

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

`_pid_namespace_members` reads the mount `proc` is: an `O_PATH` handle's `mnt_id` (`{proc}/self/fdinfo`), the
`{proc}/self/mountinfo` line with that id, its super options the last field. A `hidepid` but `0`/`off` adds `*`
to `unknown`, unless - from the initial user namespace alone (`{proc}/self/uid_map`, `gid_map` the identity) -
`CapEff` (from the one self status read, which also gives the depth) has bit 19, or for hidepid 1 and 2 `gid=` is
the fsgid or a supplementary group (`has_pid_permissions`: `ptraceable` checks ptrace alone). Any read that
fails, no id or no line: `*`. Every /proc file is decoded `surrogateescape`. The harness models the mount, its
id, the id maps, `hidden` and the auditor's `me` fields.

The verifier's held findings, on the kernel (`kernel_case.py <mount script>`; `base` is `0a23b5fe`):

```text
-- mount -t proc -o hidepid=2 '' /proc                       # an empty source: the options the last field
base unknown=[] members=[1] live2_gone=True dead7_gone=True
work unknown=['*'] members=[1] live2_gone=False dead7_gone=False
-- hidepid=2 at /mnt/x, a plain proc at /proc, mount --move /mnt/x /proc   # mountinfo lists 81 (on top) before 82
base unknown=[] members=[1] live2_gone=True dead7_gone=True
work unknown=['*'] members=[1] live2_gone=False dead7_gone=False
$ pytest -n 2 test_the_pool_never_holds_more_than_its_ceiling.py test_a_namespaced_holder_is_judged_in_its_own_namespace.py \
    test_a_file_the_sandbox_replaced_in_the_bind_freezes_no_reader.py test_the_leak_audit_reads_each_row_once.py \
    test_every_skip_reason_is_declared.py
237 passed in 8.58s
```

`*` withholds every namespaced refund on such a host until the sandbox's invocation exits (the safe direction).

### Mutations verified red and reverted (11, of `-k 1581`, 41 tests)

| # | mutation | reddened |
|---|---|---|
| M1 | the hidepid check removed | hidden, ptraceable, egid, both child-userns, no-uid-map x2, 3 kernel cases; 15 failed |
| M2 | the CapEff bit ignored | `cap-sys-ptrace` x2; 2 failed |
| M3 | the `gid=` exemption removed | `gid-group` x2, `gid-fsgid` x2; 4 failed |
| M4 | `ptraceable` exempted by `gid=` | `ptraceable-gid-exempts-nothing` x2; 2 failed |
| F1 | the super options the third field | `empty-source`, the kernel `empty-source`; 2 failed |
| F2 | the first line on proc's mount point, not its id | `shown`, `its-id-shows`, `a-byte-not-utf-8`, 3 kernel cases; 6 failed |
| F2b | no line or id shows | `empty`, `no-id`; 2 failed |
| F3 | CapEff from any user namespace | `cap-in-a-child-userns` x2, `cap-no-uid-map` x2; 4 failed |
| F4 | `gid=` from any user namespace | `gid-in-a-child-userns` x2; 2 failed |
| F5 | mountinfo decoded strictly | `a-byte-not-utf-8`; 1 failed |
| G | the fsgid read from Gid's first field | `gid-fsgid` x2, `gid-egid-not-fsgid` x2; 4 failed |

The first close's M5-M8 (last entry, octal escapes) went with the mount-point match. A kernel case of an auditor
in `unshare -U -r` did not discriminate F3 (its scan saw no member either way) and was dropped.

**Deviation:** the session's decision let `gid=` exempt every hidepid; the kernel exempts only 1 and 2. `_nspid`
parses a dict `_status_fields` reads (`_SITES`, `NOT_THE_BIND` rows renamed); `tests/jobserver_harness.py` (lane
6's) took the mount, its id, the id maps, `hidden` and `me`, plus `mount_id()`, walk() untouched;
`tests/conftest.py` declares the kernel case's skip reason (4 params).
