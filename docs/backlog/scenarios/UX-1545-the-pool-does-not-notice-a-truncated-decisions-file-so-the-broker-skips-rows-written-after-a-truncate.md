# UX-1545: the pool does not notice a truncated decisions file, so the broker skips rows written after a truncate

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the round-184 `UX-1524` part A track | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_truncated_shim_file_is_read_again_from_its_start.py`

## Motivation

`memory.py` re-checks the file's identity, so a truncate is seen. `pool.py`'s `_complete_rows` does not, and its offset
stays past the new end. Measured with the same probe (`probe184/regrow.py`: 200 rows, truncate, regrow 400 rows past the
old offset, then one tick):

```text
memory.MemoryGate (this tree)   tick2 rows: 400   new rows missing: 0      (run 2026-12-03)
pool, at UX-1524 part A         192 of 400 new rows missing               (round-184 holds record, not rerun)
```

The pool's first tick also reads the whole log into memory.

## Decomposition

surfaces: `_complete_rows` in `tools/jobserver/pool.py`
guards: a truncate followed by a regrow past the old offset loses no row
gap: the pool reader's offset is not checked against the file's identity
track: judgement

## Required Fix

Re-check the decisions file's identity in `_complete_rows` as `memory.py` does, so a truncate resets the offset.

## Out of Scope

`memory.py` (already correct); the whole-log first read, which is a separate bound.

## Acceptance Test

The regrow probe on the pool reads 400 of 400 new rows. Mutation: remove the identity re-check, and the probe reports
missing rows (red).

## Outcome

Decision (taken in the lane brief): `_complete_rows`/`_read_rows` take and return a `_Cursor` - the offset, the
file's `(st_dev, st_ino)` and the last 64 bytes read - in place of the bare offset; a cursor whose file is
another inode, shorter than its offset, or no longer holding those bytes there restarts at 0, as `memory.py`
does. Callers updated: `Broker._decisions_at`, `AdmissionBroker._requests_at`, and the two tests that pass an
offset (`test_a_torn_ledger_row_swallows_no_other_row.py`, `test_a_ledger_the_sandbox_replaced_blocks_no_reader.py`).
The surface is `tools/jobserver/_io.py` (`pool.py` was split).

### The gap, measured

```text
$ python3 regrow.py   # scratchpad: Broker._scan_decisions, 200 rows, truncate, 400 rows regrown, one scan - at 7fe154d11
broker._scan_decisions: tick1 rows 200  truncate, regrow 19780 > 9780 bytes
tick2 rows 200   new rows missing: 200
```

### The close, measured

```text
$ python3 regrow.py   # this commit
broker._scan_decisions: tick1 rows 200  truncate, regrow 19780 > 9780 bytes
tick2 rows 400   new rows missing: 0
$ python3 -m pytest -q tests/unit/test_a_truncated_shim_file_is_read_again_from_its_start.py
4 passed in 0.22s
$ python3 -m pytest -n 2 -q $(python3 tools/dev_touching.py --base 096c0fd03 --list)   # 83 files, the lane's three rows
3514 passed, 4 skipped, 4 warnings in 435.13s
```

### Mutations

| mutation in `_io.py` | reddened | run |
|---|---|---|
| `_read_rows` skips `_same_rows` (the re-check dropped) | all four | 4 failed |
| `_same_rows` drops the last-bytes check | `_complete_rows`, broker, admission regrow | 3 failed, 1 passed |
| `_same_rows` drops the inode check | the replaced file | 1 failed, 3 passed |
| `_same_rows` drops `st_size < offset` | nothing: the last-bytes read past a shorter end differs anyway | 4 passed |

Each reverted from the scratch copy; 4 passed after. The size check is a shortcut, not a discriminating guard.

### Verifier hold: a restart re-applied rows already read

A restart re-read rows into reader state never reset (`_asked`, `_open`, `_pending`, `_live`). The cursor now
carries `seen`, a 16-byte digest per line applied, kept across a restart; a line already applied is skipped.

```text
$ python3 p1545.py   # the verifier's probe - at bc6f86bcf
copy-replace: first scan 3  second scan 4 asked {'a0.bst': 2, 'a1.bst': 2, 'a2.bst': 2, 'c0.bst': 1}
partial truncate: first scan 3  second scan 5 asked {'a0.bst': 2, 'a1.bst': 2, 'a2.bst': 1, 'z0.bst': 1, ...}
$ python3 p1545.py   # this commit
copy-replace: first scan 3  second scan 1 asked {'a0.bst': 1, 'a1.bst': 1, 'a2.bst': 1, 'c0.bst': 1}
partial truncate: first scan 3  second scan 3 asked {'a0.bst': 1, 'a1.bst': 1, 'a2.bst': 1, 'z0.bst': 1, ...}
```

| mutation in `_io.py` | reddened | run |
|---|---|---|
| `_unseen` never skips | replaced file, never applied again | 2 failed, 3 passed |
| a restart drops `seen` (`cursor = _START`) | replaced file, never applied again | 2 failed, 3 passed |
| `_same_rows` drops the inode check | replaced file | 1 failed, 4 passed |

Not closed: a file rewritten with different earlier rows but the same 64 bytes at the old offset is not seen as
replaced (the probe's third shape); its new earlier rows stay unread.

Review 2: a whole row is unique (requests carry `pid` and `t`, decisions a random `nonce`), but two shims'
requests for one element torn before `pid` leave byte-identical malformed lines (`{"element": "a.bst", "`), and
the digest set counted the second as applied. The cursor now counts copies: `applied` per line across restarts,
`here` in this file; the Nth copy is applied iff fewer than N were. A copy-replace with a third torn copy reads
`[None]`, two identical torn lines read `[None, None]`.

| mutation in `_io.py` | reddened | run |
|---|---|---|
| `if digest in applied` (the digest set) | identical lines each count once | 1 failed, 5 passed |
| a restart keeps `here` | replaced file, never applied again, identical lines | 3 failed, 3 passed |

Breaker hold 5: `_Cursor.lines` held a dict a distinct line, ~150 B a row; now an `_Applied` (64-bit blake2b digest per line in `array('Q')`, collision odds at 1M rows n^2/2^65 = 3e-8). `python3 cursor_scale.py scale.jsonl 1000000` at 7f4e6d6f5: retained 126.7 MiB, peak 634.8; `cursor_scale2.py` (`lines.since`) this commit: retained 7.8 MiB, peak 515.9 (whole-log first read, out of scope). `python3 -m pytest -q tests/unit/test_a_shim_file_cursor_keeps_a_few_bytes_a_row.py` (50,000 rows, tracemalloc): 1 passed, {'first': 8.73, 'second': 9.36} B a row.
Mutations in `_io.py`: the dict cursor (07f4e6d6f5) {'first': 154.2, 'second': 203.2} 1 failed; `if True:` for `if not self.taken[i]:` 1 failed, 6 passed; a restart keeps only `since` 1 failed, 6 passed.
