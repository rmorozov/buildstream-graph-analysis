# UX-1926: a relay that starts and exits at once leaves make serial, with nothing said

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the steward's breaker brk398 on #398 (c01a7d0d, 59b4f464; /mnt/project-files/steward-breaker-2026-12-04/brk398/REPORT.md) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** test_a_make_that_mints_its_own_pool_is_fed_from_ours.py, test_a_minted_pools_books_hold_under_every_fault.py

## Motivation

`BGA_TOKEN=/bin/false`, a pair vault of 4, inner `make -f in.mk -j8`, 12 jobs of 0.4 s: peak 1, 12 of 12 ran, 4.9 s
(1.2 s with a real relay), rc 0, vault 3/3, and no `bga:` line, on 4.2.1, 4.3 and 4.4.1. `jsgate.c`'s `spawn()` sees
only an exec that failed, so every seed byte is swallowed and nothing feeds make's pool; `attach_main`'s early
`return 2`s ("cannot attach", the vault as the pool, `--ctl` or `--done` the vault) reach the same path. No hang, no
overrun: concurrency is lost silently. Two suspects from the same pass, reasoned and not run: `stop()` re-entered by a
fatal signal while make waits on `done` closes fds the inner call closed (`g_ctl`, `g_done` reset only after); and
`count()` has no `getpid() == g_pid` check, unlike swallow and stop.

## Decomposition

surfaces: `spawn`, `stop`, `count` (`jsgate.c`), `attach_main` (`token.c`)
guards: a relay that exits at once and each early `return 2`; a fatal signal during stop's wait; a forked reader
gap: a relay that dies before its first answer is taken for a live one
track: judgement — let the seed through, or say so and run ungated

## Decision

Lane B, first of four (UX-1926 -> UX-1798 -> UX-1910 -> UX-1911), all after UX-1856. Shared mechanism: every wait the
gate has on its relay is bounded by the relay's own answer or by one constant, ANSWER_MS. Before the answer the gate
may give up and run make ungated. After it, the gate never does: a relay that dies after answering leaves make inside
the pool. (Revised after breaker pass 1.)

