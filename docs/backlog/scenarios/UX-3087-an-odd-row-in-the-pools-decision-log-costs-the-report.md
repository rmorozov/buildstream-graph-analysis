# UX-3087: an odd row in the pool's decision log costs the whole report

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 277's breaker on 500, 499, 492 and 502 joined, on main too, 2026-12-24 | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

`jobserver_decisions.jsonl` sits in the sandbox's bind, so any element can write to it. One element that runs this, captured with
`--jobserver 6` on `02ddb4cde` and BuildStream 2.8.2:

```text
$ echo '{"element":["x"],"pid":5,"start":5,"decision":"joined"}' >> /tmp/.bst-native-trace/jobserver_decisions.jsonl
```

Every element is built, then the capture ends 1 with no Plane 2 report: `TypeError: unhashable type: 'list'` in
`lto_preflight_warnings`. A row `[1]` ends it with `AttributeError: 'list' object has no attribute 'get'`.

`MemoryGate._take_roots` (`tools/jobserver/memory.py`) reads the same log. An `element` that is a list or an object on a live pid, or
`[` 100,000 deep, raised in 12 of 12 controller ticks on a scripted `/proc`, so the pool stays at its width.

`UX-1976` is the same fault in the shim's own log.

## Decomposition

surfaces: `read_jobserver_decisions` and its readers in `tools/bst_native_build_tracer.py`; `_take_roots` in `tools/jobserver/memory.py`
input classes: a row that is no object; an `element` that is no string; nesting past the parser's limit; a good row beside each
guards: the report and the gate, each on every class

## Decision

`Route:` one reader, `read_decision_rows(path)`, gives the good rows and how many it left out. A line is left out and counted when it is no JSON
object, or its `element` is neither a string nor null (a sandbox with no name writes null, and the copy-out writes it for a shared root). A field
whose type is not the one the shim writes is dropped from its row, as `UX-1976` does: `policy` as a list raises the same `TypeError`. `line_rows`
catches `RecursionError` with `ValueError`, so nesting past the parser's limit is a line that does not parse, for every ledger reader. The copy-out
writes a left-out row as `null`, so the report counts what the capture saw: `unreadable.decision_rows`. `_take_roots` asks for a string and an int
that is no bool, and catches the same two errors.
`Rejected:` a check at each use: there are eleven, and the twelfth is the next row.
`Files:` `tools/jobserver/_jsonl.py`, `tools/jobserver/ledger.py`, `tools/jobserver/memory.py`, `tools/jobserver/broker.py`, `tools/jobserver/__init__.py`,
`tools/bst_native_build_tracer.py`, `bga/schemas.py`, `bga/disclosure.py`, `bga/plane2.py`, `docs/guides/jobserver.md`
`Guard:` `tests/unit/test_an_odd_decision_row_costs_only_itself.py`: each class beside a good row, through the copy-out, the preflight, the report and the gate
`Mutation:` take the check out of the reader; out of the gate; catch `ValueError` alone; drop the `null`
`Class:` product
`Invariant:` no line a sandbox can write to the decision log ends a reader or hides a good row; every line left out is counted once
`Proof:` the guard over a real shim row beside each class, and a capture through the tracer's own `main` with the log written by its fake `bst`

## Attacks

- High: `joined_load` reads the same log, and `[` 100,000 deep raises in it. Taken: it catches both errors. A row it cannot judge still leaves the pool's
  own share unknown (`UX-2140`): that only narrows the pool.
- High: the broker's `_scan_decisions` is a fourth reader, found while building. Taken: the same check.
- Medium: an `element` of `"\ud800"` cannot be printed as UTF-8. Tried through a whole capture: stderr escapes it and the report is written.
- Low: one line with a good row and a remnant. The count is of rows, so that line counts one. A number past 64 bits or not finite is dropped.

## Required Fix

A row that is not an object with a string `element` is left out where the log is read, in both readers, and the report counts it.

## Out of Scope

Rows of the right shape that lie, and the shim's own log (`UX-1976`).

## Acceptance Test

A capture whose decision log holds one row of each class still writes its report, with the good rows' elements in it, and a memory tick
over the same log returns. Taking the check out of either reader reddens its half.
