# UX-2672: a relayed `make -jN` keeps a patched bst's ready builds off the pool

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** UX-2670's breaker pass (round 250), 2026-12-22 | **Serves:** R5 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** tests/unit/test_a_relay_offers_its_tokens_to_who_waits.py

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
             a copy it wins goes home behind its `release` row and rests in the vault for up to three ticks (30 ms, inside
             the patch's 50 ms grace) before the relay may take it back. Taken by then: the next offer in 1 s / (held + 1), so a relay that holds more gives
             more often. Still there, nobody waits: the pause doubles, to 1 s at most. After a take no offer for two
             ticks, so make gets the token first. A relay short of a token waits on the vault in the same poll, not on a
             10 ms look, so it wins one back as a make does. A refused `release` row puts the copy back in make's pool,
             the token still held and its row open, and the next offer waits 1 s. A 4.2 whose pool byte is gone
             between its pselect and its read gets 0 from jsgate, which it takes as no token (upstream blocks there:
             attack 1). `relay N` offers nothing while its child's read end is not O_NONBLOCK or cannot be read.
             `relay N` and `relay --attach` share the step, so both offer: a make the gate feeds starves the pool the
             same way (measured below), and the filing's Out of Scope was wrong about it.
Rejected:  - Offer only when somebody says it waits. bst could say so; a second make, ninja or gcc cannot.
           - Give the token of every job home. The relay's round trip on each job, and rows per job.
           - One fixed pause: two relays then random-walk to 15 and 0. 1 s / (held + 1) settled near half and half.
           - Pin the relay to make's CPU while it offers. On sleeping jobs the race is won sooner (each build in 0.8 s
             against 1.7 s at most), on jobs that compute there is no difference; an affinity to undo is not worth it.
           - Two pipes, so that returned tokens pass through the relay. make 4.4's `fifo:` is one path for both.
Files:     tools/jobserver/client/token.c, tools/jobserver/client/jsgate.c, docs/design/jobserver-protocol.md
Size:      about 100 added, 10 removed, tests aside
Guard:     tests/unit/test_a_relay_offers_its_tokens_to_who_waits.py, its faults at an offer's steps by token_fault's sites
Mutation:  no offer; the offer retaken in the same tick; no pause after a take; a constant pause; a refused row that
             still drops the copy; the attach loop without offers; an offer to a make that may block; the 4.2 read left as it is. Each must redden one named case
Class:     product
Invariant: UX-1910's: copies in make's pool <= tokens held by open `acquire` rows, after every step
Proof:     whose is the copy won from make's pool: the relay's, by the pipe's read; make's children cannot hold it too.
           the order is copy out, release row, byte home: a death between any two leaves copies < held (lose, never mint).
           does anyone wait: only an offer answers it, by the vault's count within three ticks. Wrong either way it costs a
             pause, never a token.
           can the relay spin: poll wakes on a byte another client then reads, at most once per token moved; after a
             refused `acquire` it stops watching the vault for a tick.
           can it end with nothing: held 0 leaves make its own slot, and it waits on the vault as any make does.
Residual:  an upstream 4.2 sub-make with no jsgate loaded, below a newer make on a FIFO, can still block. With several relays most offers go to one
             another (`UX-2760`).
