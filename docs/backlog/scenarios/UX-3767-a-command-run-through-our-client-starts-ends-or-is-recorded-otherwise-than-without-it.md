# UX-3767: a command run through our client starts, ends or is recorded otherwise than without it

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 325, joining Lows of one cause by the owner's rule of 2026-12-26 (`UX-3751`) | **Serves:** R1, R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Lows:** `make-client` · message, `make-client` · lost-data, `make-client` · wrong-figure

**Guard:** none — open, no guard named yet

## Motivation

`bga-token`, `jobserver_pool.py` and the wrappers stand between a step and its tool. The tool's signals, its end and its records then differ: a signal reads as an exit code, our own `ld.lld --help` probe counts as a work process in any build with lld, a linker that leaves by `_exit` keeps no status.

The lines that wait with it: `dev_lows.py --group make-client message`, `dev_lows.py --group make-client lost-data`, `dev_lows.py --group make-client wrong-figure`.

## Joined

Closed into this row in round 325; each file keeps its case and its reading.

- [`UX-1950`](UX-1950-a-signal-after-bga-token-s-own-end-on-a-failed-exec-writes-exit-127-where-the-kernel-says-signal.md) a signal after bga-token's own END on a failed exec writes exit=127 where the kernel says signal. *Seen again: failed-exec paths write self END with signals unblocked.*
- [`UX-1951`](UX-1951-a-wrapper-s-zero-second-help-probe-now-counts-as-a-work-process.md) a wrapper's zero-second --help probe now counts as a work process. *Seen again: closed zero-second probe counted as a work process.*
- [`UX-1952`](UX-1952-a-wrapped-lld-that-leaves-by-exit-keeps-no-exit-status.md) a wrapped lld that leaves by _exit keeps no exit status. *Seen again: own END closes record, later reap status dropped.*
- [`UX-1955`](UX-1955-run-s-own-end-calls-getppid-so-a-filter-that-kills-getppid-sigsys-s-the-token.md) run's own END calls getppid, so a filter that kills getppid SIGSYSes the token. *Seen again: traced token's END syscalls die under a KILL filter.*
- [`UX-1956`](UX-1956-under-a-close-kill-filter-bga-token-dies-before-its-reap-end-where-main-wrote-one.md) under a close KILL filter bga-token dies before its reap END, where main wrote one. *Seen again: traced token's END syscalls die under a KILL filter.*
- [`UX-2049`](UX-2049-the-attach-relays-tail-lines-vanish-after-quiet-stdio-and-should-go-to-the-ledger.md) the attach relay's tail lines vanish after quiet_stdio and should go to the ledger. *Seen again: tail lines go to stderr already redirected to /dev/null.*
- [`UX-3160`](UX-3160-under-our-pool-script-a-command-starts-with-signals-the-real-one-resets.md) under our `jobserver_pool.py` a command starts with signals the real script resets. *Filed after 2026-12-13, not run again.*
- [`UX-3162`](UX-3162-a-tool-ended-by-a-signal-under-bga-token-is-reported-as-an-exit.md) a tool ended by a signal under `bga-token run` is reported as an ordinary exit. *Filed after 2026-12-13, not run again.*

## Decomposition

surfaces: `tools/jobserver/client/token.c`, `wrappers/`, `jobserver_pool.py`; the counts in `tools/bst_native_build_tracer.py`
inputs: each joined row's case and each line of the group
track: judgement: one cause, so one design first; a case that turns out to have another cause leaves the row

## Required Fix

A tool under the client starts with the signals and ends with the wait status that it has without it, and each process is recorded once with its own end.

## Out of Scope

A case that only a contrived program meets: it ends as dropped with that reason (`dev_lows.py --end`).

## Acceptance Test

Each joined case with the client and without: the same wait status, the same signals at the start, one START and one END. `pin.trace` counts one work process. Mutation: `128 + n` for a signal's end.
