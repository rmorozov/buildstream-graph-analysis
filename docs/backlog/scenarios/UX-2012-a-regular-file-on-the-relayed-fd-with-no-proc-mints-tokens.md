# UX-2012: a regular file on the relayed fd, with no /proc, mints tokens

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the steward's breaker brk402b on #402 `a51d6297` (2026-12-07, failure 3; `/mnt/project-files/steward-breaker-2026-12-04/brk402b/REPORT.md`); filed 2026-12-08 from the backlog overview | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

A recipe in a `/proc`-less root dup2s a regular file holding 50 `+` bytes onto fd 700, then runs
`+make -f in.mk -j8`, three times, under a pool of 4:

```text
head a51d6297   peak 36   3/3 (every job at once)
c388a190        peak 24   1/1
main 5219b728   peak 4    1/1
```

`bga_run_make` skips `bga_trusted` whenever `bga_np` is set. The relay refuses the fd (unavailable), but the make it
execs still joins `700,700` and reads the file's bytes as tokens. Invariant I1.

## Decomposition

surfaces: `bga_run_make`, `bga_noproc_pair` (`_common.sh`)
guards: fd 700 a regular file, empty and holding bytes; /dev/null; a socket; noproc; `+` and plain
gap: the noproc pair is trusted unchecked
track: judgement — the type check needs no /proc (`/dev/fd` is a /proc link), so `bga-token` fstats the fd

## Required Fix

The wrapper writes `N,N` only when fd N is a pipe or FIFO. Otherwise make gets no auth and runs at its own `-j1`, as
for a closed fd.

## Out of Scope

A pipe of the wrong direction, `UX-2013`.

## Acceptance Test

brk402b's cell on the head reads peak <= 4, rc 0, 3/3. Mutation: drop the type check, and peak reads 36.

## Outcome
