# UX-2016: the pool grants a short token to the critical path first

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** Ruslan on the backlog overview thread, 2026-12-11 (decision D2 on `UX-2009`: an architect designs the critical-path route) | **Serves:** R4, R5 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** none — open; a design row, its Acceptance Test names the Decision and the attacks

## Motivation

`UX-2009`: with 32 builders on 8 CPUs, `auto` is +10.7% against `off`, because the pool hands a free token
to whichever holder asks first. The giant on the critical path waits behind 24 single-core jobs. The Graviton reading
of the same graph at 8 builders was -18%, so the loss comes from the order, not the pool.

## Decomposition

surfaces: the pool's grant path (`tools/jobserver/`: broker, controller, proxies); where a critical-path rank comes
from at capture time (the graph is known before the build; durations only from a prior run)
guards: the `mixed` leg's `auto32` against `off32`; a unit walk with a critical-path holder waiting behind narrow
ones; the seeded harness's books under a priority grant
gap: grants are FIFO across elements
track: judgement — architect first. A systems lane (round 207 rule): one Decision with `Proof:`, then the breaker
attacks the design into `## Attacks` (`dev_breaker_due.py --design`) before any code

## Decision

Mechanism (architect, round 217; 4 vCPU container, examples/13, `bst --builders 16`, cold cache, one repeat each,
`scratchpad/arms.sh <arm> <off|auto> 16 1` = `bga capture run --jobserver <mode> . out/<arm>.json -- bst --builders 16 build all.bst`):
grant order is not the cause. The 24 narrows are `pinned` (max_jobs 1, no auth) and take no token; the giant is the only
token client, so its width is 1 + the vault, and the vault was empty 183.3 of 193.2 s. `resolve_jobserver_ceiling` opens
`auto` at cores - builders floored at 0; a `cpu_psi` withdrawal (24.14 > 10, 7.2 s) took the pool back to 0; it held at
`pool_floor` while the narrows ran, then on `rss_unsettled` through the giant's configure, then `in_band` at busy 3.0 =
capacity - 1. x64's `psiw 0` counts memory-PSI withdrawals only, so these holds never printed.

```text
arm     wall    giant span/peak/eff  note
off16   195.3s  30.2/4/3.68
auto16  202.0s  36.3/4/3.05  seed 0; 754 ticks: rss_unsettled 385, pool_floor 191, in_band 134, add 4
adm16   240.9s  50.1/3/2.77  BGA_ADMISSION=1, the ranked Broker, giant first: proxy_empty_s 217.4 of 229.6
flr16   209.0s  31.8/4/3.68  prototype: seed 3, CPU causes hold at pool <= 3
```

Revised after the breaker's pass 1 (both Highs answered by dropping the floor). auto16 by phase: 0-57 s `pool_floor` 191
(outside load drained the pool); 57-155 s `rss_unsettled` 384 (giant configure, busy ~1, no demand); 155-195 s `in_band`
123. Prototype B, scratch copy only (`scratchpad/e3.py`, 40 scripted ticks; one arm `own16`):

```text
case                                              pool   cause
noharm 4c, 4 joined, seed 3 held, psi 24          3->3   withdraw_held x40 (as today)
noharm 4c, 4 joined, seed 3 idle, psi 24          3->0   withdraw x3 (as today)
mixed 4c, 1 joined + 15 pinned, seed 0, psi 24    0->3   own_demand x3
mixed 8c, 1 joined + 31 pinned                    0->7   own_demand
twogiants 8c, 2 joined, 7 held, busy 9            7->7   withdraw_held (as today)
32 joined on 8c                                   0->0   pool_floor
memory psi 24 with cpu psi 24                     3->0   memory_psi
cold gate (MemAvailable 1 MB, giant unsettled)    0->0   rss_unsettled x39
own16   196.8 s  giant 31.0/4/3.64   (off16 3.68, auto16 3.05); pool 3 at 0.7 s into the compile

cores  ceiling-1  pool a lone joined giant keeps  off width
4      3          3                               4
8      7          7                               8
16     15         7                               8
64     63         7                               8
```

