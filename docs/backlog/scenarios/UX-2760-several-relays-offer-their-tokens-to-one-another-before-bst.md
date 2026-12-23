# UX-2760: several relays offer their tokens to one another before a ready build gets one

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** UX-2672 | **Found by:** UX-2672's breaker design pass (round 258), 2026-12-23 | **Serves:** R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

A relay offers a token by resting it in the vault, and whoever reads it first has it. A relay short of its width waits
there in the same `poll` as bst, so beside several wide makes most offers go from one to another. 16 slots, `make -j16`
over jobs of 0.3 s, three builds under the patched scheduler's floor waiting (`e3.py`, 20 s each):

```text
1 relay    the third build at 0.11-0.45 s
2 relays   2.6 s
4 relays   not in 20 s, the second at 11.3 s
main 443a2e8d1, any number: none, or one in 9 s
```

## Decomposition

surfaces: `tools/jobserver/client/token.c` (the relay's take), `tools/jobserver/bst_scheduler.py` (who waits),
`docs/design/jobserver-protocol.md`
input classes: 1, 2 and 4 relays; builds under the floor, past it, none waiting; no patched bst at all
gap: nothing tells a relay that a build under the floor waits
track: judgement, systems, with a design first

## Required Fix

A build under the floor wins an offer within about the time it does beside one relay, however many relays share the pool.
One idea to weigh: bst publishes one byte beside the gate file while such a build waits, and a short relay then leaves a
resting token to it.

**Invariant:** the relay's books (`UX-1910`), unchanged; a stale byte costs no make its tokens for good.

## Decision

```text
Route:     bst says when a build waits. The patch opens `<gate>.waits` beside the memory gate's file, one byte, `0` at its
             start: `1` behind each harvest that refused a build under the floor for want of a token, `0` behind the first that
             left none, and when no build runs. The floor is the named one, also while memory binds.
           A relay short of a token, or about to borrow, reads that byte at most every tick. At `1` it neither waits on the
             vault nor takes from it; offers go on. Once it sees a token rest 50 ms (bst dead, stopped or busy) it writes `0`, so
             every relay hears the same, competes, and does not hear the byte for 1 s. A live bst says `1` again at its next
             refusal. After 10 s with no token a relay competes for 1 s too, alone: the byte may be true. A step that wants no token starts both clocks again.
           Only a relay whose rows are booked hears it: a nested relay's parent is a pipe bst never reads.
           The gate's path names the file, so no sandbox variable, shim or tracer change.
Rejected:  - A lock bst holds while a build waits, let go by the kernel at its death. Exact on death, blind to a bst that is
             stopped or busy, so the 50 ms bound is needed anyway, and with it the byte is enough.
           - Each relay judging a stale byte for itself: attack 2, the first one deaf empties the vault for the rest.
           - A time in the file, renewed. A timer on bst's loop for what the bound already gives.
           - Offers made sooner while a build waits. Beside four relays the builds already start as beside one.
           - A second FIFO only bst reads. Tokens in two places for the controller's and the audit's sums.
Files:     tools/jobserver/client/token.c, tools/jobserver/bst_scheduler.py, tools/jobserver/bst_patch.py, docs/design/jobserver-protocol.md
Size:      about 120 added, 10 removed, tests aside
Guard:     tests/unit/test_a_waiting_build_gets_the_relays_offers.py
Mutation:  the byte never told; told at once and not behind the harvest; left up at the last build's end; no 50 ms bound; no
             10 s bound, no 1 s after them, no lowering; the clocks never started again; the borrow or the first take not held
             back; a nested relay that hears it; `1` said on a change only. Each must redden one named case
Class:     product
Invariant: UX-1910's books: nothing here moves a token, it only withholds a read; and with the byte at `1` for ever a
             relay competes for a token at least 1 s in every 11
Proof:     does a build wait: bst alone knows, and says so after each harvest, the only place a refusal happens.
           is the byte true: not asked. A token left 50 ms, or 10 s with none, ends its hold, whether bst died, stopped or is busy.
           whose token is it: the vault's until somebody reads it, as before.
Residual:  a wrapper's own client, ninja or a plain make still reads an offer first if it gets there first. With bst's loop
             busy 100 ms at a time the bound passes and the relays compete again for 1 s.
Split:     one track, with UX-2612
```

## Out of Scope

Shares between makes when no build waits.

## Acceptance Test

Beside four relays the three builds start within 4 s; with no build waiting two relays still settle near half each; a
byte left behind by a dead bst starves no relay.

## Attacks

### Pass 1, on the Decision and its prototype (breaker design pass, `def11b71a`)

Drivers in `/mnt/project-files/lane-f-round-270/attacks/`; none in the repo. No High.

1. token.c · a byte left at `1` beside clients that each hold a token 40 ms: none ever rests, so the 50 ms bound never ran and a
   relay held 0 of 3 for 8 s (`churn.py`). **Medium.** Answered: the 10 s bound (2 s at first, code pass 2).
2. token.c · with a stale byte four relays end uneven, the lowest at 0.0 to 2.2 tokens against 1.9 to 3.0 (`fair_width.py`).
   **Medium.** Answered: the relay that finds it stale lowers it for all.
3. token.c · a borrower asks the byte only while a token is there, so the second token looked 50 ms old at once (`rest_clock.py`).
   **Medium.** Answered: a step that wants nothing starts the clock again.
4. token.c · a new relay's first take asked nothing. **Low.** Answered.
5. bst_scheduler.py · the byte stays up while another queue's jobs hold bst's last slot (`byte_walk.py`). **Low.** Answered; after
   `terminate` it stays up until a token rests. Kept.
6. bst_patch.py · a FIFO at `<gate>.waits` leaked its fd. **Low.** Answered: a regular file or none.
7. token.c · a relay that waits spends 60 ms of CPU in 8 s, not 30. **Low.** Kept.