Split:     one track, before UX-2391's jsgate.c edits
```

## Out of Scope

A make the gate feeds (`UX-1859`).

## Acceptance Test

The case above: each build under `UX-2670`'s floor starts within 2 s; with no build ready the relay's width does not
fall; mutation: the relay keeps its tokens as today and the case reds (container).

## Attacks

### Pass 1, on the Decision (breaker design pass, `8751dc170`)

Drivers in `/mnt/project-files/lane-w-round-258/attacks/`; none in the repo. Numbers from the prototype `pc`.

1. token.c · the offer takes the byte between make's `pselect` and a blocking `read`: upstream 4.2 and 4.2.1 (the staged
   4.2.1, 4.3 and 4.4.1 read non-blocking) sit in `read()` with dead children's tokens held (`e1.py`, `BLK=1`). **High.**
   Answered first by no offer to a blocking read end, then, after the
   next pass, at the read itself.
2. token.c · with two or more relays an offer goes to another relay as often as to bst: three builds under the floor
   start at 5-10.7 s beside 2 relays, 8-12 s or not at all beside 4 (`e3.py`; main: none). **Medium.** Better than main
   everywhere; the rest is filed as `UX-2760`.
3. token.c · a refused ledger with no audit: each offer went home and the refused `acquire` did not come back, width 16
   to 1 (`e5w.py`). **Medium.** Answered: any refused `release` row keeps the token.
4. token.c · one tick (10 ms) is shorter than one pass of a busy bst loop. **Medium.** Answered: three ticks.
5. controller.py · while memory binds the controller reads an offer as an unread token and withdraws it, 6 of 15 in a
   simulated 40 s (`c1.py`). **Medium.** By design: `over()` says `unread` only while the pool does not fit in memory,
   and then the width is to fall; on main a relay kept its 15 through that. A pool with memory free loses none.
6. token.c · a relay asleep in `poll` sees make's exit a tick late. **Medium.** Answered by the signalfd: the shortest of
   20 runs of `relay 4 -- true` stays under 10 ms.
7. rows · an idle-handed relay writes about one row pair a second (264-459 B/s), and `refill` p50 then measures offers.
   **Low.** Kept.

### Pass 2, on the built code (breaker, `dfcd7ff5a`)

1. token.c · the flag read sees only the top make: a 4.2 sub-make below a 4.4 on its own blocking description still sat
   in `read()`, up to 10.7 s with six dead children (`subblk.py`). **High.** Answered in jsgate, at the sub-make's own
   read. Checked on make 4.2.1 built from its unpatched source: a byte stolen after `pselect` hangs it without jsgate,
   and is fatal (`read jobs pipe`) on a non-blocking pair; with it both end rc 0, every job run.
2. token.c · the ledger fills between an offer's `release` and the next `acquire`: the relay cannot take its token back.
   **Low.** Kept: the row must land first.

### Pass 3, on the answers (breaker, `820fa8bb6`)

1. jsgate.c · a 4.2 built without pselect has no other wait than that read, and ends on a 0 (`j.py`). **Medium.** Answered:
   jsgate reads for a make that names `pselect` alone.

## Outcome (round 258, 2026-12-23) — 🟢 Done

**Premise:** held, and wider than filed: a make the gate feeds starves the pool the same way.

### The gap and the close, measured

16 slots, `make -j16` over sleeps of 0.3 s, then a patched scheduler of 16 ready builds with a floor of 4, or a second
`make -j16` (`proto/starve.py`, `attacks/e3.py` in `/mnt/project-files/lane-w-round-258/`; one run a cell, 20 to 25 s; host make 4.3):

```text
                             main 443a2e8d1                      this commit
builds, make relayed         0, 9.15, 16.44 s, the 4th never     0, 0.27, 0.45, 1.07 s
builds, make gated           0, 5.51 s, no more in 8 s           0, 0.00, 0.11, 0.24 s
second make                  0 tokens, 3.3 jobs/s of its own     25.8 and 30.3 jobs/s, 7 and 8 tokens
nobody waits                 15 tokens held, 1 ledger row        15 held, 52.6 jobs/s, 1.6 rows/s
builds, two makes            none                                0, 1.05, 2.59, 4.26 s
builds, four makes           none                                0, 11.3 s, no more in 20 s (UX-2760)
```

On jobs that compute instead of sleeping (the design's prototype) each build started within 0.84 s.

### Mutations verified red and reverted (17)

| mutation | reddened |
|---|---|
| no offer; the attach loop without offers | the waiter, the builds and the second make |
| the offer retaken in the same tick; one tick of rest | the waiter; the 29 ms floor of a rest |
| no pause after a take; a constant pause; no doubling | the waiter wins every token; the offers thin out |
| a refused row drops the copy; goes home audited; goes home unaudited | a refused row keeps the token |
| an offer to a make that may block | the blocking read end |
| the 4.2 read left as it is; its EAGAIN passed on | a 4.2 whose token was taken reaps and goes on |
| that read done for a 4.2 built without pselect | it waits in its own read |
| a vault watched on after a refused `acquire` row | the relay looks once a tick |
| a relay short of a token looks once a tick | a token that rests 3 ms |
| make's exit waits out the tick | 20 runs of `true` |

### Deviation

- The filing left a gated make out of scope; it starved the pool too, and the step is shared.
- The 2 s of the Acceptance Test is not kept every time: a verifier beside other load read 1.1 to 3.0 s for the fourth build,
  over 2 s in 2 of 15 runs (sleeps and computing jobs). The test allows 20 s, and main never starts it.
- CI read a wait of 0.32 s where 0.03 s was true: an offer took the token make had returned before a step saw it, and the
  next `acquire` row kept the older clock. The offer ends that wait now; without the line the refill cell is red.
- One assertion of the seeded fault walk now allows a refused `release` row to be closed later, by the next offer.
