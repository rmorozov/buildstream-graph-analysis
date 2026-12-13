# UX-2012: a regular file on the relayed fd, with no /proc, mints tokens

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the steward's breaker brk402b on #402 `a51d6297` (2026-12-07, failure 3; `/mnt/project-files/steward-breaker-2026-12-04/brk402b/REPORT.md`); filed 2026-12-08 from the backlog overview | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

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

## Decision

Revised after breaker pass 2 (round 219). UX-2011's -j1 route is withdrawn, and this row now carries the mechanism.
Prototype: laneE/fix5 (wrapper), bin/bga-token-fix5.

```text
Route:     A refused pool is never read. In bga_run_make, an auth that fails bga_trusted becomes one
           `--jobserver-auth=-2,-2`. That includes the noproc pair: its `[ -z "$bga_np" ] &&` bypass goes, and
           bga_trusted's no-/dev/fd branch asks `bga-token check`. The rewrite is `bga_auth_word PAIR`, which is
           bga_noproc_pair's loop generalized through bga_mf_split and bga_buf_*. make is then exec'd with its own
           argv, untouched. It behaves exactly as with that pool's fds closed:
           - no -j: its own -j1, with make's warning;
           - an argv -jN: "forced in submake", its own N.
           That is what plain make does under bst alone. Deviation from the Required Fix: an argv -j8 runs at 8, not
           at 1 (attack R below).
Rejected:  - -j1 for a refused auth (route J, laneE/fixJ): J1 holds, but a make that needs two jobs at once hangs.
             `make -f rv.mk -j2` below a refused auth gives rc 124 on 4.2.1 and 4.4.1, also as the plain line of a
             wrapped 4.2.1 below a trusted pool. Plain make and main give rc 0.
           - Strip the auth and keep the width: the parent's MAKEFLAGS `-j8` then mints too. -2,-2 pins
             environment widths at 1, as closed fds do.
           - Check only in the relay: the no -j, -j1 and no-helper paths never reach it.
           - A type check in shell: it needs /proc.
Files:     tools/jobserver/client/wrappers/_common.sh (bga_run_make's trust test, bga_noproc_pair -> bga_auth_word);
             docs/design/jobserver-protocol.md (31); docs/guides/jobserver.md (a refused pool: make's -j1, or its own
             argv width); tests/unit/test_a_descriptor_the_trust_rule_refuses_is_never_a_pool.py (new)
Size:      70
Guard:     the new file:
           - noproc, fd 700 a regular file of 50 '+', an empty file, /dev/null, a socket; inner 4.2.1 and 4.4.1;
             `+` line; no -j: peak 3, rc 0, 36/36 (main: 36, every job at once from the file's bytes);
           - the same with -j8: peak <= 24 = 3 x 8, as plain make (main 36);
           - rendezvous `make -f rv.mk -j2` below closed `8,8`, and as a wrapped 4.2.1's plain line below a pool:
             rc 0 within 8 s (fixJ: 124);
           - the shim's O_RDWR FIFO at 700: peak <= 4, rc 0, as main.
           The walk: 40 seeds from random.Random(seed) over fd 700's class (closed, regular file, empty, /dev/null,
           socket, read end, write end, two write ends, fd 0 named, O_PATH, an unrelated FIFO, the shim's FIFO) x
           /proc x helper x gate x make version x line x depth x MAKEFLAGS kept, emptied or unset. Each seed checks
           rc 0 with every job run, the vault whole, a log pipe intact, and no make wider than its own argv width.
Mutation:  - Put back `[ -z "$bga_np" ] &&`: the no -j file cell reads 36.
           - Drop the rewrite (exec with the refused auth): 36, and the write-end cell gives rc 2.
           - Drop the argv width (route J): the rendezvous cell gives rc 124.
Class:     product (R4: lose-not-mint; J3')
Invariant: no byte read from a descriptor the rule refuses is read as a token; no build fails that bst would complete.
Proof:     "is fd N a pool?" -> fstat(N) and its status flags, read in `bga-token check` or the wrapper's own fdinfo.
           That state is fixed at open, only the wrapper changes its fd table, and nothing runs between the check and
           the exec. "How wide does make run?" -> make's own parse: -2,-2 fails FD_OK, so it runs at -j1 unless its
           argv names a width. That is the same answer as for closed fds, in every version.
Split:     track W, after UX-1927, before UX-2013. Track C (UX-2059) merges first: this path without jsgate's rule
           reads 12 in the stdin-closed cell (main 9).
Question:  see the report. An explicit argv width below a refused pool runs at its own N, as plain make does
           (J3' over J1, the session's round 219 call).
```

## Out of Scope

A pipe of the wrong direction, `UX-2013`.

## Acceptance Test

brk402b's cell on the head reads peak <= 4, rc 0, 3/3. Mutation: drop the type check, and peak reads 36.

## Attacks

Breaker design passes 1 and 2 (round 219; breakE/NOTES.txt, NOTES2.txt), with the architect's pass-2 repro:

- **Verdicts.** On fix4, the shell (dash, bash), the noproc helper and `bga-token check` agree on all 14 classes.
  fix5 (laneE) gives the same on 17 classes: pair, read-write pipe and O_RDWR FIFO trusted; every other class refused
  by all four.
- **Cost.** The noproc helper check adds 0.4-0.9 ms per make (300 makes: 3.14-3.42 s against 3.02-3.16 s).
  Accepted, because it applies only with no /proc.
- **R · High, against route J.** This is the pass-2 rendezvous applied to a refused auth (laneE/rvr/rvr.sh). A
  two-job make whose server reads a FIFO the client writes, run as `make -f rv.mk -j2`:
  - below closed `8,8`: plain make and main give rc 0; fixJ gives rc 124 on 4.2.1 and 4.4.1;
  - as the plain line of a wrapped 4.2.1 below a pool of 4: plain make and main give rc 0; fixJ gives rc 124.
  **Answer:** the argv is kept. fix5 gives rc 0 in all three cells.
- **Strip.** `MAKEFLAGS= ` and `env -u MAKEFLAGS ` below a trusted pool: fix5 peaks at 24, as main does for `MAKEFLAGS=`
  and as plain make does. The rendezvous gives rc 0. **Answer:** UX-2062's residual.

## Outcome
