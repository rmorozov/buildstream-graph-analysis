# UX-2672: a relayed `make -jN` keeps a patched bst's ready builds off the pool

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** UX-2670's breaker pass (round 250), 2026-12-22 | **Serves:** R5 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

A recipe's own `make -jN` that the gate cannot prove is relayed: a finished job's token returns to the relay's pipe and
the next job takes it there, so it never rests in the vault while the make has work. Beside a plain make, bst's ready
builds win a token in 0.02-0.61 s. Beside a relay of 16 over a full pool of 16 slots, jobs of 0.3 s:

```text
main 64df99f03   16 builds ready, one running: the first starts at 21.0 and 21.9 s
UX-2670          18.88 and 25.84 s; the fourth had not started at 30 s
```

A long wide element with its own `-jN` then holds every other chain at one build until it ends.

## Decomposition

surfaces: `tools/jobserver/client/token.c` (the relay), `tools/jobserver/bst_scheduler.py`,
`docs/design/jobserver-protocol.md`
guards: a relayed make over a full pool beside ready builds, and beside a second make
gap: a relay gives tokens home only when its make has nothing to start
track: one, systems, with a design first

## Required Fix

A relay's borrowed tokens pass through the vault often enough that another waiter can win one, without costing the
relayed make its width when nobody waits.

**Invariant:** the relay's own books (`UX-1910`), unchanged.

## Decision

```text
Route:     the relay offers. With the vault empty it waits in its tick on make's pool as a client would (poll, one read);
             a copy it wins goes home behind its `release` row and rests in the vault for one tick (10 ms) before the
             relay may take it back. Taken by then: the next offer in 1 s / (held + 1), so a relay that holds more gives
             more often. Still there, nobody waits: the pause doubles, to 1 s at most. After a take no offer for two
             ticks, so make gets the token first. A relay short of a token waits on the vault in the same poll, not on a
             10 ms look, so it wins one back as a make does. A refused `release` row under an audit puts the copy back in
             make's pool, the token still held and its row open, and the next offer waits 1 s.
             `relay N` and `relay --attach` share the step, so both offer: a make the gate feeds starves the pool the
             same way (measured below), and the filing's Out of Scope was wrong about it.
Rejected:  - Offer only when somebody says it waits. bst could say so; a second make, ninja or gcc cannot.
           - Give the token of every job home. The relay's round trip on each job, and rows per job.
           - One fixed pause: two relays then random-walk to 15 and 0. 1 s / (held + 1) settled near half and half.
           - Pin the relay to make's CPU while it offers. On sleeping jobs the race is won sooner (each build in 0.8 s
             against 1.7 s at most), on jobs that compute there is no difference; an affinity to undo is not worth it.
           - Two pipes, so that returned tokens pass through the relay. make 4.4's `fifo:` is one path for both.
Files:     tools/jobserver/client/token.c, docs/design/jobserver-protocol.md, tests/token_fault.py
Size:      about 70 added, 10 removed, tests aside
Guard:     tests/unit/test_a_relay_offers_its_tokens_to_who_waits.py; relay_walk's sites (tests/token_fault.py)
Mutation:  no offer; the offer retaken in the same tick; no pause after a take; a constant pause; a refused row that
             still drops the copy; the attach loop without offers. Each must redden one named case
Class:     product
Invariant: UX-1910's: copies in make's pool <= tokens held by open `acquire` rows, after every step
Proof:     whose is the copy won from make's pool: the relay's, by the pipe's read; make's children cannot hold it too.
           the order is copy out, release row, byte home: a death between any two leaves copies < held (lose, never mint).
           does anyone wait: only an offer answers it, by the vault's count one tick later. Wrong either way it costs a
             pause, never a token.
           can the relay spin: poll wakes on a byte another client then reads, at most once per token moved; after a
             refused `acquire` it stops watching the vault for a tick.
           can it end with nothing: held 0 leaves make its own slot, and it waits on the vault as any make does.
Split:     one track, before UX-2391's jsgate.c edits
```

## Out of Scope

A make the gate feeds (`UX-1859`).

## Acceptance Test

The case above: each build under `UX-2670`'s floor starts within 2 s; with no build ready the relay's width does not
fall; mutation: the relay keeps its tokens as today and the case reds (container).
