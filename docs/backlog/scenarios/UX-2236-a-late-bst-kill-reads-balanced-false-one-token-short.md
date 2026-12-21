# UX-2236: a late bst kill reads balanced false, one token short

**Priority:** High | **Status:** 🟢 Done | **Depends on:** UX-2220 | **Found by:** bst-examples killed-bst step on PR #429 (483482024), round 224 follow-up, 2026-12-19; lane L's positive control (round 230), 8 of 8 landed mid-build kills of the patched bst on the lab's mixed topology | **Serves:** R5 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** tests/unit/test_a_killed_trees_unseen_loss_reads_null.py, tests/unit/test_every_modelled_capture_is_checked_for_six_invariants.py

## Motivation

The UX-2220 kill step (13-mixed-graph, `--builders 4`, kill -9 of the patched bst) read `balanced:false` once, when
the kill landed late, and read true in both green runs beside it. Red, job 155695623550, 3 buildbox-run at the kill:

    {"ceiling":4,"pool":2,"vault":1,"lent":0,"debt":0,"holders":0,"outstanding":0,"refills":{"sandbox_exit":0,
     "wrapper_audit":1,"drain_back":0},"surplus":0,"balanced":false,"vault_empty_s":20.252,"sampled_s":20.878}

Green, jobs 155687071080 (#428) and 155676579741 (main e8c07b4ed), 4 and 5 buildbox-run at the kill:

    {"ceiling":4,"pool":3,"vault":3,"lent":0,"holders":0,"outstanding":0,"refills":{"sandbox_exit":0,
     "wrapper_audit":3,"drain_back":0},"balanced":true,"vault_empty_s":5.213,"sampled_s":6.128}
    {"ceiling":4,"pool":3,"vault":3,"lent":0,"holders":0,"outstanding":0,"refills":{"sandbox_exit":0,
     "wrapper_audit":3,"drain_back":0},"balanced":true,"vault_empty_s":6.31,"sampled_s":7.712}

In the red run the books are one byte off: a token the controller counted back that never reached the vault, with no
holder and nothing outstanding. #428 carries the same hook.c and reads true, and #429's token.c delta acts only when
`child_flags` fails with a live sub-pool. That leaves a keeper/audit race at the late phase. Whatever the cause, the
UX-2220 design says an unresolved loss reads `balanced null`, never `false`.

Round 230's positive control re-planted the kill in the scenario lab (`tools.vcpu.lab --kill 4,8,14 --arms patched`,
mixed topology 8baf86f4d8d2, N 13 and 32, seeds 1 and 2). Every kill that landed mid-build read false with the whole
pool gone, 8 of 8; the ninth kill was refused at mark (host not quiet) and two at k14 landed after the build ended:

    {"ceiling":13,"pool":12,"vault":0,"lent":0,"debt":0,"holders":0,"outstanding":0,"refills":{"sandbox_exit":0,
     "wrapper_audit":0,"drain_back":0},"surplus":0,"balanced":false,"unknown":null}

N 13 read vault 0 of pool 12 (6 of 6), N 32 vault 0 or 1 of pool 30-31 (2 of 2). The generated recipes are plain make
reading `MAKEFLAGS` (UX-2334): make takes tokens straight off the pool's fifo and writes no ledger row, so when its
sandbox dies the controller holds no holder and no refill for them, and asserts false on a loss it never saw.

## Decomposition

surfaces: `tools/jobserver/keeper.py` (the latch byte at the abnormal path's ECHILD), `tools/jobserver/controller.py`
(`_drained`'s latch states, `_write_final`'s verdict), the lab's C1 (`tools/vcpu/checks.py`), CI's killed-bst step
input classes: a kill while a plain make holds pool tokens (no ledger rows: lab, 12 of 12; CI, 1 of 2), a keeper that
dies (EOF) or gives up after one, a clean exit, a minted byte or an unpaid debt beside a killed tree
guards: a stand-in bst whose plain make is SIGKILLed by its sandbox's teardown reads null `unseen`, never false; a
clean tree's unseen loss still reads false (`UX-1643`); a mint or a debt still reads false; the walk's keeper arm
gains a rowless orphan

## Decision

The architect's, 2026-12-20, on main 5e09bdf53 (round 235, lane F). Read `UX-2220`'s Decision and Proof, `keeper.py`,
`controller.py:606-777`, `audit.py:704-844`, `bst_scheduler.py:113-300`, `shim_policy.py:120-160`, the make wrapper's
`bga_run_make`, `tools/vcpu/checks.py:79-120`, CI's two 13-mixed-graph steps. Probes in the scratchpad (`repro*.py`:
the real `Pool(dynamic)` at ceiling 4, `run_wrapped` with the keeper, the stand-in bst booking the real
`bst_scheduler` rows, GNU make 4.3 joined by `--jobserver-auth=R,W` with no `-j` and no wrapper, sleep 6 recipes,
kill -9 of the stand-in at 2 s; a sandbox runner whose TERM SIGKILLs make's session stands in for bwrap's pid
namespace teardown):