```text
Route:     (revised after pass 1)
           (1) Start. One deadline, ANSWER_MS 1000 (a #define in jsgate.c), runs from socketpair to the answer. The mid
               clone writes only the relay's pid on st and exits. The relay reports on done alone: `r` once
               attach_main's refusals pass, or `e` plus errno if its exec fails. The gate polls {done} until the
               deadline, recomputing what is left after EINTR. Three outcomes:
               - `r`: started.
               - `e`, EOF, or the deadline: gave up. The byte goes through, ungated() says its one line, and every
                 spawn fd is closed. No `+` was ever sent, so a late relay reads ctl EOF holding nothing.
               - The pid read from st is kept as g_relay. Both lines the gate can say are formatted here, once, into
                 static buffers.
           (2) Seed. ctl sends use MSG_DONTWAIT. A `+` that hits EAGAIN is owed (g_owed). Owed bytes are flushed
               ahead of the next send, at the poll(done, 0) before each of make's pool reads, and ahead of the stop
               byte. make never blocks on ctl.
           (3) Death after `r`. Either an EPIPE/ECONNRESET send, or POLLHUP on done found by a poll(0) that the gate
               runs before each of make's reads of its pool, means the relay process is gone. A relay's tail keeps
               done open until it exits, except on the stop byte (UX-1910). Then, once:
               - say "bga: jsgate: relay <pid> is gone; make <pid> goes on inside the pool";
               - drain the pool's idle bytes (relay copies) through the gate's own O_NONBLOCK description;
               - from then on, swallow make's returns to its pool. No copy of a refunded token circulates, and make
                 runs on its implicit token.
               The seed is never written through after `r`. The counted EOF (UX-1798) stays armed.
           (4) `attached` (UX-1856) is written only by a relay that has read at least one `+` on ctl. The gate sends
               `+` only after it has accepted `r`. A relay reads make's pool back only up to r.held. A relay the
               gate gave up on holds 0, so it never touches make's own seed (UX-2040 pass 2 H2).
           (5) stop() and close() take g_ctl and g_done with __atomic_exchange_n, only when getpid() == g_pid, and
               close only a value they took. count() also checks getpid() == g_pid.
           (6) high() falls back below the soft limit whenever the dup at 900 fails, not only at a soft limit <= 900.
Rejected:  - st's EOF as "started" (today): an exec that then exits passes it.
           - st read to EOF: that wait is the exec's, unbounded under a held exec.
           - Seed write-through after a death past `r`:
             - It gives up J1, which the UX-1857 walk claims for its relay-SIGKILL cells.
             - It doubles the copies the relay wrote before it died (INTERNAL 2001 vs 2000).
           - Blocking sends: 278 one-byte sends fill an AF_UNIX pair.
           - A pipe for ctl: SIGPIPE in make.
           - Retrying the relay, or feeding from the gate: the gate is not a relay.
           - A "stopping" flag: a read and then a write, which a signal handler can split.
Files:     - tools/jobserver/client/jsgate.c (1-14, 36-58, 109-130, 253-394, 412-434, 465-509)
           - tools/jobserver/client/token.c (967-1031: `r` after the refusals; the `e`<errno> in relay_exec's place;
             `attached` gated on a `+` read)
           - docs/design/jobserver-protocol.md (32: done's `r`/`e`, MSG_DONTWAIT owed bytes, death past `r`)
           - tests/unit/test_a_make_that_mints_its_own_pool_is_fed_from_ours.py (1-15, 224-245, 450-530)
           - tests/unit/test_a_minted_pools_books_hold_under_every_fault.py (31-60, 209-236)
           - tests/minted_fault.py (1-11, 46-94, 106-166)
Size:      180
Guard:     test_a_make_that_mints_its_own_pool_is_fed_from_ours.py, on 4.2.1, 4.3 and 4.4.1:
           - BGA_TOKEN=/bin/false, each early `return 2`, an exec held 1.5 s, and `r` delayed 1.1 s each give rc 0,
             12 of 12, peak > 1, exactly one "runs ungated" line, no `attached` row, and a spawn under
             ANSWER_MS + 0.1 s.
           - A stand-in that answers `r` and then exits:
             - rc 0, 12 of 12, peak <= 4, one "died" line, no INTERNAL;
             - running + free <= 4 at every sample;
             - the relay SIGKILLed at 0.6 s with its copy idle in make's pool, then with one in make's hands
               (a1/a2 1.2 s, then b1-b4), the audit's refund 0.05 s later: <= 4 once the a jobs end.
           - -j300 with the relay stopped after `r`: make's sends never wait (it ends in ANSWER_MS plus its own run).
           - Soft limit 901-903: gated.
           - FAKE_MAKE's vfork reader: the seed is swallowed whole.
           The walk gains two things:
           - make kind SIGINT (4.4.1) at "read done", with a `close` label: each fd >= 900 is closed once per open;
           - the relay SIGKILLed at each "write pool" during the seed.
Mutation:  Each of these turns red:
           - spawn back to st's EOF (/bin/false: peak 1, no line);
           - st read unbounded (held exec: 1.5 s);
           - `attached` on every path (the 1.1 s cell: 1 row);
           - blocking sends (-j300: make waits for SIGCONT);
           - no drain after a death (-j2000: INTERNAL, or running + free 5);
           - no death check (no line);
           - the exchange without the pid guard, or without the exchange (two closes of 900+);
           - count() without the pid check (vfork: a seed byte through);
           - high()'s old fallback test (901: ungated).
Class:     product (R4)
Invariant: Two states for a gated make:
           - Before `r`: it holds no swallowed byte, and it may go ungated with one line.
           - After `r`: it never goes ungated.
           Nothing the gate does waits on the relay past ANSWER_MS.
           Copies of a dead relay's tokens idle in make's pool are drained, beyond one read in the poll-to-read
           window, and make's returns of the copies it holds are swallowed: none circulates after the job it
           runs. A job already running on a copy at the death runs on after the audit refunds the dead relay's
           rows (running + free 5 under 4 until it ends), as copies a `+` sub-make holds do: UX-2043's class.
           Each gate fd is closed once.
           Walk: the relay killed or held before, at and after `r`, and at each seed copy; SIGINT at each stop site.
Proof:     - "Is the relay live?" The `r`, `e` or EOF on done[0]. done[1] is the relay's alone: keep_only, the gate's
             copy closed, mid exited.
           - "Did the gate accept this relay?" The first `+` the relay reads. The gate sends one only after `r`.
           - "Is this fd mine to close?" The value __atomic_exchange_n took, in g_pid.
           - "Is this read make's?" getpid() == g_pid. g_pid is written once, in the constructor.
Split:     One track, first in lane B: opus medium (it writes token.c).
Question:  none
```

### Pass 1 answered

