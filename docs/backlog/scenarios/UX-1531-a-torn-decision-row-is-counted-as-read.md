# UX-1531: a half-written last decision row is counted as read, so that element never runs

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** `UX-1510` | **Found by:** the round-182 UX-1510 review-fix harness | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_the_pool_never_holds_more_than_its_ceiling.py`, `tests/unit/test_a_torn_ledger_row_swallows_no_other_row.py`

## Motivation

`_scan_decisions` counts a half-written last decision row as read, so that element is never noted running: never
granted, its `make` runs on the implicit token alone. `_scan_requests` has the same shape: a torn request is never
pending, so its shim waits out the 5 s fallback. No pin for this row is in the tree; the only reproduction is
`repro_torn_decision.py` in the round-182 review scratchpad (not committed).

## Decomposition

surfaces: `_scan_decisions` and `_scan_requests` in the jobserver package
guards: a row without its terminating newline is not read until it completes
gap: no test writes a torn last row
track: judgement; the architect names the invariant

## Required Fix

Stop a scan at the first line without a newline and leave the remainder for the next poll.

## Out of Scope

The row format itself.

## Acceptance Test

A torn last row is not read; the element runs once the row completes. Mutation: count the partial row (red).

## Decision

Architect, 2026-12-02. Premise corrections: no pin for this row is in the tree (only the uncommitted scratchpad repro);
"never runs" means never granted - its make runs on the implicit token, and a torn request waits out the 5 s fallback.

```text
Route:     one reader, `_complete_rows(path, offset) -> (rows, offset)` in pool.py: bytes from a byte offset, rows up to the
           last newline only, the rest left for the next poll; _scan_decisions and _scan_requests both use it, keeping
           _decisions_read/_requests_read as counts of complete rows (the harness's _may_exit reads them)
Rejected:  fold _HolderTail into it (UX-1528 edits it in parallel; a later bookkeeping row can); readlines() with a
           last-line test (still rereads the whole file each poll)
Files:     tools/jobserver/pool.py (_complete_rows, Broker._scan_decisions, AdmissionBroker._scan_requests);
           tests/jobserver_harness.py (decision and request rows torn at TORN_P; a row counted while torn at the
           reader's open is a Violation); tests/unit/test_the_pool_never_holds_more_than_its_ceiling.py (_SITES rows for
           the new reader; two pins)
Guard:     test_a_torn_last_decision_row_is_read_once_it_completes and test_a_torn_last_request_row_is_read_once_it_completes
           (tick: not running / not pending; complete it; tick: running and granted / granted)
Mutation:  count the partial row; advance the offset past it - each red
Class:     product (R4)
Invariant: a row is read once, and only complete; the walk with torn decision and request rows
```

Estimate ~30 production + ~50 test lines; opus. No protocol change. Residual for a bookkeeping line: a row abandoned by
a short write never completes, and the next row joins it into one malformed line - both lost.

## Outcome

### The gap, measured

```text
$ python3 gap_1531.py   # scratchpad; harness, a.bst, ceiling 4: the row torn, tick, completed, tick - at d9dfad9a8
decision: running [] granted {'a.bst': 0} read 1
request: pending [] grants 0 read 1
```

### The close, measured

```text
$ python3 gap_1531.py   # this commit
decision: running ['a.bst'] granted {'a.bst': 3} read 1
request: pending [] grants 1 read 1
$ python3 -m pytest -q tests/unit/test_the_pool_never_holds_more_than_its_ceiling.py -k torn_last
2 passed, 31 deselected in 1.14s
$ python3 -m pytest -n 2 -q tests/unit/test_the_pool_never_holds_more_than_its_ceiling.py \
    tests/unit/test_each_review_reproduction_replays_under_the_harness.py
51 passed in 3.19s
$ python3 walk300.py 300   # scratchpad: the committed walk, seeds 0-299, `_complete_rows` counted
seeds 300 failed 0
{'torn requests.jsonl': 152, 'torn decisions.jsonl': 98}   # reads that met a torn last row
```

The harness tears shim rows at `TORN_P` (one write in flight at a time); a reader whose
`_decisions_read` / `_requests_read` exceeds the rows whose write returned is a `Violation`.

A row a short write abandons never completes, and the next row joins it into one malformed line - both
lost (`_complete_rows` on `{"element": "a.bst", "deci` then a whole `b.bst` row: `([], 0)`, then
`([None], 72)`). Review fix: the loss is named, never silent - each scan logs a `malformed_rows` row
(`file`, `rows`) for its complete lines that are no JSON object; the kind is on the protocol page.

```text
$ python3 gap_1531b.py   # scratchpad: that remnant then a whole row in each shim file; poll, tick
decisions read 1 running []          # at 32d39b220, and this commit: the row is read and lost
requests read 1 grants 0
malformed_rows []                                     # 32d39b220
malformed_rows [('decisions', 1), ('requests', 1)]    # this commit
$ python3 walk300.py 300   # seeds 0-299 at this commit: no `malformed_rows` row (no write is abandoned)
seeds 300 failed 0
```

### Mutations verified red and reverted

| # | mutation (`_complete_rows`) | red | count |
|---|---|---|---|
| M1 | count the partial row: `data.splitlines()` for `data[:end]` | both torn tests, walk seeds 3 7 8 12 16 17 18, the site and replay tests | 14 failed, 19 passed |
| M2 | advance the offset past it: `offset + len(data)` | both torn tests | 2 failed, 31 passed |
| M3 | `_log_malformed` names none (`lost := 0`) | `test_a_row_a_short_write_abandoned_is_named_with_the_row_it_swallowed` | 1 failed, 54 passed |
| M4 | the request scan does not call it | the same test | 1 failed, 54 passed |
| M5 | the decision scan does not call it | the same test | 1 failed, 54 passed |

M3-M5 run over the pool test file and the replay file (55 tests).

### Review 4 (UX-1512's framing; here for room: UX-1512 and UX-1528 are at 80 lines)

`badutf8.py` (breaker at a6d66a987): `token.c` writes `BST_TRACE_ELEMENT=caf\xff.bst` raw, and every reader decoded a
line as strict UTF-8, so the helper's rows were unreadable though counted landed. `line_rows` and the memory gate's
`_sandboxes` now decode with `replace`; the same bytes read as the same holder key (protocol page).

```text
badutf8.py cafXFF.bst plain    before: iter_jsonl_rows []  tail {}       after: ['acquire', 'release']   vault 4, balanced
badutf8.py cafXFF.bst enospc   before: iter_jsonl_rows []  vault 2 of 4, balanced False, no leaked row
                               after:  ['acquire'], tail ('A', 2, 'caf\ufffd.bst'), leaked 2, vault 4, balanced True
```

Red, strict decode back in `line_rows`: 4 failed (`raw_byte_in_an_element[written]`, `[refused]`, the shell row under
dash and bash); in `_sandboxes`: 1 failed (`the_memory_gate_reads_a_decision_row_with_a_raw_byte`).

### Review 5 (the verifier's hold on review 4's `replace`; here for room)

`replace` read `token.c`'s `caf\xff.bst` as `caf\ufffd.bst` and the shim's escaped element as `caf\udcff.bst`, so with a
broker the exit never closed the holder: `_audit_wrapper_leaks refunded 4 for ('E', 'caf\udcff.bst'), which lost 2`.
Every reader now decodes with `surrogateescape`, memory.py's three after a split on `b"\n"`; the verifier's repro after:
loss 2, refund 2, a `closed` row. `count_memory_psi_withdraws` read the ledger strict and takes `iter_jsonl_rows` now.
Red (`test_a_raw_byte_element_is_one_key_whichever_writer_wrote_it.py`): `replace` in `line_rows` 6 failed (with the
torn-row file); in `_read_finished`, `_sandboxes`, `follow_sandbox_roots` 1 each; `splitlines` back 3 and 2; the
strict psi read 2; `ensure_ascii=False` in the page export 1.
