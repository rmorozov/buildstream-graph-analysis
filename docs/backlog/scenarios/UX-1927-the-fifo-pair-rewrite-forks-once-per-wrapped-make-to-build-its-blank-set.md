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

```text
Route:     `bga_blanks` makes the blank set once per process: bga_ws as today, then bga_bl=${bga_ws%???} (space, tab,
           newline). bga_make_ws, bga_fifo_pair and bga_noproc_pair call it. bga_fifo_pair first returns on
           `case ${MAKEFLAGS:-} in *--jobserver-auth=fifo:*)`: nothing is built and nothing forks without a fifo auth.
Rejected:  a literal tab and newline in the source (no fork at all, but an invisible byte that editors and formatters
           rewrite); a second cached variable beside bga_ws (two blank sets that can disagree).
Files:     tools/jobserver/client/wrappers/_common.sh (bga_make_ws 1257-1262, bga_fifo_pair 1295-1298,
             bga_noproc_pair 1336); tests/unit/test_a_wrapped_make_forks_once_for_its_blank_set.py (new)
Size:      30
Guard:     the new file. Count clone, clone3, fork and vfork from the wrapper's pid before make's execve, for one
           wrapped `make -j4` on dash and bash. With MAKEFLAGS empty: 5 (main 6). With a fifo auth on 4.3 and 4.4.1:
           no more than main (9 and 7). With MAKEFLAGS unset: rc 0 and every job run (main: rc 2 on dash, rc 1 on
           bash, "MAKEFLAGS: parameter not set"). No working strace skips the file, as
           test_gold_is_pinned_without_a_threads_value.py does.
Mutation:  restore `bga_bl="$(printf ' \t\nx')"` above the fifo check: 6 clones, red. Move `bga_m=" $MAKEFLAGS"`
           back above the check: the unset cell gives rc 2, red.
Class:     optimization: one clone fewer per wrapped make with no fifo auth, 6 -> 5 (dash and bash, measured
           on 59e80833e).
Invariant: none. This is one shell process's own state, shared with nothing.
Proof:     none
Split:     one track. It runs first in the wrapper track W, because UX-2011..2013 edit the same functions.
Question:  none
```

## Out of Scope

Other forks in the wrapper.

## Acceptance Test

`strace -f -e trace=clone,fork,vfork` over one wrapped `make -j4` under dash, no fifo auth: the count falls by one
against `a9a73860`, and with a fifo auth it does not rise. Mutation: restore the `$(printf ...)` line, and the count
guard reds.

## Outcome
