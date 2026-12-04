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

Key a ledger row's own `element` in the raw log's form (`surrogateescape` bytes, decoded `ignore`) wherever
the ledger reductions key by element: the cited tracer lines read `/proc` cmdline and `#!`, not Plane 2,
and the raw log's `_open_regular_log` feeds every raw-log consumer, so the decision moved to the join.

## Out of Scope

Plane 1 readers; the element's own name in the scheduler log; any change to the ledger's bytes.

## Acceptance Test

A ledger with one element name written as raw bytes yields one key in `summarize_jobserver_tokens_by_element`. Mutation:
restore `errors="replace"` in one reader, and the test reports two keys (red).

## Outcome

**Gap measured.** Reproduced at `096c0fd03` through the real readers: a hook raw log naming `e\xff.bst`, read by
`read_pid_to_element`/`read_jobserver_tool_pids` (`_open_regular_log` decodes `ignore`), and a `LedgerRows` ledger
with one row naming its own element (kept by `surrogateescape`) and one joined by pid:

```text
$ python3 repro1546.py        (round scratchpad; the guard's fixture)
pid_to_element {5: 'e.bst'} tool_pids {'e.bst': {5}}
keys ['e.bst', 'e\udcff.bst'] unmapped 0
```

No `errors="replace"` reader in `tools/bst_native_build_tracer.py` reads a jobserver file: the cited 842/6254 (now
859/6277) read buildbox-casd's `/proc` cmdline and a `#!` line.

**Close measured.** `ledger._element` maps a row's own element to the raw log's form at all six keying sites: the
token table, holds, waits, `admission_wait_by_element` and `ledger_reductions`' admission waits.

```text
$ python3 -m pytest -q tests/unit/test_a_raw_byte_element_name_is_one_key.py
1 passed        (one key in tokens, holds, waits and both admission tables)
```

| A mutation | reddened | count |
|---|---|---|
| `_element` returns the name unchanged | tokens: `['e.bst', 'e\udcff.bst']` | 1 failed |
| the token-table site unmapped | tokens: two keys | 1 failed |
| the holds site unmapped | holds: two keys | 1 failed |
| the waits site unmapped | waits: two keys | 1 failed |
| `admission_wait_by_element` site unmapped | `{'e\udcff.bst': 7}` | 1 failed |
| `ledger_reductions` admission site unmapped | `{'e\udcff.bst': 7}` | 1 failed |
