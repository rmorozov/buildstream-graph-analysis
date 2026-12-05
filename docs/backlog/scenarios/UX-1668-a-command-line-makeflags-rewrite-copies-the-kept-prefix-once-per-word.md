# UX-1668: a command-line MAKEFLAGS rewrite copies the kept prefix once per word

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** `UX-1632` | **Found by:** Codex on #384 (P2, `_common.sh:1073`), deferred by the steward 2026-12-05 | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_the_make_scan_is_linear_in_a_words_length_and_the_argument_count.py::test_a_40000_word_makeflags_assignment_is_rewritten_in_linear_time`

## Motivation

`bga_make_mf` (`UX-1632`) appends each kept word of a `MAKEFLAGS=` value it rewrites to `bga_kept`, copying the
growing prefix, so the scan is quadratic in the value's words; `bga_run_make` reads the assignment twice (scan, refs).

```text
mf.py (scratch): `make 'MAKEFLAGS=-j8 -k -k ...'`, scan + refs, CPU s, 4000 -> 16000 words
dash 0.067 -> 0.727 (10.8x)   bash 0.263 -> 2.043 (7.8x)   Codex: 40000 words 13.4 s
```

## Decomposition

surfaces: `bga_make_mf` in `tools/jobserver/client/wrappers/_common.sh`
guards: `tests/unit/test_the_make_scan_is_linear_in_a_words_length_and_the_argument_count.py`
gap: no test times a rewritten assignment by its word count
track: judgement (which append is linear in POSIX sh)

## Required Fix

The kept value is built with each word copied a bounded number of times, output unchanged.

## Out of Scope

`bga_json` and `bga_chunk` (`UX-1630`).

## Acceptance Test

A `MAKEFLAGS=-j8` value with 10000 and 40000 `-k` words, under dash and bash: CPU at 4x the words under 8x, read
in `tests/unit/`. Mutation: the per-word `bga_kept=${bga_kept:+$bga_kept }$bga_v` restored (red).

## Outcome

Round 198. `bga_make_mf` appends a kept word through `bga_buf_add`: two buffers of 128, each piece copied a bounded
number of times, the value read back once by `bga_buf_end`.

```text
mf.py (scratch), CPU s, the assignment as in Motivation
                 before            after
dash 10000/40000 0.389 / 4.883     0.133 / 0.492  (3.7x)
bash 10000/40000 1.681 / 15.805    0.486 / 2.267  (4.7x)
```

| Mutation | Guard |
|---|---|
| `bga_keep` appends `bga_kept=${bga_kept:+$bga_kept }$1` per word | red: dash 16.5x, bash 14.4x for 4x |

The ASSIGNED table, the pool ceiling and the linear-args files: 254 passed.
