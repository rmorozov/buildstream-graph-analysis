# UX-1543: a make's own -j becomes a ceiling inside the pool

**Priority:** High | **Status:** 🔴 Not Started | **Depends on:** `UX-1542`, `UX-1512` | **Found by:** Ruslan's field reports, 2026-12-02 (the round-183 thread) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — not started; the Acceptance Test names the guard to write

## Motivation

`UX-1542` reports a make that leaves the pool with its own `-jN`. Two plain answers are both wrong. Leaving it
oversubscribes the host behind the pool's back. Dropping the `-jN` ignores what the author meant: `-j8` in a
recipe usually says "this part is safe to run at most 8 wide", or caps a step that runs out of memory. A make that
keeps our auth and drops its `-j8` can take the whole pool.

## Decomposition

surfaces: a `make` wrapper in `tools/native_trace/wrappers/`; a relay in `tools/native_trace/token.c`
(`bga-token`); the ledger rows (`docs/design/jobserver-protocol.md`); the `UX-1542` finding
guards: under a pool of P, an element's `make -jN` never runs more than min(N, P) jobs, and the pool's books balance
after a kill
gap: a sub-make with an explicit width under an injected auth
track: judgement, systems (opus, a breaker after it)

## Required Fix

Read `-jN` as a **ceiling inside the pool**, not a pool of its own. A `make` wrapper (on PATH, so `$(MAKE)` in a
recipe reaches it too) finds `-jN` (N > 1) beside an inherited auth. It then runs
`bga-token relay N -- make <argv without -jN>`, with the auth rewritten to the relay's own FIFO. The relay is a
**sub-pool** of N-1 slots backed by the parent pool, with a lookahead of one:

- the child pipe holds at most one idle token; when make takes it (FIONREAD 0), the relay acquires one parent token
  and refills, up to N-1 outstanding;
- a token make returns beyond the lookahead goes straight back to the parent;
- every parent token the relay holds is a ledger row under the element, so a kill is refunded by the existing audit
  (`UX-1512`'s framing).

An idle relay strands at most one token. That bound is the price of a demand signal the jobserver protocol lacks.
`-j1` stays a pin (serial, no relay); a bare `-j` (no number) joins the parent uncapped. `MAKEFLAGS += -jN` in a
Makefile is out of the wrapper's reach: `UX-1542` still reports it.

A hard ceiling can starve a wide make in a wide pool (`-j8` under a pool of 40 with the rest idle). Why `-jN` is
hardcoded decides what widening costs: a memory cap (the memory gate already judges it), a Makefile racy above N
(widening breaks builds), or habit (widening is free). So the width is a policy, not a constant:
`--jobserver-subpool off|ceiling|widen|adaptive`. `ceiling` holds N; `widen` drops `-jN` and joins the parent;
`adaptive` holds N and borrows past it only while the parent has an idle token and the memory gate is green, and
returns borrowed tokens first. **`adaptive` is the default** (Ruslan, 2026-12-02: the jobserver in bst exists to
gain performance, and BuildStream's own `max-jobs` 8 is already careful). The three-arm measurement below still
lands with the row, to show the default costs nothing where `ceiling` would have been right.

Record the decision on the protocol page, Version 4.

## Out of Scope

Makefile-forced widths (reported only, `UX-1542`); load limits (`-l`); a relay for ninja (its wrapper caps already).

## Acceptance Test

A pool of 4 and an element running `make -j8` over 16 one-second jobs: the peak concurrency read from the hook is 4,
never 8, and the element's books close balanced. The same element under `-j2` peaks at 2 with a free pool of 4.
SIGKILL the relay mid-build: the audit refunds every token it held. Mutations: let the relay pre-fill N-1 tokens
(the idle-strand count rises past 1, red); drop the `-jN` without a relay (peak 4 under `-j2`, red).

Three arms, `ceiling`, `widen`, `adaptive`, on an example whose sub-make runs `-j4` over work wide enough for 16, on
the 4-core runner and a 16-core host, read by peak width, cores busy, memory peak and OOM count (never the wall
alone): `adaptive` reaches `widen`'s peak when the pool is idle and `ceiling`'s when it is full. Mutation:
`adaptive` borrows with the memory gate red (red).

## Outcome