```text
Route:     A CPU cause (cpu_psi, busy_over) withdraws only while own > target, where own = pool + live joined
           sandboxes and target = min(capacity, sum of their max_jobs); else it holds "outside_load". With no Broker, an
           empty vault and own < target, the controller adds "own_demand" through the unchanged MemoryGate. Seed, memory
           causes and the gate stay as today.
Rejected:  pass 1's reserve floor: on <= 8 cores it drops CPU withdrawals (noharm 7 jobs on 4 CPUs) and puts tokens out
           before the gate has measured (breaker Highs 1, 2). Critical-path-first grants: one token client; the ranked
           Broker read 241 s, giant eff 2.77. Refuse builders > cores: bga never requires an intervention, and the loss is
           the pool's. Loosening the band to busy < capacity: widens noharm and twogiants too.
Files:     tools/jobserver/memory.py (MemoryGate's decisions tail keeps decision, max_jobs, start; joined_load() reads
           starttime from the stat _proc_table already reads) tools/jobserver/controller.py (the rule; causes
           outside_load, own_demand in CONTROLLER_CAUSES; control rows carry own and target)
           docs/design/jobserver-protocol.md examples/11-serial-giant/graviton_arms.sh (shares() prints cpu_psi,
           outside_load, own_demand, rss_unsettled) tests/jobserver_harness.py
           tests/unit/test_the_controller_decisions_are_summarized.py
           tests/unit/test_the_pool_never_holds_more_than_its_ceiling.py
           tests/unit/test_the_pool_withdraws_only_its_own_share_of_cpu_pressure.py
Size:      55
Guard:     test_the_pool_withdraws_only_its_own_share_of_cpu_pressure.py: psi 24 with 1 joined + 15 pinned on 4 cores
           never withdraws and adds own_demand to 3; 4 joined with 3 idle goes 3->0 as today; the cold gate holds
           rss_unsettled 0->0; no decisions file gives rows identical to today; 8 cores --builders 4 seed 4 unchanged; a
           reused root pid with another starttime is not counted
Mutation:  drop the own > target check (mixed case and the walk's transition check red); count pinned rows as joined
           (mixed red); skip the starttime match (pid-reuse case red)
Class:     product
Invariant: every CPU-cause withdraw row has own > target; every own_demand add has own < target, a vault read of 0 and
           the gate passed; V <= pool <= ceiling-1 every step; V+P+H+U+D+O+X == pool+M-S when quiescent. Walk:
           test_a_seeded_walk_of_every_actor_under_faults_conserves_the_pool (20 seeds x 300 steps), with separate CPU
           and memory PSI files, scripted busy, joined/pinned decision rows with starts, a reaped root's pid reused under
           a new starttime, a torn and a rotated decisions file, and today's EAGAIN, refused-write and SIGINT faults;
           checked per row (transition), not as a state conjunct.
Proof:     "may this tick withdraw?" -> own vs target; pool is written only on the controller thread. "is this sandbox
           live?" -> its root pid's /proc starttime equals the row's start; only the kernel changes it, a reused pid fails
           the match. An unread row lowers own by 1 and target by its max_jobs (>= 1), so it never widens. "is there
           demand?" -> FIONREAD 0 on the vault; a stale 0 adds one token, which lands idle, and tokens_idle stops more.
Split:     UX-2140 one track, sonnet high; UX-2141 a measurement, parallel; UX-2142 and UX-2143 conditional.
Question:  none from the architect. The route keeps D2's goal (the giant keeps its width) without a rank; Ruslan's call.
Modes:     the rule runs wherever the dynamic controller has a decisions file (auto or N, plan or typed seed or not);
           own_demand adds only with no Broker (a Broker drains the vault, so it reads empty); a fixed pool has no
           controller and is unchanged.
Amended:   (pass 2) own is unknown, and the tick takes today's path, when any decisions row is unreadable, has a
           non-int max_jobs or a start of None, or when the shim's append failed (it touches decisions.unrecorded, which
           holds own unknown for the rest of the run); start is compared on the host's boottime clock
           (audit._boottime_ticks, as UX-1534); own_demand adds only when FIONREAD read 0 (never None), no Broker runs and
           memory_gate is not None, and a refused write books vault_full / vault_refused; joined_load shares the tick's
           one _proc_table scan; the walk's ACTORS gain memory.py's joined_load over a scripted proc table, with
           transition checks for each of these. Invariant reads "every CPU-cause withdraw row has own > target or own
           unknown". Residual: k top-level makes in one sandbox count as one implicit job (k-1 jobs past target).
```