```text
elements 1, runner SIGKILLs make (3 of 3)  pool 3 vault 0 holders 0 outstanding 0 refills all 0   balanced False
elements 2, runner SIGKILLs make (2 of 2)  pool 3 vault 1 holders 0 outstanding 0 wrapper_audit 1 balanced False
elements 1, runner forwards TERM, waits (3 of 3)                     pool 3 vault 1                balanced False
elements 1, the keeper's TERM reaches make's group itself (4 of 4)   pool 3 vault 3                balanced True
```

**Cause, one for both classes.** A plain make in the pool holds tokens no ledger row names: `kind_job_env` gives
cmake (CI's giant) and `MAKEFLAGS` recipes (the lab, `UX-2334`) the pool's auth with no `-j`, and the wrapper then
execs make itself (`bga_mw` empty). A make killed with its sandbox loses them; one TERMed may or may not write them
back (rows 3 and 4). Row 1 is the lab's reading exactly, row 2 CI's red shape. The audit cannot count a refund that
never landed: a `leaked` row's `tokens` is `_put_tokens(...).landed`, so no keeper/audit race explains the red row.
CI read false only late: at an early kill bst's three builder tokens are the whole pool (green: wrapper_audit 3 of
pool 3); late, with fewer builds, a settled token went to the giant's make (`vault_empty_s` 20 s) and was killed.

