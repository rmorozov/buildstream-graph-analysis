# UX-2140: the pool withdraws only its own share of CPU pressure

**Priority:** High | **Status:** 🔴 Not Started | **Depends on:** UX-2354 | **Found by:** UX-2016's Decision (round 217, 2026-12-11) | **Serves:** R4, R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** owner:CodSpeed x64

**Guard:** tests/unit/test_the_pool_withdraws_only_its_own_share_of_cpu_pressure.py, tests/unit/test_a_pending_withdraw_takes_the_schedulers_next_release.py

## Motivation

`UX-2016` measured why `auto32` lost 10.7% to `off32` on examples/13 (`UX-2009`): the 24 narrows are `pinned` and take no
token, the giant is the only token client, and the pool sat empty 183.3 of 193.2 s (4 vCPU repro, `--builders 16`):
`auto` opens at cores - builders floored at 0, and `cpu_psi` withdrawals answer load the pool does not own. Prototype B
(scratch only) read giant effective width 3.64 against off 3.68 and today's auto 3.05.

## Decomposition

surfaces: `tools/jobserver/controller.py` (the withdraw rule, two causes), `tools/jobserver/memory.py` (`joined_load()`
over the decisions tail), the walk in `tests/jobserver_harness.py`, `docs/design/jobserver-protocol.md`
guards: the scripted-tick cases in UX-2016's Decision table; the walk's per-row transition checks
gap: a CPU cause withdraws tokens whatever load caused the pressure
track: from UX-2016's Decision and `Amended:` line; the Files, Guard, Mutation, Invariant and Proof there are this row's

## Decision

One Decision for `UX-2140` and `UX-2221` (round 231): both rewrite the PoolController's withdraw. Architect (opus,
high), scratch prototype `scratchpad/q/arch/tree` (`proto2.diff`, 328 lines); 40 scripted ticks per case over real
FIFOs, the patched rows running the real `TokenResources` in a `MiniBst` on an asyncio loop (`bin/e5.py`).

```text
## main b1386cade (UX-2221's symptom)
w0 cap 1, ceiling 3, 16 ready pinned, busy 3     2->2  held 2->2 running 3->3  withdraw_held busy_over x40
all-pinned patched 8c, 32 pinned, psi 24         7->7  withdraw_held cpu_psi x40
## the route (pass 2 prototype)
w0                                               2->0  held 2->0 running 3->1  withdraw busy_over x2 (from: ticket)
   (pool, held, running): (2,2,3) (1,1,2) ... (0,0,1): held drops at the first release after each post
mixed patched 8c, 1 joined + 31 pinned, psi 24   7->7  hold outside_load x40
all-pinned patched 8c, psi 24                    7->7  hold outside_load x40   (UX-2016's own here: 7->0, running 8->1)
UX-2016's stock table (noharm, mixed 4c/8c, twogiants, 32 joined, memory psi, cold gate, own unknown, Broker): unchanged
breaker a1 (1-2 ticks outside the sandbox, 200 ticks) 7->7 (pass 1: 7->0); a5/a9 memory PSI 10.5/9.5: 0 reversals
e6 / e6_phase, 100 seeds, vault+held+W == pool each step: 0 red, 1088 moves
```

