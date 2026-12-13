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

Revised after the breaker's design pass 1 (no High here; the attack table below).

```text
Route:     The noproc pair is checked like any other: bga_run_make drops `[ -z "$bga_np" ] &&` from its trust test, so
           `N,N` goes through bga_trusted. Its no-/dev/fd branch already asks `bga-token check`: a regular file is
           `not a pipe`, and fd 0-2 and O_PATH are refused by UX-2059's rule. A refused pair takes UX-2011's path
           (-2,-2, every argv -j dropped, BGA_POOL_ABOVE). With no helper and no /proc the pair is refused, and
           make runs at -j1 (main joined it unchecked).
Rejected:  - A type check in shell: `[ -p /dev/fd/N ]` needs /proc.
           - Strip the pair and exec: MAKEFLAGS carries -j8 (UX-1859's attack input).
           - Check only in the relay: the no -j, -j1, bare -j and no-helper paths never reach it.
Files:     tools/jobserver/client/wrappers/_common.sh (bga_run_make's trust test, bga_noproc_pair comment 1332-1333);
             docs/design/jobserver-protocol.md (31: "trusted" -> "checked by `bga-token check`");
             tests/unit/test_a_descriptor_the_trust_rule_refuses_is_never_a_pool.py
Size:      45
Guard:     the file above:
           - noproc, fd 700 a regular file of 50 '+', an empty file, /dev/null, a socket; inner 4.2.1, 4.3 and
             4.4.1; `+` and plain; -j8, no -j and a bare -j: peak <= 4, rc 0, 36/36 (main 36);
           - the O_RDWR FIFO at 700: peak <= 4, rc 0, as on main.
Mutation:  put back `[ -z "$bga_np" ] &&`: the regular-file cell reads 36.
Class:     product
Invariant: lose-not-mint: no byte of a descriptor the rule refuses is read as a token. The walk is UX-2011's draw.
Proof:     "is fd N a pool?" -> fstat(N) and its file status flags, read in `bga-token check`, the wrapper's child,
           which inherits the same description. Type and access mode are fixed at open, only the wrapper changes its
           fd table, and nothing runs between the check and make's exec.
Split:     track W, after UX-2011. Without 2011's path, a refused noproc pair execs make untouched, -j8 included.
Question:  none
```

## Out of Scope

A pipe of the wrong direction, `UX-2013`.

## Acceptance Test

brk402b's cell on the head reads peak <= 4, rc 0, 3/3. Mutation: drop the type check, and peak reads 36.

## Attacks

Breaker design pass 1 (round 219, base 3ff665c50, prototypes laneE/fix2 and bin/bga-token-fix2):

- **Verdict table.** For every fd class on fd 700, 701 and 0, the shell branch, `bga-token check` and the noproc
  helper path agree, except where the auth names fd 0. **Answer:** see UX-2013 L1 (fd 0-2 refused by every reader).
- **Cost.** 300 wrapped makes with no -j, noproc pair `700,700` with the helper: 3.14-3.42 s, against main's
  3.02-3.16 s, so +0.4-0.9 ms a make for the check's fork and exec. **Answer:** accepted. The cost is paid only with
  no /proc; the /proc branch reads fdinfo without forking (UX-2013).

## Outcome