## Attacks

### Pass 1, on the first Decision (a CPU reserve floor)

Breaker design pass brk217 (opus, scratch copies `brk217/base` and `brk217/proto`; `e2.py`, `tally.py`). new Highs: 2.

1. High · mode · CPU withdraw: on <= 8 cores R = min(min(cpus,8)-1, cpus-1) = ceiling-1 for every `--builders`, so CPU causes never withdraw: the rejected alternative. 4 cores, seed 3, busy 7.0, psi 24, 40 ticks: today 3->0, proto 3->3; noharm 7 jobs on 4 CPUs against 4 today.
2. High · capacity edge (memory) · open: R tokens go out before `MemoryGate` has a settled peak; `over()` is False while a live element is unsettled and memory PSI takes only unread tokens (40 x `withdraw_held`). memgiant on <= 8 cores: R+1 jobs at 1.5x RAM, the UX-1134 class.
3. Medium · walk: `tests/jobserver_harness.py:945` points CPU and memory PSI at one file; no `rss_*` cause runs; the floor fired 0 times in 200 seeds at R=3. Needs split PSI files and a check per transition.
4. Medium · guards: the seed change reddens `test_the_auto_seed_opens_at_bsts_own_max_jobs.py:23` and `test_the_opening_seed_scales_to_a_cgroup_cap.py:66`; `(0, 8) == 7` alone passes a seed-0 special case.
5. Medium · capacity edge: R not floored at 0 (`capped_width(8, 1/64)` = 0, R = -1, `open_jobserver` raises).
6. Medium · mode: which runs get a reserve is unstated (typed seed, `--jobserver N`, `--plan`, max-jobs None, `BGA_ADMISSION=1`).
7. Medium · mode: `--jobserver-pool fixed` has no controller and no gate; it would sit at R all build.
8. Medium · acceptance: `auto32 <= off32` on 8 CPUs cannot tell the route from off (flr16 3.68 = off16 3.68).
9. Low: the new cause must join `CONTROLLER_CAUSES`. 10. Low: `seed_bound` misreads "cores". 11. Low, pre-existing: `cpu.max` quotas are read nowhere.

The architect's revision drops the floor and the seed change: a CPU cause withdraws only the pool's own share (1, 2, 4, 5, 10 have no reserve to break; 3, 6, 7, 8, 9 are folded into Invariant, Modes, Guard and Files).

### Pass 2, on the revised Decision (own against target)

