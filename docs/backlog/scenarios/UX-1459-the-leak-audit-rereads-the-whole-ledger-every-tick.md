# UX-1459: the leak audit re-reads the whole ledger every tick

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** UX-1451, UX-1458 | **Blocks:** — | **Found by:** the jobserver scenario doc, round two, 2026-12-01 | **Serves:** every `--jobserver` capture longer than a few minutes | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_the_leak_audit_reads_each_row_once.py`

## Motivation

`_gone_holders` rebuilt the outstanding wrapper holders from the whole
ledger on every audit (1 s for `PoolController`, 100 ms for `Broker`),
and walked all of `/proc` whenever any holder carried a `pidns` - the
host's own included. `PoolController` appends a row every 250 ms, so
an hour holds 14,400 rows, and every audit reads them all:

```text
$ python3 hour.py <scratch>     # 14,400 tick rows, one audit
full read: 14400 rows, 52.7 ms per audit
tail read: 4 new rows, 0.067 ms per audit
```

The counted guard, base `pool.py`: 20 audits over 100 rows read 1,050
(`5 x 20 x 21 / 2`); a host-namespace holder walked `/proc` 5 times in
5 audits.

## Decomposition

Input classes: rows appended between audits; a holder acquired many
audits before it dies; a row half-written at the audit; a ledger
truncated under the reader, regrown past the old offset, or rotated to
a new inode; a `leaked` row the disk refused (UX-1458), whole or with a
`shortfall` (UX-1457); a holder on the host's pid namespace, in a gone
sandbox, in a live one.

## Required Fix

In `tools/jobserver/pool.py`: `_HolderTail` keeps a byte offset and the
outstanding `{(pid, inv, pidns): (tool, tokens)}`, reads only complete
rows past the offset, and starts over on a file that is not the one it
read: another inode, shorter than the offset, or different bytes just
before it (up to 64 of the last row read); a refill settles its key at
once, closed or owed the rest. `_holder_is_gone` takes `members` as a
callable, so `/proc` is walked only for a holder outside the host's
namespace whose sandbox is not already gone.

## Out of Scope

The report-side ledger readers in `tools/jobserver/ledger.py`, which
read once per capture. A file regrown on the same inode with the same
64 bytes before the old offset is read as the same file.

## Acceptance Test

`test_the_leak_audit_reads_each_row_once.py` counts the newlines the
ledger hands its reader: 100 over 20 audits, for both auditors; counts
`_pid_namespace_members` calls: 0 for a host holder and a gone sandbox,
one per audit for a live namespaced holder and 0 after its release; a
truncated-and-regrown or rotated ledger refills the new head's holder
and forgets the old one. Mutation: seek to 0 with fresh state reddens
the counts.

## Outcome

## Outcome (round 180, 2026-12-01) — 🟢 Done

**Premise:** held — each audit read every row; host holders walked `/proc`.

### The gap, measured

```text
$ cp <980a560d's pool.py> tools/jobserver/pool.py
$ python3 -m pytest -q tests/unit/test_the_leak_audit_reads_each_row_once.py
9 failed, 7 passed in 0.54s
```

1,050 rows read where 100 were written, for either auditor; 5 walks for
a host holder, 1 for a gone sandbox. On the base the refused-row tests
raise `OSError: [Errno 28]` at the first audit; on UX-1458's `pool.py`
(9 failed) they refill 3 times in 3 audits (13 tokens where 7 belong).
The 7 that pass are controls, the three new-file cases among them: a
full re-read cannot miss a truncation. The verifier's hole, on this
row's first fix: 3 failed - a regrown ledger refilled the forgotten
holder (`[2] == [1]`), a rotated one skipped its head (`[] == [1]`), and
a partial refill whose row the disk refused stopped at 4,096 of 10,000.

### After

```text
$ python3 -m pytest -q tests/unit/test_the_leak_audit_reads_each_row_once.py
16 passed in 0.43s
```

### Mutations verified red and reverted (14)

| # | mutation | reddened |
|---|---|---|
| C1 | seek to 0 with fresh state each audit | 6 of 16: both counts, the four refused rows |
| C2 | offset past a half-written row | 1: the half row |
| C3 | never a new file (`_same_file` not consulted) | 4: every truncation and the rotation |
| C4 | `audit_leaks` does not settle a refill | 2: the controller's refused rows |
| C4b | nor the broker's proxy refill | 1 |
| C4c | nor the broker's vault refill | 1 |
| C5 | `members()` called for every holder | 3: both host holders, the gone sandbox |
| C6 | `/proc` never walked | 3 of 23 with UX-1451's guard |
| F1 | a new file keeps the old holders | 1: the regrown ledger |
| F2 | no check of the bytes before the offset | 1: the regrown ledger |
| F3 | no inode check | 1: the rotation (its bytes before the offset match) |
| F4 | `settle` closes a partial refill | 1: the refused partial refill |
| F5 | no size check | 1: a ledger ending in a blank line |
| F6 | `_apply` ignores a `closed` row | 1 of 17: the closed row |

Every run reverted to green.

After #359's merge (`9894b8fa`) a `closed` row closes its key in the tail: 17 passed.

### Deviation from the Required Fix

The first fix detected a new file by size alone. A malformed `acquire`
row (no `tool`) is now skipped where it used to raise from every audit.
