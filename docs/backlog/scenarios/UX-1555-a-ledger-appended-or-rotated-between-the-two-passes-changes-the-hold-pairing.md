# UX-1555: a ledger appended or rotated between the two passes changes the hold pairing

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** `UX-1524` | **Found by:** the round-184 breaker pass 3 (F3 and a suspect) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_ledger_changed_between_the_passes_reads_one_snapshot.py`

## Motivation

The streaming report reads the ledger twice. `grow3.py` (round-184 scratchpad): acquire pid1 t1, release t2,
acquire pid2 t3, release t4; between the passes, acquire pid1 t0.5 is appended:

```text
peak_holders 2     snapshot before the append 1, after it 1
```

A rotation between the passes reads 2 where either file alone reads 1. Both are older than round 184.

## Decomposition

surfaces: the two-pass hold reduction in `tools/jobserver/ledger.py`
guards: the streaming read equals a full read of one snapshot
gap: the file changing between passes
track: judgement

## Required Fix

Fix the second pass to the first pass's identity and byte length (inode, size), and ignore bytes past it.

## Out of Scope

A ledger written while a single pass reads it.

## Acceptance Test

`grow3.py` and a rotation: `peak_holders` 1. Mutation: the second pass reads to EOF (red).

## Outcome

**Gap measured.** The guard at `096c0fd03`, through the real `LedgerRows` (the file changed once its first pass is
read to the end; `with` dropped, since the old class had none):

```text
$ python3 -m pytest -q tests/unit/test_a_ledger_changed_between_the_passes_reads_one_snapshot.py
[append] E  assert (2, 2, 0) == (1, 2, 0)        (peak_holders, holds, open)
[rotate] E  assert (2, 2, 0) == (1, 2, 0)
2 failed
```

**Close measured.** `LedgerRows`' first iteration opens the file once (`regular_file`) and `fstat`s its size; every
pass `pread`s that open file description up to that size, so an append is not read and a rotation reads the original
inode. A context manager: `report_block` holds one snapshot across all four reductions and closes it.

```text
$ python3 -m pytest -q tests/unit/test_a_ledger_changed_between_the_passes_reads_one_snapshot.py
2 passed
```

| A mutation | reddened | count |
|---|---|---|
| each pass reads to EOF (`fstat` size per pass, not the first) | `[append]` | 1 failed, 1 passed |
| each pass reopens the path (no snapshot) | `[append]`, `[rotate]` | 2 failed |
