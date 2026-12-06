# UX-1850: a width past the relay's cap execs make untouched, and make hangs

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the steward's breaker pass 3 on 1c80b198 (brk-c15 P2, /mnt/project-files/steward-breaker-2026-12-04/brk-c15/pass3/REPORT.md) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — not started; the Acceptance Test names the guard to write

## Motivation

`make -j1000000` is past the relay's `CAP_MAX` of 999999, so the wrapper execs make untouched. make resets and then
hangs writing tokens. It runs 0 jobs and is killed at 20 s (1/1 per cell, make 4.4.1, head and main; the plain
make with no wrapper times out on all three makes). The wrapper's untouched exec is the last one that is not a
refused value.

## Decomposition

surfaces: `bga_run_make` (`_common.sh`)
guards: `-j1000000`, `--jobs=4294967295`, an assignment's width past the cap
gap: the cap exists for the relay's books, not for make
track: judgement — relay at the cap (the pool bounds it anyway)

## Required Fix

A width past the relay's cap relays at the cap.

## Out of Scope

make's own hang without a wrapper.

## Acceptance Test

`-j1000000` under a pool of 4: peak ≤ 4, rc 0. Mutation: the untouched exec restored (red).
