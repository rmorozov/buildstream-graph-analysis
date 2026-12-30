# UX-4442: one damaged number in the trace log can end the whole report

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** `UX-3748`'s generated logs, round 359, 2026-12-30 | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Lows:** `tracer` · stops

**Guard:** none — open, no guard named yet

## Motivation

`UX-1682` made a number out of range cost its line and not the report. Three were left out:

```text
OPENS .. unique=999999999999999999999999999999    load_and_summarize       ValueError: Stop argument for islice() ..
START .. start=<5000 digits>                      read_jobserver_escapes   ValueError: Exceeds the limit (4300 digits) ..
START pid=<5000 digits> ..                        with `jobserver_reads`   the same
```

No writer prints one, and no cut makes one: it takes damaged bytes, as a bad disk leaves. No other garbled log raised.

## Decomposition

surfaces: `OpensReader._header` (`int(unique)`), `_start_word` and `JobserverReads.name` in `tools/bst_native_build_tracer.py`
inputs: 19, 20 and 5000 digits in each; one shard and several
gap: `_garbled` in `tests/unit/test_the_trace_reader_holds_its_properties.py` keeps `unique=` and `start=` short and names this row

## Required Fix

Such a header is a cut block, such a `start=` an unknown one, and such a pid a line dropped: the rest of the log is read.

## Out of Scope

A count of paths that is wrong and in range.

## Acceptance Test

The generated-log test with every field given every value, and with `jobserver_reads`. Mutation: each bound removed.
