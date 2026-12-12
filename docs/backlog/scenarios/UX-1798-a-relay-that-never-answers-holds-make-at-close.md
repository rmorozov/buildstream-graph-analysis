# UX-1798: a relay that never answers holds make at close

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** UX-1854 | **Found by:** round 206 (`UX-1854`'s verifier, `UX-1857`'s walk, 2026-12-06) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** test_a_minted_pools_books_hold_under_every_fault.py, test_a_make_that_mints_its_own_pool_is_fed_from_ours.py, test_an_attached_relay_feeds_a_pool_it_did_not_make.py

## Motivation

jsgate's stop handshake waits for the relay's done fd to reach EOF before make's `close(w)` returns (J1: the pool
must be whole before make reads its own books). A relay that is alive but never answers, whether SIGSTOPped or
wedged, holds make there for as long as it stays that way. Measured by the verifier: a stand-in relay that reads
ctl and never closes done timed out at 20 s. J4 says no make waits past one tick plus its own stall. The `UX-1857`
walk covers a relay that is SIGKILLed, not one that stays stopped.

## Decomposition

surfaces: the stop path in `tools/jobserver/client/jsgate.c`
guards: make 4.3 and 4.4.1, the relay stopped before the stop byte and after it, and a relay that never reads ctl
track: judgement — bound the wait, and say what a bound costs J1 (copies still out when make counts)

## Decision

Lane B, second, after UX-1926, which lays ANSWER_MS, done's `r`, the death path and the one-close rule. This row
shares its route with UX-1911: make's exit count stops depending on its pool, so neither a silent relay (here) nor a
late one (1911) can move it. (Revised after breaker pass 1.)

```text
Route:     (revised after pass 1)
           Make's exit count is the gate's, not its pool's.
           (1) On make's own close(w), the gate flushes the owed `+` and sends the stop byte unconditionally. main's
               `poll(&p, 1, 0) == 0 &&` test (jsgate.c:479) goes, so an unread byte is never "gone". It then reads
               done to EOF for at most ANSWER_MS.
               - The fatal path's wait is the same.
               - At the deadline it writes the line UX-1926 formatted at the spawn: "bga: jsgate: relay <pid> did not
                 answer the stop in 1000 ms; make <pid> counts its <n> seed bytes home without it". It is one
                 write(2), with no formatting inside a handler.
               - The line is said only when done has not reached EOF at the gate's next look after the deadline. A
                 make that stalls inside the wait reads the answer that is there.
           (2) From that stop on, the counted EOF is armed for the rest of the image. It is never disarmed.
               - Trigger: a read or __read_chk in g_pid of make's pool, matched by inode.
               - Answer: '+' up to g_seeded in all, then 0, with no syscall.
           (3) The relay closes done once it has read back the pool's idle copies. Only then does it give tokens home
               (rows, then bytes), so make's wait is the same at BORROW_MAX as at 1.
               - UX-1856's `attached` row is written before done closes.
               - The refill goes from both ends: jsgate's refill(), and the relay's width-1 put_plus at the stop, with
                 its shortfall line and its exit 1.
Rejected:  - Bounding the gate's wait alone. The stopped relay's O_RDWR description of make's pool is a writer, so
             make's own read-to-EOF hangs.
           - The gate refilling at the deadline. A relay that resumes adds its own bytes: the 1911 overcount.
           - Killing the relay at the deadline. Its tokens leave with their rows open, and below the injected pool
             nothing pays them.
           - The design's rejected J fake. That was a read-to-EOF on a shared pool; this one is make's own.
           - Disarming at make's close of r. 4.4.1's fatal path closes r before w, and 4.3's SIGCHLD handler
             closes job_rfd.
           - Release rows before done closes. That is 4096 appends inside make's wait.
Files:     - tools/jobserver/client/jsgate.c (1-14, 36-58, 412-449 with refill deleted, 451-509)
           - tools/jobserver/client/token.c (967-969, 1057-1072: done closed after the read-back; the stop's refill
             and shortfall removed)
           - docs/design/jobserver-protocol.md (32, 129-131, 295)
           - tests/unit/test_a_minted_pools_books_hold_under_every_fault.py (1-15, 31-60, 191-236)
           - tests/minted_fault.py (72-94: ctl/done labels; 106-166; 278-297)
           - tests/unit/test_a_make_that_mints_its_own_pool_is_fed_from_ours.py (224-245: `mute` stand-in)
           - tests/unit/test_an_attached_relay_feeds_a_pool_it_did_not_make.py (1-10, 135-160: the width-1 claim
             retired)
Size:      125 (40 of them deleted)
Guard:     The UX-1857 walk on 4.3 and 4.4.1 gains a relay kind `stall`, held STALL_S. Sites:
           - before the stop byte;
           - "read ctl" n-th, the stop's read;
           - the first "read pool" after the stop;
           - the first "write vault" after the stop.
           Make cells: held 1.5 s inside the wait with the relay answering at once.
           Claims:
           - Make's stop window is <= ANSWER_MS + TICK_S.
           - The "did not answer" line appears iff done had no EOF when the gate looked after the deadline.
           - No INTERNAL; rc 0 and every job; vault + open rows = seed at quiescence.
           - Answering cells keep their window <= TICK_S, adaptive borrowing included.
           The `mute` stand-in (writes `r`, never reads ctl, never closes done) ends within 2 s with one line.
Mutation:  Each of these turns red:
           - an unbounded wait (stall cells at 1.5 s; mute by timeout);
           - the counted EOF off (INTERNAL in every cell, since nothing refills);
           - the line not said;
           - the line said on a make stall;
           - release rows before done closes (window over a tick at a 4096 borrow).
           The walk's `mid-refill` cell and its "write pool refill" label retire. The counted-EOF mutation covers
           what they read.
Class:     product (R4)
Invariant: - J3: make's exit count equals its seed at every stop. That holds with the relay answering, stopped,
             dead or late.
           - J4: make waits at most one tick on a relay that answers, and at most ANSWER_MS on one that does not.
           Walk: the relay stalled at each stop site; make SIGKILLed, stalled, or sent SIGINT inside the wait.
Proof:     - "Has the relay answered the stop?" EOF on done[0], read by g_pid. done[1] is the relay's alone.
           - "How many has make counted home?" g_counted, written only by g_pid's reads after its stop. g_seeded is
             written only by swallow() in g_pid.
Split:     One track, after UX-1926 in the same worktree: opus medium (it writes token.c). UX-2040's cells follow
           it.
Question:  none
```

