# UX-2012: a regular file on the relayed fd, with no /proc, mints tokens

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the steward's breaker brk402b on #402 `a51d6297` (2026-12-07, failure 3; `/mnt/project-files/steward-breaker-2026-12-04/brk402b/REPORT.md`); filed 2026-12-08 from the backlog overview | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** tests/unit/test_a_descriptor_the_trust_rule_refuses_is_never_a_pool.py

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

Revised after breaker passes 2 and 3 (round 219). UX-2011's -j1 route is withdrawn, and this row now carries the
mechanism. Prototype: laneE/fix6 (wrapper), bin/bga-token-fix6, laneE/fix6g/jsgate.so.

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
           - noproc, fd 700 a regular file of 50 '+', an empty file, /dev/null, a socket; auth
             `fifo:/proc/self/fd/700`; wrapped `make -j3` of three `+` lines of 12 jobs, inner 4.2.1 and 4.4.1;
             no -j: peak 3, rc 0, 36/36 (main: 36, every job at once from the file's bytes);
           - the same with inner -j8: peak 3 (main 24);
           - rendezvous `make -f rv.mk -j2` below closed `8,8`, and as a wrapped 4.2.1's plain line below a pool:
             rc 0 within 8 s (fixJ: 124);
           - the shim's O_RDWR FIFO at 700: peak <= 4, rc 0, as main.
           The walk: 40 seeds from random.Random(seed) over fd 700's class (closed, regular file, empty, /dev/null,
           socket, read end, write end, two write ends, fd 0 named, O_PATH, an unrelated FIFO, the shim's FIFO) x
           /proc x helper x gate x make version x line x depth x stdin closed x MAKEFLAGS kept, emptied or unset.
           Each seed checks rc 0 with every job run, the vault whole, a log pipe intact, and no make wider than its
           own argv width. A seed with the gate on first asserts `bga-token gate` exits 0 for its make (UX-2059).
Mutation:  - Put back `[ -z "$bga_np" ] &&`: the no -j file cell reads 36.
           - Drop the rewrite (exec with the refused auth): 36, and the write-end cell gives rc 2.
           - Drop the argv width (route J): the rendezvous cell gives rc 124.
Class:     product (R4: lose-not-mint; J3')
Invariant: no byte read from a descriptor the rule refuses is read as a token; no build fails that bst would complete.
Proof:     "is fd N a pool?" -> fstat(N) and its status flags, read in `bga-token check` or the wrapper's own fdinfo.
           That state is fixed at open, only the wrapper changes its fd table, and nothing runs between the check and
           the exec. "How wide does make run?" -> make's own parse: -2,-2 fails FD_OK, so it runs at -j1 unless its
           argv names a width. That is the same answer as for closed fds, in every version.
Split:     track W, after UX-1927, before UX-2013. Track C (UX-2059) merges first. Without C this path reads main's 9
           in the stdin-closed cell (fix6 wrapper, main jsgate: 9 on 4.2.1 and 4.3); with C, 4.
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

Breaker design pass 3 (base 791b852ab, laneE/fix5; breakE/NOTES3.txt):

- **Noproc sweep** (fix5, a working gate): 4.3 all 4; 4.4.1 gateless file and wpipe 24 (3 x 8, the deviation), gated
  3; rwfifo 3. fix6, gateless, `make -j3` of three `+` lines: file and wpipe peak 3, rc 0, 36/36 on 4.2.1 and 4.4.1,
  no -j and -j8 (main: file 36 and 24; wpipe rc 2, 1/36); rwfifo peak 1, as main. The gate verb answers no under
  noproc (jsgate reopens through /proc), so these cells are relay or plain cells by construction.
- **Rendezvous and re-exec.** fix6 gives rc 0 in rv3's refused, plain, strip and unset cells and rvr's closed and
  plain421 cells, on 4.2.1 and 4.4.1, gate off and on. The re-exec cell (auth `8,8`, self-remaking makefile) is
  fix6 = main on all three makes: -j8 peak 8, no -j peak 1.
- **L · Low, the refused path's cost.** A refused auth with ` -- V=x\ y` after 4000 head words cost 1.79 s on bash
  (main 0.17), because main execs a refused auth without rewriting it. **Answer:** UX-1927's bga_mf_split runs
  under `local LC_ALL=C`, as bga_make_walk does. Measured here, 3 runs averaged, 1000 / 4000 words: fix6
  0.016 / 0.073 s on dash and 0.041 / 0.280 s on bash; fix5 0.016 / 0.076 and 0.069 / 0.802; main 0.012 / 0.025 and
  0.020 / 0.050. Residual: each head word's strip copies the rest, so bash grows 6.8x for 4x the words. A real
  MAKEFLAGS head is under 30 words.

Breaker design pass 4 (base 0a1d5cd92, laneE/fix6; breakE/NOTES4.txt):

- **Gate under no /proc.** Noproc 4.4.1, gated, file, wpipe and rwfifo: peak 3, `bga-token gate` yes 4 of 4. **Answer:**
  the guard's no-/proc cells run gateless (the verb answers no where jsgate cannot reopen through /proc, pass 3); the
  seeded walk asserts the verb yes for every seed with the gate on, and those seeds have /proc.
- **Rendezvous.** fix6 gives rc 0 in 8 of 8 runs. **Answer:** `test_a_refused_pool_leaves_make_its_own_argv_width`
  runs both shapes on 4.2.1 and reads rc 0 inside 8 s.
- **Unset.** MAKEFLAGS unset gives rc 0. **Answer:** UX-1927's `: "${MAKEFLAGS:=}"`; the walk draws kept, emptied
  and unset.
- **Re-exec.** A self-remaking makefile, gated, stdin closed: main = fix6, rc 0, peak 4, 8 of 8 on 4.2.1, 4.3 and
  4.4.1. No finding for this row.
- **Scale.** The refused path with a tail after 4000 head words costs 0.19 s on dash and 0.75 s on bash (main 0.05 and
  0.17). **Answer:** UX-1927's bga_mf_split; its guard bounds the ratio, not the cost.
- **Recipes that read their stdin, stdin closed, gated -j8.** A `+` line reads 7 `+` from its own pool on plain make,
  main reads 1 on 4.2.1 and 4.3, fix6 gets EBADF; 4.4.1 gets EBADF everywhere. **Answer:** UX-2059's (the gate's
  fd 0 filler); the walk draws a closed stdin only without the gate.
- **Closed stdout or stderr under `-Orecurse`.** 12 on 4.3 and 4.2.1 for main and fix6. **Answer:** filed as UX-2063.

## Outcome (round 219, 2026-12-13) — 🟢 Done

**Premise:** held. Container, 4 cores, Python 3.13.18, `unshare -m` with a tmpfs over /proc, the staged 4.2.1 and 4.4.1
shims, this tree's `bga-token`, no `jsgate.so` in the no-/proc cells (the gate verb answers no there); base `8e3a08e9c`
(UX-1927's commit, whose wrapper is main's on this path).

### The gap, measured

```text
# the new file against the base wrapper, -n 3
python3 -m pytest -n 3 tests/unit/test_a_descriptor_the_trust_rule_refuses_is_never_a_pool.py
22 failed, 54 passed in 69.18s     # 16 refused cells, 4 `no -j` cells, 2 walk seeds
# `make -j3` of three `+` lines of 12 jobs, fd 700 a file of 50 `+`, no /proc: rc 0, peak, jobs run
file    4.2.1 and 4.4.1:  -j3 36/36   -j3 inner -j8 24/36   no -j 36/36
socket  4.2.1 and 4.4.1:  -j3  1/36   -j3 inner -j8  8/36   no -j  1/36
```

The wrapper's `[ -z "$bga_np" ] &&` skipped `bga_trusted` for the `N,N` it wrote, so the relay (or make, with no `-j`)
read the file's bytes as tokens: every job at once. A refused socket lost the pool instead of keeping make's own width.

### After

```text
python3 -m pytest -n 3 tests/unit/test_a_descriptor_the_trust_rule_refuses_is_never_a_pool.py
76 passed in 84.18s
file    4.2.1 and 4.4.1:  -j3 3/36   -j3 inner -j8 3/36   no -j 1/36      (rc 0, 36 logged to fd 3, all)
socket  4.2.1 and 4.4.1:  -j3 3/36   -j3 inner -j8 3/36   no -j 1/36
python3 -m pytest -n 3 <6 files naming jobserver-protocol.md or guides/jobserver.md>: 77 passed in 7.25s
make lint: rc 0
```

The no-/proc pair now goes through `bga_trusted`, whose helper branch asks `bga-token check`; a refused auth becomes
`--jobserver-auth=-2,-2` (`bga_auth_word`) and make keeps its own argv: `make -j2` below a refused pool still meets its
own rendezvous (rc 0 within 8 s), and with no `-j` make runs one job at a time.

Outside the declared surfaces: `test_a_relayed_makes_plain_line_gets_the_relays_fifo.py`'s `[closed]` cell asserted the old
`-j1` for a closed N and read `12 <= 4` red; it now asserts make's own -j8 kept (`peak == 12`, 3 inner makes x 4 jobs; `> POOL` passed a `-j2`) with the vault intact, and
goes red on the base wrapper (1 failed, 1 passed).

### Mutations verified red and reverted (5)

| # | mutation (`_common.sh`) | reddened |
|---|---|---|
| A1 | put back the `bga_np` bypass of `bga_trusted` for the noproc pair | 18 of 76: the refused-descriptor cells |
| A2 | drop the rewrite (exec with the refused auth) | 6: `no -j` file and empty cells; `-j3` cells stay green, the top `-j3` resets make's jobserver |
| A3 | route J: `-j1` appended for a refused auth | 18 of 76; the two rendezvous cells alone: 2 failed (hung at 8 s) |
| A4 | the helper branch accepts any verdict | 18 of 76: the refused-descriptor cells |
| A5 | no helper: trusted instead of unchecked | 2: `no -j` file cells with no helper (the `-j3` cells never read the pair) |

Hold fixes (the verifier's, same round): the no-/proc cells launch `unshare -m`, else `unshare -r -m`, so a non-root
runner runs them. Run as uid 65534 (`unshare -m` refused, `-r -m` works): before 149 skipped (148 in the descriptor file, 1 in the relayed
file), after 0 skipped, 271 passed; both conftest skip entries stay (the static census reads the skip text) at count 0. The shim-FIFO control reads `3 < peak <= 4`
(a refusal reads 3). Mutations: no-/proc `bga_noproc_pair` refusing -> the control 2 red (old guard: green); a closed N
narrowed by `-j2` -> the `[closed]` cell red (old guard: green); `SUBPOOL` default `off` -> the same 3 walk seeds as the
old bound. The walk bound is now `walk_bound`: 480 seeds measured, the old `outer*(8|1)+1` was false for 3 of 300
honest seeds (seed 74: 24 > 17) and 24 passed at outer >= 3; the bound stays 24 for an ungated `-j8` (3 lines of 8,
as plain make) and is the pool (4) for a gated `+` line below a trusted one (seeds 257, 340 added).

Every mutation reverted from the scratch copy (`cmp` clean); 76 passed. The seeded walk is the weakest guard here: it
reddens on 2 of 40 seeds against the base wrapper, because most seeds put `-j` beside the refused auth, where make's
own pool replaces it; the named cells carry the claim and the walk checks that nothing regresses around them.

### Deviation from the Required Fix

- An argv -jN is kept, not -j1 (owner decision 2026-12-13, J3' over J1). Residue: peak 8 at -j8 below a refused pool,
  reported.
- The relayed `[closed]` cell flipped to the kept width with the vault intact.
- Every refused auth is rewritten to -2,-2, with or without /proc.
- `BST_TRACE_JOBSERVER_SUBPOOL=off` still passes a refused auth through unchanged. This is pre-existing: off exits
  before the trust test.
- Undeclared files touched: conftest, the WIDE list in test_the_loop_stays_fast.py, the protocol doc and the jobserver
  guide.
- The no-/proc cells run gateless, because the gate verb answers no without /proc.
- With `BST_TRACE_JOBSERVER_SUBPOOL=off`, no /proc and a write-only pipe on fd 700, head and base both give rc 2
  ("read jobs pipe: Bad file descriptor"). Reported residue: off exits before the trust rewrite, and no guard sets
  `BST_TRACE_*`. The off path is unchanged.
- The Acceptance Test names brk402b's cell, which is not in the repo. The descriptor guard file stands in for it:
  `test_a_refused_descriptor_with_no_proc_is_never_read_as_tokens` (file, empty, null, socket, wpipe, rpipe x 4.2.1,
  4.4.1 x no -j, -j8: rc 0, peak 3, 36 of 36), `test_a_make_with_no_j_below_a_refused_descriptor_runs_one_job_at_a_time`
  and `test_the_shims_own_fifo_with_no_proc_is_still_a_pool` (the drop-the-check mutation reads peak 36 / 24).
