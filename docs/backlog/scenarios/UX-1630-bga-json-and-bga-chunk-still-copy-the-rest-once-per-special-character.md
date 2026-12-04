# UX-1630: bga_json and bga_chunk still copy the rest once per special character

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** `UX-1562` | **Found by:** UX-1562's track, 2026-12-04 | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — not started; the Acceptance Test names the guard to write

## Motivation

`UX-1562` took the per-special `${x%"${x#?}"}` (which matches the whole rest once per special character) out of
`bga_json` and `bga_chunk` (`tools/jobserver/client/wrappers/_common.sh`). Two shapes are left: each special still
copies the rest (`${x#?}`, and `bga_s=$bga_s$pre`), and a run before a special is stripped with `${x#"$pre"}`, which
dash and bash match once per offset. POSIX sh has no linear prefix removal but a one-character IFS split, and a tab or
newline delimiter collapses under one.

```text
bench9.py (UX-1562's scratch), 30000 characters, after UX-1562
dash json run+quote   0.437 s   json every 10th  0.344 s   chunk run+space 0.419 s   chunk words 0.289 s
bash json run+quote   1.658 s   json every 10th  3.858 s   chunk run+space 1.708 s   chunk words 3.273 s
before UX-1562: json every 10th dash 39.98 s, bash 243.5 s
```

## Decomposition

surfaces: `bga_json` (`:68`), `bga_chunk` (`:421`) in `tools/jobserver/client/wrappers/_common.sh`
guards: none yet
gap: no test bounds either function's time by its input's length
track: judgement (whether a fork per call, or a bash-only `${x//}` path, is the price of linear)

## Required Fix

`bga_json` and `bga_chunk` are linear in their input under dash and bash, output unchanged.

## Out of Scope

`bga_make_scan` (`UX-1562`).

## Acceptance Test

A 30000-character input with a special every 10th character and one with a single special at its end, each under
dash and bash, finish inside a bound set on the first run, read in `tests/unit/`. Mutation: the `${x#"$pre"}` strip
restored (red).

## Outcome
