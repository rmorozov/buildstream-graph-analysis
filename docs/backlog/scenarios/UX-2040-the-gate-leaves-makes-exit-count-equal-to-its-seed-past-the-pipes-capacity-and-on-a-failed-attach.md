# UX-2040: the gate leaves make's exit count equal to its seed, past the pipe's capacity and on a failed attach

**Priority:** High | **Status:** 🟢 Done | **Depends on:** UX-1926, UX-1798 | **Found by:** breaker design pass 1 on UX-1859 (H1, M7), round 213 | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** tests/unit/test_a_minted_pools_books_hold_under_every_fault.py, tests/minted_fault.py

## Motivation

A make that mints a pool reads it back to EOF at exit and wants exactly its seed, N-1 bytes. The gate's stop
refill writes N-1 bytes without blocking, into a pipe that holds 65536. So `MAKEFLAGS=-j65538`, `-j70000` and
`-j1000000`, on 4.3 and 4.4.1, print `the attached pool took 65536 of N refill bytes` and `make: INTERNAL: Exiting
with 65537 jobserver tokens available; should be N!`. `-j65537` is clean. The same line appears on base with a
Makefile `MAKEFLAGS += -j1000000`, so the defect is in the gate, not UX-1859. A second window fails J3 the same way
(M7). On 4.4.1 under a `fifo:` auth with no /proc, the relay exits `cannot attach to 4,4`, the seed stays
swallowed, make runs at 1, and it prints `INTERNAL ... 1 ... should be 8!`. The gate's fallback `refill()` reopens
through /proc and so writes nothing.

## Decomposition

surfaces: `tools/jobserver/client/jsgate.c`, `tools/jobserver/client/token.c` (read only), the UX-1857 walk
guards: widths 65537, 65538, 70000, 4194304 on 4.3 and 4.4.1; a failed attach; a SIGKILLed relay; the ack ceiling
gap: make's exit count past the pipe's capacity and on a failed attach
track: bounded - test cells on UX-1926/1798's mechanism; extends the capture journey

## Decision

Folded into lane B (UX-1905: two passes with new Highs, so this row returns to an architect). It has no mechanism
of its own. UX-1798 and UX-1926 retire the refill and the lazy write that this row's two Decisions built on:

- UX-1798: make's exit count is the gate's;
- UX-1926: `r` is read before the second seed byte, and seed sends are non-blocking.

This row keeps the cells that prove both, at every width and on every failed attach. It needs one amendment to
UX-1926 (in the note beside this file).

```text
Route:     No code beyond lane B's. The mechanism, for each of 2040's two defects:
           (1) Past the pipe's capacity. UX-1798's counted EOF answers make's read-back after its own close(w) with
               '+' up to g_seeded, then 0. No byte is written into make's pool by anyone, so 64 KiB never binds and
               idle relay copies in the pool are never counted.
           (2) A failed or late attach. UX-1926 reads `r` in spawn(), at the first seed byte, under ANSWER_MS
               (1000 ms, this row's 1 s ceiling). Outcomes:
               - EOF, `e` or the deadline before `r`: make's own seed goes through, with one line;
               - the gate sends no `+` to a relay it gave up on;
               - stop() never reads POLLIN on done as "gone".
           Amendment to UX-1926's tail: a relay reads make's pool back only up to r.held. A relay the gate gave up on
           holds 0, so it never touches make's own seed.
Rejected:  - This row's lazy write (pass 2 H1: owed served on top of idle copies, make reads 10).
           - Its forked writer (pass 1 M3, M4).
           - An ack read at each swallow (pass 1 H1).
           - A separate abandon byte on ctl (the read-back cap says the same with no new protocol).
           - F_SETPIPE_SZ (1 MiB bound).
Files:     - tests/unit/test_a_minted_pools_books_hold_under_every_fault.py (31-60: the cells below)
           - tests/minted_fault.py (a no-/proc driver: a mount namespace with /proc unmounted)
Size:      90
Guard:     UX-1857's walk on 4.3 and 4.4.1 gains these cells:
           - widths 65537, 65538, 70000 and 4194304 (the relay's width clamps at 999999);
           - no /proc under `fifo:` (the relay refuses) and under N,N (no relay, no line, no row: plain make's own seed, peak past the pool);
           - the relay refused at attach;
           - the relay held 1.5 s before its `r`, alive after the deadline;
           - the relay SIGKILLed before `r`, after `r` with copies idle in make's pool, and inside the stop;
           - make SIGKILLed during read-back;
           - on 4.3, a `+` recipe leaving `sleep 4 &` holding both pool ends.
           Claims:
           - No INTERNAL. Make's rc is 0 with every job run, unless make is killed.
           - vault + open rows = seed, less one per SIGKILL window.
           - Make waits <= one tick on a relay that answers, and <= ANSWER_MS otherwise. The orphan cell exits
             without waiting, where plain 4.3 waits 4 s: J3 timing, stated.
           - A failed or late attach says its one line and runs make's own seed: peak > 1, the seed intact.
Mutation:  Each of these turns red:
           - the counted EOF off with the relay's width-1 refill restored (65538: "took 65536", INTERNAL);
           - an uncapped read-back (the direct relay test: make's seed drained; the late-`r` cell returns at
             token.c's EPIPE on `r` before the read-back, so only the direct test reaches the cap);
           - `r` read lazily at stop (the refused and no-/proc cells: make at 1, INTERNAL);
           - the count read from the pool (SIGKILL after `r`: make reads 10).
Class:     product (R4)
Invariant: For every pool a make mints under the gate, make's read-back after its close(w) equals its seed, at any
           width, attached or refused or late or killed, with or without /proc. No relay reads more of make's pool
           than it fed. Walk: the cells above.
Proof:     - "How many bytes does make expect?" g_seeded, written only by swallow() in g_pid.
           - "Did the relay attach?" The `r` on done, read once by g_pid inside spawn().
           - "May this relay read make's pool?" r.held > 0, its own counter; it is 0 until a `+` is read, and the
             gate sends one only after `r`.
Split:     One track, after UX-1798 (it needs the counted EOF and `r`) and before UX-1910: sonnet high (tests only).
           It blocks UX-1859.
Question:  none
```

