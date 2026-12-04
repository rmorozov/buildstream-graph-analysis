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

**Review (verifier).** Three holes at `44bf506e2`: an empty `pread` before the pinned size ended the pass as EOF
(truncate to 0 between passes read `{'ninja': (0, 2)}` - peak, holds), a truncate and rewrite to the same size read
the new bytes (peak 2), and `_lines` re-joined its pending tail to every chunk (64 MiB of NUL 58 s, base 0.26 s).
Now an early end is a failure, a pass whose CRC-32 differs from the first whole pass's is one, both counted in
`failures` (`UX-1641` names the pass), and each chunk is searched alone, a line's parts joined once.

```text
$ python3 -m pytest -q tests/unit/test_a_ledger_changed_between_the_passes_reads_one_snapshot.py
44bf506e2: 4 failed, 2 passed (truncate, truncate-rewrite, cut inside pass 1, linear)        now: 6 passed
verifier's longline.py 64: wall 0.32 s
```

| A mutation | reddened | count |
|---|---|---|
| an early empty `pread` is EOF | cut inside pass 1 | 1 failed, 5 passed |
| no CRC across passes | truncate-rewrite | 1 failed, 5 passed |
| the pending tail re-joined to each chunk | linear (16 MiB 3.3 s) | 1 failed, 5 passed |
