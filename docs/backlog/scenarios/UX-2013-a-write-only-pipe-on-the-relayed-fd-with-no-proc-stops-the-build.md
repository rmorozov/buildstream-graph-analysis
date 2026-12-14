# UX-2013: a write-only pipe on the relayed fd, with no /proc, stops the build

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the steward's breaker brk402b on #402 `a51d6297` (2026-12-07, failure 4; `/mnt/project-files/steward-breaker-2026-12-04/brk402b/REPORT.md`); filed 2026-12-08 from the backlog overview | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** tests/unit/test_a_descriptor_the_trust_rule_refuses_is_never_a_pool.py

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

Breaker design pass 4 (base 0a1d5cd92, laneE/fix6; breakE/NOTES4.txt):

- **Low · the no-/proc helper call clobbers fds 1 and 2.** Verdicts agree on 22 classes (dash, bash, `bga-token check`),
  but the shell with no /proc and the helper differs on `w_at2` and `w_at1`: auth `700,2` and `700,1`, W a pipe's write
  end on fd 2 or 1, are trusted with /proc and refused without it. `$(... "$BGA_TOKEN" check 2>/dev/null)` replaces
  fds 1 and 2 in the helper before it looks, so the end it fstats is /dev/null or the capture pipe. **Answer:**
  bga_noproc_check dups an end named on fd 1 or 2 onto the first closed fd of 8..3 the pair does not name, in the
  wrapper and before the substitution, hands the helper the pair of dups (a dup shares the description's flags, so
  the verdict is the same), and closes them after; a dup that cannot be made refuses. The table runs both classes
  through all four readers, and the walk draws no class that names fd 1 or 2.
- **fd 9 busy.** A lock file on fd 9 and the pool on `0,703`: trusted, and fd 9 is still the lock after, on dash and
  bash. **Answer:** `fd9_busy` in the table reads fd 9 back through `readlink` after the verdict.
- **t15 and pipe34.** 4.2.1 and 4.3, the gate on and off: the log intact in 0.62 s, rc 0. **Answer:**
  `test_a_log_pipe_named_by_the_auth_is_never_read_as_a_pool`, gated and plain, with the gate verb asserted yes first.
- **Rendezvous, unset, scale.** UX-2012's cells; the pair rule adds no fork to them.
- **Non-GNU binary named make, stdin closed.** rc 0 reading /dev/null where main gives rc 1 EBADF. **Answer:** UX-2059's.

## Outcome (round 219, 2026-12-13) — 🟢 Done

**Premise:** held. Container, 4 cores, Python 3.13.18, dash, bash, `unshare -m` with a tmpfs over /proc, the staged 4.2.1,
4.3 and 4.4.1 shims; base `f32469c8f` (UX-2012's commit). The helper's verdict is UX-2059's `pair_trusted`
(`trust.h`, track C, unmerged here): the cells that read it are measured against both helpers.

### The gap, measured

```text
# the new file against the 2012 wrapper, -n 3
python3 -m pytest -n 3 tests/unit/test_a_descriptor_the_trust_rule_refuses_is_never_a_pool.py
# helper = this tree's token.c (one FIFO by inode):  78 failed, 174 passed in 116.20s
#   66 verdict-table cells, 8 + 2 no-/proc wpipe cells, 2 `0,701` cells
# helper = UX-2059's pair rule (token.c + trust.h):  29 failed, 223 passed in 108.20s
#   26 verdict cells: dash and bash trust wrong ends (wpipe, rpipe, wpipe2, swapped, rpipe2, rofifo, wofifo, opath,
#   r_at2, zero_r_wend, logpipe); `w_at1` and `w_at2` refused by the no-/proc shell alone; 1 log-pipe cell
#   (4.2.1, plain); 2 `0,701` cells (4.3 and 4.4.1)
```

With /proc the wrapper's `/dev/fd` branch asked only that both ends be one pipe, so a write end named as R, a pair of
read ends or an O_PATH FIFO went to make; with no /proc the helper's `2>/dev/null` and the capture pipe replaced fds 1
and 2 before it looked, so `700,2` and `700,1` (W a write end) read as refused where /proc trusted them.

### After

```text
# helper = UX-2059's pair rule copied in from the architect's fix6 (not committed): 252 passed in 108.20s
python3 -m pytest -n 3 tests/unit/test_a_descriptor_the_trust_rule_refuses_is_never_a_pool.py
# this tree's own token.c:  52 failed, 200 passed in 115.64s - every failure reads a wrong end through bga-token
#   (42 verdict cells on the `check` and `noproc` readers, 8 wpipe/rpipe refused cells, 2 `no -j` wpipe cells)
verdict table: 27 classes x dash, bash, no-/proc dash, no-/proc bash, check, no-/proc check: all agree (154 table cells; 252 for the file)
wpipe, no /proc, 4.2.1 and 4.4.1, no -j and -j8: rc 0, peak 3, 36 of 36, 36 logged (main: rc 2)
make lint: rc 0
```

`bga_trusted`'s `/dev/fd` branch adds `bga_ends R W` (the access mode from `/proc/self/fdinfo`, no fork; fds 0 and 2
through a dup on fd 9; O_PATH refused); the no-/proc branch is `bga_noproc_check`, which dups an end named on fd 1 or 2
onto a closed fd of 8..3 before the helper's substitution replaces them.

Outside the declared surfaces: `test_a_makes_own_width_is_a_ceiling_inside_the_pool.py`'s `_pool(..., "fd")` named `R,R` with R a
read-only end, which the pair rule refuses (R==W needs O_RDWR): 6 failed at this commit, 254 passed once it names an O_RDWR end.

### Mutations verified red and reverted (6)

| # | mutation | reddened |
|---|---|---|
| B1 | `bga_ends` returns 0 | 23 of 158 (`verdict` and `log_pipe` cells) |
| B2 | fd 0 read directly | 8 of 156: the verdict cells whose pair names fd 0, and the `0,701` cells |
| B3 | `case $1 in 0 \| 1 \| 2) return 1` back | 12 of 154: the verdict cells whose pair names fd 0, 1 or 2 (`fd9_busy`, `w_at1`, ...) |
| B4 | the O_PATH test dropped | 2: `opath` on dash and bash |
| B5 | token.c's `pair_trusted` back to `pool_same` | 52: the 52 above, and no others |
| B6 | `bga_std_dup` returns its argument undupped | 4: `w_at1`, `w_at2` on the two no-/proc shells |

Every mutation reverted from the scratch copy (`cmp` clean). B5 is the dependency made visible: the helper's rule is
UX-2059's, and this branch alone is red on those 52 cells by construction. The first draft of the table asserted its
verdict through `fi > "$2"`, which replaced fd 1 for `bga_trusted` itself and read `w_at1` as refused: the verdict is
now written after the call.

### Deviation from the Required Fix

- The rule is UX-2059's pair rule, not "both ends read-write". fds 0-2 are judged through a dup.
- A refusal is `-2,-2` with the width kept.
- The ceiling `_pool` fixture is now O_RDWR.
- With fds 3-8 all busy, a no-/proc end on fd 1 or 2 is refused: a loss, not a mint.
- With `BST_TRACE_JOBSERVER_SUBPOOL=off`, no /proc and a write-only pipe on fd 700, head and base both give rc 2
  ("read jobs pipe: Bad file descriptor"). Reported residue: off exits before the trust rewrite, and no guard sets
  `BST_TRACE_*`. The off path is unchanged.