```text
Revised:   v1 -> v2, answering brk235 pass 1. (1) C now means "bst exited idle and ended no tree": bst_scheduler
           records a terminate, the keeper records a forwarded signal, either turns a C reap into K. (2), (3) a
           bst-scheduler refund runs only in stop()'s audit, after both joins, bracketed by two FIONREAD counts:
           a delta != landed (a lost or a minted write) is `unwitnessed` and the final reads False, never excused;
           the walk's oracle is the harness's own rowless count, not the subtraction. Suspect: bst_patch arms the C
           pipe with `A`; a drain after a reap with nothing on it ends in `N` (unarmed), its own reason, not K.
Revised:   v2 -> v3 amendments, answering brk235 pass 2 (no new High). (1) The guard's bst-TERM cell is 2.8's
           `terminator_handler`: each sandbox killed, then `os._exit(255)`, no cli() return; the `wrap_ended` mutation
           rides a `kill -INT` of bst cell and an `--on-error terminate` cell, both `Job.terminate`. (2) The Invariant's
           witness covers scheduler-key writes only; the walk gains "under K, a wrapper refund mints 1 beside a rowless
           loss -> X + W violation" (the residual, caught by the oracle, not the product). (3) `_kill_process_tree`
           sets `ended` only when its pid still resolves (a reaped buildbox-run ends no tree); `wrap_ended` keeps
           `functools.wraps`, so a post-install `moved()` reads the wrapped source.
           Verifier (opus, 713910b75): a vault count around the scheduler refund that cannot be read (FIONREAD
           fails) is unknown, not a mismatch: `uncountable: n`, `balanced: null`, `_UNCOUNTABLE` ("the vault could not
           be counted around a bst-scheduler refund: whether it landed is unknown"), below `unwitnessed`'s False; an
           `unwitnessed` count rides every final row, another null's included.
Route:     The patch. bst_scheduler.py gains `ended` (a module bool, set True once, never cleared) and
           `wrap_ended(owner, name)`, which wraps a callable to set `ended` before calling through and never raises
           itself; `install` applies it to `Job.terminate` and `utils._kill_process_tree` (both already in bst_patch's
           29 hashed OBJECTS: no digest moves). bst_patch: `clean_fd()` writes one `A` on the C fd it accepted;
           `run_cli` writes `C` only when `idle()` and not `ended`. The keeper: `forwarded` set when it sends INT, TERM,
           HUP or USR1's KILL to the child's group; at the child's reap it reads up to 2 bytes of C: `AC`, exited by
           code, not forwarded -> D at once; anything else takes the abnormal path (UX-2220's drain, unchanged) and at
           its ECHILD writes N when nothing was read (never armed), else K (a signal death, `A` alone, a forward); a
           child that never started -> D. The controller: `_drained` reads D drained, K killed, N unarmed, EOF never;
           drained, killed and unarmed open the gate. `audit_leaks(final=False)` skips a bst-scheduler key unless
           `final` (stop()'s call after both joins): there each `_put_tokens` sits between two `_count_tokens`, and a
           delta != landed adds the key's tokens to `unwitnessed`. `_write_final`: an `unwitnessed` > 0 reads False with
           `unwitnessed: n`. Where the verdict would be False, it reads `balanced: null` with `unseen: pool - vault -
           outstanding` iff some latch is not drained, 0 < unseen, surplus 0, debt 0, unwitnessed 0; `unknown` _UNARMED
           ("bst never armed the keeper's C pipe: whether its tree ended clean is unknown") when a latch is unarmed and
           none killed, else _UNSEEN ("a bst tree that did not end clean held pool tokens no ledger row names: lost
           unseen"), both in `_io.py`. The existing nulls keep precedence. C1: on a kill run, null _UNSEEN with unseen
           == pool - vault records `lost_unseen`, no finding (a consistency check, the same subtraction: the oracle is
           the product's delta and the walk); _UNSEEN on a run with no landed kill is a finding. CI's killed-bst step
           accepts true or _UNSEEN.
Rejected:  v1's K-only route (pass 1 High 1: TERM 3/3, INT 2/2 read False); refilling the shortfall after K (a
           tautology that mints beside a live rowless holder); rows for every pool client (no end: make 4.4's fifo,
           ninja, cargo; a hook-less sandbox reads plainly); the keeper TERMing make inside the sandbox (not its
           children: a reuse window against UX-2220 Proof 5; probe row 3: TERM is no refund); the exit code for
           abnormal (by code without C is abnormal); a FIONREAD delta on the audit thread's refunds (the tick moves
           the vault beside it: not quiescent); refusing a run whose C fd is lost (the inhibitor may close it:
           UX-2220 runs it down the abnormal path today); excusing any shortfall in a patched run (UX-1643's false
           unreachable).
Files:     tools/jobserver/keeper.py, tools/jobserver/bst_scheduler.py, tools/jobserver/bst_patch.py,
           tools/jobserver/controller.py, tools/jobserver/_io.py, tools/vcpu/checks.py, .github/workflows/ci.yml,
           tests/jobserver_harness.py, tests/unit/test_a_killed_trees_unseen_loss_reads_null.py,
           tests/unit/test_a_dead_bsts_refund_waits_for_its_sandboxes.py,
           tests/unit/test_the_patched_scheduler_holds_one_token_per_job.py,
           tests/unit/test_every_modelled_capture_is_checked_for_six_invariants.py,
           docs/design/jobserver-protocol.md, docs/guides/jobserver.md
Size:      ~520 (keeper 15, bst_scheduler 20, bst_patch 8, controller 45, _io 6, checks 15, ci 3, harness 100, new
           guard 240, keeper bytes 15, walk seeds 10, c1 cases 15, protocol 25, guide 5)
Guard:     tests/unit/test_a_killed_trees_unseen_loss_reads_null.py. The stand-in bst: `clean_fd()` and `run_cli`
           (so A and C are bst_patch's own), real bst_scheduler rows, a stub Job whose `terminate` SIGTERMs its
           sandbox runner, wrapped by the real `wrap_ended`, and a TERM/INT handler that terminates every job,
           releases, and lets cli() return 255. The sandbox runner SIGKILLs make's session on TERM (probe rows 1-2);
           make is GNU make with the pool's auth and no -j. Cells, each through run_wrapped, the keeper and
           Pool(dynamic) at ceiling 4, at 1 and 2 elements: kill -9 of bst; kill -TERM of bst; SIGINT to the keeper
           (bga's ctrl-C, forwarded); SIGTERM to the keeper - each: latch K, null _UNSEEN, unseen == pool - vault,
           no process of the tree left. Clean: every job done -> AC, D, True. A clean run whose make an outsider
           SIGKILLs (no terminate) -> D, False (UX-1643). BGA_KEEPER_CLEAN scrubbed -> N; short -> null
           _UNARMED; whole -> True. The lost refund: kill -9 at 2 elements with `_put_tokens` reporting the
           scheduler key landed and writing nothing -> False, unwitnessed 1. The netted mint: kill -9 at 2 elements,
           rowless loss 2, the scheduler refund writing 2 for 1 -> False, unwitnessed 1. Controller cases on
           UX-2220's `Books`: K short -> null; D short -> False; K with a byte written in past the pool -> False; K
           with a debt -> False; EOF and pending short -> null _UNSEEN; K whole -> True. Walk (keeper arm, scheduler
           walks, 300 steps): an orphan takes k vault bytes rowless and dies at the drain, then K; faults: K between
           `_gone_holders`' refreshes, EOF after the take, ENOSPC on the final append, a scheduler refund that
           loses or mints one byte. `_judge_final`: under a latch not drained, False is a violation unless
           unwitnessed > 0, and a null's `unseen` must equal the harness's X + W (its rowless bytes and spent
           unbooked tickets), never pool - V - live; null _UNSEEN with every latch drained, or beside a surplus,
           debt, unwitnessed or V + live > pool, is a violation.
Mutation:  the keeper ignoring `forwarded` (the INT and keeper-TERM cells read False); `run_cli` ignoring `ended`
           (bst-TERM cell False); `wrap_ended` not applied to Job.terminate (bst-TERM cell False); `_drained`
           reading K as D for the verdict (KILL cell False); the scheduler refund on the audit thread, or without
           the delta (lost-refund and netted-mint cells read null); the excuse without the sign, debt or
           unwitnessed test (Books cases red); N read as K (scrubbed cell reads _UNSEEN); the excuse on a D latch
           (UX-1643 cell null); the walk's `unseen` read as pool - V - live (its lose and mint arms pass: red when
           restored to X + W).
Class:     product (R5)
Invariant: per pool at the final, vault + outstanding + unseen == pool, unseen >= 0, nonzero only when a latch is
           not drained; every scheduler-key write to the vault under a killed latch is witnessed (FIONREAD delta ==
           landed) or reads False (v3); `balanced` True iff vault + outstanding == pool, no surplus, debt or unwitnessed; null
           _UNSEEN/_UNARMED iff a latch is not drained, 0 < unseen and none of the three; False otherwise.
Proof:     1. "did bst's tree end clean?": D, written by the keeper alone (UX-2220 Proof 3) iff it read AC, the
           child exited by code and the keeper forwarded no signal. `A` is written by bst_patch only on the fd whose
           dev:ino BGA_KEEPER_CLEAN named; `C` only after cli() returned with idle() and not `ended`; `ended` only
           goes False -> True, set before the call that terminates a job or kills a tree, so a kill bst makes is
           preceded by it; `forwarded` is the keeper's own, in its one thread. The controller moves a latch out of
           pending once, in `_drained`, one reader at a time.
           2. "has this tree left?": UX-2220 Proof 2; K is written only after it.
           3. "did bga's own refund write what it says?": the scheduler refund runs only in stop() after the tick
           and audit joins (`stopped`); admission stopped before (PoolShutdown's order); no broker under the patch;
           a scheduler key refunds only with every latch drained, killed or unarmed, and under K no process of the
           tree lives, so between the two counts nothing else moves the vault: delta == landed or a defect.
           N, like K, is written only after the drain's ECHILD: under either the tree is gone.
           4. "is the shortfall a loss?": read in `_write_final` with `stopped`; a mint above the pool is
           `surplus`, one through the scheduler refund is `unwitnessed`.
Split:     one track: A/C/K/N, the latch, the witnessed refund and the verdict are one Proof; the walk needs all
Question:  none
Model:     opus medium (dev_track_model.py: writes tools/jobserver/keeper.py and bst_scheduler.py)
```

