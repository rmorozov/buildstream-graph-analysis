# UX-1840: a wrapper's strip of leading blanks before a MAKEFLAGS name is quadratic in dash

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** round 203's breaker on UX-1710 (scratch) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — joined into UX-3765; the guard is that row's

## Motivation

`bga_make_mf` (`tools/jobserver/client/wrappers/_common.sh`) strips a word's leading isspace bytes with
`${1#"${1%%[![:space:]]*}"}`; dash's `#` tries every prefix against the literal, so a word of n blanks then
`MAKEFLAGS=-j8` costs n^2. `bga_make_scan` under dash, CPU of the child: 25000 blanks 0.204 s, 100000 blanks
3.304 s (x16 per 4x). The same strip ran on every `=` word before round 203, which gated it to words naming
MAKEFLAGS; the isspace runs between the name and the operator, and before the value, have the same shape.

## Decomposition

surfaces: `bga_make_mf` in `_common.sh`
guards: n blanks before, and between, the name and the operator; under dash and bash
gap: a quoted-literal `#` strip is quadratic in the literal's length in dash
track: judgement — an IFS split of the name part, or a two-level halving strip

## Required Fix

A word of n leading isspace bytes before a MAKEFLAGS or GNUMAKEFLAGS name is scanned in time linear in n, with the
width read as now.

## Out of Scope

The value's own words (already split by IFS, linear).

## Acceptance Test

`test_leading_blanks_are_read_in_linear_time` with a `"name"` case: `" " * n + "MAKEFLAGS=-j8"`, 100000 under 8x
25000 CPU, width 8. Mutation: the current strip restored (red).

## Outcome (round 325, 2026-12-26) — 🟢 Done

Joined into [`UX-3765`](UX-3765-the-wrappers-read-text-in-shell-where-bytes-are-lost-and-time-grows-with-the-square.md), which carries the common cause (`UX-3751`). No code changed, so no mutation.

Read again on `e9256cf33` (stands): bga_make_scan, 25000 then 100000 blanks before / between / after the MAKEFLAGS name; width read 8. Sits only in the reader UX-2042 deletes.

```text
dash lead 0.252 -> 3.974 ; between 0.265 -> 3.965 ; before value 0.255 -> 3.982
bash lead 0.798 -> 10.976
```
