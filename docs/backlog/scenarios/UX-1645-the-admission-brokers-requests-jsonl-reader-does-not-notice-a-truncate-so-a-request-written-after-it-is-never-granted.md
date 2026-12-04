# UX-1645: the admission broker's requests.jsonl reader does not notice a truncate, so a request written after it is never granted

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the round-191 breaker on bfe589739 | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_the_admission_broker_reads_a_truncated_requests_file.py`

## Motivation

`UX-1545`'s sibling: `AdmissionBroker` reads `requests.jsonl` through the same `_io._complete_rows`, whose offset
stays past the end of a truncated file. In the `UX-1640` harness, three a.bst admissions, then the file truncated to 0,
then b.bst's request at byte 0, three ticks, six more rows regrowing it past the old offset, three ticks:

```text
offset 165, size after b's row 59; b.bst granted: 0
regrown to 323: b.bst granted: 0, pending [zz.bst 90003, 90004, 90005], rows read 7 of 10 written
```

b.bst's request is never granted; its build waits on a token that does not come.

## Decomposition

surfaces: `tools/jobserver/_io.py` (`_complete_rows`), `tools/jobserver/admission.py` (`_requests_offset`)
guards: a pin under `UX-1644`'s requests-file fault, flipped
gap: a read offset past a truncated file's end skips the rows written after it
track: bounded

## Required Fix

`_complete_rows`' callers notice a file shorter than their offset, or a new inode, and start over at 0 - the fix
`UX-1545` makes for the decisions file, on the same function.

## Out of Scope

The decisions file (`UX-1545`). Re-granting a request read twice after a restart, beyond what the broker's pending
list already deduplicates.

## Acceptance Test

The schedule above grants b.bst, and the walk with the requests file faulted (`UX-1644`) and this row's keep-out
released is green over seeds 0-999.

## Outcome

The row is worked from the coordinator's line (task file and lane 6's pin not on `origin/claude/project-thread-e3ruj1`,
head bfe589739). Closed by `UX-1545` (a535a2fca, the `_Cursor` re-check; 00bfe8bfa / 4086723cb, rows applied once):
`AdmissionBroker._scan_requests` reads through `_complete_rows`. This commit is the guard alone: 4 requests read, the
file truncated and regrown to 2, 4 or 9 new requests, one scan.

### The gap, measured

```text
$ python3 -m pytest -q tests/unit/test_the_admission_broker_reads_a_truncated_requests_file.py   # tools/jobserver at 096c0fd03
FAILED [shorter]    ['a0.bst', ..., 'a3.bst'] - no b row read
FAILED [same-size]  ['a0.bst', ..., 'a3.bst'] - no b row read
FAILED [longer]     ['a0.bst', ..., 'b5.bst', ...] - b0..b3 missed, read from the old offset
3 failed in 0.23s
```

### The close, measured

```text
$ python3 -m pytest -q tests/unit/test_the_admission_broker_reads_a_truncated_requests_file.py   # this commit
3 passed in 0.19s
```

### Mutations

| mutation in `_io.py` | reddened | run |
|---|---|---|
| `_read_rows` skips `_same_rows` | shorter, same-size, longer | 3 failed |
| `_same_rows` drops the last-bytes check | same-size, longer | 2 failed, 1 passed |
| `_same_rows` drops `st_size < offset` | nothing: the last-bytes check catches a shorter file | 3 passed |

Each reverted from the scratch copy; 3 passed after.

**Deviation.** No code change: the fix landed under UX-1545; this row adds the guard.