```text
Revised:   (pass 1) F1: the patched form reads no sandbox at all: own = pool + 1, target = capacity. Under the patch
           every job the pool's clients run is a pool token or bst's one floating slot: each build's token is its
           make's implicit slot. So pool + 1 bounds the pool's own load, and a CPU cause withdraws only while
           pool + 1 > capacity. Not B (the breaker's steer): B would only refine the target below capacity, where
           idle tokens cannot overload, and it adds a shared input with +-1 windows; each under-read posts a ticket
           and destroys a token, and nothing gives it back while PSI stays over. F2: under the patch, own_demand
           fills to capacity-1 for whichever reader waits; grant order is UX-2141/2142's. F3: own_demand needs 2
           ticks in a row, no memory-PSI-over tick and no memory withdraw in the last REVERSAL_TICKS, both forms.
           F4: the booking row keeps the posting reason. F5: the booking tick writes its gate and notes surplus; own
           is read after the booking; a CPU cause never posts with own unknown; stop() reads back only once the tick
           thread is joined. Install's new argument is in Files.
Route:     One withdraw policy. A CPU cause (cpu_psi, busy_over) withdraws only while own > target, else holds
           outside_load. Stock: own = pool + J, target = min(capacity, sum of max_jobs) over live unpinned sandboxes
           (UX-2016 with Amended). Patched: own = pool + 1, target = capacity. With no Broker, own < target, a vault
           read of 0, 2 ticks in a row and a quiet window, own_demand adds through the unchanged MemoryGate.
           Patched only: a due withdraw (memory_psi, or a CPU cause with own known and own > target) whose vault
           read is empty posts one ticket byte on a second FIFO. At its next release or settle the scheduler writes
           its release row, then reads the ticket without blocking: got one, the token is destroyed; none, the token
           goes home. Each tick starts by reading back the posted ticket: back, unspent; EAGAIN, spent: pool -= 1 as
           the tick's one move (from: ticket, the posting cause and reason), after which the tick writes its gate,
           samples the vault and notes surplus. stop() reads back the same way once the tick thread is joined. A
           withdraw takes from the vault first, then the scheduler's next release, never a make's running job.
Rejected:  B (builds running) as the patched target unit: see Revised. Patched target counting live sandboxes (pass
           1): a build outside its sandbox makes own > target and drains to serial (breaker a1: 7->0). The ledger
           form pool - S + L: S is shared with the audit thread, off by one in three windows, and an unreadable
           ledger makes own unknown more often. UX-2016's formula under the patch: target 0 all-pinned drains (e5:
           7->0, running 8->1). Many tickets counted by FIONREAD: a None reading stalls the books, the pool moves >1
           per tick. A cap file: the scheduler's destroys cannot be booked without a second counter. Writing the
           kept token home: the harvest reads it straight back (UX-2213 M2). Counting holds without taking them:
           under capacity 1 the pool never shrinks. Dropping own_demand under the patch: after a memory withdraw,
           outside load would hold the pool below its share until busy fell. Preemption: out of scope.
Files:     tools/jobserver/controller.py (both own forms; outside_load, own_demand in CONTROLLER_CAUSES; own_demand's
           2-tick count and quiet window; post, read back and book the ticket; stop's read-back; rows carry own,
           target, ticket/from) tools/jobserver/memory.py (joined_load(), stock only: live rows, starttime from the
           tick's one _proc_table, None on a row it cannot judge) tools/jobserver/bst_scheduler.py (Vault.tickets;
           install(..., tickets); release gives a waiting ticket its kept token; _put_token spends a ticket first)
           tools/jobserver/bst_patch.py (tickets_fd pops BGA_BST_PATCH_TICKETS, opens O_RDWR|O_NONBLOCK|O_CLOEXEC,
           must be a FIFO; on failure None and one say line) tools/jobserver/lifecycle.py (PoolSpec.patched; the FIFO
           in a mkdtemp 0700 directory outside bind_dir, named in env() only when patched; closed by _close_fds)
           tools/bst_native_build_tracer.py (patched passed to PoolSpec; an inherited BGA_BST_PATCH_TICKETS dropped)
           docs/design/jobserver-protocol.md examples/11-serial-giant/graviton_arms.sh tests/jobserver_harness.py
           tests/unit/test_the_pool_withdraws_only_its_own_share_of_cpu_pressure.py
           tests/unit/test_a_pending_withdraw_takes_the_schedulers_next_release.py
           tests/unit/test_the_pool_never_holds_more_than_its_ceiling.py
           tests/unit/test_the_controller_decisions_are_summarized.py
           tests/unit/test_the_bst_patch_refuses_moved_code.py (its stubs take install's 4th argument)
           tools/native_trace/bwrap_shim.py docs/guides/cli.md tests/unit/test_the_protocol_names_every_row_kind.py
           tests/unit/test_a_token_write_that_fails_part_way_is_booked_at_every_site.py
           tests/unit/test_every_token_write_is_counted.py tests/conftest.py
Size:      ~540 (controller 75, memory 30, bst_scheduler 22, bst_patch 14, lifecycle 15, tracer 6, arms 4, protocol
           20, harness 130, guards 225)
Guard:     test_the_pool_withdraws_only_its_own_share_of_cpu_pressure.py: the e5 stock table unchanged; patched mixed
           8c and all-pinned 8c hold outside_load 7->7; breaker a1 (1-2 ticks outside the sandbox, completions every
           tick, 200 ticks) 7->7; a7 (0.3-1 s staging and caching, 120-300 s) (7,8) throughout; a5 and a9 (memory
           PSI 10.5/9.5) 0 reversals; a6: count_memory_psi_withdraws counts the ticket bookings; a8: the gate is
           written on a booking tick; own unknown (stock) posts nothing.
           test_a_pending_withdraw_takes_the_schedulers_next_release.py (real FIFO, asyncio loop, MiniBst): capacity
           1, ceiling 3, 16 ready: held 2->1->0 at the first release after each post; stop() books a ticket spent
           after the last tick; a4's SIGKILL windows lose, mint 0.
Mutation:  patched target from live sandboxes (a1 7->0); own_demand without its 2-tick count or quiet window (a5: 25
           reversals); booking reason replaced (a6: 0); booking tick skips the gate (a8); stop skips its read-back
           (pool 2, not 1); release keeps its token while a ticket waits (w0 2->2); _spend_ticket peeks without
           reading (e6: AssertionError (0,0,0,0,1)); ticket read before the release row (a4/walk: surplus); a CPU
           post with own unknown; env not popped.
Class:     product (R4, R5)
Invariant: V+P+H+U+D+O+X+W == pool+M-S at quiescence, W (0 or 1) a spent ticket not yet booked. |delta pool| <= 1
           per tick. At most one ticket outstanding. Scheduler held <= max(running-1,0)+1. Patched: a CPU-cause
           withdraw only while pool+1 > capacity. Stock: own > target or own unknown. No own_demand add within
           REVERSAL_TICKS of memory PSI over or a memory withdraw. Every from:ticket row follows a tick that posted.
           Lose, never mint. Walk: test_a_seeded_walk_of_every_actor_under_faults_conserves_the_pool (20 seeds x 300
           steps), the scheduler arm with tickets plus UX-2016's decisions/proc actors. Faults: bst SIGKILL between
           peek, row, ticket read and put; ENOSPC/EFBIG on the release row; EIO on the read-back (tickets off);
           read-back racing the scheduler's read, both orders; a second bst; ceiling > capacity; memory PSI at its
           bound; a stop whose join times out. Checked per transition.
Proof:     1. "May this tick withdraw for CPU (patched)?" pool + 1 > capacity: only the controller thread writes
           both (capacity is re-read in _sample_busy_cores on the same thread); no sandbox or scheduler state is
           read. Stock: own vs target as UX-2016. 2. "Was the ticket spent?" EAGAIN on the read-back of the one
           byte posted: the kernel gives a byte to one reader, and there are two, the controller (the tick thread,
           or stop() only once that thread is joined) and bst's TokenResources (bst's loop thread); the path is
           outside the bind, the env is popped before cli(), the fd is O_CLOEXEC. 3. "May the scheduler destroy
           this token?" It read a ticket after the token's release row landed (or the token never had an acquire
           row); never a kept token. 4. "May release give up its harvest token?" FIONREAD > 0 on the tickets; a
           stale peek puts the token home, as settle does. 5. "May the controller post?" A withdraw is due under
           the rule above, the vault read empty, patched, pool >= 1, none outstanding. 6. "May own_demand add?" own
           < target, the vault reads 0 (never None), 2 ticks in a row, the quiet window, the gate passed, no Broker.
Split:     One track, two commits: UX-2140 then UX-2221.
Modes:     Patched: a dynamic controller only (fixed, --plan and admission are refused); no Broker; tickets on; own
           always known. Stock: UX-2016's Modes, no ticket FIFO. --jobserver-capacity and the cpu budget enter
           through capacity.
Question:  none
Model:     opus medium (writes bst_scheduler.py, lifecycle.py)
Residual:  under the patch, CPU load the pool does not meter is outside load and is held, not withdrawn for: a tool
           that ignores the jobserver, or k top-level makes in one sandbox (k-1 jobs). Which waiting reader gets a
           token (the scheduler or the giant's make) is grant order (UX-2141/2142). rss_over_width stays vault-only
           (UX-2143). Under the patch a CPU cause withdraws only when the ceiling exceeds capacity, so the patched
           arm shows no CPU withdrawals on a normal host; UX-2140's "noharm still shows CPU withdrawals" is the
           stock arm's.
Amended:   (pass 2, 0 Highs) own_demand's quiet window doubles, from REVERSAL_TICKS to at most 64 ticks, each time a
           memory withdraw lands within the window after an own_demand add, and halves after a full window with no
           memory event (b4: memory PSI over once every 6-8 ticks read 12-16 reversals). The 2-tick count resets on
           every tick that does not reach the own_demand check (b6). The patched CPU rule is checked at the posting
           tick: the Invariant reads "a from:ticket row follows a tick whose rule held"; a capacity rise between post
           and booking books one token it no longer needed, restored by own_demand (b2, b1). tickets_fd's open
           failure says one line (b4 of pass 2). The a4 guard posts in two modes, capacity 4 and memory PSI 24, at
           ceiling 8 (on capacity 8 it posts no ticket and proves nothing). Pre-existing, filed: a tick outliving
           stop's join books after `final` (UX-2350); BGA_BST_PATCH and BGA_BST_PATCH_LEDGER reach bst's children
           (UX-2351).
Amended:   (merged head, 0 Highs) the liveness check compares raw starttime with the shim's raw start, as the Broker
           does; a live joined row with max_jobs null (no -j: manual, script) counts with want = capacity, an exited one
           is skipped; a decisions file not ending in a newline reads own unknown. Residual: a start written across a
           time-namespace boundary reads exited (no such boundary today); a complete row missing only its newline
           reads unknown until the next row. Walk: the rule actors run in walk(rule=True), 20 seeds each arm.
```

