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

```text
$ pytest tests/unit/test_the_pool_never_holds_more_than_its_ceiling.py -k 1547     # at 096c0fd03's _scan_one
Violation: audit_leaks refunded (6, '3001', 'pid:[4026532001]') in a.bst: a live holder
Violation: _audit_wrapper_leaks refunded (6, '3001', 'pid:[4026532001]') in a.bst: a live holder
2 failed
```

A real kernel, read by a non-root auditor (`setpriv --reuid=65534`) of a root-owned `tail -f /dev/null`: the `ns`
link refused, the status read - so an entry read whatever its euid sees no namespace, and reads `*`, never absent.

```text
os.readlink('/proc/<pid>/ns/pid')  ->  PermissionError(13, 'Permission denied')
/proc/<pid>/status NSpid           ->  31679
```

### After

`_scan_one` drops `os.stat(entry).st_uid != uid`; a foreign entry's refused `ns` link reads `("*", None)` as any
other refused link (UX-1523's lesson: partial visibility is unknown, never dead). The harness's `_readlink` now refuses
another euid's link, as the kernel above does; `_SITES` loses the `os.stat` and `os.getuid` rows.

```text
$ pytest -n 2 tests/unit/test_the_pool_never_holds_more_than_its_ceiling.py \
    tests/unit/test_a_namespaced_holder_is_judged_in_its_own_namespace.py tests/unit/test_the_leak_audit_reads_each_row_once.py
128 passed in 3.66s
$ python3 -m tests.jobserver_harness 0 3000
0 red of 3000
```

### Mutations verified red and reverted (2)

| # | mutation | reddened |
|---|---|---|
| A1 | the uid filter restored in `_scan_one` (`getuid() != 0 and stat(entry).st_uid != getuid()` -> `None`) | `test_1547_...[audit]`, `[broker]`: Violation "a live holder"; 2 failed, 16 passed of `-k "1547 or 1523"` |
| A2 | the harness's foreign `ns` link readable again (`if False:`) | `test_1547_...` x2 and `test_1523_a_namespace_with_no_member_in_sight_proves_no_death` x2: the dead holder refunded on the scan that cannot see; 4 failed, 14 passed |


**Deviation:** `tests/jobserver_harness.py` (lane 6's) took two lines: without them a foreign entry reads whole in the
walk and `test_1523_a_namespace_with_no_member_in_sight_proves_no_death` loses its premise. The rename `pool.py` ->
`audit.py` is the split's.
