# UX-1771: a source path with a space loses its subtree, because the subtree fold re-splits the display string

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** UX-1573 | **Found by:** Codex on PR #384's head, `tools/native_trace/source_subtree.py:89` (2026-12-05, relayed by the merge steward) | **Serves:** R1, R2 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** test_an_elements_compile_cpu_is_split_by_source_subtree.py

## Motivation

`SubtreeCost.add` splits `record["cmd"]` on whitespace, but `stream_trace_events` has already turned the hook's framed
argv (`argv=whole`, `\x20` for a space inside a word) into a space-joined display string. An absolute input such as
`/src/llvm/lib\x20space/a.cpp` comes back as two words, neither with a source suffix, so the element's root is `null`
and its CPU lands in `unkeyed.pathless` or `relative` instead of under `/src/llvm/lib space`.

## Decomposition

Surfaces: `stream_trace_events` and the pairing that copies a record's fields, `_join_argv`, `SubtreeCost.add`.
Input classes: framed whole argv with an escaped space in the input; with an escaped space only in an option value;
unframed (pre-UX-1554) record; a spine record joined to such a hook record.

## Required Fix

A record whose framed argv holds a word with whitespace carries the decoded word list (`argv`) through pairing and the
spine join; `SubtreeCost.add` reads it before falling back to `cmd.split()`. Records with no such word carry nothing
extra.

## Out of Scope

Other `cmd` readers that split the display string (the escape classifier reads its own framing).

## Acceptance Test

A `cc1plus` record framed `argv=whole` with input `/src/llvm/lib\x20space/a.cpp` keys its CPU under
`/src/llvm/lib space`; the same with the decoded words dropped reddens the guard.

## Outcome

### The gap, measured

```text
$ python3 -m pytest -q -p no:xdist tests/unit/test_an_elements_compile_cpu_is_split_by_source_subtree.py
    (the two new cases, with `SubtreeCost.add` reading `cmd.split()` as on bc0a6583)
FAILED test_a_framed_input_with_a_space_keeps_its_directory
FAILED test_a_spine_partner_takes_the_hooks_decoded_words
2 failed, 14 passed in 0.80s
```

### The close, measured

`stream_trace_events` keeps `argv_words` (the decoded list) on a record only when a framed word holds whitespace; the
pairing's closed and open records copy it, `_join_argv` gives a spine partner the hook's list, and `SubtreeCost.add`
reads it before `cmd.split()`. Every other record carries nothing new.

```text
$ python3 -m pytest -q -p no:xdist tests/unit/test_an_elements_compile_cpu_is_split_by_source_subtree.py
16 passed in 0.52s    (`/src/llvm/lib\x20space/a.cpp` keys 2,000,000 us under `lib space`, unkeyed 0)
$ python3 -m pytest -q -n 4 tests/unit/test_the_records_parse_in_pid_shards.py tests/unit/test_the_fold_merges_from_sandbox_shards.py
(in a 110-test run with this round's other guards) 110 passed in 9.75s
```

| mutation | result |
|---|---|
| `SubtreeCost.add` ignores `argv_words` | 2 failed |
| `_join_argv` drops the hook's list | `test_a_spine_partner_takes_the_hooks_decoded_words` red |
| the closed-record pairing drops `argv_words` | 2 failed |

### Deviation

None.
