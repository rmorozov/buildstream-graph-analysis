# UX-1661: `jobserver-protocol.md` says the shim files are read "from where the last read stopped", and `UX-1545` and `UX-1645` read a truncated or replaced one again from its start

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** architecture review 44, 2026-12-04 | **Serves:** a writer of a shim file, or a reader reconciling the books after a truncate | **Topic:** docs | **Area:** unassigned | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_the_protocol_says_when_a_shim_file_is_read_again.py`

## Motivation

A later row's change that the sentence under an earlier row does not restate. The page's reader contract is one
clause; two closes made it conditional, and one page sentence (`UX-1642`'s `restarted`) restates only the ledger's.

```text
$ sed -n 166,168p docs/design/jobserver-protocol.md
Beside the ledger, a shim writes three things the brokers read; each JSONL file is framed as the ledger
is and read in written rows only, from where the last read stopped, so a row still being written waits for
the next poll; a complete line that is no JSON object is skipped and counted in a `malformed_rows` row.
$ grep -n -i "truncat\|rotat" docs/design/jobserver-protocol.md | cut -c1-80
290:| the ledger was truncated or replaced under the audit: its holders are uncounted | the verdict's writer's tail started ove
$ sed -n 287,288p tools/jobserver/_io.py
    """UX-1545: where a shim-file reader stopped - the byte after its last row, the file's `(st_dev, st_ino)`,
    and the last bytes it read, so a replaced or truncated file is read again from 0, as `memory.py` does.
```

`_Cursor` (`tools/jobserver/_io.py:286`) is the offset, the file's `(st_dev, st_ino)` and the last 64 bytes read; a
cursor whose file is another inode, shorter than its offset or no longer holding those bytes restarts at 0 in
`Broker._decisions_at` and `AdmissionBroker._requests_at` (`UX-1545`, `UX-1645`), and `_HolderTail` reads one `fstat`
for identity and size (`UX-1646`). The page names the effect on the books (`:290`) and not the rule a writer of
`decisions.jsonl` or `requests.jsonl` can rely on: a file truncated and written past its old length is read from the
top. The cursor keeps a digest of each line applied (`_Applied`, `UX-1545` review), so a re-read row is not applied twice;
the page does not say so.

## Decomposition

surfaces: `docs/design/jobserver-protocol.md:166-168`
guards: none
gap: none — `_Cursor.lines` answers it in the code; the page is the gap
track: judgement

## Required Fix

The shim-files paragraph says when a reader's position resets (another inode, a shorter file, bytes no longer there)
and that a row already applied is not applied again, derived from `_Cursor` and `_Applied`.

## Out of Scope

The ledger's `restarted` and `forgotten` fields, which the page states; the page's **Version:** (no row kind, action,
auth style or the invariant changed).

## Acceptance Test

A guard reads the conditions `_Cursor` restarts on and requires the paragraph to name each.

## Outcome (round 200, 2026-12-05) — 🟢 Done

**Premise:** held.

### The gap, measured

```text
$ grep -c -i "truncat\|another inode\|not applied again" docs/design/jobserver-protocol.md   # main 3ca511e7
1                                   # :290, the audit's verdict row only
```

`_same_rows` (`tools/jobserver/_io.py`) restarts a reader on three comparisons; the shim-files paragraph named none,
and nothing said a re-read line is not applied twice.

### After

```text
$ python3 -m pytest -q -p no:xdist tests/unit/test_the_protocol_says_when_a_shim_file_is_read_again.py
2 passed in 0.19s
```

The paragraph names the three restarts, the 64 bytes kept (read from `_ROW_CHECK`) and the applied-line digest.

### Mutations verified red and reverted (4)

| # | mutation | reddened |
|---|---|---|
| M1 | a fourth comparison in `_same_rows` (`stat.st_mtime_ns > 0`) | 1 of 2 |
| M2 | "shorter than the offset" reworded | 1 of 2 |
| M3 | `_ROW_CHECK = 128` | 1 of 2 |
| M4 | the page as on main | 2 of 2 |

### Deviation from the Required Fix

None. The page's **Version:** stays 5: no row kind, action or auth style changed.
