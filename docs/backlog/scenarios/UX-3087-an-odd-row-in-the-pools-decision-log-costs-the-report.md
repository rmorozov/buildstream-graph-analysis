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

## Required Fix

A row that is not an object with a string `element` is left out where the log is read, in both readers, and the report counts it.

## Out of Scope

Rows of the right shape that lie, and the shim's own log (`UX-1976`).

## Acceptance Test

A capture whose decision log holds one row of each class still writes its report, with the good rows' elements in it, and a memory tick
over the same log returns. Taking the check out of either reader reddens its half.
