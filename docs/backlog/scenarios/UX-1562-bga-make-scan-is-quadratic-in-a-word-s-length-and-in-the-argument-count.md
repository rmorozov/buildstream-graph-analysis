# UX-1562: bga_make_scan is quadratic in a word's length and in the argument count

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** `UX-1554` | **Found by:** breaker on #365's breaker-fix commit b30593ad1, 2026-12-03 (F1, F7) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_the_make_scan_is_linear_in_a_words_length_and_the_argument_count.py`, `tests/unit/test_a_makes_own_width_is_a_ceiling_inside_the_pool.py`

## Motivation

The cluster loop that `b30593ad1` touched (`tools/jobserver/client/wrappers/_common.sh:709-711`) still copies the
rest of the word once per letter: `${bga_rest#?}` runs in the `%%` pattern and in the assignment. A long option
cluster therefore costs quadratic time. The argument scan has the same shape: `eval "bga_next=\${$((i + 1))-}"`
(`:697`) makes the shell walk the positional list for each argument, and `bga_drops` grows and is searched with
`case $bga_drops in *" $j "*)` (`:725`, `:747`, `:756`).

Measured, `brk185d/` (`/mnt/project-files/round-184-breaker/brk185d/`), `$sh -euc '. ./_common.sh; bga_make_scan "$@"' x "-$(k x N)j8"`
in `wrappers/`, with `breaker-fix.md` F1:

```text
N letters         dash      bash
1000              0.011 s   0.024 s
10000             0.351 s   0.971 s
30000             2.855 s   8.231 s
131000           50.29 s  144.5 s     make 4.4.1, same argv: 0.013 s
```

10k to 30k is 8.1x in dash for 3x the input. The pre-commit `%` form was worse (dash 131.2 s, bash over 300 s at
N=10000), so the commit cut cubic to quadratic; it did not reach linear. The zero strip itself holds
(131000 zeros: dash 0.030 s, bash 0.144 s).

Argument count (F7), `$sh -euc '. ./_common.sh; bga_make_scan "$@"; eval "set -- $(bga_make_refs $#)"' x <args>`:

```text
args      dash      bash      scan alone (bash)
2000      0.07 s    0.16 s
8000      0.80 s    1.89 s
32000    11.5 s    30.6 s     13.2 s;   make itself 0.046 s
```

The other per-character loops have the same shape and are not in the commit's diff: `_common.sh:75` and
`_common.sh:434-460` (the quoted-token loop).

## Decomposition

surfaces: `bga_make_scan` cluster loop (`:709-711`), argument scan (`:697`, `:725`, `:747`, `:756`), per-character
loops (`:75`, `:434-460`) in `tools/jobserver/client/wrappers/_common.sh`
guards: none named in `breaker-fix.md`; the Acceptance Test names one to write
gap: no test bounds the scan's time by the word's or the argument list's length
track: judgement (one loop shape, replaced by one walk per word and an index-free argument lookup)

## Required Fix

The scan is linear in a word's length and in the argument count: no per-letter copy of the rest of the word, no
positional-list walk per argument, no growing string searched per argument. The loops at `:75` and
`:434-460` take the same treatment where they copy the rest. Output is unchanged on the spelling sweep.

## Out of Scope

The width semantics (`UX-1563`); the trace framing (`UX-1564`); `bga_strip_zeros` correctness (held).

## Acceptance Test

A 131000-letter cluster and a 32000-argument `-j8` run under dash and bash each finish within a fixed bound
(figure set on the first run and pasted), and the time ratio between 10k and 30k letters stays under 4x.
Mutation: the per-letter `${bga_rest#?}` copy restored at `:709-711` (red).

## Outcome (round 190, 2026-12-04) — 🟢 Done

**Premise:** held — the cluster cut and the argument scan were quadratic; measured on this host, slower than the
breaker's.

### The gap, measured

```text
bench.py (scratch), wrappers/, "$sh -euc '. ./_common.sh; bga_make_scan "$@"'" x "-$(k x N)j8"; then N `-j8` args
                with "eval set -- $(bga_make_refs $#)"
cluster  N=1000 dash 0.017 s  bash 0.114 s | N=10000 dash 0.818 s  bash 9.448 s | N=30000 dash 6.227 s  bash 68.740 s
args     N=2000 dash 0.107 s  bash 0.516 s | N=8000  dash 1.119 s  bash 7.178 s | N=32000 dash 19.801 s bash 122.721 s
bench9.py, 30000 chars, a `"` every 10th: bga_json dash 39.98 s, bash 243.5 s
```

10k to 30k letters was 7.6x in dash and 7.3x in bash for 3x the input.

### After

```text
cluster  N=10000 dash 0.004 s bash 0.008 s | N=30000 dash 0.007 s bash 0.018 s | N=131000 dash 0.012 s bash 0.097 s
args     N=2000 dash 0.019 s bash 0.179 s  | N=8000 dash 0.092 s bash 0.473 s  | N=32000 dash 0.262 s bash 2.693 s
bench9.py, 30000 chars, a `"` every 10th: bga_json dash 0.344 s, bash 3.858 s
```

One cut per word: `${rest%%[jCfIoWElO]*}` gives the flag letters, a `case` the letter, one IFS split on `j` the value
(`bga_make_after`). No argument is looked up: a word's fate is decided while it is read (a bare `-j` looks behind
at the next word) and `bga_make_refs "$@"` prints `"${i}"`/`"${i%%j*}"` as it goes; a per-index mark variable was
tried first and dash's 39-bucket variable table made it quadratic (32000 marks: set 0.63 s, read 1.12 s, 18x 8000's).
`bga_strip_zeros` sets `bga_z` with no subshell. Of bash's 2.69 s at 32000 args, 1.0 s is bash sourcing the file
under 32000 positional parameters (filed, `UX-1631`). The spelling sweep and the newline rows read as before
(`test_a_makes_own_width_is_a_ceiling_inside_the_pool.py`: 108 passed).

### Mutations verified red and reverted (2)

| # | mutation | reddened |
|---|---|---|
| A1 | the per-letter `${bga_r%%"${bga_r#?}"}` / `${bga_r#?}` walk restored for the cluster | both 131000-letter bounds (past 3 s) and both ratios (dash 3.64 s vs 0.44, bash 13.59 vs 1.56): 4 failed |
| A2 | a growing `bga_drops` string searched and appended per argument | both 32000-argument bounds (dash past 5 s, bash past 15 s): 2 failed |

An `eval "bga_next=\${$((i + 1))-}"` per argument restored did not redden the 32000-argument bound (2 passed,
10.96 s): dash indexes positional parameters, and bash's walk is not the cost at this size.

### Deviation from the Required Fix

`bga_make_refs` takes the args (`bga_make_refs "$@"`), not a count; `bga_json` and `bga_chunk` lost their
per-special whole-rest match but still copy the rest per special and strip a run by offset (filed, `UX-1630`).
They stay `UX-1630`'s, not a modest change: POSIX sh's one linear prefix removal is a one-character IFS split, and
their delimiters include tab and newline, which collapse under one, so linear costs a fork per call or a bash-only
path. Residual at 30000 characters (`bench9.py`): dash 0.29-0.44 s, bash 1.66-3.86 s (243.5 s before).

```text
the wrapper-naming test files (63): 1409 passed, 1 skipped in 494.31s
```