new Highs: 0 (`brk217/protoB`, `e4.py` with real processes; `e3.py`'s nine rows reproduce). noharm 4 cores 4 joined: 3->0 `cpu_psi`; 16 joined on 8 cores: 7->0; cold gate 0->0 `rss_unsettled` x39; busy alternating in band and over: no oscillation.

1. Medium · failed write · an unread row lowers own but not a capped target: 16 joined on 8 cores with 15 rows unread holds 7->7, 23 jobs on 8 cores.
2. Medium · failed read: `(_count_tokens(fd) or 0)` reads an uncounted vault as empty; 3 `own_demand` adds onto 3 idle tokens.
3. Medium · mode: `own_demand` under a running Broker (vault drained): 0->3.
4. Medium · mode: `--plan` with no Broker has `memory_gate` None; `own_demand` adds ungated (the underload add already is, pre-existing).
5. Medium · colliding identity: `start` is on the shim's clock; `unshare --time --boottime 1000` reads 401072 against the host's 301072, so every row fails and the rule turns off silently.
6. Medium · walk: `ACTORS` excludes `memory.py`, so pid reuse never reaches `joined_load()`.
7. Low: a row with `start: None` matches on pid alone (0->3 on an unrelated `sleep`).
8. Low · two orders: own unknown one tick, known the next (8 adds, 8 withdraws in 24 ticks); the Invariant needs "or own unknown".
9. Low: a non-int `max_jobs` raises every tick and freezes the pool. 10. Low · scale: 31.5 ms per `_own()` at 10,001 rows. 11. Low: k makes in one sandbox count as one implicit job (bounded k). 12. Low: a refused `own_demand` write books as `outside_load`.

The session's answer, no third revision (0 Highs): 1-10 and 12 are folded into `Amended:`; 11 is a stated residual.

## Required Fix

An architect's Decision for critical-path-first grants: the rank's source (graph depth, prior durations, or both),
how a per-element proxy is preferred without starving the rest (an ageing bound), what happens when no rank is known,
and the invariants the books keep. Then the implementation rows it names, filed from the Decision.

## Out of Scope

The warning, `UX-2015`. Changing BuildStream's own scheduler.

## Acceptance Test

The Decision carries `Proof:` and the breaker's `## Attacks` with no open High. Its implementation rows are filed,
each with an Acceptance Test that reads `auto32 <= off32` on the `mixed` leg (8 CPUs, 3 repeats) and the books
whole on the seeded walk.

## Outcome

Round 217, 2026-12-11. A design row: the Decision, its `Proof:` and the breaker's `## Attacks` are the deliverable.

**Premise:** falsified. The Motivation's claim, that the loss comes from grant order, does not hold: the 24 narrows
are `pinned` and take no token, and the giant is the only token client, so its width is set by an empty pool.

### The gap, measured

```text
scratchpad/arms.sh <arm> <off|auto> 16 1  =  bga capture run --jobserver <mode> . out/<arm>.json -- bst --builders 16 build all.bst
4 vCPU container, examples/13, cold cache, one repeat each
arm     wall    giant span/peak/eff
off16   195.3s  30.2/4/3.68
auto16  202.0s  36.3/4/3.05   754 ticks: rss_unsettled 385, pool_floor 191, in_band 134, add 4
adm16   240.9s  50.1/3/2.77   BGA_ADMISSION=1, ranked Broker, giant first
vault empty 183.3 of 193.2 s
```

The giant is the only token client, so its effective width is 1 + the vault. The giant's effective width is 2.77-3.68
across the three arms. Grant order cannot add a token the pool does not hold; the loss is the pool's own withdrawal.

### After

```text
prototype B, scratch copy only (scratchpad/e3.py, 40 scripted ticks), arm own16, 4 vCPU
arm     wall    giant span/peak/eff
own16   196.8s  31.0/4/3.64   (off16 3.68, auto16 3.05); pool 3 at 0.7 s into the compile
breaker pass 2 (brk217/protoB, e4.py with real processes): 0 new Highs
```

The revised route withdraws only the pool's own share of CPU pressure. The giant's peak stays at 4 with effective
width 3.64, against 3.05 for auto16. Pass 2's ten Mediums and Lows are folded into the Decision's `Amended:`.

### Mutations verified red and reverted (0)

None. A design row has no guard to redden; the guard and its mutations belong to `UX-2140`.

### Deviation from the Required Fix

The Required Fix asked for a rank (critical-path-first grants). The premise was wrong, so the route is a withdraw rule,
filed as `UX-2140` (High), with `UX-2141` (does grant order ever cost), `UX-2142` (ranked grants, depends on 2141)
and `UX-2143` (memory gate, conditional).

Close note: "design: the mixed-graph loss is an empty pool, not grant order; UX-2140 withdraws only the pool's own share".

```text
make lint   rc 0; last line: clean: 631 finding(s) match tests/quality_baseline.json
```
