# UX-2011: a /proc-less middle make on a plain line doubles main's overrun

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the steward's breaker brk402b on #402 `a51d6297` (2026-12-07, failure 1; `/mnt/project-files/steward-breaker-2026-12-04/brk402b/REPORT.md`); filed 2026-12-08 from the backlog overview | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

Three levels, pool 4 (FIFO vault 3 bytes plus the implicit token): an outer wrapped make 4.4.1 `-j8` runs 2 plain
recipes `noproc.sh make -f o.mk -j8` (4.4.1, `/proc` replaced by an empty tmpfs). Each runs 2 plain recipes
`make -f in.mk -j8`.

```text
head a51d6297   peak 32   9/9 (inner level noproc, remounted /proc or inherited; inner 4.2.1, 4.3, 4.4.1)
main 5219b728   peak 16   8/8
c388a190        peak 16   3/3
vault 3/3, rc 0, no hang
```

The middle wrapper turns the dead `fifo:/proc/self/fd/700` into `700,700` (`bga_noproc_pair`, ca0b822c). The relay is
unavailable, so the middle make joins that pair, and make 4.4 closes a pair for plain lines. Each inner make then runs
its own `-j8`. On main the middle make ran its own `-j8` FIFO pool and the inner relays capped inside it. With the
middle line `+`, head and main both peak 32 (pre-existing). Invariant I1, peak <= pool: both break it, and this head
doubles the overrun.

## Decomposition

surfaces: `bga_noproc_pair`, `bga_run_make` (`tools/jobserver/client/wrappers/_common.sh`)
guards: the 3-level noproc plain-middle cells, inner 4.2.1/4.3/4.4.1, plain and `+`
gap: a pair that a 4.4 make closes for plain lines leaves the inner makes with no pool and no relay
track: judgement — keep the relay for a noproc middle, or give plain lines a width they can read

## Required Fix

A make whose auth the wrapper rewrote for a `/proc`-less root never runs its plain-line children wider than the
pool: peak <= 4 in the cells above, or no worse than main's 16 where the pool cannot reach them.

## Decision

Revised after the breaker's design pass 1 (H2, M1, M2, L2 below).

```text
Route:     One rule in bga_run_make: a make whose ancestor named a pool never becomes a private pool. It applies in two
           cases: the auth fails bga_trusted; or there is no auth, BGA_POOL_ABOVE is set, and a width is present. A
           width is any -j in argv (bga_make_scan), or a switch word holding j, other than `-j1`, in the head of
           MAKEFLAGS or GNUMAKEFLAGS (`bga_env_width`, no fork). The wrapper then:
           - exports BGA_POOL_ABOVE=1 (UX-2062 moves this export onto every auth);
           - turns every auth word before ` -- ` into one `--jobserver-auth=-2,-2` (`bga_auth_word PAIR`, built from
             bga_noproc_pair's loop and appending through bga_buf_*, as bga_fifo_pair's twin loop now does too);
           - drops every argv -j (bga_make_refs);
           - execs through bga_make_exec.
           4.2.1, 4.3 and 4.4.1 read -2,-2 as -j1, whatever -j words the environment carries. No auth and no width:
           the make runs untouched, at make's own -j1, with no warning. SUBPOOL=off: untouched.
Rejected:  - Keep the relay for a noproc middle: that needs a fresh description of fd 700, which needs /proc.
           - Strip the auth but keep the width: make finds `-j8` in MAKEFLAGS and mints (UX-1859's attack input).
           - Restore main's 16: 4x the pool.
           - Act only on -2,-2: a 4.2.1 middle's plain lines would still mint 24.
           - Drop the variable: the children of a refused make get no auth and mint (16).
           - Silence make's warning with 2>/dev/null: that hides make's real errors.
           - Read makefile text for widths: the wrapper cannot (M1). The gate below make can; see Out of Scope.
Files:     tools/jobserver/client/wrappers/_common.sh: bga_run_make 1361-1398 (the trust test, header 1361-1363),
             bga_noproc_pair 1332-1351 -> bga_auth_word, bga_env_width (new), bga_fifo_pair's word loop;
             docs/design/jobserver-protocol.md (31); docs/guides/jobserver.md (a refused pool runs make at -j1, with
             make's own warning line); tests/unit/test_a_descriptor_the_trust_rule_refuses_is_never_a_pool.py (new);
             tests/unit/test_a_wrapper_reads_its_args_in_linear_time.py (a MAKEFLAGS head of 1000 and 4000 words)
Size:      130
Guard:     the new file, built on brk402b's h.py (pool 4, 48 jobs of 0.4 s). Each cell reads peak <= 4, all jobs run,
           vault 3/3, rc 0:
           - noproc plain middle (main 32); the same with the middle line `+` (main 32);
           - a /proc 4.2.1 plain middle (main 24); a top 4.4.1 on a pair vault (main 16);
           - a refused auth under argv MAKEFLAGS=-j8, --jobs=8, -kj8, -j, GNUMAKEFLAGS=-j8 in the environment;
           - MAKEFLAGS unset with BGA_POOL_ABOVE=1 and -j8, on dash and bash: rc 0, peak 1 (fix2: rc 2 and 1);
           - no auth and no width below a refusal: stderr holds no "jobserver unavailable" (fix2 prints it).
           Linear-time file: a refused auth after 1000 and 4000 head words: CPU ratio <= 8 (fix2: 15x dash, 16x bash).
Mutation:  (a) refused -> `bga_make_exec "$@"`: 32. (b) no BGA_POOL_ABOVE export: pair-vault cell 16. (c) bga_env_width
           always reports a width: the silent cell warns. (d) the loop back to `bga_pf="$bga_pf $bga_w"`: ratio 15.
Class:     product (R4, J1)
Invariant: J1 at every level below a refused auth; lose-not-mint. The walk is the new file's: 40 seeds from
           random.Random(seed), shared with UX-2012, 2013 and 2062. Each seed draws:
           - fd 700: closed, a regular file of 50 '+', empty, /dev/null, a socket, a pipe's read end, its write end,
             two write ends, fd 0 or 1 named, an O_PATH FIFO, an unrelated FIFO, the shim's O_RDWR FIFO;
           - /proc, helper and gate, each on or off;
           - the make (4.2.1, 4.3, 4.4.1), the line (`+` or plain), the depth (2 or 3);
           - MAKEFLAGS kept, emptied or unset.
           The fault is a recipe's dup2 onto fd 700, or its strip, between levels. Each seed checks J1, rc 0 with
           every job run, the vault whole, and a log pipe's bytes intact.
Proof:     "does this make run past one slot?" -> make's own parse of -2,-2 at its start (FD_OK(-2) fails, so
           arg_job_slots = 1). An argv width the scan reads is dropped. Makefile text is not the wrapper's (M1): a
           makefile MAKEFLAGS or GNUMAKEFLAGS assignment, MAKEFILES, --eval, -E, or an argv GNUMAKEFLAGS on 4.3 still
           takes make to its own width (peak 8 on 4.3 and 4.4.1, as on main). That is the residual. "Is this make
           below a pool?" -> BGA_POOL_ABOVE in its own environment, which only an ancestor's wrapper writes.
           A stray copy costs throughput, never a slot.
Split:     track W: after UX-1927, before UX-2062, UX-2012 and UX-2013. The track merges as one PR.
Question:  below a refused pool, a wrapped `make -jN` runs at -j1. J1 holds, but the build is slower than with bst
           alone (4.2.1 plain middle: 10.7 s, against 2.0 s minting at 24). Accept (recommended), or keep N and
           name the make?
```

