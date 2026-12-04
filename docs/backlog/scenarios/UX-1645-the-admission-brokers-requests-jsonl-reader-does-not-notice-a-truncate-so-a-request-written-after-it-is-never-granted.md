# UX-1645: the admission broker's requests.jsonl reader does not notice a truncate, so a request written after it is never granted

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the round-191 breaker on bfe589739 | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — not started; the Acceptance Test names the guard to write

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
