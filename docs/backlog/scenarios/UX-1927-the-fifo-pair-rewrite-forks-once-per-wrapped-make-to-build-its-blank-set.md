# UX-1927: the fifo-pair rewrite forks once per wrapped make to build its blank set

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the steward's breaker brk398b on #398 `33722626` (2026-12-06, L1); filed 2026-12-08 from the backlog overview | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

`bga_fifo_pair` (`tools/jobserver/client/wrappers/_common.sh:1298` on `a9a73860`) runs
`bga_bl="$(printf ' \t\nx')"` before its `--jobserver-auth=fifo:` check, so every wrapped make pays one command
substitution, a fork under dash, even when no fifo auth is present: 11 clones against 10 per wrapped make on dash
(brk398b). `bga_noproc_pair` (`:1336`) repeats the same line. `bga_make_ws` already builds the blank set once per
process (`bga_ws`, `:1260`) because a fork per word made the scan quadratic (round 198).

## Decomposition

surfaces: `bga_fifo_pair`, `bga_noproc_pair` (`_common.sh`)
guards: the clone count of one wrapped make with and without a fifo auth, dash and bash
gap: the blank set is made per call, not per process
track: bounded

## Required Fix

Both functions reuse a blank set made once per process, as `bga_make_ws` does, and `bga_fifo_pair` builds nothing
before its fifo check.

## Decision

Revised after breaker passes 1-3 (H2; L2 in pass 2; two Lows in pass 3). Prototype: laneE/fix6.