### Pass 1 answered

1-3. Held, per the breaker. The refill's removal costs nothing across a re-exec: both images mint again.
4, 5. Answered in UX-1926 (owed sends; no write-through after `r`; the drain on a death). Restored: J4 at the seed,
   and J3 with the counted EOF armed after a death.

6. **Low.** Kept as written. The line reports the relay's silence, never make's stall. Restored: the line is true.
   The make-held-1.5 s cell guards it both ways.
7. **Low.** The counted EOF is never disarmed in an image. It is matched by inode and pid. Restored: J3 on 4.4.1's
   fatal-path order.
8. **Low.** done closes before the tail's rows. Restored: J4 at any borrow.
9. **Low.** The line is formatted at the spawn; stop() does one write(2). Restored: async-signal safety in 4.4.1's
   handler.

### Pass 2 answered

No new finding. 1-4 held on proto2.

UX-2040's fold adds one change: the stop byte is sent unconditionally, with no POLLIN test. That confirms UX-1859
pass 1's Low, "stop() reads done with no ceiling": the wait is bounded at ANSWER_MS on the normal and fatal paths.

## Attacks

### Pass 1, on the first Decision

Prototype and harnesses as in UX-1926-attacks.md (`brk-relay/proto/`, `cell.py`, `cell2.py`); vault 3, pool 4.

1. stop · the relay SIGSTOPped at 0.4 s, through make's stop, continued at 3 s (4.2.1, 4.3, 4.4.1) · J3, J4, J1.
   Held on the prototype: one "did not answer the stop in 1000 ms" line each, rc 0, 8 of 8 jobs, no INTERNAL,
   max(running + free) 4, vault 3 and no open row after the late relay finished.
2. stop · the counted EOF arms in close(w) only if make closes w before it counts. Held: strace shows close(4)
   then read(3) x7 (4.4.1) and close(5) then read(3) (4.3, 4.2.1), the stop running inside that close.
3. stop · a remade makefile (re-exec) · no image counts an old pool nobody refills. Held: 4.3 and 4.4.1 both mint
   again in the second image (strace: a second pipe / mknodat GMfifo), so the refill's removal costs nothing.
4. seed · a relay that answered but does not read ctl · J4 "<= ANSWER_MS on one that does not answer" is not
   true at the seed: -j300 blocks make in sendto. **Medium**, counted under UX-1926 #3.
