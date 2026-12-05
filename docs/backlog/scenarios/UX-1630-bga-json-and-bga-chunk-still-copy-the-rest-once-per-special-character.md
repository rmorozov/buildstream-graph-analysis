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

Measured in round 194 (`prim.py`, `prim2.py`, `b1630.py`, scratch; CPU seconds, 4x or 3x the input):

```text
dash: ${x%%[set]*} ${x#?} ${x##*[set]} linear; ${x#"$pre"} 15.5x and ${x#*[set]} 16.6x for 4x (quadratic)
bash: ${x//\"/\\\"} 12.5x for 4x (quadratic when it matches); ${x:i:1} per character 8.8x
IFS split + "$*" join: linear in both, but it maps one character to one character, and tab and newline collapse
today, 10000 -> 30000: json every 10th dash 0.029 -> 0.235 s, bash 0.261 -> 2.688 s; chunk quoted with a double
space (the whole line to bga_chunk) dash 0.152 -> 0.835 s, bash 1.325 -> 9.183 s
```

Every fork-free route either copies the rest once per special or grows the output by an append that copies it, and
the one linear primitive cannot lengthen a string, which escaping must. Linear costs a fork per long input: a
subshell that streams `printf` over IFS splits (format reuse joins with a multi-character separator), tab and newline
still read some other way. `bga_chunk`'s grammar (quotes, two gold grammars, a token that spans fields) would move
into that subshell whole. Ruslan's call, asked 2026-12-04; the row stays open meanwhile.

## Required Fix

`bga_json` and `bga_chunk` are linear in their input under dash and bash, output unchanged.

## Out of Scope

`bga_make_scan` (`UX-1562`).

## Acceptance Test

A 30000-character input with a special every 10th character and one with a single special at its end, each under
dash and bash, finish inside a bound set on the first run, read in `tests/unit/`. Mutation: the `${x#"$pre"}` strip
restored (red).

## Outcome
