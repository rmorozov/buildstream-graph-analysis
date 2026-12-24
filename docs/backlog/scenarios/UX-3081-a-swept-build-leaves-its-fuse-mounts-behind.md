# UX-3081: a build swept under a deaf script leaves its FUSE mounts behind

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the steward's joint attack on PRs 484 and 485, 2026-12-23 | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Medium:** `tools/process_tree.py` · signal

**Guard:** `tests/unit/test_the_kill_step_leaves_no_process_of_the_build.py`

## Motivation

`bga capture run ... -- ./w.sh`, where `w.sh` is `trap '' INT TERM; bst ... build all.bst; exit 0`, then one SIGINT to the capture. Real
BuildStream 2.8.2, three elements building at once, main `18af04dee` and 484 with 485 joined alike:

```text
rc=130 after 18.0s left=0
bga: ended what the capture had left running: buildbox-fuse (…), buildbox-fuse (…), buildbox-fuse (…)
procs 0 mounts 3
```

The three mounts under `<cache>/buildstream/cas/staging/cas-tmpdir*` have no server left. `rm -rf` of the cache says `Device or resource
busy` until `umount -l`. A killed shim under a deaf script (`UX-2683`) leaves the same three. A script that hears signals leaves none.

## Decomposition

surfaces: the sweep in `tools/process_tree.py`, its callers in `tools/bst_run_wrapped.py`
input classes: a deaf script and one that hears; a stop and a killed shim; a mount of this build and of another on the same cache
guards: the mounts under the cache after each

## Decision

```text
Route:     The kill step reads, while each process is frozen, which FUSE connection it serves (`fuse_connection` in the fdinfo of
           its `/dev/fuse`; on a kernel without that line, the mount point in its command line). Once it is dead, a mount of
           that connection whose `statvfs` says ENOTCONN (asked in a thread, at most 1 s for all) is unmounted lazily: `umount2`, else `fusermount3 -u -z`.
Rejected:  Every dead mount under the cache: another build's, or one left before, is not ours. SIGHUP first, which
           `buildbox-fuse` hears under `trap '' INT TERM`: not under one that ignores HUP too. `bst` started with its signals at their default: a
           capture would change what the build inherits. `stat` as the question: it answered from its cache on a dead mount.
Files:     tools/process_tree.py
Size:      60
Guard:     test_the_kill_step_leaves_no_process_of_the_build.py
Mutation:  no unmount; one of a mount that answers; `stat` for `statvfs`; asked in our thread; the command line not read, or naming two
Class:     product (R4)
Invariant: After the kill step no mount is left that one of the killed served, and every other mount is as it was.
Proof:     "is it this process's": the kernel's connection number, read while it is stopped. "is it dead": ENOTCONN from the
           kernel, which a connection with any holder of its descriptor alive does not give.
```

## Attacks

Round 285's breaker on the design and its prototype; the answer is in the code.

| input | on the prototype | answer |
|---|---|---|
| another process holds the connection's descriptor and does not read it | `statvfs`, and the capture, hang for ever | asked in a daemon thread, one deadline for all |
| a kernel without `fuse_connection`, a command line that names two mount points | another's dead mount unmounted | only when it names exactly one |
| two mounts at one point (suspect) | - | only the topmost counts |
| a SIGCONT while the kill step freezes (suspect) | - | who moves again is stopped again |

## Required Fix

What the sweep ends leaves no mount of this capture's build. A mount of another build on the same cache is not touched.

## Out of Scope

A build whose capture itself was killed with SIGKILL.

## Acceptance Test

The command above leaves 0 mounts under the cache, and a second build's live mount on the same cache stays (container, with FUSE).

## Outcome (round 285, 2026-12-24) — 🟢 Done

**Premise:** held.

### The gap and the close, measured

Real BuildStream 2.8.2, 4 CPUs, three elements building; one SIGINT to the capture, `trap '' INT TERM` in the script; the state after the capture:

```text
                                    main                             here
one Ctrl-C                          18.0 s, 3 dead mounts            18.0 s, 0 mounts
the same, `bst` by its path         18.0 s, 3 dead mounts            17.9 s, 0 mounts
a killed shim, a left build         -                                3.8 s, 0 mounts
```

As root through `umount2`; for a user through `fusermount3 -u -z`. A second server's live mount stays.

### Mutations verified red and reverted

| mutation | reddened |
|---|---|
| nothing unmounted; the command line not read; a mount point's `\040` not | `test_a_killed_fuse_server_leaves_no_mount_and_no_other_is_touched` |
| a mount unmounted on any error; `stat` for `statvfs`; asked in our own thread | `test_only_a_mount_without_a_server_is_unmounted` |
| a covered mount taken; one of two named; every connection's | `test_a_mount_another_covers_or_a_command_line_that_names_two_is_left` |

**Deviation:** the kill step does it, not the sweep's callers, so a stop, a sweep and a dead shim's build all have it.