1. **High.** A late `r` led to a relay writing `attached` for an ungated make. Restored: no `attached` row names a
   make the gate gave up on. The row needs a `+` read, and the gate sends none before it accepts `r` (Route 4).
2. **Medium.** The st read was unbounded. Restored: J4 at the spawn, one deadline from socketpair to `r`. st carries
   only mid's pid. The exec's errno moves to done.
3. **Medium.** -j >= 280 blocked make's sends. Restored: J4 at the seed. Sends are MSG_DONTWAIT, and unsent `+` are
   owed and flushed before the next send and the stop byte.
4. **Medium.** The fallback double-wrote the seed. Restored: J1/J3 after `r`. There is no write-through past `r`. A
   death drains the dead relay's copies, and the counted EOF answers make's count.
5. **Medium.** A death after the seed was silent. Restored: one line. The death is seen by poll(done, 0) before each
   of make's pool reads, and the pool is drained as in 4.
6. **Low.** TERM to the relay alone was silent. The relay says it on a caught signal (UX-1910's tail line).
7. **Low.** vfork. The exchange in close() and stop() is pid-guarded.
8. **Low.** st order. st carries only the pid, and the errno is on done.
9. **Low.** Soft limit 901-903. high() falls back whenever the dup at 900 fails.

10, 11. Held.

### Pass 2 answered

The pass-1 cells (#1-#5) are restored on proto2.

1. **Medium, pre-existing.** A SIGKILLed relay while a `+` sub-make holds copies read 7 after the audit's refund.
   This is out of this lane: the remedy is the broker's audit, which must not pay a dead attach relay's rows while
   its make's tree (UX-1856's `attached` make, plus its lifeline) still runs. The Invariant now names it, and it
   becomes row **UX-2043**, "the leak audit pays a dead attach relay's rows while its make's `+` sub-makes run on
   the copies". Guard input: the breaker's shape `client`, read as running + free <= 4.
2. **Low.** Owed bytes reached the relay only at the stop. Restored: J5 width and no silent narrowing. Owed bytes
   are flushed at every pre-read poll as well (Route 2). Guard: -j400 with the relay 50 ms late after `r`; peak 400.
3. **Low.** TERM to the relay alone printed a false "died" line. Restored: the line is said only when the relay
   process is gone. The signal tail keeps done open until the relay exits (UX-1910 Route 3), and the line says "is
   gone". Guard: TERM to the relay alone gives the relay's own line only.
4. Held.
5. Answered in UX-1942 (dup3 only onto a 700 that is the relay's own vault).

## Attacks

### Pass 1, on the first Decision

Prototype: `brk-relay/proto/` (scratch copies of jsgate.c/token.c patched to 1926 + 1798 + 1910, with UX-1856's
`attached` row on every exit path); harnesses `brk-relay/cell.py`, `cell2.py` (5 ms vault sampler, faults). Makes
4.2.1, 4.3, 4.4.1 (the staged pins). Vault 3, pool 4.

1. spawn wait · the relay answers `r` late (1.1 s, 1.3 s: exec held, loaded host) · a make the gate gave up on has
   no `attached` row naming it (UX-1856: never a false negative). **High, new.** Reproduced on the prototype,
   4.4.1 and 4.3: `BRK_R_DELAY_MS=1100` and `1300` give "this make runs ungated", peak 8 under pool 4, and the
   ledger holds 1 `attached` row; at 900 ms peak 4. The late relay's `r` lands in done before the gate closes it
   (or gets EPIPE, SIGPIPE is in token.c's caught set, so it takes the signal path), then it reads ctl EOF and
   writes the row on the ctl-EOF/signal path. Guard input: relay held 1.1 s before `r`; claim no `attached` row.
   One fix: the row only after the first `+` on ctl (the gate sends none to a relay it gave up on).
2. spawn wait · the relay held before its execve (ptrace, SIGSTOP, slow exec) past ANSWER_MS · spawn ends within
   ANSWER_MS. **Medium, pre-existing.** Reproduced on base: strace `inject=execve:delay_enter=2500000` on the
   relay's path, make 2.94 s against 0.41 s. The Decision keeps st (mid writes the pid on it) and does not say its
   read is inside the deadline; read to EOF it is the exec wait. Guard input: exec held 1.5 s.
3. seed · the relay past `r` but not reading ctl (SIGSTOP, ptrace hold) and -jN >= 280 · no seed send waits on
   the relay. **Medium, pre-existing.** Measured: 278 one-byte sends fill an AF_UNIX stream pair
   (wmem_default 212992). Base, 4.4.1 -j300, relay stopped: make in sendto (wchan sock_alloc_send_pskb) 3 s,
   released by SIGCONT. A third wait on the relay the Decision does not bound (J4).
4. seed · the relay SIGKILLed after copying k tokens, before the gate's last send · the send-failure path leaves
   make's pool at its seed. **Medium, new path.** Reproduced on the prototype (relay killed after its first copy),
   4.4.1 -j2000: "make: INTERNAL: Exiting with 2001 jobserver tokens available; should be 2000!"; the copy
   circulates while the audit refunds its open acquire row (J1 +k). The fallback must read back what the dead
   relay wrote before it writes the seed.
5. after the seed · the relay dies (SIGKILL, crash) once every seed byte is sent · "runs ungated with one line".
   **Medium, pre-existing.** Reproduced on the prototype at -j8: rc 0, no line, make on one dead-relay copy that
   the audit also refunds (J1 +1). Nothing notices a death after the last ctl send; the Rejected line names the
   seed window only.
6. a caught TERM/INT/HUP to the relay alone while make lives (with UX-1910's tail) · 1926's detection. **Low.**
   Prototype, 4.4.1, 16 jobs, relay TERM at 0.3 s: 2.06 s against 1.04 s, no line, J1 4 (base: 7). The relay
   lingers on L, held by make, so ctl stays open and no send fails.
7. stop/close · SIGINT in 4.4.1's handler at "read done" re-entering close(w) · one close per fd. Held by the
   exchange (the re-entered close sees g_ctl -1). Measured: all three makes vfork (16-17 CLONE_VM per 8 jobs);
   close()'s exchange must be pid-guarded like count(), or a vfork child closing a gate fd number takes make's
   g_ctl. **Low**, not reproduced.
8. st · the relay's exec errno and mid's pid on one pipe in either order · g_relay names the relay. **Low**: the
   line's text only.
9. capacity · soft fd limit 901-903 · the gate needs 4 fds >= 900 with L; high()'s fallback runs only at soft
   <= 900. **Low, pre-existing.** Base ungated at 901-902, prototype at 901-903; the line is said.
10. no /proc · the relay's vault_open(W,W) fails, `return 2` before `r`: ungated with the line (today silent
    serial). Held.
11. EINTR in the `r` poll · remaining time recomputed. No signal source at the seed (mid's exit signal 0, relay a
    grandchild). Not reproduced; held by reasoning.

Tried with no break: SIGKILL of make inside the wait; relay death before `r` (/bin/false shape: EOF first).
Not tried: pid reuse (only the line uses g_relay), scale beyond -j2000.

### Pass 2

Prototype `brk-relay/proto2/`: base sources patched to the revised Routes of 1926, 1798, 1910 and 1942. That means
one deadline from socketpair to `r`, `e` on done, MSG_DONTWAIT seeds with owed bytes, and a death after `r` that
drains and swallows. It also means `attached` only after a `+`, the shared tail, relay_main's L, and dup3 onto 700.
`cell2.py` gains AUDIT=1, which refunds a dead relay's open rows into the vault as the broker's audit does.

Pass-1 cells re-run:

- \#1: `r` at 1100 and 1300 ms gives "runs ungated", peak 8, and 0 `attached` rows. At 900 ms the make stays
  gated: peak 4, 1 row. **Restored.**
- \#2: with the relay's exec held 2.5 s, the poll times out at 1.000 s (strace -tt), followed by the line.
  **Restored.**
- \#3: -j2000 with the relay SIGSTOPped after `r` ends in 1.21 s with the stop line; no send waits.
  **Restored.**
- \#4, #5: the relay killed after its first copy at -j8, -j300 and -j2000 gives rc 0, one "died" line and no
  INTERNAL. **Restored.**

New:

1. death after `r` · the relay SIGKILLed while a `+` sub-make of the gated make (a client of its pool) holds
   copies · the Invariant "no copy of a dead relay's token circulates beyond one read". **Medium,
   pre-existing (narrowed, not closed).**
   - The gate drains once and swallows make's own returns.
   - The sub-make reads and writes the pool directly, so its copies keep circulating after the audit refunds
     their tokens.
   - Shape `client`, 4.4.1, 6 jobs of 1.2 s, relay SIGKILL at 0.6 s and at 1.3 s, audit refund 3:
     max(running + free) 7 on the prototype, 7 on base.
   - Either name `+` sub-makes as a residual, or the audit must not pay while the dead relay's make lives.
2. seed · the relay descheduled just after `r` (on a loaded host) at -j >= 280 · owed `+` reach the relay.
   **Low, new.** Owed bytes are retried only on the next send and at the stop, and after the seed there is no next
   send.
   - Vault of 400, -j400, 400 jobs of 6 s, relay 50 ms late to its loop: peak 279 against 400 when it is not
     late. Make takes 13.27 s against 10.04 s, nothing is said, and the `attached` width reads 400 because the
     stop flushed the owed bytes.
   - Fix: flush owed bytes at the poll(done, 0) that runs before each of make's pool reads.
3. death check · TERM to the relay alone · the "died" line is false. **Low, new.** The relay is alive in its tail
   with done closed. Both lines appear ("signal 15: feeding stops; 3 tokens held", then "relay died"). J1 stays 4
   on 4.4.1 and 4.3.
4. stop · owed flush racing the stop byte with the relay stalled. Held: the `.` cannot pass the owed `+`, the
   gate waits ANSWER_MS and says the line, and the counted EOF answers (-j2000: rc 0, no INTERNAL).
5. high()'s new fallback · at soft 761 the gate's L lands on fd 700 in every recipe, where `relay N`'s dup3 lands
   too. **Medium**, counted under UX-1942 pass 2 #1.

### Pass 3 (owed flush re-check)

- proto3 flushes owed `+` at every pre-read check. Vault 400, -j400, relay 50 ms late after `r`: peak 400 and
  10.08 s (pass 2: peak 279, 13.27 s). **Restored.**

## Required Fix

A relay that exits before it answers lets the seed through with one `bga:` line, as a relay that cannot start does;
`stop()` closes each fd once, and `count()` runs only in make's own process.

## Out of Scope

A relay that never answers (`UX-1798`) and one that returns tokens while orphans run (`UX-1910`).

## Acceptance Test

`pytest tests/unit/test_a_make_that_mints_its_own_pool_is_fed_from_ours.py -k "does_not_answer_r"`, its `/bin/false` cell
(`BGA_TOKEN=/bin/false`): peak 1 and one `bga:` line naming the ungated make, on 4.2.1, 4.3 and 4.4.1; the exit cells
(`/bin/false`, `no attach`, `vault`, `done`) start the first job within 0.5 s of the parse (measured 0.003-0.024 s), the
deadline cells (`held`, `late r`) within ANSWER_S + 0.1 (measured 1.004-1.005 s).
Mutation: `poll(&p, 1, left)` at jsgate.c:678 made `poll(0, 0, left)`, the early-exit check removed: the 4 exit cells
x 3 makes red (12 failed, 6 passed; first job at 1.004 s, bound 0.5).

## Outcome (round 213, 2026-12-12) — 🟢 Done

**Premise:** held. A relay that starts and exits at once left make serial with nothing said; an unanswered `r` ran make ungated with no line.

### The gap, measured

Recorded in the task file (the lane's measurement): `/bin/false` relay, peak 1 and no line; the exit cells started their
first job within 0.5 s of the parse. Not re-run by the closer.

### After

```text
$ python3 -m pytest tests/unit/test_a_make_that_mints_its_own_pool_is_fed_from_ours.py -q -p no:cacheprovider
105 passed in 369.51s (0:06:09)
$ python3 -m pytest tests/unit/test_a_minted_pools_books_hold_under_every_fault.py -q -p no:cacheprovider
190 passed in 266.67s (0:04:26)
```

The `r` answer is bounded by `ANSWER_MS`; the exit cells start within 0.5 s, the deadline cells within `ANSWER_S + 0.1`
(recorded measurements 0.003-0.024 s and 1.004-1.005 s). Both files pass in full.

### Mutations (recorded by the lane, not re-run by the closer)

| mutation (as the task file records it) | reddened |
|---|---|
| spawn back to `st`'s EOF (`/bin/false`) | peak 1, no line |
| `st` read unbounded | held exec: 1.5 s |
| `attached` on every path | the 1.1 s cell: 1 row |
| blocking sends (`-j300`) | make waits for SIGCONT |
| no drain after a death (`-j2000`) | INTERNAL, or running + free 5 |
| no death check | no line |
| the exchange without the pid guard, or without the exchange | two closes of 900+ |
| `count()` without the pid check (vfork) | a seed byte through |
| `high()`'s old fallback test (901) | ungated |

### Deviation from the Required Fix

None recorded. The lane's own review fixes (a late `r` writing `attached`, an unbounded `st` read, blocking sends) are in
the commit `673240791`.
