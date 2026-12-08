# UX-1927: the fifo-pair rewrite forks once per wrapped make to build its blank set

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the steward's breaker brk398b on #398 `33722626` (2026-12-06, L1); filed 2026-12-08 from the backlog overview | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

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

## Out of Scope

Other forks in the wrapper.

## Acceptance Test

`strace -f -e trace=clone,fork,vfork` over one wrapped `make -j4` under dash, no fifo auth: the count falls by one
against `a9a73860`, and with a fifo auth it does not rise. Mutation: restore the `$(printf ...)` line, and the count
guard reds.

## Outcome