## Out of Scope

The `+` middle line's 32 on main (pre-existing; the same invariant, separate row if it outlives this one). The gate's
coverage of this cell, `UX-1856`.

- Makefile text that sets a width below a refused pool: a makefile `MAKEFLAGS`/`GNUMAKEFLAGS` assignment,
  `MAKEFILES`, `--eval`, `-E`, and an argv `GNUMAKEFLAGS=-j8` on 4.3. Each peaks at 8, as on main (attack M1). The
  wrapper cannot read makefile text. A follow-up row would have jsgate take its fail-closed path under
  BGA_POOL_ABOVE when no auth reopens.
- A recipe that scrubs the environment (`env -i`): BGA_POOL_ABOVE does not survive (UX-2062's residual).
- make's own `jobserver unavailable: using -j1` line under a refused auth: plain make prints it for closed fds too.

## Acceptance Test

brk402b's harness (`h.py`, third level) on the head: the plain-middle noproc cells read peak <= 16 in 9/9, vault 3/3,
rc 0. Mutation: restore the unconditional `700,700` rewrite, and the guard reads 32.

## Attacks

Breaker design pass 1 (round 219, base 3ff665c50, prototype laneE/fix2; notes breakE/NOTES.txt):

- **H2 · High.** `env -u MAKEFLAGS BGA_POOL_REFUSED=1 make -j8` gives rc 2 on dash and rc 1 on bash: bga_auth_word
  reads `$MAKEFLAGS` under `set -u`. **Answer:** UX-1927's `: "${MAKEFLAGS:=}"` at bga_run_make's top, plus this
  row's unset cell. laneE/fix3 gives rc 0 on both shells.
- **M1 · Medium.** Some widths survive the route below a refused auth `9,9` (8 jobs):
  - `--eval=MAKEFLAGS+=-j8`, `--eval X` and `-E X`: 4.3 and 4.4.1 peak 8, 4.2.1 peaks 1;
  - argv `GNUMAKEFLAGS=-j8`: 4.3 peaks 8;
  - a makefile `MAKEFLAGS += -j8`, and `MAKEFILES=inc.mk`: 4.3 and 4.4.1 peak 8.
  Main also peaks 8 in each case. **Answer:** this is makefile text, which the wrapper cannot read. It is named as a
  residual, the Proof is narrowed to argv widths, and the residual's number is corrected (8, not 6). Proposed follow-up:
  under BGA_POOL_ABOVE, with no auth it can reopen, jsgate takes its existing fail-closed path ("runs on its own
  slot").
- **M2 · Medium.** `MAKEFLAGS= BGA_POOL_REFUSED=1 make` with no -j prints make's "jobserver unavailable: using -j1"
  warning on all three makes, where main is silent. **Answer:** with no auth and no width the make runs untouched
  (bga_env_width), so the line appears only where a width would otherwise mint. A refused auth keeps the line:
  plain make prints it for closed fds too.
- **L2 · Low.** The -2,-2 rewrite is quadratic in the MAKEFLAGS head: 1000 words take 0.23 s on dash and 0.59 s on
  bash (main 0.02 and 0.03); 4000 take 3.51 and 9.35 (main 0.06 and 0.17). **Answer:** bga_auth_word and
  bga_fifo_pair append through bga_buf_* (UX-1668), and the linear-time guard covers it.
- **P1 · pre-existing High.** A recipe that empties or unsets MAKEFLAGS below a trusted pool mints (peak 24).
  **Answer:** UX-2062. It uses this row's path and marker; laneE/fix3 reads peak 3, gated and gateless.

## Outcome
