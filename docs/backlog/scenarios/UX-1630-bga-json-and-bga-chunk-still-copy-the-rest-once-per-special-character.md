# UX-1630: bga_json and bga_chunk still copy the rest once per special character

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** `UX-1562` | **Found by:** UX-1562's track, 2026-12-04 | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_wrappers_json_and_response_file_reads_are_linear.py`, `tests/unit/test_a_linkers_width_is_its_last_word.py::test_the_wrapper_reads_a_response_file_as_gold_does`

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

Round 198, on Ruslan's call (2026-12-05, "Buffered split, no fork"): the growing append, not the scan, was the
quadratic part. `bga_json` splits on each special once (`bga_sub`: IFS split, a join through `bga_buf_add`'s two
buffers of 128); `bga_rsp` hands each line to `bga_chunk`, which splits it on `"`, each piece on `'`, each of those
on `\`, and reads pieces and delimiters in order (`bga_cl`, `bga_ed`, `bga_et`), the token through the same buffer.

```text
CPU s, 10000 -> 40000 characters (jt.py, time.py, scratch; LC_ALL=C)   before                 after
bga_json every 10th "     dash 0.041 -> 0.598  bash 0.112 -> 0.900     dash 0.008 -> 0.020  bash 0.015 -> 0.039
bga_json a\b"            dash 0.196 -> 2.214  bash 0.375 -> 5.332     dash 0.019 -> 0.067  bash 0.060 -> 0.187
bga_rsp "o.o", 2 spaces  dash 0.176 -> 2.509  bash 0.431 -> 6.620     dash 0.082 -> 0.239  bash 0.239 -> 0.979
bga_rsp 'ab'c            dash 0.116 -> 1.773  bash 0.399 -> 3.857     dash 0.057 -> 0.304  bash 0.339 -> 1.093
bga_rsp 'ab'c at 160000  bash 59.8 s                                   bash 2.7 s
```

Differential: 12000 random `bga_json` inputs (dash, bash; C and C.UTF-8) byte-identical to the old function; 2500
random @files (both shells, both grammars, C and C.UTF-8) identical to the old whole-line tokenizer.

| Mutation | Guard |
|---|---|
| the old `bga_json` restored | red: 5 of 6 json linear cases; dash's every-10th-quote case stays green, the old code's 0.03 -> 0.39 s under the 0.05 s floor's 0.40 |
| the old `bga_rsp` and `bga_chunk` restored | red: 13 of 16 rsp linear cases, and gold's `[*-pinned-space]` |

Deviations:

- The guard is a CPU ratio at 4x the input, under 8x (UX-1670's form), not the fixed bound the Acceptance Test names.
- Not one IFS split for every character: \t \n \v \f \r collapse as bash's IFS white space, and bash reads \001
  and \177 in an IFS as its own quoting bytes (measured). Those seven go one at a time, a copy of the rest each:
  linear in the length, times their count; quadratic in a value dense in them (UX-1714).
- Output changed in one place, to gold's: the single-space tier read a line a field at a time and dropped a `\`
  before a blank inside `"..."` (`"a\ b"` read `a b`; pinned gold 2.44 reads `a\ b`). The tier is gone; the gold
  test now writes each word with a space as well as a tab.
- The common CMake line (`"o.o" "o.o" ...`, one space) costs more than under the tier: bash 0.417 -> 0.604 s at
  40000 characters, dash 0.100 -> 0.191 s; both linear.
- Found: bash 5.2 in a UTF-8 locale returns heap bytes from `${x%%...}` on invalid UTF-8, old code and new
  (UX-1712).

Verifier (round 198): the Acceptance Test's single special at the end is now its own case
(`test_json_of_one_special_at_its_end_is_linear_in_its_input`); the old `bga_json` reds it at 14.5x and 15.6x.

### Breaker (round 198), answered

`bga_rsp` in dash was superlinear in the word count: a `local` with no global behind it joins the tail of its hash
chain, behind every `bga_t_N`, so each access to `bga_cl`'s and `bga_et`'s locals walked them. The names are now
declared once at the top of the functions. `"a b"` a line, CPU s (`brk/t2.py`, dash, LC_ALL=C): before the round
0.21 -> 1.30, the round's first head 0.67 -> 18.78, now 0.28 -> 1.61 at 10000 -> 40000 lines; bash unchanged.
Guard: `test_a_response_file_is_linear_in_its_word_count_under_dash`, best of two under 12x; removing the
declarations reds it at 23.7x and 23.5x. A quote-free file is already 5x to 6x per 4x in dash, old code and new:
creating each `bga_t_N` walks its chain.
