# Round 187 - lane 3 of seven, jobserver ledger readers: UX-1536, UX-1541, UX-1545, UX-1546, UX-1553, UX-1555, UX-1641, UX-1642, UX-1645, UX-1646 closed; UX-1643 partial; UX-1600 filed

Run on 2026-12-04 on `claude/project-thread-bmbxku`, base `main` 997f28a13, head `fc6566d07` before this close. Lane 3 of seven
parallel lanes (185-191 run at once). The gate (`make push-check`) and the push are the session's; this document is
written before them.

```text
closed        UX-1536 UX-1541 UX-1545 UX-1546 UX-1553 UX-1555 UX-1641 UX-1642 UX-1645 UX-1646 (ten rows)
partial       UX-1643 (rotate closed; truncate open; status left as Not Started)
filed         UX-1600 (one row)
index         derived: `dev_close_task.py --counts` (printed, not committed)
```

## What closed

- `UX-1536`: a shell row torn behind a helper row is read, and the verdict's one owner names each malformed line at stop.
- `UX-1541`: the holder tail reads a newline-free run in linear time, in `tools/jobserver/audit.py`.
- `UX-1545`: the decisions reader keeps a `_Cursor` (offset, file identity, last 64 bytes); a truncated file restarts at 0.
  The `UX-1545` review 3 breaker hold (a dict cursor at ~150 B a row) is an `_Applied` digest array, 8.7-9.4 B a row.
- `UX-1546`: `read_pid_to_element` and `read_jobserver_tool_pids` decode with `surrogateescape`, so a raw-byte element is
  one key (UX-1512 canon). The capture's report maps still come from the shard parse; that is `UX-1600`.
- `UX-1553`: a relay's hold stats read every token it holds, not one per row.
- `UX-1555`: the ledger is read as one snapshot across both passes, so an append or rotate between them cannot change the
  hold pairing.
- `UX-1641`: an unreadable ledger pass reads unknown, not a zero peak; the reductions name the pass.
- `UX-1642`: a replaced ledger resets the tail, names the holders it forgot (`forgotten`), and makes the books unknown; no
  refund follows a restart.
- `UX-1645`: the admission broker's requests reader re-reads from the start on a truncate; the fix landed under `UX-1545`,
  this row adds the guard.
- `UX-1646`: `_HolderTail.refresh` takes one `fstat` for identity and size, so a truncate-and-regrow between two looks
  cannot lose an acquire.

## Partial

- `UX-1643` (open): rotate is closed (the tail reads the ledger it creates, a rotate before its first read is another
  inode; the broker's final row reads unknown). Truncate is open: a truncate to the size the tail already read erases an
  unread acquire with no trace, and the final row reads `balanced: false` with a shortfall nothing names.

## Filed

- `UX-1600`: the shard parse decodes Plane 2 element names with `ignore`, so a capture's report still splits a raw-byte
  element into two keys (`shard1546.py`: `pid_to_element {5: 'e.bst'}` against the ledger's `'e\udcff.bst'`).

## Breaker

One breaker pass found 5. One was critical: ENOSPC plus an `mtime` restart re-refunded a dead holder on every audit, and
the vault went 7 -> 9 -> 11. All five are fixed.

## Decisions

- `UX-1546` reversed at review: the readers keep the raw byte (UX-1512 canon) rather than dropping it to `ignore`.
- `UX-1642`: a restart resets the tail and withholds the verdict; no refund follows any restart.
- The `mtime` check in `_HolderTail._same_file` is removed. It restarted the tail on a healthy append-only ledger and, on
  an ENOSPC-refused append, re-refunded a dead holder. Its removal leaves the truncate case of `UX-1643` open.

## Agents

Ledger rows: `docs/audits/agent-runs.md`, nine rows for round 187. Tokens are the subagent totals the brief carried. The
brief carried no transcript paths, so `dev_track_cost.py --list` found none and the rows were written through its
`append_row` with `unknown` for calls, wall and cost. Effort was not given and is not stated. Not priced, because the
brief left the token or task figure unknown: a breaker pass 2, an integrator seed-15 keep-out, a sonnet outcome trim,
and the closer's own run.

| role | model | effort | task | outcome | tokens | tool calls | wall |
|---|---|---|---|---|---|---|---|
| implementer (track A) | opus | not given | `UX-1541`, `UX-1536`, `UX-1545`, `UX-1642`, `UX-1643`, `UX-1645`, `UX-1646` | seven rows worked; `UX-1643` partial | 344k | unknown | unknown |
| implementer (track B) | opus | not given | `UX-1555`, `UX-1553`, `UX-1546`, `UX-1641` | four rows worked; `UX-1546` reversed to keep the raw byte | 299k | unknown | unknown |
| verifier (track A) | opus | not given | `UX-1541`, `UX-1536`, `UX-1545`, `UX-1642`, `UX-1643`, `UX-1645`, `UX-1646` | verdict not given | 132k | unknown | unknown |
| verifier (blind, track A) | haiku | not given | `UX-1541`, `UX-1536`, `UX-1545`, `UX-1642`, `UX-1643`, `UX-1645`, `UX-1646` | verdict not given | 133k | unknown | unknown |
| verifier (track B) | opus | not given | `UX-1555`, `UX-1553`, `UX-1546`, `UX-1641` | verdict not given | 115k | unknown | unknown |
| verifier (blind, track B) | haiku | not given | `UX-1555`, `UX-1553`, `UX-1546`, `UX-1641` | verdict not given | 166k | unknown | unknown |
| integrator | opus | not given | all ids | merge | 23k | unknown | unknown |
| breaker pass 1 | opus | not given | all ids | 5 found (1 critical), all fixed | 100k | unknown | unknown |
| integrator (harness pins) | opus | not given | `UX-1545`, `UX-1555`, `UX-1641`, `UX-1642`, `UX-1643` | harness pins | 73k | unknown | unknown |
