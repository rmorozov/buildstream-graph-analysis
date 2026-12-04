# UX-1536: a shell row glued behind a torn helper row is lost, and the ledger counts no malformed line

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** `UX-1512` | **Found by:** the round-182 breaker's fourth pass (`enospc.py bash`, `swallow.py bash 5`, `30`) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** bounded | **Reading:** container

**Guard:** `tests/unit/test_a_shell_written_row_carries_no_tokens.py`

## Motivation

bash writes a `_common.sh` row's leading `\n` alone (it line-buffers). When a helper's frame is torn between that
`\n` and the body, the body lands glued after the torn prefix and `line_rows` reads the line as one malformed row: the
shell row is lost. `swallow.py bash 5`, after the fix of `UX-1512` review 3:

```text
bytes b'\n\n{"event":"acquire","tool":"A",...,"element":"e.b{"event":"unavailable","tool":"make",...,"element":"e.bst"}\n'
iter_jsonl_rows []      _complete_rows [None]      _HolderTail {}      vault 4 [('final', None, True)]
```

No tokens move: a shell row is `unavailable` and carries `"tokens":0` (the protocol page's invariant, pinned by the
guard). The loss is silent all the same: `_log_malformed` counts the decisions and request files (`UX-1531`), never the
ledger, so no `malformed_rows` row names it.

## Decomposition

surfaces: `_HolderTail` and the controller's stop in `tools/jobserver/pool.py`
guards: the invariant pin above; a ledger malformed-line count named by a `malformed_rows` row with `file: ledger`
gap: a torn helper frame between a shell row's two writes
track: bounded; resync after a torn prefix is refused (a `{` inside a string forges a row)

## Required Fix

In `tools/jobserver/pool.py`, count the ledger's malformed lines as the tail reads them and write a `malformed_rows`
row (`file: ledger`) at stop when any were lost, so a lost shell row is named. Do not resync inside a malformed line.

## Out of Scope

Resynchronising inside a line; a shell row that carries tokens (forbidden by the invariant, not handled).

## Acceptance Test

`swallow.py bash 5` and `30`'s shape end to end: the final rows include a `malformed_rows` row with `file: ledger`,
`rows: 1`. Mutation: drop the ledger count (red).

## Outcome