Stop progress, amended after the merge with UX-1910: ANSWER_MS restarts only on the relay's own progress (`g_owed` or
ctl's TIOCOUTQ fell), never on make's pool's FIONREAD, which other processes move while the relay is SIGSTOPped.

### Prior findings answered

| finding | answered by: the invariant it restores |
|---|---|
| Motivation: `-j65538`+ prints INTERNAL | 1798's counted EOF: no byte is written into make's pool, so its exit count is its seed at any width |
| Motivation (M7): no /proc, `cannot attach`, seed swallowed | 1926: no `r`, so the seed goes through with one line |
| P1 H1: `a` after the seed, read as "gone" at stop | 1926 reads `r` before the second seed byte; 1798's stop has no POLLIN test |
| P1 M2: a late failure is never written back | the same synchronous `r`; make writes its own seed |
| P1 M3, M4, L5, L7: the forked writer | no writer: nothing writes make's pool after its stop |
| P1 L6, P2 L6: 4294967295 tests nothing | the cell is 4194304 |
| P2 H1: SIGKILLed relay, 3 idle + 7 owed = 10 | the count is never read from the pool; 1926's death path drains the idle copies |
| P2 H2: the ceiling fires, the late relay's EOF drain eats make's seed | the amendment: read-back capped at r.held (0 for a relay given up on) |
| P2 M3: 4.3 waits for an orphan holding w | gated make no longer waits (counted EOF); stated as a J3 timing difference |
| P2 L4, and UX-1859's Low: stop() reads done with no ceiling | 1798 bounds it at ANSWER_MS, including the fatal path's wait |

## Attacks

### Pass 1, on the first Decision

This is a design pass, and nothing in the Decision is built yet. Each line is reasoned from main's jsgate.c and
token.c and the Decision's text, and each becomes an input for the walk.

new Highs: 1

1. The attach ack `a` on done -> stop()'s `poll(done)` · two orders of the same two events · J2 and J3. **High.**
   - The gate reads done only "at each swallowed byte". spawn() returns once the relay has exec'd, but before
     its checks. make then writes its N-2 remaining seed bytes in a tight loop, so all are swallowed before a
     static relay can open and check the vault.
   - So on the common path `a` arrives after the last swallow and is never read.
   - At close(w), stop() runs `poll(&p, 1, 0) == 0 && send(".")` (jsgate.c:466). POLLIN on that unread `a`
     reads as "relay gone": the stop byte is not sent, the gate refills on its own, and it closes ctl while the
     relay is still feeding.
   - Make's pool can then hold relay-fed vault tokens on top of the gate's refill. make reads them back as
     seed, those vault tokens are never returned, and make prints INTERNAL.
   - Input: `make -j8` under the gate with no fault. The claim: stop() consumes `a`, or the ack is read
     blocking at the first swallow.
