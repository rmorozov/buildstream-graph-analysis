# UX-3766: a make that passes alone fails, or keeps our descriptor, at the edges of the gate

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 325, joining Lows of one cause by the owner's rule of 2026-12-26 (`UX-3751`) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Lows:** `make-client` · stops, `make-client` · slow

**Guard:** none — open, no guard named yet

## Motivation

The wrapper and the gate need one process, some descriptors and a make started as `make`. Where a step has none to spare, or starts its make through a loader, it fails with 2 where plain make ends with 0. On make 4.2.1 and 4.3 a recipe's child also inherits descriptors of the pool, so that a stranger could read tokens.

The lines that wait with it: `dev_lows.py --group make-client stops`, `dev_lows.py --group make-client slow`.

## Joined

Closed into this row in round 325; each file keeps its case and its reading.

- [`UX-2048`](UX-2048-make-421-parses-the-auth-after-reading-its-makefiles-so-shell-children-inherit-fd-900.md) make 4.2.1 parses the auth after reading its makefiles, so `$(shell)` children inherit fd 900. *The same fault as UX-2055.*
- [`UX-2051`](UX-2051-the-probe-hand-off-leaves-residue-a-path-race-an-unreachable-unsetenv-an-unguarded-re-raise-a-silent-nofile-12.md) the probe hand-off leaves residue: a path race, an unreachable unsetenv, an unguarded re-raise, a silent nofile-12 loss. *Still so by the text or the code: probe hand-off residue, seven small items.*
- [`UX-2055`](UX-2055-a-make-4-2-1s-shell-child-holds-the-gates-pair-as-it-holds-makes-own-pipe.md) a make 4.2.1's `$(shell)` child holds the gate's pair, as it holds make's own pipe. *Seen again: 4.2.1 parses auth late; its shell function inherits fd 900.*
- [`UX-2056`](UX-2056-make-makeflags-j2-on-a-4-2-1s-argv-makes-its-sub-make-a-j2-master-whose-plain-lines-hold-900.md) `make MAKEFLAGS=-j2` on a 4.2.1's argv makes its sub-make a -j2 master whose plain lines hold 900. *Seen again: argv MAKEFLAGS width makes 4.2.1 sub-make keep the pair.*
- [`UX-2057`](UX-2057-on-4-2-and-4-3-the-relays-fifo-proc-self-fd-700-source-reaches-plain-lines-unnamed-after-the-rewrite.md) on 4.2 and 4.3 the relay's `fifo:/proc/self/fd/700` source reaches plain lines unnamed after the rewrite. *Seen again: the pair rewrite leaves the named procfd source unmarked.*
- [`UX-2058`](UX-2058-bga-token-relay-n-hands-its-child-make-the-top-makes-own-pipe-unnamed.md) `bga-token relay N --` hands its child make the top make's own pipe, unnamed. *Seen again: relay passes the parent make's inheritable pipe to its child.*
- [`UX-3660`](UX-3660-a-make-by-path-the-gate-cannot-reach-stops-or-runs-past-the-pool.md) a make by absolute path the gate cannot reach stops, or runs past the pool. *Filed after 2026-12-13, not run again.*
- [`UX-3664`](UX-3664-the-gate-misreads-a-make-started-in-a-way-nobody-starts-one.md) the gate misreads a make started in a way nobody starts one. *Filed after 2026-12-13, not run again.*

## Decomposition

surfaces: `tools/jobserver/client/jsgate.c`, `token.c`, `wrappers/make`
inputs: each joined row's case and each line of the group
track: judgement: one cause, so one design first; a case that turns out to have another cause leaves the row

## Required Fix

Where the gate or the wrapper cannot work, the make runs as with no capture and the ledger says so. No child of a recipe holds a pool descriptor that make did not give it.

## Out of Scope

A case that only a contrived program meets: it ends as dropped with that reason (`dev_lows.py --end`).

## Acceptance Test

Each joined case and each line of the group ends as plain make does; a `$(shell)` child and a plain line name no pool descriptor on 4.2.1, 4.3 and 4.4.1. Mutation: the descriptor opened before the makefile is read.
