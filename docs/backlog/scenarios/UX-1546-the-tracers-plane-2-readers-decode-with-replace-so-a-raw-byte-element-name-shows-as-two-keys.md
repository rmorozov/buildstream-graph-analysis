# UX-1546: the tracer's Plane 2 readers decode with replace, so a raw-byte element name shows as two keys

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the round-184 lane A track's review | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — not started; the Acceptance Test names the guard to write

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

Decode Plane 2 names one way in every reader, so a raw-byte name keeps one key.

## Out of Scope

Plane 1 readers; the element's own name in the scheduler log; any change to the ledger's bytes.

## Acceptance Test

A ledger with one element name written as raw bytes yields one key in `summarize_jobserver_tokens_by_element`. Mutation:
restore `errors="replace"` in one reader, and the test reports two keys (red).

## Outcome