2. The relay checks before the ack -> a failed attach · two orders · "a failed attach names could not attach
   once, and make runs its own seed". **Medium.** In the M7 cell (4.4.1, `fifo:`, no /proc,
   `MAKEFLAGS=-j8`), the relay's EOF arrives after the last seed byte is swallowed, for the same reason as
   item 1. No later swallow looks at done, so the gate never writes the seed back and make runs at 1 again.
   The exit count holds through the fallback refill. The guard's claim does not.
3. The forked writer, SIGKILLed mid-remainder · a signal · Invariant "whatever happens ... the only exception
   is the one-syscall window". **Medium.** No process is left to write the remainder: make reads EOF short by
   up to N-1-65536 and prints INTERNAL. The Decision's own guard cell expects no INTERNAL line. Either the gate
   keeps a dup of w and writes the shortfall when its read() wrapper sees an early EOF, or the invariant names
   this window.
4. The writer's exit on EPIPE when make is gone · a capacity edge (a full pipe) and an identity (a reader that
   is not make) · J4. **Medium.** On 4.3, a `+` recipe that leaves `sleep 1000 &` passes both pool ends to the
   orphan. If make is SIGKILLed during read-back, the orphan holds the read end and reads nothing. The full pipe
   blocks the writer with no EPIPE, so it never exits. Input: that recipe, with make killed at read-back
   byte 65536.
5. The write-back after a failed attach · a capacity edge · J3. **Low.** For a seed above 64 KiB, the
   write-back into make's own w blocks make inside its setup write. Plain make hangs the same way, so this is
   residue, but the guard should name it.
6. The width cell `-j4294967295` · a mode · the guard covers what it names. **Low, reproduced in pass 1 of
   UX-1859.** make 4.4.1 reads this as no `-j` at all: no rows, 0.42 s. The cell tests nothing; use
   4294967294 or 2^31.
7. The writer's inherited fds · an identity (a reused fd) · J2. **Low.** The writer forks from the relay and
   must close everything except its own write end: the vault, ctl, done and the ledger. A held vault
   description or ctl keeps the relay's EOF or make's EOF from ever arriving.

Tried: a signal (KILL on the writer); a failed write (EPIPE); an identity (an orphan reader); a capacity edge
(64 KiB, UINT_MAX); two orders (the ack against the seed loop). Not tried: scale beyond 1000000, which the
Decision already bounds.

### Pass 2, on the revised Decision (the lazy refill, the 1 s ack ceiling)

Two scratch gates stand in for parts of this design:

- `jsgate-dbg.c` is main's gate plus one line printing FIONREAD and g_seeded at stop().
- `jsgate-ceil.c` is main's gate plus a 1 s wait for `a` at make's first pool read. On a timeout it closes ctl,
  stops swallowing and writes back make's seed. Main's relay never sends `a`, so with it every run is the
  "relay stalled past the ceiling, still alive" cell.

Both are in `/tmp/claude-0/-home-user/77207cd5-b00e-52da-9826-7c4e1348de35/scratchpad/brk1859/`. The pool is 4,
the jobs `-j8`, 10 jobs.

new Highs: 2

1. Relay SIGKILLed mid-run -> lazy write "when FIONREAD is 0, min(owed, 65536)" · a signal · Invariant: the
   bytes read back equal N-1 "whether the relay was ... killed". **High, new, reproduced (input) plus the
   Decision's arithmetic.**
   - With the attach relay SIGKILLed at 1.2 s, make's pool holds k = 3 relay-fed vault tokens at stop:
     `at stop idle=3 seeded=7`, on 4.3 and 4.4.1.
   - Main writes 7-3 = 4 and is clean: rc 0, no INTERNAL line, vault 0 plus 3 open rows equals 3 (J2).
   - Under this Route, make reads the 3 first, with FIONREAD > 0 so no write. Then the gate writes owed = 7.
     make reads 10, which gives `INTERNAL ... should be 8`.
   - This regresses a cell main passes today, and the guard names it ("SIGKILLed ... after its `a`").
   - Fix: owed = g_seeded - FIONREAD at stop, or count down owed for every byte make reads after stop.
