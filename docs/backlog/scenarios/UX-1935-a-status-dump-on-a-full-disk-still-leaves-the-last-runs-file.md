# UX-1935: a status dump on a nearly full disk can fail where the old write fit, and a later dump still leaves the last run's file

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** round 209's breaker code pass 2 on 2a2d3144c (`/tmp/brk208-code1/wps.py`, `ct.py`) | **Serves:** R1 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — read again on `e9256cf33` and gone; no code changed here

## Motivation

UX-1826's dump (mkstemp + os.replace, in place only for a read-only file we own) answers four constraints that pull
against each other: stale file, owner, read-only, directory permissions. Its second breaker pass found 0 Highs and:
a disk full to within the old file's pages (8 KiB tmpfs; `nr_inodes=3`) fails the dump with ENOSPC where the old
truncating write fit, and the unlink leaves the file absent; `_write_pool_status` stops at the first refused dump, so
the later status files keep the previous run's JSON and `ledger._admission_pool_block` reads it (pre-existing); an
inode-table ENOSPC names the temp file, not the target; copytree's `shutil.Error` loses errno 28.

## Decomposition

surfaces: `_dump_status`, `_write_pool_status`, `_naming` in `tools/bst_native_build_tracer.py`
guards: real ENOSPC on a small tmpfs (blocks and inodes), stale files from a previous run
gap: the status files carry no run identity a reader can check
track: judgement — a run id in each status file that the ledger compares, rather than more write strategies

## Required Fix

A reader never takes a status file from another run as this run's, whatever write failed.

## Out of Scope

Hard links (UX-1826's residual).

## Acceptance Test

wps.py: no previous-run block read as current. Mutation: the run-id compare removed (red).

## Outcome (round 325, 2026-12-26) — 🟢 Done

No longer happens on main. No code changed in this round, so no mutation.

Read again on `e9256cf33` (gone): stale ctl and brk files on a full 16k tmpfs, `_write_pool_status`: ctl absent, brk rewritten; no old JSON left (ENOSPC still fails the dump).

```text
full/ctl.json ABSENT
full/brk.json {"x": 1}
[('full/ctl.json', 28, '.../full/ctl.json')]
```

Control: same script on 2a2d3144c's tree: `raised 28`, brk.json still `{"previous":"run"}`.
