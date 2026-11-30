# UX-1431: the Plane 2 report calls `os.path.basename` twelve million times on a 1M-process log

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** [the tail audit](../../audits/perf-snapshot-tail-2026-11-29.md)'s cProfile (2026-11-29) | **Serves:** R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** test_the_report_names_a_binary_without_basename.py

## Motivation

cProfile of `load_and_summarize` at 1M processes: 12,329,036
`posixpath.basename` calls, 19 s of 290 s under the profiler.
7,387,852 of them come from `_is_element_build_driver`, which takes a
basename of every token of every command looking for `make`, `gmake` or
`ninja`. The rest are `_binary_name`, two fold `add`s and
`_executable_candidates`.

## Decomposition

Input classes: a plain driver, one behind a path, behind a `cmake -E env` wrapper, `--build`, a near-miss name, empty. Journey: `bga snapshot`'s `Plane 2 report` row.

## Required Fix

`rpartition("/")[2]`, which gives the same answer for a `str`. In
`_is_element_build_driver`, return early when the command contains
neither `make` nor `ninja`, since every driver name contains one of the
two.

## Out of Scope

The rest of the per-record cost (`UX-1432`).

## Acceptance Test

`test_the_report_names_a_binary_without_basename.py`: the three
readers equal a `basename` reference on 16 commands (wrappers, `gmake`,
`--build`, near-misses such as `maker.o` and `samurai`, empty, a
trailing slash). The report's sorted-key sha256 is unchanged at 1M.

## Outcome (round 177, 2026-11-29) — 🟢 Done

**Gap measured.** `de60350c`, 248,545 processes: `report` 26.9 / 26.9 /
27.0 s.

**Close measured.** Interleaved with those: 24.0 / 24.0 / 23.0 s, which
is -12%. At 1M, interleaved: 113.9 / 103.2 s before against 88.3 / 92.2 s
after. The container spreads about ±12% at that length. Sorted-key
sha256 `0e1cf8b8055fc3cc` on both trees.

| mutation | reddened |
|---|---|
| the early return checks `make` only | the `ninja` cases, 1 failed |
| `_binary_name` takes the text after the first slash | 1 failed |
| `_executable_candidates` keeps the whole token | 1 failed |

**Deviation.** None.