2. The ack ceiling fires with the relay alive · two orders (the ceiling against a stalled relay) · the
   Invariant, and "runs make's own seed". **High, new, reproduced by emulation.**
   - Closing ctl does not stop the relay. Its socket still holds g_seeded queued `+`, and those are read
     before the EOF.
   - attach_main's EOF path (token.c:1050-1053, `while (read(r.own, sink, ...) > 0)`) then drains make's pool
     through the relay's own description of it. That eats the seed the gate just served.
   - Emulated: make ran at peak 2 on 4.3 and peak 1 on 4.4.1, both at `-j8`, taking 3.5 s and 5.5 s against
     0.4 s. It printed `could not attach`, then `INTERNAL: Exiting with 2 (1) jobserver tokens available;
     should be 8!`. rc 0, vault 3.
   - The 2040 change keeps that drain ("the relay reads back its copies"). After the ceiling, the relay must
     not touch make's pool: an abandon byte on ctl that skips the drain, a drain limited to the bytes it fed,
     or the gate serving the seed only after done EOF.
3. The guard cell "a `+` recipe leaves `sleep 1000 &` holding both ends" · an identity (a reader and writer
   that is not make) · J4 "no make waits beyond one tick". **Medium, reproduced on plain make.** Plain make
   4.3 with no gate, whose `+` recipe runs `(sleep 4 &)`, exits after 4.01 s: its read-back waits for EOF,
   and the orphan holds the write end. 4.4.1 on a FIFO pool exits in 0.21 s. The claim cannot hold on 4.3
   whatever the gate does. It should read "make's own wait for its orphans, as plain make".
4. stop() reads done to EOF with no ceiling · a signal (SIGSTOP of the relay inside the stop) · J4. **Low,
   pre-existing.** A relay stalled inside the stop holds make in close(w) for the whole stall. The 1 s ceiling
   covers only the ack. Same behaviour on main.

Held:

- A make that never reads its pool again after close(w): 4.3's re-exec drops owed, and a fatal signal ends the
  question.
- A make that never takes a second token: the ack is read in stop(), which drains done.
- The lazy write into an empty pipe never blocks.
- A 4.3 pool read through pselect on a dup'd fd is matched by inode.

Tried:

- **Signals:** SIGKILL and SIGSTOP of the relay.
- **Capacity edges:** the empty-pool write, and seeds above 64 KiB (reasoned).
- **Identity:** an orphan holding a pool end, and the relay's own description of make's pool.
- **Orders:** the ack against the seed loop, and the ceiling against the stall.
- **Modes:** a make that never reads after close, and a re-exec.
- **Not tried:** EPIPE or ENOSPC on the lazy write, since the pool is a pipe make itself reads.

## Required Fix

The Decision's cells, run against UX-1926's and UX-1798's mechanism; no code of its own.

## Out of Scope

The relay's mechanism (UX-1926, UX-1798).

## Acceptance Test

The Decision's Guard, read in this container: widths 65537, 65538, 70000 and 4194304 on 4.3 and 4.4.1 end with no `INTERNAL` line, and the failed-attach cell runs at its seed.

## Outcome (round 213, 2026-12-12) — 🟢 Done

**Premise:** held. Make's exit count was not its seed past the pipe's capacity: `-j65538` printed `took 65536` and INTERNAL.

### The gap, measured

Recorded in the task file: `MAKEFLAGS=-j65538`, `-j70000`, `-j1000000` on 4.3 and 4.4.1 print `the attached pool took
65536 of N refill bytes` and `INTERNAL: Exiting with 65537 jobserver tokens available`. Not re-run by the closer.

### After

```text
$ python3 -m pytest tests/unit/test_a_minted_pools_books_hold_under_every_fault.py -q -p no:cacheprovider
190 passed in 266.67s (0:04:26)
```

The stop flushes every owed `+` and bounds the relay's silence; the silence clock reads the relay's own progress, never the
pool's FIONREAD (`dac1d0cc0`). The guard file passes 190 with the walk's counted-EOF cells included.

### Mutations (recorded by the lane, not re-run by the closer)

| mutation (as the task file records it) | reddened |
|---|---|
| the counted EOF off, with the relay's width-1 refill restored | `65538`: "took 65536", INTERNAL |
| an uncapped read-back | the direct relay test: make's seed drained |
| `r` read lazily at stop | the refused and no-/proc cells: make at 1, INTERNAL |
| the count read from the pool | SIGKILL after `r`: make reads 10 |

### Deviation from the Required Fix

None recorded. Under UX-1859's review the said=0 no-/proc cell was renamed for what it checks (`b4f240ff3`).
