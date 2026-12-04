# UX-1536: a shell row glued behind a torn helper row is lost, and the ledger counts no malformed line

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** `UX-1512` | **Found by:** the round-182 breaker's fourth pass (`enospc.py bash`, `swallow.py bash 5`, `30`) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** bounded | **Reading:** container

**Guard:** `tests/unit/test_a_shell_written_row_carries_no_tokens.py`, `tests/unit/test_a_lost_ledger_line_is_named_at_stop.py`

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

The surfaces are `_HolderTail` in `tools/jobserver/audit.py` and the stops in `controller.py` and `broker.py`
(`pool.py` was split); `_log_malformed` (`_io.py`) takes a count. Only the verdict's owner writes the row - the
controller when no broker owns the audit, else the broker - so one stop names one count. The protocol page's
`malformed_rows` row names the `ledger` file.

### The gap, measured

```text
$ python3 swallow_gap.py   # scratchpad: bash's `\n`, the real helper torn after K bytes, bash's body; controller.stop() - at b34703f41
cut 5: bytes b'\n\n{"ev{"event":"unavailable","tool":"make","pid":3383,"tokens":0,...,"element":"e.bst"}\n'
  rows ['final']  malformed_rows []  balanced True
cut 30: bytes b'\n\n{"event":"acquire","tool":"A"{"event":"unavailable","tool":"make","pid":3391,...'
  rows ['final']  malformed_rows []  balanced True
```

### The close, measured

```text
$ python3 swallow_gap.py   # this commit
  rows ['malformed_rows', 'final']  malformed_rows [('ledger', 1)]  balanced True
  rows ['malformed_rows', 'final']  malformed_rows [('ledger', 1)]  balanced True
$ python3 -m pytest -q tests/unit/test_a_lost_ledger_line_is_named_at_stop.py
4 passed in 0.31s
$ python3 -m pytest -n 2 -q $(python3 tools/dev_touching.py --base b34703f41 --list)   # 82 files
1 failed, 3509 passed, 4 skipped   # the new skip reason, undeclared; reworded to the declared one, 10 passed
```

### Mutations

| mutation | reddened | run |
|---|---|---|
| `audit.py`: drop `self.malformed += row is None` | controller [5], [30], broker | 3 failed, 1 passed |
| `controller.py`: drop its `_log_malformed(self, "ledger", ...)` | controller [5], [30] | 2 failed, 2 passed |
| `broker.py`: drop its `_log_malformed(self, "ledger", ...)` | broker | 1 failed, 3 passed |
| `controller.py`: write the row whoever owns the audit | broker (two rows) | 1 failed, 3 passed |
| `audit.py`: count every row | broker, clean ledger | 2 failed, 2 passed |

Each reverted from the scratch copy; 4 passed after.

### Verifier hold: a row torn at the end when the pool stops

The tail kept a torn last line as carry, and stop's own row completed it after the read, so it was never counted.
`_HolderTail.torn` records a read that ended inside a line (not one landed through its `}`); the stop counts
`lost` (`malformed + torn`). Under a broker the controller's final row completes the line and the broker's read
counts it as malformed, so it is named once.

```text
$ python3 ptorn.py   # the verifier's probe: a frame's first 20 bytes at EOF, controller.stop() - at 303bc6b7d
malformed_rows [] tail.malformed 0
$ python3 ptorn.py   # this commit
malformed_rows [{'event': 'malformed_rows', 'file': 'ledger', 'rows': 1, 't': 1796353876.8926616}] tail.malformed 0
```

| mutation in `audit.py` | reddened | run |
|---|---|---|
| `lost` ignores `torn` (the carry at stop) | torn at the end [controller] | 1 failed, 6 passed |
| `torn = any(carry)` (a landed last row counted) | clean ledger [landed-through-its-brace] | 1 failed, 6 passed |
| `torn` sticky across reads | torn at the end [broker] (named twice) | 1 failed, 6 passed |
