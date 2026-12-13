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

```text
Route:     One rule in bga_run_make: a refused pool never becomes a private pool. The rule applies when the auth fails
           bga_trusted, or when there is no auth but BGA_POOL_REFUSED is set (a wrapper above refused one). Then the
           wrapper:
           - exports BGA_POOL_REFUSED=1;
           - turns every auth word before ` -- ` into one `--jobserver-auth=-2,-2` (bga_noproc_pair's loop becomes
             `bga_auth_word PAIR`);
           - drops every -j from argv and from an argv MAKEFLAGS assignment (bga_make_scan, then bga_make_refs);
           - execs through bga_make_exec.
           Makes 4.2.1, 4.3 and 4.4.1 all read -2,-2 as "jobserver unavailable: using -j1", whatever -j words
           MAKEFLAGS or GNUMAKEFLAGS carry. Their children get `s -j1` with no auth, plus the variable, so they are
           refused too. SUBPOOL=off still execs make untouched.
Rejected:  - Keep the relay for a noproc middle: the relay needs a fresh description of fd 700, and getting one needs
             /proc (vault_open, UX-1337).
           - Strip the auth but keep the width: the parent writes `-j8` into MAKEFLAGS (measured on all three makes),
             so make mints 8. This is UX-1859's attack input.
           - Restore main's 16: that is still 4x the pool.
           - Match only -2,-2: a 4.2.1 middle's plain lines, whose fds are closed, still mint 24.
           - No variable: a refused make at -j1 gives its children no auth, so they mint (16 in the 3-level file cell).
Files:     tools/jobserver/client/wrappers/_common.sh: bga_run_make 1361-1398 (the trust test at 1398, header
             1361-1363), bga_noproc_pair 1332-1351 -> bga_auth_word; docs/design/jobserver-protocol.md (31, the
             wrapper's untrusted path); tests/unit/test_a_descriptor_the_trust_rule_refuses_is_never_a_pool.py (new)
Size:      95
Guard:     the new file, built on brk402b's h.py with its third level: pool 4, 48 jobs of 0.4 s. Each cell must read
           peak <= 4, 48/48, vault 3/3, rc 0:
           - noproc plain middle, inner 4.2.1, 4.3 and 4.4.1 (main 32);
           - the same with the middle line `+` (main 32);
           - a /proc 4.2.1 plain middle (main 24);
           - a top 4.4.1 on a pair vault with plain lines (main 16);
           - a refused auth under argv MAKEFLAGS=-j8, --jobs=8, -kj8, a bare -j, and GNUMAKEFLAGS=-j8.
Mutation:  (a) put back `! bga_trusted "$auth"` -> `bga_make_exec "$@"`: the noproc plain middle reads 32. (b) drop the
           BGA_POOL_REFUSED export: the pair-vault cell reads 16.
Class:     product (R4, J1)
Invariant: J1: the jobs' peak stays within the pool at every level below a refused auth. Also lose-not-mint. The walk
           is the new file's: 40 seeds from random.Random(seed), shared with UX-2012 and UX-2013. Each seed draws fd 700
           (closed, a regular file with 50 '+', empty, /dev/null, a socket, a pipe's read end, its write end, two write
           ends, an unrelated FIFO, the shim's O_RDWR FIFO), /proc on or off, the helper set or unset, the gate on or
           off, the make (4.2.1, 4.3, 4.4.1), the line (`+` or plain) and the depth (2 or 3). The fault is the recipe's
           dup2 onto fd 700 between levels. Every seed checks J1, rc 0 with every job run, the vault whole, and a log
           pipe's bytes intact.
Proof:     "does this make run past one slot?" -> make's own parse of -2,-2 at its start: FD_OK(-2) fails, so
           arg_job_slots = 1. Only two things change that: an argv width (dropped here) or a makefile `MAKEFLAGS += -jN`
           (4.3 and 4.4.1 peak 6: a residual, the same as for a closed fd today). "Is this make below a refusal?" ->
           BGA_POOL_REFUSED in its own environment, which only a wrapper above writes. A stray copy costs throughput,
           never a slot.
Split:     track W, after UX-1927 and before UX-2012
Question:  a wrapped `make -jN` below a refused pool runs at -j1. J1 holds, but the build is slower than with bst alone
           (4.2.1 plain middle: 10.7 s, against 2.0 s minting 24). Accept -j1 (recommended, lose-not-mint), or keep N
           and name the make?
```

## Out of Scope

The `+` middle line's 32 on main (pre-existing; the same invariant, separate row if it outlives this one). The gate's
coverage of this cell, `UX-1856`.

## Acceptance Test

brk402b's harness (`h.py`, third level) on the head: the plain-middle noproc cells read peak <= 16 in 9/9, vault 3/3,
rc 0. Mutation: restore the unconditional `700,700` rewrite, and the guard reads 32.

## Outcome
