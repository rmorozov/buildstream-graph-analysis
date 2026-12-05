# UX-1582: a scan reads every other-euid `/proc` entry twice

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** `UX-1547` | **Found by:** the round-185 opus verifier of `UX-1547` at `845046e2e`, 2026-12-04 | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_namespaced_holder_is_judged_in_its_own_namespace.py` (`test_1582_a_host_entry_costs_one_read_then_none`, `test_1582_a_pid_reused_by_a_nested_process_is_read_again`)

## Motivation

`UX-1547` dropped the uid filter, so each other-euid entry now costs a refused `readlink` plus a status read, where
one `stat` skipped it. The verifier's reading, per `_pid_namespace_members` call:

```text
1000 root sleeps:      base 1.6 ms   head 28.7 ms
148 /proc entries:     base 0.2 ms   head 1.7 ms
```

The `UX-1547` hold answer adds a `stat` read per entry (its start, read first) and one more per same-depth parent of
a blind process. Beside the cost, a safe-direction delay: with a sandbox's pid 1 blind and a root container beside
it, a blind process at the container's top places nothing, so dead holders at small inner pids are withheld until
the container exits.

## Decomposition

surfaces: `_scan_one` and `_pid_namespace_members` in `tools/jobserver/audit.py`
guards: a scan's cost per entry, measured
gap: no bound on the scan's cost against the host's process count
track: judgement (skip entries at this depth before reading `ns`, from `stat`'s field or the status alone)

## Required Fix

A host-namespace entry of another euid costs no more than it did before `UX-1547`; a nested one is still read.

## Out of Scope

`hidepid` (`UX-1581`).

## Acceptance Test

1000 root sleeps: a scan within 2x the base's 1.6 ms, on the same machine. Mutation: the early skip removed (red).

## Outcome

## Outcome (round 195, 2026-12-04) — 🟢 Done

**Premise:** held — every other-euid entry cost a `stat` read, a refused `readlink` and a status read, where one
`os.stat` had skipped it.

### The gap, measured

`bench.py` (scratch): 1000 root `sleep`s, `_pid_namespace_members()` CPU per call as euid 65534 (`setresuid` after
import), 30 calls after a first; `base` is `096c0fd03` (the uid filter), `head` `02686548f`:

```text
-- 1000 root sleeps, auditor 65534, no sandbox
base    first cpu   2.06 ms  then cpu   1.81 ms
head    first cpu  37.66 ms  then cpu  31.31 ms
```

### After

Every entry is `os.stat`ed first. An entry of another euid than the auditor's fsuid (`Uid`, from the one self
status read) is read for its depth alone - one status read, parsed up to `NSpid` - and skipped at this depth or
above (or a zombie), before its start or `ns` link. A nested one is read as `UX-1547` reads it, start first. Any
entry found above is remembered by its stat identity `(st_dev, st_ino, st_ctime_ns, depth)` until the next scan:
a process's pid namespace is fixed for its life and a reused pid is a new `/proc` inode, so the next scan skips
it on its `stat` alone. `work` is this tree, `nocache` it with the identity lookup removed:

```text
-- 1000 root sleeps, auditor 65534, no sandbox
work    first cpu  14.27 ms  then cpu   2.02 ms        # 1.1x base, one round
-- 1000 root sleeps, a 65534 sandbox, auditor 65534
base    first cpu   1.42 ms  then cpu   1.33 ms
head    first cpu  31.17 ms  then cpu  32.10 ms
nocache first cpu  16.14 ms  then cpu  14.14 ms        # the status read alone: 10.6x base
work    first cpu  13.77 ms  then cpu   1.78 ms        # 1.34x base
-- the same, auditor root
base    first cpu   2.64 ms  then cpu   1.72 ms
head    first cpu  11.39 ms  then cpu  10.12 ms
work    first cpu  11.90 ms  then cpu   1.73 ms        # 1.0x base
102 /proc entries, auditor 65534: base 0.14 ms  head 2.41 ms  work 0.24 ms (first 1.43 ms)
-- 1000 root sleeps, auditor 65534, no sandbox, three rounds at 1d59245b (with the UX-1581 review's mount id)
base    first cpu   1.85 ms  then cpu   1.73 ms     work    first cpu  15.45 ms  then cpu   2.44 ms   # 1.41x
base    first cpu   1.88 ms  then cpu   1.70 ms     work    first cpu  15.22 ms  then cpu   2.34 ms   # 1.38x
base    first cpu   1.82 ms  then cpu   1.69 ms     work    first cpu  14.00 ms  then cpu   1.93 ms   # 1.14x
$ python3 -m tests.jobserver_harness 0 3000
1 red of 3000            # seed 2356, books sum to 10, pool 9 - red at 02686548f too (UX-1650)
```

A scan after the first pays a `stat` per entry: steady state 1.1-1.4x base here, and the round-195 verifier read
1.33-1.43x over three interleaved runs of 1000 root sleeps and 1.2x of 8000. The first scan after the auditor
starts pays one status read per other-euid entry: 14-15.5 ms per 1000, 8x base here, 6-7x the verifier's. The guard counts reads through the injectable `open`/`os`, never time: a host entry of another
euid is one status read, then none; the namespace's entries are read in full every scan.

### Mutations verified red and reverted (4, of `-k "1582 or 1547 or 1523 or 1581"`, 51 tests)

| # | mutation | reddened |
|---|---|---|
| K1 | the early skip removed (`other and _depth_at_most` never true) | `..._costs_one_read_then_none[other]`; 1 failed |
| K2 | the identity lookup removed | `..._costs_one_read_then_none` x2; 2 failed |
| K3 | any remembered pid skipped, its inode unchecked | `..._a_pid_reused_by_a_nested_process_is_read_again` x2; 2 failed |
| K4 | one namespace down skipped too (`<= depth + 1`) | both 1582 `[other]`, every 1547/1581 harness case; 22 failed |

`UX-1547`'s A1 (the uid filter restored), S and S2 still redden 22, 3 and 1 of the same 51.

**Deviation:** the first scan is not within 2x - 6-8x base, one status read per other-euid entry; a long-lived
auditor (the broker's, the controller's) pays it once. The decided per-scan NSpid read alone measured 10.6x base
every scan (`nocache`), so a found-above entry is remembered by its stat identity across scans (module state,
`_SHALLOW`); the root path takes the same skip. The fixture's Uid fields differ, so the fsuid's index reddens
`[own]` when moved to the real uid (1 failed).
`_scan_one` is the cache over `_read_entry` (the old body; its `_SITES` row renamed) and `_depth_at_most`.