## Attacks

### Pass 1, on the first Decision (patched target over live sandboxes)

Breaker design pass brk231-1 (opus, `scratchpad/q/brk1`, drivers a1-a9, real FIFOs, real `TokenResources`, a real forked
bst SIGKILLed for a4). new Highs: 1.

1. High · a phase the guards never run · own/target -> ticket post: under the patch own = pool + 1 >= target, so a
   build outside its sandbox (staging, caching; one 250 ms tick) makes own > target; psi 24 all-pinned 8c drains 7->0,
   running 8->1, and own_demand can never restore it. a7 (0.3 s + 0.3 s per 10-30 s build): (7,8) -> (0,1) and stays.
2. Medium · two orders · patched own_demand: the vault reads 0 because the scheduler armed a reader, so adds for a
   joined giant feed pinned builds (a3: 0->7, the giant's make 0).
3. Medium · memory PSI at its bound · own_demand has no streak or memory check: a5 25 reversals patched, a9 11 stock.
4. Low · the booking row's reason drops "memory psi", so count_memory_psi_withdraws reads 0 of 7.
5. Low · prototype: posted with own unknown (a2: 7->0); booking tick skipped the gate (a8); stop() never read back.
Held: a4 SIGKILL in each ticket window, 25 runs each: mint 0, lose only between the release row and the ticket read.

The architect's revision drops the sandbox count under the patch: own = pool + 1 against capacity (1 has no target to
under-read; 2 is grant order, `UX-2141`; 3-5 are folded into Route, Proof and Guard).

