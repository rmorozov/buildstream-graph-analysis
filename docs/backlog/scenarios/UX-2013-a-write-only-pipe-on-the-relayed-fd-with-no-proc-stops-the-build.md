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

Revised after the breaker's design pass 1 (L1, L3 below).

```text
Route:     The wrapper gets the access-mode half of the rule. bga_trusted's /dev/fd branch adds `bga_ends R W`:
           - it returns 1 at once when R or W is 0, 1 or 2, so it never reads the fdinfo of a descriptor that its own
             `< /proc/self/fdinfo/N` redirect replaced (L1);
           - otherwise it reads the flags line of /proc/self/fdinfo/R and /W with `read`, without forking;
           - it then requires: neither O_PATH (010000000), R not O_WRONLY, W not O_RDONLY, and R == W only when
             O_RDWR.
           That is token.c's pair_trusted (UX-2059). With no /proc, the helper's token_check applies the same rule,
           so `700,700` on a write end reads `wrong end` and takes UX-2011's path.
Rejected:  - `bga-token check` on every pair: a fork and an exec per wrapped make (UX-1927 counts one fork).
           - Relying on the relay's verdict: its unavailable path hands make the refused pair (EBADF, rc 2).
           - Reading fdinfo through a spare fd chosen to miss R and W: an eval'd redirection to answer a case that the
             fd > 2 clause refuses anyway.
Files:     tools/jobserver/client/wrappers/_common.sh (bga_trusted 215-243, plus bga_ends);
             tests/unit/test_a_descriptor_the_trust_rule_refuses_is_never_a_pool.py
Size:      50
Guard:     the file above:
           - fd 700 a pipe's write end with its reader closed, noproc, inner 4.2.1/4.3/4.4.1, `+` and plain:
             rc 0, 36/36, peak <= 4 (main: rc 2, 3/36);
           - the read end: rc 0;
           - with /proc and BGA_TOKEN set, t15 wrapped on 4.3 and 4.2.1: the log is intact and elapsed >= 0.6 s
             (main: bytes reversed, 0.46 s);
           - auth `0,701` with fd 0 a write end: rc 0, all jobs run (fix2: rc 2, 1/8);
           - auth `700,700` with fd 700 an O_PATH FIFO: refused by the shell and by the helper.
Mutation:  bga_ends returns 0: the /proc t15 cell gives rc 2. The fd > 2 clause dropped: the `0,701` cell gives rc 2.
           The O_PATH test dropped: the O_PATH cell is trusted. UX-2059's rule back to inode-only: the noproc
           write-end cells give rc 2.
Class:     product
Invariant: no build fails that bst would complete; lose-not-mint. The walk is UX-2011's draw (fd 0 and O_PATH among
           its classes).
Proof:     the description's file status flags, read in the deciding process from its own fdinfo; F_SETFL cannot
           change O_ACCMODE or O_PATH. Fds 0-2 are refused before anything is read.
Split:     track W, after UX-2012, and after UX-2059 merges (its noproc cells need token_check's rule).
Question:  none
```

## Out of Scope

Other fd types, `UX-2012`.

- A make started with fds 0-2 closed whose own pipe lands on them: refused, so it runs at -j1 (lose, not mint).

## Acceptance Test

brk402b's write-end cells on the head read rc 0 in 7/7. Mutation: drop the mode check, and rc reads 2.

## Attacks

Breaker design pass 1 (round 219, base 3ff665c50, prototypes laneE/fix2 and bin/bga-token-fix2):

- **L1 · Low.** An auth naming fd 0 is judged differently by bga_ends, whose own `< file` redirect replaces fd 0,
  and by the helper. Auth `0,701` with fd 0 a pipe write end: the shell says trusted and check says refused, so
  4.3 and 4.4.1 end rc 2 with 1/8 jobs run (main: rc 0). `700,0` and an O_RDWR FIFO on `0,0`: the shell refuses,
  check trusts, and make runs at -j1. **Answer:** fds 0-2 are refused by every reader (bga_ends, pair_trusted), before
  anything is read. No pool the shim, the relay or the gate makes sits on fds 0-2.
- **L3 · Low, pre-existing.** An O_PATH descriptor reads as O_RDONLY, so every reader trusts it as R. **Answer:**
  O_PATH is refused in bga_ends and in pair_trusted.

## Outcome
