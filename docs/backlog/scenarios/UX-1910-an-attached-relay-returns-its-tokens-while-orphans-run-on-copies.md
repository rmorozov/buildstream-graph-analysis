# UX-1910: an attached relay returns its tokens while orphaned jobs still run on their copies

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** UX-1854 | **Found by:** round 206's breaker, 2026-12-06 | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_a_minted_pools_books_hold_under_every_fault.py`, `tests/unit/test_an_attached_relay_feeds_a_pool_it_did_not_make.py`, `tests/unit/test_a_make_that_mints_its_own_pool_is_fed_from_ours.py`, `tests/unit/test_a_sandbox_exit_leak_does_not_stop_the_broker.py`, `tests/unit/test_a_row_names_a_token_of_the_injected_pool.py`

## Motivation

Design §3.4 has the relay send every token home on ctl EOF or a caught signal. When make is SIGKILLed its jobs run on
as orphans on the copies they read, so the vault is whole while copies are still out: J1 says copies out never exceed
the relay's open rows, and here open rows are 0 with 3 copies out. Measured on the breaker's scripts
(`scratchpad/b206`): `sigint_refill.py m441 1 SIGKILL` reads running + free = 6 against a pool of 4 (3 of 3);
`chain.py` with any make of 4.4.1 > 4.3 > 4.4.1 SIGKILLed, 7; the relay sent TERM or INT, 6-7. An ungated make
SIGKILLed reads 4 (its tokens leak to the audit instead).

## Decomposition

surfaces: the attach stop path in `tools/jobserver/client/token.c`; design §3.4
guards: make 4.3 and 4.4.1 SIGKILLed mid-build, each make of the nested chain, the relay sent TERM/INT/HUP
track: judgement — a token goes home only for a copy read back, or once the pool has no writer left

## Decision

Lane B, third, after UX-1798: the relay's stop no longer refills, so its tail is books only. This row shares its rule
with UX-1911: one rule for when any relay, attach or `relay N`, gives a parent token home, at every level of a chain.
The owner accepted the lifeline fd (Ruslan, 10:11Z). (Revised after breaker pass 1.)

