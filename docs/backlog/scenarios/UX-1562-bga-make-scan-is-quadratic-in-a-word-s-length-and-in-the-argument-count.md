# UX-1562: bga_make_scan is quadratic in a word's length and in the argument count

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** `UX-1554` | **Found by:** breaker on #365's breaker-fix commit b30593ad1, 2026-12-03 (F1, F7) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — not started; the Acceptance Test names the guard to write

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

## Outcome
