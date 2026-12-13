# UX-2013: a write-only pipe on the relayed fd, with no /proc, stops the build

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the steward's breaker brk402b on #402 `a51d6297` (2026-12-07, failure 4; `/mnt/project-files/steward-breaker-2026-12-04/brk402b/REPORT.md`); filed 2026-12-08 from the backlog overview | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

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

## Decision

Revised after breaker passes 1-3 (L1, L3; pass 3's fd 0-2 High). Prototype: laneE/fix6.

```text
Route:     The wrapper gets the access-mode half of the rule. bga_trusted's /dev/fd branch adds `bga_ends R W`:
           - it reads the flags line of /proc/self/fdinfo/R and /W with `read`, without forking. Fds 0 and 2 are
             read through a dup on fd 9 (`9<&"$1" 2>/dev/null < /proc/self/fdinfo/9`), because the read's own `<` and
             `2>` replace them (L1's cause). dash takes only one digit there, so other fds are read directly;
           - it then requires: neither O_PATH, R not O_WRONLY, W not O_RDONLY, and R == W only when O_RDWR.
           No fd number is special. That is pair_trusted (UX-2059). With no /proc, the helper's token_check applies it:
           `700,700` on a write end reads `wrong end`. Both branches then take UX-2012's path: -2,-2, argv kept.
Rejected:  - `bga-token check` on every pair: a fork and an exec per wrapped make.
           - Relying on the relay's verdict: its unavailable path hands make the refused pair (EBADF, rc 2).
           - Refusing fds 0-2 (fix5): pass 3's peak 12 (UX-2059).
           - `9<&"$1"` for every fd: dash stops with "Bad fd number" (rc 2) on `9<&700`.
           - `$(cat /proc/self/fdinfo/N)`: a fork per fd.
Files:     tools/jobserver/client/wrappers/_common.sh (bga_trusted 215-243, plus bga_ends);
             tests/unit/test_a_descriptor_the_trust_rule_refuses_is_never_a_pool.py
Size:      55
Guard:     the file above:
           - fd 700 a pipe's write end, reader closed, noproc, auth `fifo:/proc/self/fd/700`, wrapped `make -j3` of
             three `+` lines of 12 jobs, inner 4.2.1 and 4.4.1, no -j and -j8: rc 0, 36/36, peak 3 (main: rc 2,
             1/36, "read jobs pipe: Bad file descriptor");
           - with /proc and BGA_TOKEN set, t15 wrapped on 4.3 and 4.2.1, gate loaded and verified: the log is intact;
           - auth `0,701` with fd 0 a write end, 4.3 and 4.4.1: refused, rc 0, 8/8 (main: rc 2, 1/8 with no -j);
           - a pipe pool on `0,3` and a read end on 700 with W at fd 2: trusted; fd 2 a read end as W: refused;
           - an O_PATH FIFO: refused by both branches;
           - all 20 of cls.py's classes, including zero_w, zero_rw and zero_r_wend: dash, bash, the noproc helper
             and `bga-token check` agree (fix6: 20/20).
Mutation:  - bga_ends returns 0: the /proc t15 cell gives rc 2.
           - Fd 0 read directly (laneE/mut3): `0,701` gives rc 2, and zero_w and zero_rw read F in the shell,
             `trusted` in check.
           - `case $1 in 0 | 1 | 2) return 1` back (laneE/mut2): the same two disagree, and the pool-on-0 cell
             peaks at 8.
           - The O_PATH test dropped: O_PATH is trusted.
           - pair_trusted back to inode-only: the noproc write-end cells give rc 2.
Class:     product
Invariant: no build fails that bst would complete; lose-not-mint. The walk is UX-2012's.
Proof:     the description's status flags, read in the deciding process from its own fdinfo for the fd itself or a dup
           of it (a dup shares the description's flags); F_SETFL changes neither O_ACCMODE nor O_PATH.
Split:     track W, after UX-2012, and after UX-2059 merges
Question:  none
```

## Out of Scope

Other fd types, `UX-2012`.

- A make started with fd 0 closed, whose own pipe lands on it: UX-2059's constructor moves the pool above stdio.

## Acceptance Test

brk402b's write-end cells on the head read rc 0 in 7/7. Mutation: drop the mode check, and rc reads 2.

## Attacks

Breaker design pass 1 (round 219, base 3ff665c50, laneE/fix2; breakE/NOTES.txt):

- **L1 · Low.** An auth naming fd 0 is judged differently by bga_ends, whose own `< file` redirect replaces fd 0,
  and by the helper. `0,701` with fd 0 a write end: 4.3 and 4.4.1 give rc 2 with 1/8 jobs run (main rc 0).
  **Answer (pass 1):** every reader refuses fds 0-2. Superseded by pass 3.
- **L3 · Low, pre-existing.** O_PATH reads as O_RDONLY. **Answer:** refused in bga_ends and pair_trusted.

Breaker design pass 2 (base 3ed646bee, breakE/p2/fix4; breakE/NOTES2.txt):

- **Verdicts.** fix4 agrees on all 14 classes. fix3 lacked the fd and O_PATH clauses (`check` trusted opath, zero_w
  and zero_rw). **Answer:** fix5 carries both clauses in the shell and in C.
- **Noproc class sweep and strip cells** (file, wpipe, rwfifo x 4.3, 4.4.1 x gate): peak <= 4, rc 0, every job,
  vault 3/3 on fix4.

Breaker design pass 3 (base 791b852ab, laneE/fix5; breakE/NOTES3.txt):

- **High (UX-2059's).** Refusing fds 0-2 sends a stdin-closed make's own pool to -2,-2 with -j8 kept: peak 12.
  **Answer:** L1 is fixed where it starts. bga_ends reads fds 0 and 2 through a dup on fd 9, and no number is
  refused. Found while doing it: dash rejects `9<&700` as a syntax error and the shell exits, so the dup is for 0
  and 2 alone. The old `2>/dev/null` had replaced fd 2 too: fd 2 a read end as W read as write-only. fix6's shell
  check gives yes for `0,3`, `8,9`, `9,8`, `700,2` and `700,701`, and no for a write end at fd 0 as R and a read end
  at fd 2 as W, on dash and bash. The 20-class table agrees 20/20.
- **Verdicts.** 19 classes agree on fix5 (fd 0 and O_PATH -> wrong end). On fix6 a real pool on fd 0 is trusted by
  all four readers.

## Outcome