```text
Route:     (revised after pass 1)
           A parent token goes home once: against a copy read back from the pool it fed, or after that pool's
           lifeline closes. Both relays share one tail, tail(struct relay *, int life), in token.c.
           (1) Lifeline, attach relay. spawn() makes a pipe L:
               - its write end stays in make at high(), without FD_CLOEXEC, so every process make forks after the
                 spawn holds it;
               - its read end goes to the relay as `--life FD`, which attach_main requires;
               - stop() closes make's own L before the stop byte.
           (2) Lifeline, `relay N` (relay_main). It makes L before its fork. The child make inherits the write end,
               and the relay closes its own copy after the fork. relay_main is the `make` on PATH that every $(MAKE)
               reaches, so the fork-time L is the only one this path gets.
           Attach relays keep no other L (keep_only). relay_main keeps any L it inherited. It holds copies of that
           pool, so the relay above it must wait for it.
           (3) The tail runs on the stop byte, ctl EOF, a caught TERM/INT/HUP, or relay_main's reap of its child:
               - it feeds no more, and says one line on a caught signal: "bga: make-relay: <sig>: feeding stops; <n>
                 tokens held until make's children leave";
               - it reads back what is idle, but never more than r.held (UX-2040);
               - an attach relay closes done there on the stop byte. On ctl EOF and on a signal it keeps done open
                 until it exits, so the gate's death check is never false (UX-1926 pass 2 #3);
               - then each tick it polls the pool and L. One token goes home per copy read back while held > 0, and
                 the rest go when L reports POLLHUP. It exits as soon as held reaches 0, re-raising a caught signal.
           (4) relay_main never holds the outer make's recipe on L. After its reap, with held > 0, it hands the tail
               to a detached holder, in the protocol's lose-not-mint order (jobserver-protocol.md:31):
               - It double-forks. The holder sets stdio to /dev/null and keeps only its vault, its own pool and L's
                 read end. The ledger is opened per row, by path.
               - relay_main writes `release` for `held` (audited relays only; a nested relay_main books none). Only
                 after that row has landed does it write `g` on a hand pipe, close it, and exit with its child's
                 status, as base does.
               - The holder waits for `g`.
                 - EOF without `g`: it exits giving nothing. Either relay_main's rows are still open and the audit
                   pays them once, or they were closed and the tokens are lost until the sandbox_exit refund.
                 - After `g`: it writes `acquire` for `held` under its own pid, with its own start read from
                   /proc/self/stat. A refused acquire sends the tokens home at once, as relay_take does.
               - The holder then runs the tail on L, with no bound, and dies with the sandbox.
               A kill anywhere in the hand-off loses tokens; none is minted.
Rejected:  - Keeping the tokens at ctl EOF for the leak audit. The audit pays when the holder's pid is gone, so the
             orphans still run on refunded copies.
           - The pool's own writers as the end. Plain-recipe orphans hold no pool fd.
           - A /proc walk per tick. Orphans reparent at make's death, so it misses them.
           - An environment tag: as visible to recipes as the fd, and it needs a /proc scan.
           - relay_main waiting on L in the foreground (pass 1's route). A daemon in the dead make's tree held the
             outer make 21 s, and `sleep infinity &` held it forever.
           - A bound on the tail's wait. It gives tokens home while orphan compiles run (J1), at whatever the bound
             is.
           - A detached tail with no row transfer. The holder's pid changes, so the audit refunds relay_main's rows
             while the tail still holds the tokens.
           - The holder's acquire first, then relay_main's release (pass 2's order). A kill between the two leaves
             both rows open: the audit pays relay_main's, and the holder gives the same tokens home (vault 6 against
             a seed of 3).
           - One atomic transfer row. It needs a broker change, which is out of this lane.
           - relay_main giving everything home at reap (today): 5 under 4, 7 on the chain.
Files:     - tools/jobserver/client/jsgate.c (1-14, 48-58, 317-377 spawn, 465-509 stop and close)
           - tools/jobserver/client/token.c (20, 614-624 usage, 802-931 relay_main's L, fork and reap, 967-1072
             attach_main's `--life` and tail, plus the shared tail())
           - docs/design/jobserver-protocol.md (31, 32, 295: the holder's rule)
           - tests/unit/test_an_attached_relay_feeds_a_pool_it_did_not_make.py (1-10, 162-176, 198-208)
           - tests/unit/test_a_relayed_makes_plain_line_gets_the_relays_fifo.py (1-10: a `relay N` cell with its
             child SIGKILLed)
           - tests/unit/test_a_make_that_mints_its_own_pool_is_fed_from_ours.py (341-370: recipes see plain's fds
             plus L; 401-431: running + free)
           - tests/unit/test_a_minted_pools_books_hold_under_every_fault.py (1-15, 121-236)
           - tests/minted_fault.py
           - tests/unit/test_a_sandbox_exit_leak_does_not_stop_the_broker.py (one cell: a live holder across a
             sandbox exit)
           - tests/unit/test_a_row_names_a_token_of_the_injected_pool.py (the attach site passes `--life`)
Size:      270
Guard:     The UX-1857 walk gains a vault sampler (FIONREAD every 5 ms, stamped) and one claim: running + free <=
           POOL at every sample. Cells:
           - make SIGKILLed at each make site with jobs running;
           - each make of the nested shape SIGKILLed;
           - a nested shape through `+$BGA_TOKEN relay 4 -- $(MAKE)`, with its sub-make SIGKILLed;
           - the relay sent TERM, INT and HUP at each relay site, with jobs that log their end on a signal (a trap),
             so a killed job is never counted as running;
           - `relay N`'s child SIGKILLed and SIGTERMed with `(sleep 20 &)` and `sleep infinity &` in its tree: the
             outer recipe ends within one tick of the reap, and J1 holds until the orphans end;
           - a recipe that holds L in a daemon (`(sleep 3 &)`) under a clean stop: the relay exits at held 0 and
             does not wait for the daemon.
           At quiescence: vault == seed, no open row.
           The attach unit test, with a reader holding 3 copies and L and ctl's writer SIGKILLed:
           - vault 0 + 3 open rows;
           - one copy back: vault 1;
           - L closed: vault 3, rows 0.
           The `relay N` cell: child SIGKILLed with 3 orphans, running + free <= 4, vault whole once they exit.
           The hand-off cells (breaker's hold.py, with a simulated leak audit every 20 ms):
           - relay_main SIGKILLed before its release, between its release and `g`, and after `g`;
           - the holder SIGKILLed before its acquire;
           - a process-group KILL in each of those windows;
           - `relay 4 -- $(MAKE) 2>&1 | cat` with a stdio-redirecting daemon: the outer make ends within a tick of
             the reap.
           The claim in every cell: vault <= seed at all times, with no mint; at most `held` lost until the
           sandbox_exit refund.
           The broker cell: a live holder with open rows across its element's sandbox exit. The missing tokens are
           paid once under sandbox_exit, the holder's acquire is closed, and there is no second refund.
Mutation:  Each of these turns red:
           - every token home at ctl EOF (the sampler reads 6-7);
           - relay_main home at reap (the wrapper cell reads 5);
           - home at POLLHUP without the per-copy reads (the "one copy back" step);
           - L kept CLOEXEC (POLLHUP while recipes run);
           - the tail waiting for POLLHUP at held 0 (the daemon cell lingers 3 s);
           - relay_main's tail in the foreground (the daemon cell: 21 s);
           - the holder's acquire before relay_main's release (a kill in the window: vault 6, a mint);
           - the holder acquiring on EOF without `g` (relay_main killed before its release: a mint);
           - the holder keeping relay_main's stdio (the `| cat` cell: 21 s);
           - the holder's rows without start (a reused pid holds the holder alive).
           The UX-1857 mutation "keeps its tokens on ctl EOF" stays red.
Class:     product (R4)
Invariant: - J1 at every instant: running + free <= pool.
           - Per relay: each parent token read is given home at most once, and copies out of its pool are <= r.held
             while any process forked from its make lives.
           - Assumption: the relay dies with its sandbox's pid namespace (--unshare-pid, --die-with-parent), so it
             never outlives the sandbox_exit refund.
           Walk: SIGKILL of make (attach and relay N) with orphans at each site; TERM/INT/HUP of the relay at each
           site; the nested, wrapper and chain shapes.
           Residuals:
           - A recipe that closes L, or a fifo reopener that never held it, runs uncounted, as under plain make.
           - A relay, relay_main, or a hand-off holder SIGKILLed at any point has its rows refunded while copies
             circulate (pre-existing; UX-2043's class).
           - A kill inside the hand-off loses up to `held` tokens until the sandbox_exit refund. It never mints.
           - A daemon holding L keeps the detached holder's tokens out until the sandbox exits.
Proof:     - "Has every process that could hold a copy left?" POLLHUP on L's read end. The last close of L's write
             end sets it. Its holders are the make and what that make forked after L was made, relay_main
             included. An attach relay never holds it, and make no longer does after its stop.
           - "Is this token mine to give?" r.held, in a single-threaded process. After the hand-off, the holder's,
             and only once it has read `g` and its own acquire has landed. relay_main writes `g` only after its
             release has landed, and the holder alone reads it.
Split:     One track, after UX-2040, in the same worktree: opus medium (token.c). Its relay_main hunks sit next to
           UX-1942's (856-907), so 1942 merges first. Breaker pass 4 on the hand-off order before building.
Question:  none (the owner accepted the fd)
```

