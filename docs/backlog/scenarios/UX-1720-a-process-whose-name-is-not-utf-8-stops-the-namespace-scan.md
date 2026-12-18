# UX-1720: a process whose name is not UTF-8 stops the namespace scan

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** `UX-1451` | **Found by:** the round-195 verifier of `UX-1581` at `0a23b5fe`, 2026-12-04 | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_namespaced_holder_is_judged_in_its_own_namespace.py` (`test_1720_a_comm_that_is_not_utf_8_breaks_no_scan`)

## Motivation

`prctl(PR_SET_NAME)` takes any byte, and `/proc/<pid>/status`'s `Name:` prints it raw. The scan decodes status as
strict UTF-8, so one process named `x\xff` raises `UnicodeDecodeError` out of `_pid_namespace_members` - out of
`Broker.tick` - for an auditor that reads that status: a non-root one, on the base and on `UX-1582`'s head.

## Decomposition

surfaces: `_status_fields` in `tools/jobserver/audit.py`
guards: a scan of a /proc holding a process named `x\xff` returns its table
gap: one status line that is not UTF-8 raises out of the audit
track: mechanical (decode the status `surrogateescape`)

## Required Fix

No status read of the scan raises on a byte that is not UTF-8.

## Out of Scope

The hidepid reads (`UX-1581`, already `surrogateescape`).

## Acceptance Test

A fake /proc with a host process and a namespace member each named `x\xff`, scanned as their euid and as another:
the table, no raise. Mutation: the status decoded strictly (red).

## Outcome

## Outcome (round 195, 2026-12-04) — 🟢 Done

**Premise:** held — a root process named `x\xff` stops a non-root auditor's scan, on the base and on the head.

### The gap, measured

`comm_case.py` (scratch): a root `python3` that `prctl(15, b"x\xff")`s and sleeps; `_pid_namespace_members()` as
euid 65534 from each tree:

```text
/proc/12719/comm: b'x\xff\n'
02686548f raised UnicodeDecodeError 'utf-8' codec can't decode byte 0xff in position 7: invalid start byte
```

### After

`_status_fields` decodes `surrogateescape`: the name is carried escaped, no field the scan reads is changed.

```text
work members {} unknown []
$ pytest -n 2 test_a_namespaced_holder_is_judged_in_its_own_namespace.py test_the_pool_never_holds_more_than_its_ceiling.py \
    test_the_leak_audit_reads_each_row_once.py
208 passed in 4.17s
```

### Mutations verified red and reverted (1)

| # | mutation | reddened |
|---|---|---|
| A1 | the status decoded strictly | `[other]` (the host entry's depth read), `[own]` (the member's full read), `UnicodeDecodeError`; 2 failed |

**Deviation:** none.