5. a send failure after `r` turns the gate off, so the counted EOF never arms and make counts its real pool,
   which holds a dead relay's copies: INTERNAL (J3). **Medium**, counted under UX-1926 #4.
6. stop wait · make stopped longer than ANSWER_MS inside the wait (SIGTSTP, the spine, the walk's stall) after the
   relay answered · no "did not answer" line. **Low.** poll's first pass reports done's EOF even past the deadline;
   a loop that checks the clock before polling (token.c take()'s `if (left < 0) return 0` shape) says the line.
   Guard input: make held 1.5 s inside the wait, relay answering at once.
7. disarm · "disarmed when make closes the read end": 4.4.1's jobserver_clear (fatal path) closes r before w, so
   the arm follows the disarm; 4.3's SIGCHLD handler closes job_rfd. **Low**, not reproduced: no read follows
   either. Disarm by fd and pid, or never.
8. scale · if the tail's release rows come before done closes, J4's "<= one tick" fails at BORROW_MAX 4096 held.
   **Low**, suspect, not reproduced.
9. the deadline line is written inside 4.4.1's fatal handler; snprintf is not async-signal-safe. **Low.**

Tried with no break: make SIGKILLed inside the wait (relay ends on ctl EOF, lifeline shut); the late relay's
give-back after make's counted EOF lands in a pool nobody counts (prototype: vault 3, open 0).
Not tried: the walk's own `mute` stand-in (the prototype relay never mutes); musl.

### Pass 2

Prototype `brk-relay/proto2/` (see UX-1926 pass 2).

1. stop · the relay SIGSTOPped at 0.4 s and continued at 3 s, on 4.2.1, 4.3 and 4.4.1 · J3, J4, J1. Held: one
   "did not answer" line each, rc 0, 8 of 8 jobs, max(running + free) 4, vault 3, open 0.
2. stop · owed `+` at the stop with the relay stalled (-j2000) · J3, J4. Held: 1.21 s, rc 0, no INTERNAL.
3. the counted EOF never disarmed (matched by inode and pid) · a later pipe with the same inode in one image.
   Held: pipefs and tmpfs hand out fresh inode numbers, and the image exits or execs after its stop. Not
   reproduced.
4. done closed before the release rows · J4 at any borrow. Held by construction in the prototype. A 4096 borrow
   was not run.

No new finding.

## Required Fix

A make whose relay does not answer finishes within a bounded wait and says so on stderr, and its pool is whole.

## Out of Scope

A relay that dies (`UX-1857` covers it); the relay's own vault books; its late give-back once resumed (`UX-1911`).

## Acceptance Test

A stand-in relay SIGSTOPped across the stop: make exits within the bound, with no `INTERNAL` line, and prints one
line naming the relay. Mutation: an unbounded wait (red by timeout).

## Outcome (round 213, 2026-12-12) — 🟢 Done

**Premise:** held. A stand-in relay SIGSTOPped across the stop held make at close, for as long as it stayed stopped.

### The gap, measured

Recorded by the verifier in the task file: a stand-in relay that reads nothing holds make at close while it stays so.
Not re-run by the closer.

### After

```text
$ python3 -m pytest tests/unit/test_a_minted_pools_books_hold_under_every_fault.py -q -p no:cacheprovider
190 passed in 266.67s (0:04:26)
$ python3 -m pytest tests/unit/test_a_make_that_mints_its_own_pool_is_fed_from_ours.py -q -p no:cacheprovider
105 passed in 369.51s (0:06:09)
$ python3 -m pytest tests/unit/test_an_attached_relay_feeds_a_pool_it_did_not_make.py -q -p no:cacheprovider
9 passed in 5.23s
```

A stopped relay no longer holds make: the line names the relay's silence, and make counts its own seed after `ANSWER_MS`.
The walk's `mid-refill` cell and its label retire with the lazy write (UX-1926's record).

### Mutations (recorded by the lane, not re-run by the closer)

| mutation (as the task file records it) | reddened |
|---|---|
| an unbounded wait | stall cells at 1.5 s; muted by timeout |
| the counted EOF off | INTERNAL in every cell, since nothing refills |
| the line not said | recorded red |
| the line said on a make stall | recorded red |
| release rows before `done` closes | the window over a tick at a 4096 borrow |

### Deviation from the Required Fix

None recorded. Findings 4 and 5 were answered in UX-1926; the line reports the relay's silence, never make's stall.