### Pass 1 answered

1. **High.** relay_main gave its tokens home at reap while orphans ran: 5 under 4, chain 7. Restored: J1 at every
   instant, for the `relay N` path too. relay_main gets its own L and the shared tail (Route 2, 3), and its recipe
   ends when its make's last orphan does.

2, 11. Held.

3. **Low.** A TERM to the relay alone was silent. The tail says one line on a caught signal.
4. **Low.** A recipe that closes L. It stays a stated residual.
5. **Low.** The tail exits at held 0 and never waits on L for nothing. Restored: no relay outlives its books. The
   daemon cell guards it.
6. **Low.** The Invariant now reads copies out <= r.held, not open rows (a copy relay books none).
7. **Low.** The fd claim reads "plain's fds plus L", wherever high() put it.
8. **Low.** Accepted by the owner.
9. **Low.** Stated as an Invariant assumption.
10. **Low, pre-existing.** A residual.

### Pass 2 answered

The pass-1 cells are restored on proto2: wrapper 4, chain 4.

1. **Medium.** A daemon in a signal-killed sub-make's tree held the outer make (21 s, or forever). This is answered
   by the daemon rule, not a bound. relay_main hands its held tokens to a detached holder: acquire under the
   holder's pid, then relay_main's release, then relay_main exits with its child's status (Route 4).
   - Restored: liveness (the outer recipe ends when its make does, as base), and J1, since the tokens stay out
     while the orphans run.
   - A bound would trade J1 for a number.
