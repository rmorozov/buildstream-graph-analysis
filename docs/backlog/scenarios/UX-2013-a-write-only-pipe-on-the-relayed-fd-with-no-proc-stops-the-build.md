# UX-2013: a write-only pipe on the relayed fd, with no /proc, stops the build

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the steward's breaker brk402b on #402 `a51d6297` (2026-12-07, failure 4; `/mnt/project-files/steward-breaker-2026-12-04/brk402b/REPORT.md`); filed 2026-12-08 from the backlog overview | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

As `UX-2012`, with fd 700 the write end of a fresh pipe:

```text
head a51d6297   rc 2, 3/36 jobs, "make[1]: *** read jobs pipe: Bad file descriptor.  Stop."   7/7
                (inner 4.4.1 "+" 3/3, plain 2/2; inner 4.3 "+" 1/1; inner 4.2.1 "+" 1/1)
c388a190        rc 0, peak 24   2/2
main 5219b728   rc 0            2/2
with /proc      rc 0, peak 3 (the relay's unrelated-pair refusal)
```

Invariant: no build fails that bst would complete.

## Decomposition

surfaces: `bga_noproc_pair`, `bga_run_make` (`_common.sh`)
guards: fd 700 a pipe's write end and read end, noproc, inner 4.2.1/4.3/4.4.1, `+` and plain
gap: the pair is written without checking that fd N reads and writes
track: judgement — one check with `UX-2012`'s

## Required Fix

The wrapper writes `N,N` only when fd N is open for both read and write. Otherwise make runs at its own `-j1` and
the build completes.

## Out of Scope

Other fd types, `UX-2012`.

## Acceptance Test

brk402b's write-end cells on the head read rc 0 in 7/7. Mutation: drop the mode check, and rc reads 2.

## Outcome