**Still false after this row:** a shortfall with every latch drained (a plain make SIGKILLed from outside while bst
lives, `UX-1643`'s unrowed token, the `UX-2213` windows), every unpatched run (no latch), a mint above the pool, an
unpaid debt, an unwitnessed scheduler refund. Residual, named for the breaker: a mint below the pool through a path
other than the scheduler refund (a wrapper holder's refund) nets inside a killed tree's loss in the product; the
walk's X + W oracle catches it there, and the same path runs in clean runs, where it reads False. A job thread
calling `_kill_process_tree` after `run_cli` wrote C is not seen by `ended` (it is set before the call, after C).
The existing False guards keep passing - none holds a latch: `test_a_refused_release_row_mints_no_token.py:131`,
`test_an_exit_refund_the_vault_refused_is_a_debt_retried.py:87`,
`test_a_holder_killed_after_the_stop_audit_never_reads_balanced.py:137,168`,
`test_the_pool_never_holds_more_than_its_ceiling.py:746,777`,
`test_each_review_reproduction_replays_under_the_harness.py:257`,
`test_an_acquire_erased_before_any_read_leaves_the_books_unknown.py:68`,
`test_the_report_says_whether_the_pool_balanced_its_books.py:183,221`. In
`test_a_dead_bsts_refund_waits_for_its_sandboxes.py` the keeper's byte moves to `K` on the abnormal path (181, 190,
198, 213, 237, 260, 279, 361, 386), to `N` for the unarmed argv cell (327), and stays `D` for the clean exit (354)
and the latch cases (468-479); the container case's scheduler refund lands in stop()'s audit, still after the last
recipe's end.

## Required Fix

Find which refund the audit counted without the token reaching the vault, and either close the race or make the
final row read `null` when the count and the vault disagree after D.

## Out of Scope

The make relay's intermittent books test (UX-2235, UX-2310).

## Acceptance Test

The killed-bst step at a late kill (sampled past 20 s) 20 times in CI: no `balanced:false`. A container cell that forces
the race reads true or null (container). The lab's mixed-topology kill (`--arms patched --kill 4,8` at N 13) reads true or
null on every landed kill.

## Attacks

Breaker design pass brk235 on the Decision (opus, 2026-12-20). Tree: `proto` = 5e09bdf53 + the Decision's keeper `K`,
`_drained`'s `killed` and `_write_final`'s `_UNSEEN` excuse (`/tmp/claude-0/brk235/rep/proto_2236.diff`, worktree
`/tmp/claude-0/brk235/tree`). Probe: the architect's `repro_runner.py` stand-in bst (real `Pool(dynamic)` at ceiling
4, real keeper, real `bst_scheduler` rows, GNU make 4.3 on `--jobserver-auth`, the runner SIGKILLing make's session)
plus a TERM/INT handler that tears its sandboxes down, releases, writes `C` when `idle()` and exits 255, as
`run_cli` does. `cd /tmp; <ENV> python3 /tmp/claude-0/brk235/rep/probe.py`. Baseline `SIG=KILL`: latch `killed`,
null `_UNSEEN`, `unseen 3`, as the Decision predicts.

### Pass 1 (UX-1904 design pass, 2026-12-20)

**new Highs: 2**

1. **High · two orders (signal kind) · design gap, False on base too** - a TERMed or INTed bst, not a KILLed one ·
   *null for a loss bga could not see*. Input: `SIG=TERM WRITE_C=1` (direct `kill -TERM` of bst), and
   `TARGET=keeper SIG=INT WRITE_C=1` (bga's ctrl-C: the keeper forwards INT to bst's group). Measured: 3 of 3 TERM
   and 2 of 2 INT `latch drained, pool 3 vault 0 outstanding 0 balanced False`; `ELEMENTS=2 SIG=TERM` 2 of 2
   `vault 1 balanced False`. bst's own teardown kills the rowless make with its sandbox, then bst exits by code and
   idle, so `C` -> `D`. The Decision's `K` covers only a bst that dies by signal; the commonest user interrupt keeps
   reading False. Fix: `C` means "no job was terminated": the patch withholds `C` once BuildStream's scheduler
   terminates a job (hook its terminate path), and the keeper writes `K` at a C-read reap if it forwarded INT, TERM
   or HUP. Guard rows: TERM and INT cells beside the KILL cell.
2. **High · a mode the guards never run (a bga refund bug on a killed tree) · new** - the excuse nets every loss,
   bga's own included, and the bst-scheduler refund runs only on a killed tree · *a real bga book bug still reads
   False*. Input: `ELEMENTS=2 SIG=KILL` with the stop/audit refund of the `bst-scheduler` holder reported landed but
   not written (`BRK_LOSE_SCHED=1`, a stand-in for a refund to the wrong fifo). Measured: unmutated `vault 1,
   wrapper_audit 1, unseen 2, null`; mutated 2 of 2 `leaked tokens 1, vault 0, unseen 3, null _UNSEEN`. C1's
   `unseen == pool - vault` passes it (3 == 3 - 0): it is the same subtraction. A clean bst leaves no scheduler
   holder, so this refund path can never read False after the row. Fix: an oracle that is not the subtraction - in
   the product, under `killed` the vault is quiescent but for the tick's moves, so `_UNSEEN` only when the vault's
   FIONREAD delta across each audit refund equals its `landed` (else False); in the walk, `_judge_final` requires
   `unseen == X` (the harness's rowless bytes), not `pool - V - live`.
3. **Medium · a mint netted inside a loss · new** - a minted refund under `K` beside a larger rowless loss · *the
   excuse covers a loss, never a mint*. Input: `ELEMENTS=2 SIG=KILL BRK_MINT_SCHED=1` (the scheduler refund writes 2
   bytes for 1 owed). Measured 2 of 2: `vault 2, surplus 0, unseen 1, balanced None`. `surplus` sees only vault >
   pool, so a mint below the pool is invisible and `0 < short` excuses it. The Decision's mutation row "K + a byte
   written in (vault over the pool) -> False" tests only the visible mint. Fix: same as 2 (refund delta check);
   add the guard case "K, rowless loss 2, mint 1 -> False".

Suspects (not reproduced): a lost `C` fd (`clean_fd` None on a dev:ino mismatch or a scrubbed env) turns every exit
into `K`, so a clean tree's `UX-1643` shortfall reads null - the keeper cannot tell "no C" from "C never offered".

Tried, no failure: `SIGKILL` of the keeper itself (`TARGET=keeper SIG=KILL`: latch `never`, the orphan make ran
out and wrote back, `vault 3 balanced True`); `unseen` negative or mis-signed (`0 < short` gates it; vault > pool
reads False through `surplus`); two latches (one call site, `bst_native_build_tracer.py:3715`, one keeper per
capture: unreachable); broker-owned audit (`bst_patch_refusal` refuses `--plan`: unreachable from the CLI; the
broker's `_audit_wrapper_leaks` reads no latch, so a future `Pool(patched, plan)` would refund bst's tokens early);
pid reuse (K carries no pid; ECHILD from `waitpid(-1, __WALL)` under a subreaper); K while a child lives (none:
every orphan reparents to the keeper). Not tried: ENOSPC on the final append, the 45 s give-up, a forced pending
latch at the final, scale past 2 elements, `dash`.

Architect v2 (2026-12-20): High 1 - C withheld once bst ends a job (`ended`) or the keeper forwarded a signal, TERM
and INT cells; High 2 and Medium 3 - the scheduler refund runs in stop() under a FIONREAD witness, `unwitnessed`
reads False, the walk's oracle is X + W; suspect - `A` arms C, an unarmed reap is `N` with its own reason.

### Pass 2 (UX-1904 design pass on v2, 2026-12-20)

Tree: v2 rebuilt over `proto` (`/tmp/claude-0/brk235/rep/p2/proto_v2.diff`: `ended`/`wrap_ended`, keeper `forwarded`,
2-byte C read, `N`/`K`, `final`-only witnessed scheduler refund, `unwitnessed`, `_UNARMED`). Probe `p2/probe2.py`: the
stand-in writes `A`, models real bst's TERM (`os._exit(255)` from the handler) and non-interactive INT (a wrapped
`Job.terminate` SIGINTs each runner, cli() returns). `cd /tmp; WRITE_C=1 <ENV> python3 /tmp/claude-0/brk235/rep/p2/probe2.py`.
Real BuildStream: `p2/term_real.py` (2.8.2 and 2.8.0 `_signals`, `_run_buildbox`, `utils`), `p2/digest.py`.
Pass 1 closed: `SIG=TERM`, keeper INT, direct INT -> `killed`, null `_UNSEEN` 3; clean `AC`, `drained`, True;
`BRK_LOSE_SCHED`/`BRK_MINT_SCHED` at 2 elements -> False, `unwitnessed 1`; `BRK_NO_A` -> `unarmed`, null `_UNARMED`.

**new Highs: 0**

1. **Medium · a mode the guards never run (real bst's SIGTERM) · new (guard design)** - the TERM cell models a path bst
   2.8 never takes. `Scheduler.run` calls `_connect_signals()` and then enters `_signals.terminator(lambda: None)` as
   outermost, which puts `terminator_handler` over asyncio's SIGTERM handler: a TERMed bst runs each sandbox's
   `kill_proc` and `os._exit(-1)`, with no `Job.terminate` and no cli() return. `term_real.py TERM`, both versions:
   `SIGTERM handler during the build: terminator_handler`, exit 255, no `_terminate_event`, no `ended`. The outcome
   is still K (`A` alone). But `BRK_UNWRAPPED=1 SIG=TERM` stays null `_UNSEEN`, so the Mutation row "`wrap_ended` not
   applied to Job.terminate (bst-TERM cell False)" reddens only against the stand-in's fiction. `BRK_UNWRAPPED=1
   SIG=INT` is the real path: `AC`, `drained`, False. Fix: model the TERM cell as the handler's `os._exit(255)`, and
   carry that mutation on a `kill -INT` of bst cell and an `--on-error terminate` cell (one element fails while
   another's make holds tokens). Both reach `Job.terminate` through `stream.terminate`.
2. **Medium · a failed write (a wrapper holder's refund mints) · new (the named residual)** - `WRAPHOLD=1 SIG=KILL`
   (a `bga-mw` acquire row, one byte read, killed with its sandbox): `leaked 1, vault 1, unseen 2, null`. With
   `BRK_MINT_WRAP=1` (writes 2, reports 1): `leaked 1, vault 2, surplus 0, unseen 1, null _UNSEEN`. That is netted,
   which breaks the Invariant's "every bga write to the vault under a killed latch is witnessed". Judged acceptable,
   not High: unlike the scheduler key, `audit_leaks`' wrapper refund is the same code that unpatched (latchless) runs
   execute and that the False guards hold. token.c also writes its `release` row before the byte (UX-1460), so no
   kill-only mint is known. Fix: narrow the Invariant to "every scheduler-key write", and add the walk cell "under
   K, a wrapper refund mints 1 beside rowless loss 2 -> X + W violation".
3. **Low · an identity that collides (`ended` from a call that ended nothing) · new** - when a buildbox-run dies by
   signal, `_run_buildbox` calls `utils._kill_process_tree` on the reaped pid. `term_real.py OUTSIDER` (an outsider
   SIGKILLs the runner): `ended<-_kill_process_tree`, `SandboxError ... returncode -9`, `cli() returned;
   ended=['_kill_process_tree']`. So an outsider or OOM kill of buildbox-run reads K/null, while the same loss with
   make killed reads D/False. Proof 1's "a kill bst makes is preceded by it" holds; its converse does not. Fix: name
   the case under "Still false" as excused, or set `ended` from `_kill_process_tree` only when `psutil.Process(pid)`
   resolves.

Confirmed:

- Paths. Every way bst 2.8.0/2.8.2 ends a running sandbox and still returns from cli() goes through
  `Job.terminate`: SIGINT non-interactive via `App._interrupt_handler`, `--on-error terminate`, a non-element job
  failure, a BUG with the stream running, and casd death, each through `Stream.terminate` and
  `_terminate_jobs_real`. SIGTERM, SIGHUP and SIGKILL never return from cli(), so there is no `C`.
- There is no job timeout (grep: none). The interactive prompt is unreachable because bga's stdout is the log.
  utils.py, `_sandboxbuildboxrun.py` and job.py differ between 2.8.0 and 2.8.2 only in lines unrelated to
  termination.
- Digests. `moved()` runs before `install` and nowhere after it, so no digest moves. Caveat, reproduced: a
  post-install `moved()` reads `Job.terminate moved` unless `wrap_ended` uses `functools.wraps`, so require it.
- FIONREAD bracket. A real `bwrap --unshare-pid` sandbox orphaned by its runner (`BWRAP=1 ORPHAN=1`) reparents to the
  keeper and is waited on before K: vault 3, True. With teardown (`BWRAP=1`) the result is null `_UNSEEN` 3. Only
  a non-descendant can write during the bracket, and it reads False, never a mask.
- N, K and D. `AC` gives D at once; `A` gives K after ECHILD; nothing gives N after ECHILD. A forward is K even with
  `AC`, which only widens null.

Not tried: ENOSPC on the final append, the 45 s give-up (EOF) at the final, an INT landing between `C` and the reap,
scale past 2 elements, `dash`, the 64 KiB pipe and fd limits.

## Outcome (round 235, lane F, 2026-12-20)

### The gap, measured

The guard's stand-in on 5e09bdf53 (`_bst_cell`, 1 element, `Job.terminate` unhooked; `_io` given stub reason names):

```text
kill -9 bst            latch drained  pool 3 vault 0 balanced False unknown None
kill -TERM bst         latch drained  pool 3 vault 0 balanced False unknown None
kill -INT bst          latch drained  pool 3 vault 0 balanced False unknown None
SIGINT to the keeper   latch drained  pool 3 vault 0 balanced False unknown None
```

### The close, measured

`python3 -m pytest -n 2 -q tests/unit/test_a_killed_trees_unseen_loss_reads_null.py`: 33 passed, 1 skipped (the
`-m bst` install cell) (kill -9, kill -TERM
as `os._exit(255)`, kill -INT, keeper INT, keeper TERM at 1 and 2 elements; forwarded INT alone; `--on-error
terminate`; clean `D` True; outsider-killed make `D` False; scrubbed `N` null `_UNARMED` and True; lost and netted
scheduler refunds False `unwitnessed 1`; FIONREAD EIO at the refund null `_UNCOUNTABLE` (walk seeds 154, 178, 244);
`unwitnessed` kept on a `_FORGOTTEN` row; `wrap_ended`; 9 latch verdicts; the walk's wrapper-mint residual). The lab, mixed topology seed 1 (`topo-8baf86f4d8d2`), N 13, this tree:

```text
$ PYTHONPATH=$PWD PATH=$PATH:/opt/bst282/bin python3 -m tools.vcpu.lab topo-8baf86f4d8d2 --cores 13 --arms patched \
    --seeds 1,2 --repeats 1 --kill 4,8
normal-n13-patched-s2-r0   passed   C1 pass  balanced True, pool 12       (s1: refused at mark, host not quiet)
kill-n13-patched-s1-r0-k4  passed   landed   C1 pass  lost_unseen 12  balanced None, unknown _UNSEEN
kill-n13-patched-s2-r0-k4  passed   landed   C1 pass  lost_unseen 12  balanced None, unknown _UNSEEN
kill-n13-patched-s1-r0-k8  passed   landed   C1 pass  lost_unseen 12  balanced None, unknown _UNSEEN
kill-n13-patched-s2-r0-k8  passed   landed   C1 pass  lost_unseen 12  balanced None, unknown _UNSEEN
N13:patched:kill C1: no failure in 4 of 4 runs
```

The first attempt refused every run but one at mark (other tracks' suites on the 4 shared cores). CI's 20 late kills
are not run here: they need the bst-examples job.

Existing guards changed: `test_a_dead_bsts_refund_waits_for_its_sandboxes.py` (stand-ins arm `A`; the abnormal path
reads `K`, the argv cell and the reaped-signal cell `N`, the clean exit `D`; `Books.refunded` passes `final`; the
gate case asserts no refund outside the final audit; the CI-step case reads the `_UNSEEN` tail);
`test_the_patched_scheduler_holds_one_token_per_job.py` (the `os._exit` case refunds at `final`; the park-site case
asks for `K` between the refreshes, a rowless take, a lost and a minted scheduler refund);
`tests/jobserver_harness.py` (keeper byte D/K, rowless orphan takes into X, the vault losing or minting a final
scheduler refund, `_judge_unseen`, `walk(wrap_mint=)`); C1 cases in
`test_every_modelled_capture_is_checked_for_six_invariants.py`; undeclared:
`test_a_holder_killed_after_the_stop_audit_never_reads_balanced.py` (its `audit_leaks` stand-ins take `final`) and
`test_the_loop_stays_fast.py` (`tools/bst_run_wrapped.py` joins WIDE, 55 against `HANDFUL` 54); `ci.yml`'s bst-tier pin 56 -> 57 (the
`-m bst` install cell).

### Mutations verified red and reverted (23 of 25)

| # | mutation | reddened (failed of run) |
|---|---|---|
| M1 | keeper ignores `forwarded` | forwarded INT alone (1 of 33); no other cell: `ended` and `os._exit` cover it |
| M2 | `run_cli` ignores `ended` | kill -INT 1 and 2, on-error (3 of 33) |
| M3 | `wrap_ended` a no-op | kill -INT 1 and 2, on-error, wrap_ended (4 of 33) |
| M3b | `install` skips `Job.terminate` | not here: the install cell runs only where pip BuildStream imports (`-m bst`, bst-tests); red 1 of 1 on 713910b75's `bst`-shebang lookup |
| M4 | `_drained` reads K as D | every kill cell (16 of 33) |
| M5a | scheduler refund on the audit thread | gate case, park sites, uncountable seeds, walk seeds (8 of 107) |
| M5b | the refund without the delta | lost and netted refund, park sites, 2 walk seeds (5 of 71) |
| M6a | the excuse without the sign | latch "K over-counted" (1 of 33) |
| M6b | the excuse without debt | latch "K beside a debt" (1 of 33) |
| M6c | the excuse without unwitnessed | lost and netted refund, the carried count, park sites, walk seeds (6 of 71) |
| M7 | N read as K | scrubbed short and whole, latch "N short" (3 of 33) |
| M8 | the excuse on a D latch | outsider-killed make, latch "D short" (2 of 33) |
| M9 | the walk's oracle as pool - V - live | the wrapper-mint residual (1 of 1) |
| M10 | `live_pid` ignored | wrap_ended (1 of 1) |
| M11 | no `functools.wraps` | wrap_ended (1 of 1; the install cell skips here) |
| M12 | `clean_fd` writes no `A` | 17 of 69: kill cells read `_UNARMED`, the dead-bsts `K` cells read `N` |
| M13 | C1 ignores the landed kill | C1 lost-unseen case (1 of 31) |
| M14 | the keeper writes K when unarmed | scrubbed cells, argv cell, reaped-signal cell (4 of 69) |
| M15 | an uncountable refund read as unwitnessed | walk seeds 154, 178, 244 (3 of 33) |
| M16 | `unwitnessed` dropped on another null | the `_FORGOTTEN` row (1 of 33) |
| M17 | `CheckedLab.checks` passes `killed=False` (guard audit) | the landed kill reaches C1 (1 of 32, `test_every_modelled_...`) |
| M18 | `read_run` hands C1 `killed=False` | the same cell (1 of 32) |
| M19 | `killed = True` on every run | the same cell: a normal run's `_UNSEEN` reads pass (1 of 32) |
| M20 | `killed` read under another run id | the same cell (1 of 32) |
| M21 | `landed` ignored (`kill_s` alone) | survives: the harness refuses an unlanded kill's exit before C1 runs (32 of 32) |