### Pass 2, on the revised Decision (pool + 1 against capacity)

new Highs: 0 (`scratchpad/q/brk2`, b1-b6, a4b). a1 7->7, a7 (7,8) throughout; a4b posting at capacity 4 and at memory
PSI 24: mint 0 in every window, balanced 25/25 past the ticket read. A capacity drop 8->4 drains to 3 and stops.

1. Medium · memory PSI near its bound · own_demand then a memory withdraw: over once every 6, 7, 8 ticks reads 12, 16,
   14 reversals (b4); the window covers only periods up to 5.
2. Low · two orders · the 2-tick count is reset only inside own_demand, so a withdraw between two in_band ticks is
   followed by an add (b6).
3. Low · capacity moves · the rule is checked at the post, not the booking: a ticket posted at capacity 4 books at 8
   (b2); capacity flapping 8/4 every 3 ticks: 16 withdraws, 14 adds (b1).
4. Low · prototype: tickets_fd fails silently where the Decision says one line.
5. Low, pre-existing · a tick stalled past stop's 3.25 s join books after `final` (b5); the books stay whole.
6. Low, pre-existing · bst's children still see BGA_BST_PATCH and BGA_BST_PATCH_LEDGER.

The session's answer, no third revision (0 Highs): 1-4 are folded into `Amended:`; 5 and 6 are filed as `UX-2350`
and `UX-2351`.