```text
Route:     Three mechanisms in the wrapper's prologue:
           - `: "${MAKEFLAGS:=}"` at bga_run_make's top, after BGA_MAKE_DEPTH. No later `$MAKEFLAGS` can stop
             the wrapper under `set -u`, and the variable is not exported.
           - `bga_blanks` makes the blank set once per process (bga_ws, then bga_bl=${bga_ws%???}). bga_fifo_pair
             returns before building anything when there is no `--jobserver-auth=fifo:` word.
           - `bga_mf_split` sets bga_hd and bga_tl from " $MAKEFLAGS", under `local LC_ALL=C` (bash matches
             bytes, not characters). With no blank-delimited `--` it computes no tail. With one, it strips the head
             words off in turn, then sets bga_tl to ` --` and the rest after the separator, byte for byte. A single
             `${m#"$hd"}` is quadratic in the head: on main's fifo->pair path, 4000 head words cost 1.4 s on dash
             and 3.4 s on bash. bga_fifo_pair and bga_noproc_pair (bga_auth_word after UX-2012) call it, and their
             word loops append through bga_buf_* (UX-1668).
Rejected:  - `${MAKEFLAGS:-}` at each site: H2 is that site list going stale.
           - A literal tab in the source.
           - A second cached blank set.
           - `${m#*[$bl]--[$bl]}` for the tail: 13.0 s on dash and 20.7 s on bash at 4000 words, measured.
           - Keeping the original blank before `--`: a tab there becomes a space, which make reads the same.
Files:     tools/jobserver/client/wrappers/_common.sh (bga_run_make's top, bga_make_ws 1257-1262, bga_fifo_pair
             1295-1331, bga_noproc_pair 1334-1351, bga_mf_split new);
             tests/unit/test_a_wrapped_make_forks_once_for_its_blank_set.py (new);
             tests/unit/test_a_wrapper_reads_its_args_in_linear_time.py (the MAKEFLAGS head)
Size:      55
Guard:     - Clone, clone3, fork and vfork from the wrapper's pid before make's execve, one wrapped `make -j4`, dash
             and bash: 5 with MAKEFLAGS empty (main 6). With a fifo auth: 9 on 4.3 and 7 on 4.4.1, as main.
           - MAKEFLAGS unset, with -j8 and with no -j: rc 0 on dash and bash (main: rc 2 and rc 1).
           - Linear time: a fifo auth on 4.3 after 1000 and 4000 head words, 3 runs averaged. The CPU ratio is
             <= 8 without `--` (fix6: 2.8 dash, 2.8 bash; main: 12.5, 13.0) and <= 8 with ` -- V=x\ y`, on the
             fifo and the refused path (fix6: 4.4 and 4.6 dash, 6.6 and 6.8 bash; fix5 bash 11.1 and 11.6). No
             working strace skips the count.
           - The split against main's formula, 21 MAKEFLAGS values x dash and bash: the same head and tail, except a
             tab before `--` (40 of 42).
Mutation:  - Restore the `$(printf ' \t\nx')` line: 6 clones.
           - Remove the `:=` line: the unset cells give rc 2 and rc 1.
           - Restore `bga_tl=${bga_m#"$bga_hd"}`: ratio 12.8.
           - Drop `local LC_ALL=C`: the bash ratio with `--` reads 11.1 (fix5).
Class:     optimization: one fork per wrapped make with no fifo auth (6 -> 5); the fifo->pair path at 4000 head words
           drops from 1.43 to 0.03 s on dash and from 3.41 to 0.07 s on bash.
Invariant: none; one process's own state.
Proof:     none
Split:     the first commit of track W. With the crash gone, `env -u MAKEFLAGS make -jN` below a pool runs at its own N,
           as `MAKEFLAGS= make -jN` does on main and as plain make does. That is UX-2062's residual, named there.
Question:  none
```

## Out of Scope

Other forks in the wrapper.

## Acceptance Test

`strace -f -e trace=clone,fork,vfork` over one wrapped `make -j4` under dash, no fifo auth: the count falls by one
against `a9a73860`, and with a fifo auth it does not rise. Mutation: restore the `$(printf ...)` line, and the count
guard reds.

## Attacks

Breaker design pass 1 (round 219, base 3ff665c50, laneE/fix2; breakE/NOTES.txt):

- **H2 · High.** `env -u MAKEFLAGS BGA_POOL_REFUSED=1 make -j8` gives rc 2 on dash and rc 1 on bash: bga_auth_word
  read `$MAKEFLAGS` under `set -u`. **Answer:** `: "${MAKEFLAGS:=}"` at bga_run_make's top. Pass 2 measured rc 0 on
  both shells (fix3, fix4); fix5 gives rc 0 with no marker, with -j8 and with no -j.

Breaker design pass 2 (base 3ed646bee, breakE/p2/fix4; breakE/NOTES2.txt):

- **L2 · Low.** The quadratic cost was `bga_tl=${bga_m#"$bga_hd"}`, not the split loop: 3.43 s on dash and 6.99 s on
  bash alone at 4000 words. **Answer:** bga_mf_split. With no `--` no tail is computed; with one, the head's words
  are stripped in turn. At 4000 words fix5 takes 0.03-0.14 s on dash and 0.07-0.62 s on bash, against main's
  fifo->pair path at 1.4 and 3.4 s. Residual: with variables after `--` the cost grows faster than linear (ratio 9.9
  on bash), because each strip copies the rest.

Breaker design pass 3 (base 791b852ab, laneE/fix5; breakE/NOTES3.txt):

- **Low.** ` -- V=x\ y` after 4000 head words: 0.19 s on dash and 1.79 s on bash, against main's 0.05 and 0.17.
  **Answer:** `local LC_ALL=C` in bga_mf_split. At 4000 words the bash split alone goes from 0.73 to 0.22 s, and the
  whole wrapper from 0.80 to 0.28 s on the refused path (UX-2012's Attacks carry the table).
- **Low.** With more than one blank before `--`, the tail kept the extras (`  -- X=1`). make reads it the same.
  **Answer:** the tail is now ` --` plus the rest after the separator, which matches main's formula on 40 of 42
  cells; the 2 that differ have a tab before `--`.
- **Forks and unset.** fix6 = fix5: 10 clones with MAKEFLAGS empty (main 11, make's own included), 14 with a fifo
  auth, as main. MAKEFLAGS unset gives rc 0 on dash and bash, -j8 peak 8 and no -j peak 1; main dies before make.

## Outcome