2. **Low, pre-existing.** The residual now covers relay_main killed at any point, under UX-2043's class.
3. **Low.** The guard instrument. Jobs log their end on a signal by a trap, so the TERM/INT/HUP cells read real
   running.
4. Answered in UX-1942.

### Pass 3 answered

1. **High.** relay_main was killed between the holder's acquire and its own release: vault 6, a mint. Restored:
   lose-not-mint (protocol:31), so each parent token goes home at most once.
   - The order is now release, then `g`, then the holder's acquire (Route 4).
   - The holder gives nothing on EOF without `g`.
   - The breaker measured this order: no kill gives J1 4, vault 3, no refund; a kill in the window loses 3 and
     mints none.
   - My pass-2 reason for acquire-first did not reproduce, and that mutation is replaced.
2. **Medium.** The holder kept relay_main's stdio and fds (21 s through `| cat`). Restored: the outer recipe ends
   as on base. The holder keeps only its vault, its pool and L's read end, with stdio on /dev/null.
3. **Low.** The residual now names the holder (UX-2043's class).
4. **Low.** The holder dying before its acquire is now stated: the tokens are lost until the sandbox_exit refund,
   with no fallback. A foreground fallback cannot tell a missing acquire from a landed one, so it could mint.
5. **Low.** The holder writes its own start, so a reused pid never keeps a dead holder alive.
6. **Low.** The broker cell above holds a live holder across a sandbox exit: one sandbox_exit refund and no
   second.
7. **Low.** A residual, as stated; #6's cell now measures its backstop.

### Pass 4 answered (session)

No new High. Medium 1: a refused holder acquire keeps its tokens with no ledger row (J1 held at 4 in the breaker's
EFBIG cell) and gives them home when the lifeline closes by plain writes to the pool, never relay_give, so no
release row follows an acquire that never landed. Low 2: relay_main writes `g` with quiet_write (SIGPIPE ignored,
EPIPE read as "holder gone"); make's status is its exit status. Low 3: the holder closes every other fd with
close_range(3, ~0U), keeping vault, own pool and the lifeline read end by dup to known slots first. Low 4: UX-2043's
class. Cells: the EFBIG holder (prlimit --fsize=1), the dead holder before `g` (exit status kept), an inherited fd 1500.

## Attacks

### Pass 1, on the first Decision

Prototype and harnesses as in UX-1926-attacks.md. `cell2.py` samples the vault's FIONREAD every 5 ms against the
jobs log (`date +%s.%N` at each job's start and end); the claim is running + free <= 4.

1. give-back · a `relay N` wrapper (relay_main, the `make` on PATH that every `$(MAKE)` reaches in a sandbox)
   whose child make is SIGKILLed while its recipes run · J1 at every instant. **High, pre-existing code, inside the
   Decision's invariant.** relay_main gives every parent token home when its child is reaped; the gated make above
   hands them out again (or R1 reads them back as copies) while the orphans still run on the sub-pool.
   Reproduced, 4.4.1 top -j8 gated, `sub: ; +@$BGA_TOKEN relay 4 -- $(MAKE) -f in2.mk`, 1.2 s jobs, sub-make
   SIGKILL at 1.6 s: max(running + free) 5 on the prototype and on base. Same shape with `+@$(MAKE)` (the sub-make
   gated directly): 4 on the prototype, 5 on base. Three-level chain through the wrapper, mid SIGKILL: 7 on the
   prototype (two runs) and base; without the wrapper: 4. The rule needs relay_main too: a lifeline its child
   inherits, the rest home at POLLHUP, not at reap.
2. tail · make SIGKILLed at 0.3 s with 1 s jobs running (4.2.1, 4.3, 4.4.1; plain and nested) · J1. Held on the
   prototype: 4 in every cell; the mutation "every token home at ctl EOF" 7; base 7. The sampler reddens it.
3. tail · TERM to the relay alone while make lives · J1 held (4 against base 7), but the relay lingers on L held
   by make, make slows (2.06 s against 1.04 s) and nothing is said. **Low**; see UX-1926 #6.
4. lifeline · a recipe closes L (`exec 903>&-`, SHELL=bash) and make is SIGKILLed · the stated residual: 7.
   `exec 990>&903` (a dup) holds: 4. dash cannot name an fd >= 10. **Low**: under a `fifo:` auth a process with
   L closed reopens the pool by path, so the uncounted width is a sub-make's, not one job's.
5. lifeline · a daemon holds L (`(sleep 3 &)`) · clean stop: every copy is read back, held 0. **Low**: "then
   exits" after POLLHUP would keep a relay (and make's stderr) alive for the daemon's life; say "exits at held 0".
6. invariant text · "copies out <= its open rows": a copy relay books no row (UX-1855's book_injected_only), so
   per relay the bound is r.held. **Low.**
7. capacity · L through high(): soft 64, 512, 900 hold (prototype, J1 4 after make SIGKILL); soft 901-903 go
   ungated (UX-1926 #9); the guard's "one fd >= 900" is false under a soft limit <= 900. **Low.**
8. the Question · every recipe sees fd 903, a pipe's write end (prototype `ls /proc/self/fd` in a recipe:
   `0 1 2 3 903`; base `0 1 2 3`); a test suite asserting its fd table sees it. **Low**, suspect.
9. pid namespace · a relay lingering past the sandbox's `sandbox_exit` refund would give home twice; held while
   buildbox-run passes `--unshare-pid` and `--die-with-parent` (strings of the BuildStream 2.4.0 wheel's
   buildbox-run). **Low**, suspect.
10. a relay SIGKILLed in its tail with orphans running: the audit refunds its rows while copies circulate.
    **Low, pre-existing**: its sources (OOM, a pgrp KILL) take the orphans too, mostly.
11. two orders · a copy read back and L's POLLHUP in one tick: one counter (r.held), either order once. Held.

Not tried: pid reuse (L is a kernel object, no pid read), 1000x holders.

### Pass 2

Prototype `brk-relay/proto2/` (see UX-1926 pass 2).

Pass-1 cells re-run:

- \#1: wrapped sub-make SIGKILLed at 1.6 s gives max(running + free) 4 (pass 1: 5). Direct nested gives 4.
  **Restored.**
- The chain through the wrapper (mid SIGKILL; R2 held, then continued at 0.7 s or after quiet; top SIGKILL;
  wrapper SIGKILL) gives 4 in all five cells (pass 1: 7).
- relay_main SIGKILLed mid-run, and in its tail after its sub-make's SIGKILL: 4. A nested relay_main books no
  rows, and R1 waits on L1, which the orphans hold.

New:

1. relay_main's tail · its child make dies by SIGTERM or SIGKILL with a daemon in its tree (`(sleep 20 &)` in
   in2.mk) · the outer make's recipe ends. **Medium, new: liveness on a failure path.**
   - A make that dies by a signal returns no tokens, so held > 0. The tail then waits for L's POLLHUP, which the
     daemon holds.
   - The outer make took 21.2 s (TERM) and 21.2 s (KILL) against 2.41 s on base. With `sleep infinity &`, or an
     Xvfb a TERMed test left behind, the element hangs until the sandbox is cancelled.
   - Bound the tail's foreground wait, or detach the tail once the child is reaped and the books are named.
2. the shared tail · a top-level `relay N` (injected pool, audited rows) SIGKILLed at any point, not only in its
   tail · its rows are refunded while its child runs on copies. **Low, pre-existing:** 7 on the prototype and on
   base (audit simulated). The residual says "in its tail"; for relay_main it applies whenever relay_main is
   killed.
3. guard instrument · a job killed by TERM or INT never writes its "-1", so the jobs-log sampler counts it as
   running forever. My TERM cells read 5 with no real excess (2 unmatched starts). **Low**: the walk's
   TERM/INT/HUP cells need jobs that log their end on a signal (a trap), or a /proc count.
4. dup3 onto 700 closes the gate's L at soft 761: J1 5. **Medium**, counted under UX-1942 pass 2 #1.

### Pass 3

Prototype `brk-relay/proto3/`: proto2 plus Route 4's hand-off. relay_main double-forks a holder; the holder writes
`acquire held` and acks on a pipe; relay_main writes `release held` and exits with its child's status. Two knobs:
BRK_HANDOFF_PAUSE_MS widens the window between the two rows, and BRK_RELEASE_FIRST reverses the order.

Harness `brk-relay/hold/hold.py`:

- a top-level `relay 4 -- make 4.4.1` on an injected, audited pool (vault 3);
- the child make SIGKILLed at 0.4 s with 8 jobs of 1.2 s running (the jobs trap TERM and log their end);
- a simulated leak audit that refunds each gone pid's open rows every 20 ms, as `_audit_wrapper_leaks` does;
- a vault sampler every 5 ms.

Re-run first:

- Hand-off with no kill: relay_main exits at 0.41 s, J1 4, vault 3, no refund. The daemon cells (`(sleep 20 &)`
  under a sub-make SIGTERMed or SIGKILLed) end the outer make in 2.41 s (pass 2: 21.2 s), J1 4. **Restored.**

1. hand-off · relay_main SIGKILLed between the holder's `acquire` and its own `release` · each parent token goes home
   at most once. **High, new.**
   - The audit refunds relay_main's open rows, and the holder later gives the same tokens home at POLLHUP.
   - Result: vault 6 against a seed of 3 (3 tokens minted for the rest of the run), J1 7.
   - With both killed in the window (a process-group KILL), both pids are refunded: J1 10, vault 6.
   - The real window is one ledger append wide; the pause only widens it. The walk class that kills relays at a
     ledger write reaches it.
   - The order breaks the protocol's own rule. docs/design/jobserver-protocol.md:31: a SIGKILL between a row and
     its counterpart "loses that one token ... writing either row on the other side would mint".
   - The Decision's mutation says release-first gives "the audit reads 0 held: a refund, J1 5". That did not
     reproduce. With release first and no kill: J1 4, vault 3, no refund. With relay_main killed between its
     release and the holder's acquire: J1 4, vault 0, which is the documented "lose" direction.
   - Fix within the lane: release, then the holder's acquire. Or one atomic transfer row, which needs the audit.
2. holder · it keeps relay_main's stdio (and every other fd relay_main had) · the outer recipe ends as on base.
   **Medium, new: liveness.**
   - Setup: `+$BGA_TOKEN relay 4 -- $(MAKE) ... 2>&1 | cat`; the sub-make SIGKILLed with a daemon that
     redirects its stdio (`sleep 20 </dev/null >/dev/null 2>&1 &`).
   - Outer make 21.23 s on the prototype against 2.44 s on base: the holder holds the pipe's write end.
   - With the holder's 0-2 on /dev/null: 2.44 s.
   - The same holds for any inherited fd, such as a `flock` lock fd, which stays locked until the daemon exits.
   - Fix: the holder keeps only its pool, vault and L read end, with stdio on /dev/null.
3. holder SIGKILLed after the hand-off while orphans run · the audit refunds its rows: J1 7, vault 3 at the end.
   **Low, residual:** UX-2043's class. Name the holder in the residual next to relay_main.
4. holder dies before its `acquire` (or its ack never arrives) · the Route does not say what relay_main does.
   Releasing anyway leaves the tokens with no open row and no bytes: never home. **Low**, design gap. The prototype
   falls back to the foreground tail.
5. pid reuse · the holder's rows carry no `start`, because BGA_TOKEN_START names relay_main's pid, so they key
   `(pid, inv, pidns)` (protocol:41-50). A dead holder's reused pid reads as alive, and its refund waits for
   sandbox_exit: the safe direction. **Low.** Fix: the holder writes its own start (proc_start of /proc/self/stat).
6. sandbox exit while the holder waits · the holder dies with the pid namespace. From a code read of
   `broker._drain_proxy`, the element's missing tokens move to `sandbox_exit` once, and `_close_holders_of` closes
   the holder's acquire with no second refund. **Not measured:** no test holds a live hand-off holder across a
   sandbox exit, and the broker was not run here. **Low**, guard gap.
7. a lifeline whose last holder is a daemon that never exits (`sleep infinity &`) · the tokens stay out until the
   sandbox exits. The backstop is #6's refund, from code and not measured. Most such builds fail at the killed
   sub-make anyway. Under `-k` or a `-` recipe, the element runs the rest of its build `held` tokens short.
   **Low**, residual as stated.

### Pass 4

Prototype `brk-relay/proto4/`: proto3's gate with the Pass 3 answered hand-off. relay_main does release, then
`g`, then the holder writes its acquire with its own start. The holder gives nothing on EOF without `g`. It has
stdio on /dev/null and keeps vault, own pool, L and the hand read end. Knobs:

- BRK_PAUSE_BEFORE_RELEASE, BRK_PAUSE_BEFORE_G, BRK_HOLDER_PAUSE_BEFORE_READ and BRK_HOLDER_PAUSE_BEFORE_ACQ,
  each 600 ms;
- BRK_HOLD_ON_REFUSED_ACQ.

Harness `brk-relay/hold/hold.py`, as in pass 3 (vault 3, J1 bound 4, audit every 20 ms). Refused writes are made by
`prlimit --fsize=1:1` on one pid inside its window (`hold/fsz.py`), which gives EFBIG.

Windows, each `J1 max / vault_end / refunds`:

| window | relay_main KILL | holder KILL | both (process-group KILL) |
|---|---|---|---|
| no kill | 4 / 3 / none | | |
| before release | 7 / 3 / 3 to relay_main | | 7 / 3 / 3 to relay_main |
| release to `g` | 4 / 0 / none (lose) | | 4 / 0 / none |
| `g` to acquire | 4 / 3 / none | 4 / 0 / none (lose, as stated) | 4 / 0 / none |
| after acquire | | 7 / 3 / 3 to holder | 7 / 3 / 3 to holder |

- No cell ends above vault 3, so there is no mint. Every 7 is the audit paying while orphans run: UX-2043's class.
- `g` buffered while the holder is not yet reading (read pause 600 ms): 4 / 3. With relay_main killed after `g`:
  4 / 3. **Holds.**
- Holder rows carry `"start":490328`, its own, so a reused pid cannot stand in for it. **Holds.** Not run with no
  /proc: start is 0, so no start is written and the pid alone keys it. That is the pass-3 safe-direction delay,
  still a suspect.
- The `2>&1 | cat` daemon cell (quiet daemon) takes 2.44 s against 21.23 s in pass 3. **Restored.** A non-quiet daemon
  takes 21.23 s on proto4 and 21.23 s on base: the daemon's own stdout, pre-existing, not this lane.

1. Refused holder acquire · "sends the tokens home at once, as relay_take does" · J1. **Medium, new.**
   - Setup: EFBIG on the holder's acquire. With home at once: J1 7, vault 3, no refund. With the tokens kept and no
     row (BRK_HOLD_ON_REFUSED_ACQ): J1 4.
   - relay_take's refused token has no copy out. The holder's tokens are copied into make's pool and held by orphans
     still running. The copies that come back later go nowhere, so there is no lasting mint, but J1 breaks for the
     orphans' lifetime on one failed write with no signal.
   - Read literally as relay_give, the path writes `release` rows for an acquire that never landed, which drives
     the ledger negative. The prototype's first build did that: 3 release rows, all refused, then lost.
   - Fix: keep the tokens with no row and give them home at POLLHUP with no rows. Or lose them (protocol:31).
2. relay_main writes `g` with a bare write(): the holder is dead before reading, so the write gets EPIPE and the
   caught SIGPIPE is left pending. **Low, new.**
   - Measured: relay_rc -13, where make's status was 137. A make that exits 0 with orphans would fail its recipe.
   - Fix: quiet_write.
3. The holder closes fds 3..1023 only. **Low, new.**
   - Measured: an inherited fd 1500 (soft limit 4096) is still open in the holder, with fds
     `[0,1,2,3,6,7,1500]`; fd 1000 is closed. This breaks "keeps only vault, own pool and L".
   - Effect: a pipe or lock above 1023 is held until the orphans end.
   - Fix: close_range(3, ~0U) around the kept fds.
4. Refused `release` (EFBIG on relay_main before release) · no `g` is sent, which is correct. **Low, residual,
   pre-existing path** (relay_give's refused row on base).
   - The holder gives nothing. The audit refunds relay_main's 3 while orphans run: J1 7, vault 3, no mint.

Tried, not reached:

- ENOSPC through /dev/full: the ledger must be a regular file, so EFBIG stood in for it;
- EIO;
- scale beyond 8 jobs.

## Required Fix

After make dies, a token the relay holds goes home only when its copy is back or no process can hold one.

## Out of Scope

A make killed with the gate inert; `UX-1911`'s late give-back.

## Acceptance Test

`test_a_minted_pools_books_hold_under_every_fault.py`, the walk cells on 4.3 and 4.4.1 where a relay or a make is
SIGKILLed: `read-row 0|2`, `copy 0|1|2`, `SIGKILL before the attached row`, `SIGKILL before its r`, `SIGKILL after r,
copies idle`, `SIGKILL inside the stop`, `nested, read-row 1`, `nested, top mid-feed`, `nested, its sub-make`, `wrap, top
mid-feed`, `wrap, its sub-make` and `wrap at soft 761, top`: running + free <= 4 at every sample (the FIONREAD sampler),
vault whole once the orphans exit. Mutation: send every token home at ctl EOF (red).

## Outcome (round 213, 2026-12-12) — 🟢 Done

**Premise:** held. An attached relay returned its tokens while orphaned jobs still ran on their copies: 5 under 4, chain 7.

### The gap, measured

Recorded in the task file: `relay_main` gave its tokens home at reap while orphans ran (5 under 4, chain 7). Not re-run by
the closer.

### After

```text
$ python3 -m pytest tests/unit/test_a_minted_pools_books_hold_under_every_fault.py -q -p no:cacheprovider
190 passed in 266.67s (0:04:26)
$ python3 -m pytest tests/unit/test_an_attached_relay_feeds_a_pool_it_did_not_make.py -q -p no:cacheprovider
9 passed in 5.23s
$ python3 -m pytest tests/unit/test_a_make_that_mints_its_own_pool_is_fed_from_ours.py -q -p no:cacheprovider
105 passed in 369.51s (0:06:09)
$ python3 -m pytest tests/unit/test_a_sandbox_exit_leak_does_not_stop_the_broker.py -q -p no:cacheprovider
6 passed in 0.60s
```

A stopped relay gives a token home per copy back; the rest at its lifeline `L`, which is at least 900 (`e21033400`,
`de774a040`). The owner accepted one inherited fd on 2026-12-11 10:11Z; the attach relay runs quiet_stdio in its tail
(`d21858660`). All four files pass.

### Mutations (recorded by the lane, not re-run by the closer)

| mutation (as the task file records it) | reddened |
|---|---|
| every token home at `ctl` EOF | the sampler reads 6-7 |
| `relay_main` home at reap | the wrapper cell reads 5 |
| home at POLLHUP without the per-copy reads | the "one copy back" step |
| `L` kept CLOEXEC | POLLHUP while recipes run |
| the tail waiting for POLLHUP at held 0 | the daemon cell lingers 3 s |
| `relay_main`'s tail in the foreground | the daemon cell: 21 s |
| the holder's acquire before `relay_main`'s release | a kill in the window: vault 6, a mint |
| the holder acquiring on EOF without `g` | relay_main killed before its release: a mint |
| the holder keeping `relay_main`'s stdio | the `\| cat` cell: 21 s |
| the holder's rows without start | a reused pid holds the holder alive |

### Deviation from the Required Fix

None against the Required Fix. The UX-1857 mutation "keeps its tokens on ctl EOF" stays red. The chain walk is
timing-sensitive (UX-2052).