### Merged head

Breaker on the merged head: 0 Highs; 2 Med (timens clock; null max_jobs); 2 Low (an unrecorded mark on a full fs,
filed `UX-2352`; a short-by-newline row). Verifier (opus, high) hold on 3 Lows: timens, the reset-on-fail guard M15,
and the stock walk never reaching own_demand. All fixed in 49a8c66d2; post-fix breaker 0 Highs, 2 Low residuals.

## Readings (open: the head)

Built in round 231 (#437). `mixed`, bga-bench run 50519651313 (x64, 8 of 16 vCPUs, 3 repeats): auto32 47.44 s against
off32 45.33 s (+4.7%, was +10.7%), giant effective width 6.6 (was 5.1), `outside_load` ~138 and `own_demand` 6 a run.
`noharm`, run 50666980132 on main eb924277f (x64, 8 vCPUs, 3 repeats):

```text
off   wall 6.13 / 5.41 / 5.47 s   head 0.7 / 0.5 / 0.5 s   span 3.1 / 3.0 / 3.0 s
auto  wall 7.17 / 7.05 / 7.12 s   head 2.0 / 2.0 / 2.1 s   span 3.1 / 3.1 / 3.1 s   cpu_psi 3 / 5 / 5   own_demand 0 / 3 / 3
```

CPU withdrawals still land (cpu_psi 3-5 a run). Auto's +1.6 s over off is its head (1.5 s); the build span is equal.
No x64 `noharm` reading predates this round, so "at or below today's auto" has no baseline on this host. Both wall
criteria wait on the jobserver head (`UX-2354`); the giant width, both counts and CPU withdrawals are met.

## Required Fix

The Decision's Route with its `Amended:` line, the first of its two commits: both own forms, `outside_load`,
`own_demand` with its count and quiet window, `joined_load`, and the walk's decisions actor. `UX-2221` is the second.

## Out of Scope

The opening seed; grant order between token clients (`UX-2141`, `UX-2142`); `cpu.max` quotas.

## Acceptance Test

The `mixed` leg on x64 (8 CPUs, 3 repeats): median `auto32 <= off32`, giant effective width >= 6.5, and the notice
counts `outside_load` > 0 and `own_demand` > 0. The `noharm` leg reads at or below today's auto and still shows CPU
withdrawals. The seeded walk, 20 seeds, keeps the books whole and every transition check passes.
Mutation: drop the own > target check (the mixed case and the walk red).

## Outcome
