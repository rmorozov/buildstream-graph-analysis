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

Revised after the breaker's design pass 1 (High H2 below).

```text
Route:     Two mechanisms, one per defect:
           - bga_run_make starts with `: "${MAKEFLAGS:=}"`, placed after BGA_MAKE_DEPTH and before anything reads
             MAKEFLAGS. No later `$MAKEFLAGS` can stop the wrapper under `set -u`, whichever function reads it, so
             no `:-` is needed at each site. The variable is not exported, so make's environment is unchanged.
           - `bga_blanks` makes the blank set once per process: bga_ws as today, then bga_bl=${bga_ws%???}.
             bga_make_ws, bga_fifo_pair and bga_auth_word (UX-2011) call it. bga_fifo_pair first returns on
             `case $MAKEFLAGS in *--jobserver-auth=fifo:*)`, so nothing is built or forked without a fifo auth.
Rejected:  `${MAKEFLAGS:-}` at each site: H2 is that site list going stale (bga_auth_word). A literal tab and newline
           in the source: editors and formatters rewrite them. A second cached set beside bga_ws: two sets can
           disagree.
Files:     tools/jobserver/client/wrappers/_common.sh (bga_run_make's top, bga_make_ws 1257-1262, bga_fifo_pair
             1295-1298); tests/unit/test_a_wrapped_make_forks_once_for_its_blank_set.py (new)
Size:      30
Guard:     the new file:
           - Count clone, clone3, fork and vfork from the wrapper's pid before make's execve, for one wrapped
             `make -j4` on dash and bash. With MAKEFLAGS empty: 5 (main 6). With a fifo auth on 4.3 and 4.4.1: no
             more than main (9 and 7).
           - MAKEFLAGS unset, with and without BGA_POOL_ABOVE=1, and with -j8 and with no -j: rc 0 and every job run.
             Main gives rc 2 on dash and rc 1 on bash. The fix2 prototype with the variable set, which is H2, does the
             same.
           - With no working strace the count is skipped, as test_gold_is_pinned_without_a_threads_value.py does.
Mutation:  restore the `$(printf ' \t\nx')` line above the fifo check: 6 clones. Remove the `:=` line: the unset cells
           give rc 2 on dash and rc 1 on bash.
Class:     optimization: one fork fewer per wrapped make with no fifo auth, 6 -> 5 (dash and bash, measured
           on 59e80833e).
Invariant: none. This is one shell process's own state.
Proof:     none
Split:     the first commit of track W. With the crash gone, `env -u MAKEFLAGS make -j8` below a pool mints (peak 24)
           until UX-2062 lands, so track W merges as one PR with UX-2062.
Question:  none
```

## Out of Scope

Other forks in the wrapper.

## Acceptance Test

`strace -f -e trace=clone,fork,vfork` over one wrapped `make -j4` under dash, no fifo auth: the count falls by one
against `a9a73860`, and with a fifo auth it does not rise. Mutation: restore the `$(printf ...)` line, and the count
guard reds.

## Attacks

Breaker design pass 1 (round 219, base 3ff665c50, prototype laneE/fix2; notes breakE/NOTES.txt):

- **H2 · High.** `env -u MAKEFLAGS BGA_POOL_REFUSED=1 make -j8` gives rc 2 on dash ("1355: MAKEFLAGS: parameter not
  set") and rc 1 on bash ("unbound variable"). bga_auth_word's `bga_m=" $MAKEFLAGS"` runs on the new no-auth
  route, and this row's guard never set the variable. **Answer:** `: "${MAKEFLAGS:=}"` at bga_run_make's top makes
  every later reference safe, and the guard now covers the unset cells with the variable. The prototype (laneE/fix3)
  gives rc 0 on dash and bash.
- **P1 · pre-existing High, outside this row.** After this row, `env -u MAKEFLAGS` below a trusted pool goes from
  main's rc 2 to a mint at peak 24. **Answer:** UX-2062. Track W merges this row and UX-2062 in one PR.

## Outcome
