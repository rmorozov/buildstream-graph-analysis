# UX-1546: the tracer's Plane 2 readers decode with replace, so a raw-byte element name shows as two keys

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the round-184 lane A track's review | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_raw_byte_element_name_is_one_key.py`

## Motivation

A Plane 2 reader that decodes with `errors="replace"` turns the same raw element name into a different string than a
reader that keeps the bytes, so `summarize_jobserver_tokens_by_element` reports one element as two keys. The symptom is
reported in the round-184 holds record; it was not reproduced at this close, so no measurement is pasted here. The
readers are `tools/bst_native_build_tracer.py` (decode at lines 842 and 6254) and the summary at
`tools/jobserver/ledger.py:584`.

## Decomposition

surfaces: the Plane 2 readers' decode in `tools/bst_native_build_tracer.py`; `summarize_jobserver_tokens_by_element`
guards: one raw-byte element name is one key in the per-element table
gap: the display splits a name that is one element
track: judgement

## Required Fix

Decode Plane 2 names one way in every reader, so a raw-byte name keeps one key: `surrogateescape`, the canon
`UX-1512` set, in the raw-log readers that build the jobserver's pid and tool-pid maps (the cited 842/6254 were not
Plane 2 readers).

## Out of Scope

Plane 1 readers; the element's own name in the scheduler log; any change to the ledger's bytes.

## Acceptance Test

A ledger with one element name written as raw bytes yields one key in `summarize_jobserver_tokens_by_element`. Mutation:
restore `errors="replace"` in one reader, and the test reports two keys (red).

## Outcome

**Gap measured.** At `096c0fd03`: a hook raw log naming `e\xff.bst` read by `read_pid_to_element` /
`read_jobserver_tool_pids` (`ignore`), and a `LedgerRows` ledger with one row naming its own element (kept by
`surrogateescape`) and one joined by pid (`repro1546.py`, track scratchpad):

```text
pid_to_element {5: 'e.bst'} tool_pids {'e.bst': {5}}
keys ['e.bst', 'e\udcff.bst'] unmapped 0
```

**Close measured.** First taken at the join (`478c737b7`, `_element` mapping a row's name to the `ignore` form):
reversed at review - it broke `UX-1512`'s canon (`test_a_raw_byte_element_is_one_key_whichever_writer_wrote_it.py`
2 failed) and raised `UnicodeEncodeError` on a JSON-escaped `\ud800` element (3 failed in
`test_one_malformed_ledger_row_breaks_no_reader.py`, two rows added). Now `read_pid_to_element` and
`read_jobserver_tool_pids` decode with `surrogateescape` (`_open_regular_log` / `_open_maybe_gzipped` take `errors`,
default `ignore` for every other consumer).

```text
$ python3 -m pytest -q tests/unit/test_a_raw_byte_element_name_is_one_key.py \
    tests/unit/test_a_raw_byte_element_is_one_key_whichever_writer_wrote_it.py \
    tests/unit/test_one_malformed_ledger_row_breaks_no_reader.py
69 passed
```

Not closed: the capture's report takes its maps from the shard parse (`JobserverReads`, `UX-1440`), which decodes the
raw log `ignore` for every Plane 2 consumer (`shard1546.py`: `shards pid_to_element {5: 'e.bst'}`).

| A mutation | reddened | count |
|---|---|---|
| `read_pid_to_element` decodes `ignore` | one key | 1 failed, 68 passed |
| `read_jobserver_tool_pids` decodes `ignore` | one key | 1 failed, 68 passed |
| `_element` at the six keying sites (`478c737b7`'s `ledger.py`) | one key, `UX-1512` x2, lone surrogate x3 | 6 failed, 63 passed |
