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

```text
Route:     The noproc pair is checked like any other pair: bga_run_make drops `[ -z "$bga_np" ] &&` from its trust test.
           `N,N` goes through bga_trusted, whose no-/dev/fd branch already asks `bga-token check`, and fstat calls a
           regular file `not a pipe`. A refused pair takes UX-2011's path (-2,-2, every -j dropped). With no helper and
           no /proc the pair is refused and make runs at -j1 (main joined it unchecked).
Rejected:  - A type check in shell: `[ -p /dev/fd/N ]` needs /proc.
           - Strip the pair and exec: MAKEFLAGS carries -j8 (UX-1859's attack input).
           - Check in the relay alone: the paths with no -j, -j1, a bare -j or no helper exec make without the relay.
Files:     tools/jobserver/client/wrappers/_common.sh (bga_run_make's trust test, bga_noproc_pair comment 1332-1333);
             docs/design/jobserver-protocol.md (31: "trusted" -> "checked by `bga-token check`");
             tests/unit/test_a_descriptor_the_trust_rule_refuses_is_never_a_pool.py
Size:      45
Guard:     the file above, with noproc and fd 700 a regular file holding 50 '+', an empty file, /dev/null, a socket;
           inner 4.2.1/4.3/4.4.1, `+` and plain; -j8, no -j and a bare -j. Each reads peak <= 4, rc 0, 36/36 (main 36).
           The O_RDWR FIFO at 700: peak <= 4, rc 0, as on main.
Mutation:  put back `[ -z "$bga_np" ] &&`: the regular-file cell reads 36.
Class:     product
Invariant: lose-not-mint: no byte read from a descriptor the rule refuses counts as a token. The walk is UX-2011's draw.
Proof:     "is fd N a pool?" -> fstat(N) and its O_ACCMODE, read in `bga-token check`. That is the wrapper's child, and
           it inherits the same description. Type and access mode are fixed at open. Only the wrapper changes its fd
           table, and nothing runs between the check and make's exec.
Split:     track W, after UX-2011. Without 2011's path, a refused noproc pair execs make untouched, -j8 included.
Question:  none
```

## Out of Scope

A pipe of the wrong direction, `UX-2013`.

## Acceptance Test

brk402b's cell on the head reads peak <= 4, rc 0, 3/3. Mutation: drop the type check, and peak reads 36.

## Outcome
