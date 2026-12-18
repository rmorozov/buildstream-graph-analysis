# UX-2270: the jobserver arms are modelled at N virtual cores with real tools and fake work

**Priority:** High | **Status:** 🟡 In Progress | **Depends on:** — | **Found by:** Ruslan, 2026-12-14 and 2026-12-18 (the backlog overview thread: "model such situation with artificial payload tasks and simulation of n times of cores", then "let's file this and start design") | **Serves:** R4, R5 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

**Re-scoped by the owner, 2026-12-18 16:21Z** (after Decision v3.1): "why do we need real speed numbers? ... a
simulator with real tool usage can show us a lot of corner cases and problems as also we can measure every tool
impact on full build. we can simulate different build graph topologies - like thin narrow and wide graph, giant and
small recipes, cases with lots of linkage". The lane is a **scenario lab**, not a speed predictor: no wall, delta or
ordering claim at any core count, and no calibration against a host. What it reads: the system's invariants at
every width and topology (corner cases), each real tool's own cost over a whole build, and each topology's token
flow, stamped `modelled`. The text below this paragraph is the original filing; Decision v4 answers the re-scope.

Every jobserver gain the guide states comes from two hosts: CodSpeed Graviton (16 slow A72 cores, 2026-09-25) and
CodSpeed x64 (8 usable CPUs, 2026-12-07/08). The container has 4 vCPUs on 2 SMT cores. DTLTO and the recc interplay
pay only when idle cores exist to lend, so neither host can show them: x64 run 47990286182 read dtlto = pin = off at
64 modules, and recc both-warm +7.4% against recc-warm. The patched single pool (`--bst-patch jobserver`, round 222)
has the same gap (`UX-2216`). The owner's 16-core run (`UX-2017`) is one host and one shape, and it waits on the owner.

The proposal: real BuildStream, make, ninja, `bga-token`, the pool, the controller, the wrappers and lld's DTLTO
distributor, driving fake work whose cost is virtual CPU time, not real CPU. With the pool's capacity at N, a 4-vCPU
container can host a 16-, 32- or 64-core build. The token flow is the product's own; only the payload and the
controller's host sensors are fake.

What such a model cannot show, and must not pretend to:

```text
contention        the +12-15% host CPU of a wider build (Graviton cap3), memory bandwidth, SMT
the pool sensors  cpu_psi, busy and rss read a host that a sleeping payload leaves idle; UX-2140 is a
                  pressure defect, so a model without a pressure source hides the policy High it should rank
```

So the model predicts and the owner run checks: its first duty is to reproduce the arm ordering already measured
on Graviton (`docs/guides/jobserver.md`'s table) and x64 (`/mnt/project-files/codspeed-x64-2026-12-07/readings.md`)
at their own core counts. Only a model that passes that is read at 16, 32 and 64.

Pieces that exist: `examples/11`, `13`, `19` and their `graviton_arms.sh`, `tests/dtlto_arms.py`, `tools/recc_arms.py`,
`tools/patched_arms.py` (PR #425), `tools/owner_reading.py`, `bga gen-synthetic`, the jobserver harness
(`python3 -m tests.jobserver_harness`). This row designs the lane; route rows `UX-2271`.. take their Files, Guard,
Mutation, Invariant and Proof from the Decision.

This touches the pool's sensors and fds handed through sandboxes: a systems lane (`UX-1904`), so one Decision with
`Proof:` and the breaker's `## Attacks` come before code.

## Decomposition

surfaces: a payload program (C: the sandbox has no Python, `UX-918`), a virtual-CPU accountant shared by every
payload of a run, a sensor seam in `tools/jobserver/` (the controller's busy, `cpu_psi` and rss inputs), an arms
driver beside `tools/owner_reading.py`, fixtures under `examples/`, `docs/guides/jobserver.md` (a "modelled" table
kept apart from the measured one)
guards: one per route row, each named in the Decision
gap: no Decision says how fake work spends a virtual CPU, how oversubscription costs time in a model whose work
costs none, what the controller reads in place of the host, or what reading falsifies the model
track: architect, then breaker on the design

## Required Fix

Re-scoped (2026-12-18), superseding items 2's "so that ... every arm comparison lies" premise, 4's core list and 5
below: (a) a **topology generator** for BuildStream projects (thin-deep vs wide graphs, giant vs tiny recipes,
link-heavy fan-in, LTO, DTLTO and recc mixes, many builders vs few), seeded and reproducible; (b) **invariant
checkers** run on every modelled capture (tokens conserved, no process wider than the pool, no leak, no hang, no tool
that sizes itself to the real host's cores); (c) a **per-tool cost table**: real CPU and wall per job of bst, casd,
make, ninja, the wrappers, the hook, `bga-token`, recc and the lld distributor, measured because those tools run for
real; (d) the virtual-core meter without a host fit; (e) no calibration and no time claim.

A Decision section in this file covering:

1. **The payload.** A fake compiler, linker and ThinLTO backend that make, ninja, cmake, recc and lld accept
   (outputs and depfiles valid enough for the real tool to continue; for lld, real objects), its duration and peak
   memory drawn from a profile, deterministic per seed.
2. **Virtual CPU and oversubscription.** How a run's payloads share N virtual cores so that more runnable jobs
   than N stretch every one of them (processor sharing or another stated model). Without it `off` with an
   escape or `--builders` past the cores runs free, and every arm comparison lies.
3. **The sensors.** What the controller reads for busy, CPU pressure and rss under the model, at what seam, and
   how the output names each input as modelled. A pressure the payloads did not create must be expressible, so
   `UX-2140` can be ranked.
4. **The arms.** `off`, `auto` at the guide's builders, `patched` at builders = cores, `dtlto` against `pin`,
   recc cold, warm and remote-execution (the remote pool's virtual cores separate from the host's), on at
   least the 11, 13 and 19 shapes, at 4, 8, 16, 32 and 64 virtual cores.
5. **Calibration and falsification.** Where the duration profile comes from (a Plane 2 report of a real capture
   is the candidate), which measured readings the model must reproduce before its other numbers are read, and
   by what tolerance.
6. **Output.** A JSON stamped `modelled` with every fake input named, never mixed into the measured table; its
   reader; how the owner run's JSON lines up beside it.
7. **The implementer model per route row** (`UX-1906`).

**Invariant:** a modelled run's tokens move exactly as a real run's would (the same binaries, pool, controller
and wrappers, only the payload and the sensor values replaced), and every replaced input is named in its output.

## Decision

v4.3 (session, 2026-12-18), amending v4.2 for breaker pass 6 with no new route; the lane is the owner's scenario lab.

v4.3 answers pass 6 in the Amended block below and edits rows UX-2272 to UX-2277 in place; where v4.3 and the v4.2
text differ, v4.3 wins. v4.2 (architect, 2026-12-18) amended v4.1 for breaker pass 5.

An amendment of v4.1, itself v4 amended: the newest Amended block wins where they differ; (b), (c), the harness
bound and rows UX-2272 and 2274-2277 are edited in place for v4.2. Also read: attacks-pass4.md. v4 replaced v3.1, answering the owner's re-scope (task file at 5d867d474: the Motivation's and Required Fix's first
paragraphs). Read as v3.1 was, plus `tools/native_trace/hook.c` (:781-906, START's `argv=`/`cmd=`), `spine.c` (:1-40,
:255-480), `tools/jobserver/client/token.c` (:22, :79, :170-171: `acquire` rows carry `want`, `got`, `wait_s`),
`tools/bst_native_build_tracer.py` (:846-913, casd discovery; :4343-4345, bga-token's own END lines).


```text
Amended:   v4.2 -> v4.3, one line per finding of pass 6:
  P6-1     the hook-off cost run is an `off`-arm run only: without the hook's END lines the MemoryGate reads
           rss_unsettled (memory.py:248-266) and the controller holds (controller.py:361-363), so under auto and
           patched the pool never grows past its seed. UX-2273 adds --model-no-hook (only the hook leaves
           LD_PRELOAD; the gate preload, bind, env and wrappers stay), refused unless the arm is `off`; UX-2277's
           hook row is on - off on `off` pairs, and under auto and patched reads `off arm only`. A pair whose
           control rows differ by more than one token is refused
  P6-2     exec lag is dropped. The hook records no spawn time (hook.c:1324-1333 wraps fork alone, sets g_forked;
           gcc spawns by vfork, make by posix_spawn), and a hook change is out of this lane. The lab prints
           start_lag, the charge's arrival less the payload's own START (post-exec, ld.so included), labelled
           `post-exec; spawn queue unmeasured`
  P6-3     under `fixed` the ledger exists in the bind (bwrap_shim.py:557-561); under the model the tracer copies
           it in every pool mode (today dynamic-only, tracer :3630-3632) and records the vault's FIONREAD at the
           Pool's close. C1 and C3 judge `fixed`, `no controller` printed beside
  P6-4     the generator marks every LTO function __attribute__((noinline, used)) and declares main `ltrans<P>`:
           at -O2 GCC inlines 8-line callees at WPA and P partitions collapse to 1 (reproduced); `partitions` P
           means P + 1 LTRANS charges, and the guard compiles at -O2
  P6-5     Lows (a) and (b) go into what C5 cannot see: t_cap held at 4 on 2 real CPUs counts queued work as
           cores (the three-point filter makes a false flag unlikely, not impossible); tools sized by a cgroup CPU
           quota (ninja 1.12+, GOMAXPROCS, Rust available_parallelism), which a cpuset leaves unchanged;
           load-limited tools (make -l, ninja -l), which follow the VM's loadavg; C5a runs only at N 13 on the
           first seed of each (family, arm)
  bga-token stays C5a's worked case, not a filed defect: outside bst with BST_TRACE_WRAPPER_CAP unset it sizes to
           its affinity (token.c:545-552), which is right on a real host and wrong only under the model

Amended:   v4.1 -> v4.2, the last amendment on C5; one line per finding of pass 5:
  P5-1     C5 splits in two named coverages. C5a, affinity-sized tools: the differential, now over three
           affinity points (all real CPUs c0, then 2 and 3 when c0 is 4; generally c0, c0/2, 3c0/4). C5b,
           online-count readers (sysconf _NPROCESSORS_ONLN, get_nprocs, hardware_concurrency, os.cpu_count,
           /proc/cpuinfo, /sys/devices/system/cpu/online), which affinity cannot move: bga's own code is covered by
           readers.py's static grep guard; for third-party tools the lab names any (element, binary) whose peak
           children or peak threads at N equals the real online count c (or c+1, c+2, 2c) while N != c and the
           value is no bound the topology at N explains (max-jobs, builders, ceiling, partitions, link inputs), as
           `suspect, online-sized`: reported, never a pass, never a failure. C5b reads runs at N 13 and 64 with
           max-jobs = N, far from every c-form at c 4. CPU offlining (root-only, host-wide) is rejected. What C5
           cannot see is stated in (b)
  P5-2     the meter is held still across C5a's runs: N and T's cap (`t_cap` in the manifest) keep the full run's
           values, so only the real CPUs move; a flag needs the value to follow one c-form f across all three
           points (f(4), f(2), f(3): 8, 4, 6 for 2c), which pool starvation at half speed does not produce
  P5-3     exec lag is the charge's arrival less the immediately previous exec in its own chain: the payload pid's
           fork ts when the hook's fork wrapper records it, else that pid's START ts (its exec into the payload);
           cc1's charge before `as`, or siblings before collect2, are no longer inside it
  P5-4     under `fixed` (no PoolController, no ledger: tracer :12302-12304) C1 and C3 read `not applicable
           (fixed: no controller, no ledger)`; the summary counts them apart and never as a pass
  P5-5     the hook's cost is acct's, kernel-counted: per (topology, N) chosen for costs, one more run with the
           hook left out of LD_PRELOAD and everything else (the jobserver gate preload included) unchanged; the
           cost table is that run's acct records by comm (net of the hook by construction), the hook row is
           on - off per class; C2-C5 are never judged on the hook-off run. The synthetic A/B is dropped; with no
           acct, sandbox rows print gross from the hook's END lines, labelled `hook included`, and no hook row
  P5-6     `lto` emits P functions per LTO link and links with -flto-partition=max (one LTRANS per function, the
           only split that 8-line miniatures reach); `partitions` = P exactly. LTRANS `as` (`-o
           /tmp/ccXXXX.ltransK.ltrans.o`) is keyed `ltrans<K>` with its lto1, kind as, declared `lto_as_s`; the
           ltrans pattern is matched before the /tmp/cc* probe rule
  Lows     (a) acct's floor is count x 20 ms (utime and stime truncated apart), and comp_t rounds to 8 ticks past
           81.9 s and 64 past 655 s: bst, casd and the tracer read from the sampler's last /proc/<pid>/stat
           before exit, acct beside as a check; (b) every k-of-k verdict prints its bound: at 95% it excludes
           only races failing in more than 1 - 0.05^(1/k) of runs (63% at k 3); (c) C4's deadline adds the
           reference run's measured per-element overhead x the elements on CP; (d) the 50 ms sampler misses
           children shorter than 50 ms (named in what C5 cannot see); its own CPU is a cost row and runs in T;
           (e) with no quiet 100 ms window the idle rate and the residual print `undefined`; (f) both runs of the
           DTLTO pair are extra (normal runs set the cap to N), three with C5a's third point
Amended:   v4 -> v4.1, one line per finding of pass 4 (no re-architecture):
  P4-1     (refined by P5-1, P5-2) C5 becomes a differential check on behaviour, not argv. A sample of runs is built twice, the same
           topology, seed, N and arm, changing only the real CPUs the run can see: affinity on all real CPUs
           (the normal run, reused) and on half of them (sched_setaffinity on the lab before it starts bga, which
           every descendant and sandbox inherits; plus a child cgroup's cpuset.cpus when cgroup v2 is writable,
           stamped). Per (element, binary), the lab's own /proc sampler (every 50 ms, every pid under the driver,
           static and unhooked tools included: comm, exe, ppid, Threads from /proc/<pid>/status) gives peak
           child processes, peak threads and process count; the ledger gives acquire `want` where rows exist. A
           (element, binary) is sized to the host when an observable differs between the pair AND in each run
           equals c, c+1, c+2 or 2c for that run's visible CPUs c: the second condition keeps timing noise out.
           The DTLTO route's pair runs with BST_TRACE_WRAPPER_CAP popped, as dtlto_arms runs today, so
           bga-token's cpus() is reached (its distributor's peak backend children read 2 then 4); the bst route
           runs as bga capture does, cap set, and C5 says cpus() is unreachable there. argv, START's 8 KiB cut and
           static tools' missing STARTs no longer matter to C5. Cost: one more run per (family, arm) at N 13 on
           the first seed; the half-CPU run meets the harness bound at half the real CPUs or C5 reads `unjudged`
  P4-2     every kind has a declared default in bga-topology.json (`defaults`, seconds; `probe_s` 0): a step whose
           key lies under /tmp/cc* or a CMakeFiles/ component charges the `probe` class, of any kind (cc1, as,
           collect2, lto1); LTRANS lto1 is keyed `ltrans<K>` from its `*.ltransK.o` input, WPA lto1 (no -o) `wpa`;
           any other miss charges its kind's default; misses are counted per kind in lab.json; `err nokind` only
           for a kind outside the list
  P4-3     C1 and C3 reckon independently from raw rows, the product's verdicts printed beside as `product says`:
           C1 pool from the seed plus the control rows' adds less withdraws, against the final row's raw vault
           reading (FIONREAD, not `balanced`); C3 pairs every raw acquire with a release or refund row per holder
           (pid, start) and checks each unpaired holder's exit (hook END or acct record); a disagreement between
           the reckoning and the product's verdict is itself a finding
  P4-4     C4's deadline is 3 x (W/P + CP) + 120 s, W the declared work, CP the critical path, P = min(N, the
           arm's admission width: builders x max-jobs off, N under auto or patched) (Graham's bound)
  P4-5     verdicts are per run and race-dependent, never "proven": a topology reads "no failure in k of k runs"
           over k seeds with jitter on (default k 3, sigma 0.1 on step seconds, so interleavings differ)
  P4-6     (superseded by P5-5) the hook A/B runs per hooked tool class at that class's own argv lengths (p50, p95, max of its START
           cmd lengths in the capture, capped at the 8 KiB the hook writes) and its p50 fork count; tool rows
           print net of it; the hook row is the sum of those estimates, so nothing counts twice
  P4-7     acct rows print sums with their truncation bound [sum, sum + count x 10 ms]; p50 and p95 only for rows
           whose p50 is >= 2 ticks
  P4-8     bst's and the tracer's rows split: an idle rate (median CPU per second over 100 ms samples with no
           element transition and no new process) and a per-job residual ((total - rate x wall) / jobs)
  P4-9     (exec lag's origin superseded by P5-3) two harness checks join: exec lag = the charge's arrival less its parent gcc driver's START ts (p99 <=
           30 ms; the driver is hooked even when the payload's t0 is late); queued share = 10 ms samples with
           runnable - 1 > real CPUs while R > 0, refused above the Poisson tail at twice the admitted need; and a
           cpu_psi withdrawal whose avg10 window overlaps a queued burst >= 10% of that window refuses that run's
           controller-moves observable
  Lows     (a) the name hashes project parameters, the generator version and the staged toolchain's manifest
           sha only, as topo-<sha12>; cores, arms, tenant, repeats and seeds are the lab plan's; (b) `lto` runs
           the product's path: under BST_TRACE_FLTO_ACTIVE the wrapper strips the auth and pins -flto=<cap>,
           cap = BST_TRACE_LTO_CAP = N (UX-2273); (c) C2 is pool-wide: concurrent work processes in joined
           sandboxes <= the pool at that instant (control rows) + one implicit slot per running joined sandbox
           (ceiling under patched), so clients with no ledger row (sub-makes, lto-wrapper's make) are counted;
           (d) ar and ranlib are named in the cost table, as miniature rows with bytes; (e) peak builder holds
           is marked sensitive (bst's first pass interleaves with cache-query completions); (f) harness bounds
           come from three repeats of the reference run, 2 x the largest p99
  P1-1     stays closed as v3.1 closed it; v4's claim that C5 caught the class as written was wrong (P4-1)
Re-scoped: v3.1 -> v4. The lane is a scenario lab: no wall, delta, ordering or bound at any core count, no host fit.
  Cut      calibration whole: sigma, s(u) and the contention tables, the x64 and Graviton targets, the
           five-powered-rows rule, the null rule, profile.py's real-capture profile and targets.py; the two
           contention edges and the P3-1 classification check (no contention is modelled, so there is no edge);
           every time claim and the model_reading delta and ordering printers; the fixed examples 11/13/19 arm
           tables (the generator emits those shapes and more); time dilation (UX-2279's half: unit costs are
           now generator parameters, so a topology meets the harness bound by its own costs)
  Kept     the payload ahead of cc1, cc1plus, as and collect2 by one -B prefix (adds lto1 and lto-wrapper);
           the accountant at s = 1, T and the tenant; the sensor seam, manifest and nonce; `.modelled.` naming,
           the wrapped JSON, the refused flags; readers.py and its grep guard; BST_TRACE_WRAPPER_CAP = N off the
           bst route; the subreaper driver and the accountant's exempt pid; the harness refusals (lateness,
           start_lag, tick spacing, done-to-EOF, no_sample, sensor drift, free-run count, exit, records window)
  Added    (a) a seeded topology generator; (b) six invariant checkers on every modelled capture; (c) a per-tool
           cost table of the real tools, from process accounting and the hook; (e) a lab output of token-flow
           observables, each marked contention-sensitive or not
Highs:     P1-1 stays closed (the cap off the bst route); its class is caught by C5a (affinity), suspected by C5b; P1-2 closed
           (busy = min(N, R+B+T)); P1-3 closed (two integrals; the rate is min(1, N/(R+B+T)) with s gone);
           P1-4, P2-2, P3-1 moot (no contention model, no calibration, no time claim); P2-1 moot (the probe was
           cut, sensor drift kept). Mediums and Lows of P1-P3 keep their v3.1 answers where the piece survives;
           those about calibration (P1-6, P1-15, P1-16, P2-9, P2-12, P3-5) are moot
Route:     `tools/vcpu/topology.py` writes a seeded BuildStream project from named parameters; `tools/vcpu/lab.py`
           builds it with real bst, bga, pool, controller, shim, wrappers, make, ninja, cmake, recc, lld and
           bga-token over the model toolchain, at each requested N of virtual cores and arm, every compile step
           a payload charging the topology's own declared virtual seconds to the accountant; after each capture
           the six checkers read its facts, the cost table reads process accounting and the hook, and lab.json
           prints the checker verdicts, token-flow observables and tool costs, stamped modelled
Rejected:  v3.1's list, plus: keeping a host fit for "realistic" durations (the owner: no speed numbers; a fit adds
           a claim nothing checks); bga gen-synthetic as the generator (it writes logs, not buildable projects);
           a /proc sweep for host-side tool cost (misses every process shorter than the sweep: a proxy where
           the kernel's exit accounting is exact); cgroups per tool class (bst spawns the sandboxes: a class
           cannot be placed in its own group from outside); attributing the hook's cost from Plane 2 (it runs
           inside every traced process: only a hook-off run's acct separates it); a spine over bst's host tree (setuid or
           userns bwrap breaks ptrace of its exec)
Files:     tools/vcpu/{__init__.py,accountant.py,payload.c,stage.py,readers.py,wrap.py,topology.py,lab.py,
           checks.py,costs.py}, tools/jobserver/model_sensors.py, tools/bst_native_build_tracer.py, bga/cli.py,
           tools/toolchain_params.py, tests/dtlto_arms.py, docs/design/jobserver-protocol.md,
           docs/guides/jobserver.md, 8 guards
Size:      ~4320 over 7 rows; 2 deferred
Guard:     one per row; the shared one is test_the_accountant_never_runs_more_than_n_virtual_cores.py
Mutation:  per row
Class:     product (R4, R5)
Invariant: a modelled run's tokens move as a real run's: the same binaries and code move every token; replaced, and
           named from the one dict or table that replaced it: each compile step's duration (the topology's
           declared virtual seconds), the controller's busy, cpu_psi, memory_psi, capacity, ceiling cores,
           opening share and mem_available, and every core count readers.py lists. Accountant: payload rates sum
           to at most N x R/(R+B+T) <= N; integral(stat busy) == integral(min(N, R+B+T)); sum(progress) ==
           integral(R x rate); one end per charge (done xor EOF xor drop); T <= real CPUs. Lab: no process of
           run i alive at run i+1's mark. Seeded walk: UX-2271's guard
Proof:     per row: a connection's EOF (the kernel), the subreaper's child list (the kernel), process accounting
           records and the hook's END lines (written at each exit, by the kernel and by the process), the
           accountant's loop state, a nonce only the live accountant holds
Split:     pass 6 answered by v4.3 with no new route (UX-1904 closes on no open High). Then UX-2271 || UX-2272 || UX-2273 || UX-2274; then UX-2275; then
           UX-2276 || UX-2277
Question:  none blocking; owner calls at the end
```

### Route rows (round 226)

| Id | Title | Priority | Files | Size | Model |
|---|---|---|---|---|---|
| UX-2271 | the vCPU meter runs N virtual cores by processor sharing, the real running processes counted | High | tools/vcpu/{__init__,accountant}.py, walk guard | ~560 | sonnet high |
| UX-2272 | a payload charges each compile step's declared virtual seconds, then runs the real tool | High | tools/vcpu/{payload.c,stage.py}, tools/toolchain_params.py, guard | ~620 | sonnet high |
| UX-2273 | a modelled capture reads its sensors from the meter, only under a live manifest, and every file it leaves says modelled | High | tools/jobserver/model_sensors.py, tools/vcpu/{readers,wrap}.py, tools/bst_native_build_tracer.py, bga/cli.py, docs/design/jobserver-protocol.md, 2 guards | ~580 | sonnet high |
| UX-2274 | a seeded generator writes a BuildStream project from named topology parameters | High | tools/vcpu/topology.py, guard | ~640 | sonnet high |
| UX-2275 | the lab builds a topology at each N and arm, reaps every run, and refuses a saturated harness | High | tools/vcpu/lab.py, tests/dtlto_arms.py, docs/guides/jobserver.md, guard | ~800 | sonnet high |
| UX-2276 | the invariant checkers read every modelled capture | High | tools/vcpu/checks.py, guard | ~600 | sonnet high |
| UX-2277 | the lab's per-tool cost table reads process accounting | Medium | tools/vcpu/costs.py, guard | ~500 | sonnet high |
| UX-2278 | recc remote execution on a remote virtual pool of its own (deferred) | Low | researcher first | - | - |
| UX-2279 | modelled memory: declared peak rss per step into the MemoryGate (deferred) | Low | - | - | - |

All product, none bookkeeping. The breaker is due (a named Invariant; tools/jobserver/ and the tracer).

#### (a) The topology generator (UX-2274)

`python3 -m tools.vcpu.topology --seed S [--family F] [--param k=v ...] --out DIR` writes one buildable project. Its
parameter space, each with its default:

| Parameter | Values | What it shapes |
|---|---|---|
| `family` | `chain`, `wide`, `layered`, `fanin-objects`, `fanin-libs`, `mixed` | the graph's form: thin-deep, flat, D x W layers, many objects into one link, many libraries into one binary, a giant beside many narrows |
| `depth`, `width`, `edge_p` | 1-64, 1-128, 0-1 | layers, elements per layer, chance of a dependency on each element of the layer below |
| `units` | a distribution, e.g. `giant:256@0.1,tiny:2` | compile units per element; a `giant` share of elements gets the large count |
| `unit_s` | lognormal `mean,sigma` (virtual s) | each unit's declared virtual CPU; drawn per (seed, element, unit) |
| `link_s`, `link_inputs` | virtual s; objects or libraries per link | a link step's charge and its fan-in (fanin families: up to 4096 objects or 256 libraries) |
| `build_system` | `make`, `ninja`, `cmake-make`, `cmake-ninja`, mixed shares | the recipe's build tool (cmake runs real try-compiles; probe charges 0 s) |
| `notparallel` | share | elements pinned at -j1 (take no token) |
| `lto` | share; `partitions` P | gcc -flto elements whose link holds P functions, linked with -flto-partition=max: one LTRANS lto1 and one LTRANS as per function, keyed `ltrans<K>`; the wrapper's static -flto=<cap> path (v4.1 Low b) |
| `dtlto` | modules, backend_s, burners | a ThinLTO link through lld's distributor, run off the bst route by tests/dtlto_arms.py --model (no clang/lld sysroot in the sandbox yet) |
| `recc` | share; `cold`, `warm` | elements compiled through recc in cache-only mode against casd's socket (warm keeps the cache) |
| `max_jobs`, `builders` | integers or `N`-relative (`N`, `N/2`, `safe`) | bst's knobs, resolved at each N |
| `arms` | `off`, `auto`, `patched`, `fixed` | the jobserver modes the lab runs |
| `tenant` | `[[t0, t1, cores_frac, mem_psi]]` | outside load in virtual cores (UX-2140's corner) |
| `cores` | list, default `4,8,13,16,32,64` (the lab plan's, not the hash) | N; C5a's affinity points run at 13; C5b reads 13 and 64 at max-jobs = N |

Naming (v4.1, Low a): the canonical JSON of the resolved project parameters (sorted keys, the generator's version, the
staged toolchain's manifest sha; never the lab plan's cores, arms, tenant, repeats or seeds) hashes to `topo-<sha12>`;
that is the project's directory, its `project.conf` `name:`, and the file `bga-topology.json` at its root, which holds
every parameter, the seed, each element's role and unit count, and each step's declared seconds (the meter's cost
table: the manifest's `profile` points at it). Elements are named for their role (`chain-03.bst`, `L2-w07.bst`,
`lib-0042.bst`, `link-final.bst`, `giant-00.bst`, `narrow-17.bst`). Sources are a generated C tree per element (units
of 8 lines with the symbols the link needs) and its Makefile, build.ninja or CMakeLists.txt; the toolchain element
imports the staged model toolchain. Same parameters, same bytes: the generator is deterministic.

#### (b) The invariant checkers (UX-2276), on every modelled capture

| Checker | Claim | Facts read | Fact added |
|---|---|---|---|
| C1 conserved | every token home at the end | seed, the control rows' adds and withdraws, the final row's raw vault reading; the product's `balanced` printed beside | none, if the final row carries its FIONREAD reading; else the tracer's final row adds `vault_unread` |
| C2 no wider than the pool | at every instant, concurrent work processes in joined sandboxes <= the pool (control rows) + one implicit slot per running joined sandbox (ceiling under patched), and no escape | Plane 2 START/END and decisions (joined or pinned), control rows, `jobserver_escapes` | none |
| C3 no leak | every acquire paired with a release or refund per holder (pid, start); no unpaired holder outlived by its tokens | raw acquire, release and refund rows, the `.acquires` file, hook END and acct exits; the product's `leaks_by_cause` beside | none |
| C4 no hang | bst exits 0 before 3 x (W/P + CP) + 120 s, and no span >= 10 s with no charge live, no hook START or END and no bst log line before bst's summary | bst's log stamps, the hook's ts, bga-topology.json's W and CP | the meter's records |
| C5a affinity-sized | over three affinity points (c0, c0/2, 3c0/4) with the meter held still, no (element, binary) whose peak children, peak threads, process count or acquire want follows one c-form f (c, c+1, c+2, 2c) at all three | the lab's /proc sampler, the ledger's acquire rows | the sampler's table (comm, exe, ppid, Threads, Cpus_allowed_list per pid) |
| C5b online-sized (suspects) | at N 13 and 64, max-jobs = N: an (element, binary) whose peak children or threads equals c, c+1, c+2 or 2c of the real online count and no bound the topology explains is listed `suspect, online-sized`; never a pass or a failure | the sampler's table; readers.py's grep for bga's own code | none |
| C6 nothing outlives its run | no process of a run alive at the next run's mark | none in the capture | the lab's reap count |

Verdicts are per run and race-dependent: a topology reads "no failure in k of k runs" over k seeds with jitter
(default 3), never "holds", each verdict printed with its bound (at 95% it excludes only races failing in more than
1 - 0.05^(1/k) of runs: 63% at k 3). A failing checker names its facts and fails the run's verdict; the lab
continues. Under `fixed` C1 and C3 judge the bind ledger and the close vault, `no controller` beside (v4.3). C5a's worked case: the
DTLTO runs with the cap popped, as dtlto_arms runs today; the distributor runs slots + min(cpus(), free) children with
slots itself cpus()-sized, 2c: 8, 4 and 6 at the three points, so C5a names `bga-token dtlto`.

What C5 cannot see, stated in lab.json beside every C5 verdict: a third-party tool sized by the online count is only
suspected (C5b), never caught, and a suspect can be a coincidence; a size equal to a bound the topology explains;
sizing whose children live under 50 ms (the sampler's period) or that uses neither children nor threads (one
process's internal queue); host daemons sized once at start (casd's pools appear only as C5b suspects by thread
count); tools no topology runs; anything on a remote worker (UX-2278); tools sized by a cgroup CPU quota (ninja 1.12+,
GOMAXPROCS, Rust available_parallelism), which a cpuset leaves unchanged; load-limited tools (make -l, ninja -l),
which follow the VM's loadavg; queued work read as cores while t_cap holds at the full run's value on fewer real CPUs;
every run but N 13 on the first seed of each (family, arm).

#### (c) The per-tool cost table (UX-2277)

Each real tool's own CPU and, where the span holds no modelled work, its wall, per invocation and over the build:

| Tool | Attributed by |
|---|---|
| buildbox-run, the bwrap shim + bwrap (one pid, one row) and every sandbox tool on the hook-off run | BSD process accounting v3, the kernel's record at each exit for pids under the driver; sums print [sum, sum + count x 20 ms] (utime and stime truncated apart); p50 and p95 only where p50 >= 2 ticks |
| bst, buildbox-casd, the tracer, the sampler | the sampler's last /proc/<pid>/stat before exit (clock ticks, exact); acct beside as a check (comp_t rounds 8 ticks past 81.9 s, 64 past 655 s) |
| make, ninja, cmake, recc, the wrappers, bga-token (run, dtlto) | the hook-off run's acct by comm (net of the hook); the hook-on run's END lines and ts map them to elements; with no acct, the END lines gross, `hook included`; an exec chain lands on its last image (named) |
| ar, ranlib | the hook, as miniature rows with bytes |
| the hook | acct, hook on less hook off (P5-5): one more run of the same topology and N with the hook left out of LD_PRELOAD (the jobserver gate kept); the hook row is on - off per class |
| the meter | the accountant's own CPU, and its self-test's per-charge CPU |

bst and the tracer print two figures each (`undefined` when no quiet window exists): an idle rate (median CPU per second over 100 ms samples with no element
transition and no new process; the controller's 4 Hz tick, the 1 Hz audit, HostSampler and bst's loop live there)
and a per-job residual ((total - rate x wall) / jobs). Wall prints only for spans that hold no charge (bst's head and
tail, sandbox setup, cmake configure with probes at 0 s, casd staging). Excluded: cc1, cc1plus, as, collect2/ld, lto1
and clang backends are miniature plus payload, reported as `miniature`, never summed.

Why these are real: each tool runs as itself on the real kernel and its CPU is the kernel's count at its exit. Where
they are not: 4 real CPUs on 2 SMT cores (each table carries the run's queued share and prints only when the harness
passed); container x86 speed; byte-scaled work (casd, staging, ar, as, ld) on miniature objects, bytes beside; the
hook separated only by the hook-off run, so costs cost one more build per (topology, N) chosen. Pre-3 (process accounting, `acct(2)` as root) held in the breaker's container run.

#### (d) The virtual-core meter (UX-2271), still needed

Yes, at s = 1 with no host fit, for three reasons: without it a payload either burns real CPU (a run cannot exceed
4 cores) or sleeps (oversubscription is free, so `off` with an escape or builders past N never queues and C2's
"wider than the pool" has no consequence to show); the controller's busy and cpu_psi need a source that moves with
N, or every topology at every N reads an idle host and the pool simply fills; and the harness refusals that say "the
real tools ran unsaturated" - which (c)'s numbers depend on - are the meter's lateness, start_lag and T readings. What
it costs: one Python process (its CPU is in the table), one socket round trip and one exec hop per compile step
(the self-test's per-charge figure), the T sampler every 10 ms, and ~1700 lines over UX-2271..2273. Each step's
duration is the topology's declared seconds, so no profile, no sigma and no s(u).

#### (e) What a topology's run prints (UX-2275), stamped modelled

`<out>/topo-<sha12>/lab.json`, schema `bga-lab/1`, `"modelled": true`, per (N, arm, repeat): `topology` (the
parameters and hash), `inputs` and `core_counts` (from replaced(M)), `harness` (each check, value, bound, verdict),
`checks` (C1-C6, verdict and the facts that failed), `token_flow`, `costs` (only when harness passed). No wall, delta
or ordering of builds anywhere. The token-flow observables, each named and marked:

| Observable | Contention-sensitive | Why |
|---|---|---|
| C1-C6 verdicts | yes (race-dependent) | a violating instant depends on the interleaving; read over k seeds with jitter |
| C1's and C3's reckonings beside the product's verdicts | yes (race-dependent) | as above; a disagreement is reported whatever the run |
| peak width per joined element | yes, unless the element ran alone | concurrent elements share the pool, and their overlap moves with step lengths |
| peak tokens held per element, wrapper `want`/`got` | `want` no, `got` yes | the ask is configuration; what is granted depends on overlap |
| tokens-idle and tokens-starved shares | yes | tick-weighted |
| controller moves by cause (add, withdraw, cpu_psi, rss) | yes | cpu_psi follows R+B+T > N, which overlap sets |
| peak builder holds (patched) | yes | bst's first pass interleaves with real-time cache-query completions that run `_sched` |
| DTLTO backends widened past the pin, peak backends | no alone, yes with burners | burners hold tokens for a fixed span |
| recc hits and misses | no | the action cache's content |
| recc-returned tokens taken by another element | yes | overlap |
| tenant-induced withdrawals | yes | timing against the tenant's window |

"Contention-sensitive" means: a real host whose contention stretched some steps more than others could move it; the
lab models none (s = 1), so these read as the token flow of an uncontended N-core build, said beside each.
`tools/vcpu/lab.py --print DIR` prints the table per topology; the guide gets a "Scenario lab (modelled)" section on
running it and reading the stamp, with no measured-table rows.

#### Wire formats

v3.1's, with: the manifest's `contention` and `sigma` removed and `profile` pointing at `bga-topology.json`; the
accountant's cost lookup `topology[element][key]` per kind (cc1, cpp, as, link, lto1, backend, lld, lld-serial,
burn), a miss charging the probe class or the kind's declared default and counted (P4-2), `err nokind` (payload exit
70) only for an unknown kind; the rate `min(1, N/(R+B+T))`; T =
min(runnable - 1, real CPUs); stat extrapolated at read; charge lines carry `t0_ns`; the control socket under a
mkdtemp in /tmp; listeners bound by fchdir; `ok` after bind; listener ids, `mark`, `drop`, `stop`.

#### The sensors and core counts

v3.1's table unchanged (busy, CPU and memory pressure, capacity, ceiling and seed cores, wrapper and distributor
cap, -flto cap: now reached by `lto` topologies, so `BST_TRACE_LTO_CAP` is typed N by the lab and the row reads
`manifest`; opening share; mem_available; live rss and finished peaks real; bst max-jobs typed by the topology at N;
host header real; recipe nproc counted). readers.py and its grep guard as v3.1 (P2-7's patterns).

#### The harness bound

Need = N x c_harness / mean declared unit seconds; the lab refuses a (topology, N) above 0.5 x real CPUs before it
runs (at the fewest CPUs for C5a's points) and names the unit seconds that would fit. After a run: lateness, start_lag,
exec lag (the charge's arrival less the payload pid's fork ts, else its START ts: P5-3), done-to-EOF, tick spacing, no_sample, sensor
drift, the queued share (10 ms samples with runnable - 1 > real CPUs while R > 0, refused above the Poisson tail at
twice the admitted need), the free-run count, the exit and the records window. A cpu_psi withdrawal whose avg10
window overlaps a queued burst for >= 10% of the window refuses that run's controller-moves observable only. Bounds
come from three repeats of the reference topology (`chain`, N 4), 2 x the largest p99, written to lab.py's
constants with the run ids, before any cost table is read.

### The rows, shaped

```text
UX-2271    the vCPU meter runs N virtual cores by processor sharing, the real running processes counted
Files:     tools/vcpu/__init__.py, tools/vcpu/accountant.py,
           tests/unit/test_the_accountant_never_runs_more_than_n_virtual_cores.py
Size:      ~560 (accountant ~310, walk and cases ~250)
Route:     v4's, with the lookup of P4-2: (kind, element, key) in bga-topology.json, else the probe class for a
           key under /tmp/cc* or CMakeFiles/, else the kind's default, each miss counted per kind; `err nokind`
           only for an unknown kind; jitter per (seed, kind, element, key) when the plan turns it on
Guard:     v4's, plus: an `as` with key /tmp/ccAb12.o charges probe (0 s) and counts one probe miss; an lto1
           `ltrans3` charges the declared partition seconds; an undeclared cc1 key charges cc1's default and
           counts it; kind `foo` answers `err nokind`
Mutation:  answer `err nokind` on a miss (the /tmp and default cases red); also T uncapped (reds), busy from R +
           B (reds)
Class:     product
Invariant: the Decision's accountant clauses. Seeded walk: this guard
Proof:     v4's
Model:     sonnet high (dev_track_model.py: a written Decision, no CONCURRENT path)
```

```text
UX-2272    a payload charges each compile step's declared virtual seconds, then runs the real tool
Files:     tools/vcpu/payload.c, tools/vcpu/stage.py, tools/toolchain_params.py,
           tests/unit/test_the_payload_charges_then_runs_the_real_compiler.py
Size:      ~620 (payload ~220, stage ~150, toolchain_params ~15, guard ~235)
Route:     v4's, with keys per P4-2: lto1 `ltrans<K>` from an input matching *.ltransK.o, `wpa` for lto1 with
           -fwpa or no -o; any kind's key under /tmp/cc* or a CMakeFiles/ component sent as such (the meter
           classes it probe); stage.py writes the staged toolchain's manifest sha for the topology hash
Guard:     v4's, plus, with the host gcc (skipped without): cmake's compiler identification runs to a GNU
           compiler with depfile flags through the payload (no exit 70); a 4-function LTO link at -O2, each
           function noinline and used, with -flto-partition=max sends lto1 `ltrans0`..`ltrans4` (main the
           fifth), as `ltrans0`..`ltrans4` (from /tmp/cc*.ltransK.ltrans.o, matched before the probe rule) and
           one `wpa`
Mutation:  key LTRANS by its -o (every key a fresh /tmp/cc*.s: the ltrans case reds); drop noinline (one LTRANS:
           reds); also v4's
Class:     product
Invariant: none of its own
Proof:     v4's
Model:     sonnet high (dev_track_model.py: a written Decision)
```

```text
UX-2273    a modelled capture reads its sensors from the meter, only under a live manifest, and says so
Files:     tools/jobserver/model_sensors.py, tools/vcpu/readers.py, tools/vcpu/wrap.py,
           tools/bst_native_build_tracer.py, bga/cli.py, docs/design/jobserver-protocol.md,
           tests/unit/test_a_modelled_capture_reads_only_the_accountants_sensors.py,
           tests/unit/test_every_core_count_reader_is_named_by_the_model.py
Size:      ~580
Route:     v3.1's row, with BST_TRACE_LTO_CAP typed N under the flag (readers.py's -flto row now `manifest`);
           v4.3: --model-no-hook drops only the hook from LD_PRELOAD, refused unless the pool mode is off; under
           the flag the bind's jobserver_ledger.jsonl is copied in every pool mode, with the vault's FIONREAD at
           the Pool's close
Guard:     v3.1's cases, plus: under the flag a wrapper's environment carries BST_TRACE_LTO_CAP = N; a fixed
           modelled capture holds the ledger and a close vault count; --model-no-hook on auto exits non-zero
           naming P6-1, and on off leaves the gate preload in LD_PRELOAD and the hook out
Mutation:  v3.1's, plus: leave BST_TRACE_LTO_CAP unset (the wrapper falls to nproc: reds); copy the ledger in
           dynamic only (the fixed case reds); accept --model-no-hook on auto (reds)
Class:     product
Invariant: no token moved by this row's code; controller.py and memory.py byte-identical
Proof:     v3.1's
Model:     sonnet high (dev_track_model.py: a written Decision)
```

```text
UX-2274    a seeded generator writes a BuildStream project from named topology parameters
Files:     tools/vcpu/topology.py, tests/unit/test_a_topology_is_named_by_its_parameters.py
Size:      ~640 (topology ~410, guard ~230)
Route:     (a), with Low (a): the name is topo-<sha12> of the canonical project parameters, the generator's
           version and the staged toolchain's manifest sha; the full sha256 sits in bga-topology.json; cores,
           arms, tenant, repeats and seeds belong to the lab plan, not the hash. bga-topology.json carries
           `defaults` (seconds per kind, `probe_s` 0), W (declared work) and CP (critical path) for C4. v4.3:
           every LTO function noinline and used; `partitions` P declares `ltrans0`..`ltrans<P>`, main the last
Guard:     v4's, plus: two plans over one project (cores 4 vs 64) give one name; a toolchain manifest change gives
           another; `defaults` round-trips; a `wide` W 128 x 256 units at 1 s gives W 32768 s and CP 32 s; an LTO
           element with partitions 4 declares five ltrans keys and writes noinline on each function
Mutation:  hash the plan with the project (two plans, two names: reds); also v4's
Class:     product
Invariant: none (writes files)
Proof:     none outside systems code
Model:     sonnet high (dev_track_model.py: a written Decision)
```

```text
UX-2275    the lab builds a topology at each N and arm, reaps every run, and refuses a saturated harness
Files:     tools/vcpu/lab.py, tests/dtlto_arms.py, docs/guides/jobserver.md,
           tests/unit/test_a_lab_run_is_refused_when_its_harness_lagged.py
Size:      ~800 (lab ~550, dtlto_arms ~70, guide ~30, guard ~150)
Route:     v4's driver, plus: the /proc sampler (50 ms, every pid under the driver: comm, exe, ppid, Threads,
           Cpus_allowed_list, utime, stime; its own CPU recorded); C5a's three affinity points per (family, arm)
           at N 13 on the first seed, set by sched_setaffinity on the lab before bga starts (a child cgroup's
           cpuset too when writable), the manifest's N and t_cap held at the full run's; the DTLTO points with
           BST_TRACE_WRAPPER_CAP popped (all three extra); C5b's runs at N 13 and 64 with max-jobs = N; the
           hook-off cost run per (topology, N) chosen for costs, on the `off` arm only, through UX-2273's
           --model-no-hook (no existing mode drops only the hook: pass 6); k seeds with jitter; start_lag
           labelled post-exec (P6-2) and the queued share; three-repeat reference bounds and per-element overhead for C4
Guard:     v4.1's, plus: the planted affinity tool's children read 4, 2, 3 at the three points and C5a flags it;
           a make -j8 that reads 8, 4, 8 (pool starvation at 2 CPUs, the meter held) is not flagged; t_cap in the
           manifest is equal across the three runs; a planted sysconf(_SC_NPROCESSORS_ONLN) tool reads 4 at all
           points, C5a passes it and C5b lists it as suspect at N 13; a cc1 of 2 s then as has start_lag of
           milliseconds, labelled post-exec; the hook-off run's LD_PRELOAD holds the gate and not the hook; a
           plan asking a hook-off run on auto is refused before bga starts
Mutation:  halve t_cap with the affinity (the make -j8 case is flagged: reds); also start_lag from the driver's
           START (the 2 s case refuses: reds), a hook-off run allowed on auto (reds), C5b silent on the online-sized tool (reds)
Class:     product
Invariant: no process of run i alive at run i+1's mark (the orphan case)
Proof:     v4.1's
Model:     sonnet high (dev_track_model.py: a written Decision)
```

```text
UX-2276    the invariant checkers read every modelled capture
Files:     tools/vcpu/checks.py, tests/unit/test_every_modelled_capture_is_checked_for_six_invariants.py
Size:      ~600 (checks ~340, guard ~260)
Route:     (b) above: C1 and C3 from raw rows, the product's verdicts beside, judged under fixed from the bind ledger and close vault with `no controller` beside (v4.3); C2
           pool-wide; C4 Graham's deadline plus measured per-element overhead on CP; C5a over three affinity
           points, one c-form across all; C5b suspects; C6 reaps; each verdict with its k-of-k bound; "what C5
           cannot see" written beside every C5 verdict.
Guard:     v4.1's fixtures with C5 split: C5a flags a tool reading 8, 4, 6 and passes one reading 8, 4, 8;
           C5b lists a tool with 4 threads at N 13 on 4 online CPUs and not one whose 8 equals max-jobs 8; a
           fixed-arm capture with one unreleased acquire reads C3 fail, `no controller` beside; a 64-deep chain of 0.1 s units passes C4 with
           its overhead term; k 3 prints 63%.
Mutation:  read C1 and C3 `not applicable` under fixed (the leak case: reds); also flag on two of three points (8, 4, 8 flags: reds), C5b
           without the explained-bound exclusion (max-jobs 8 is suspect: reds)
Class:     product
Invariant: none (reads files)
Proof:     v4.1's
Model:     sonnet high (dev_track_model.py: a written Decision)
```

```text
UX-2277    the lab's per-tool cost table reads process accounting
Files:     tools/vcpu/costs.py, tests/unit/test_the_tool_cost_table_reads_only_real_tools.py
Size:      ~500 (costs ~300, guard ~200)
Route:     (c) above: the hook-off run's acct by comm, mapped to elements through the hook-on run; the hook row on -
           off per class on `off`-arm pairs only, `off arm only` under auto and patched (v4.3); bst, casd, tracer and sampler from the sampler's last /proc stat, acct beside; sums with
           count x 20 ms bounds; idle rate and residual or `undefined`; miniature rows apart; wall only for
           no-charge spans; with no acct, gross hook-END rows labelled `hook included`
Guard:     200 acct records of 0 ticks print [0, 4.0 s] and no p50; a comp_t past 81.9 s decodes to its rounded
           value and the bst row prefers the sampler's ticks; make's row equals the hook-off record, and the hook
           row is the on - off difference by comm; no quiet window prints `undefined`; no acct prints gross with
           the label and no hook row; a pair whose control rows differ by more than one token is refused
Mutation:  take the tool rows from the hook-on run (the hook counted in them: reds); also the 10 ms bound (reds),
           a residual from an undefined rate (reds)
Class:     product
Invariant: none (reads files)
Proof:     "whose CPU is this?": the kernel's acct record at that process's exit, or its /proc stat read by the
           sampler before exit
Model:     sonnet high (dev_track_model.py: a written Decision)
```

**Deferred:** `UX-2278` recc remote execution on a second virtual pool: still matters (a second pool the jobserver
does not govern is a corner case the lab exists for), still blocked on a local execution service; a researcher on
buildbox-worker + buildbox-run-bubblewrap against casd first. `UX-2279` modelled memory: declared peak rss per step
into the MemoryGate through a proc view keyed by SO_PEERCRED pids, so memory-bound topologies (examples/16's shape)
can reach the gate's withholds; time dilation is cut from it. Also deferred: DTLTO inside bst (needs a clang/lld
sysroot element), ninja if Pre-4 finds no pin.

**Where the Invariant can still break, each named in lab.json:** T's real processes are not slowed by virtual load;
no contention is modelled; memory never binds; a recipe's nproc and the capture header read the container; real lld
spawns 4 threads where width 0 charges N; a stopped payload keeps progressing; /proc/loadavg is the VM's.

#### For the owner

1. The lab reports what happens, not how fast: checker verdicts, token flow and real tool costs per topology and N.
   Observables that a real host's contention could move are marked, not dropped.
2. Host-side tool costs (bst, casd, buildbox-run, bwrap) need process accounting (root in the container). Without
   it those rows read `unmeasured`; the sandbox-side tools still measure through the hook.
3. Recipes inside the sandbox see the container's CPUs. C5a rebuilds a sample of runs at three affinity points and
   names a tool whose children or threads follow the visible count (bga-token's distributor with its cap unset);
   it costs two more runs per (family, arm), three for DTLTO. A tool sized by the online CPU count cannot be caught
   without offlining CPUs; C5b lists it as a suspect only. Tool costs cost one hook-off build per (topology, N).

## Attacks

### Pass 1, on Decision v1 (ecc8217c5, UX-1904)

Read against the cited lines at ecc8217c5; run in the container (host gcc 13.3, cmake 3.28, pinned GNU make 4.4.1,
this tree's `bga-token` built by `tests/token_fault.build_helper()`); scratch `/tmp/claude-0/brk2270`
(`cap/`, `cm/`, `pl/`, `gccshim`, `payload.log`). No lane code exists yet, so nothing below is a suspect unless it says so.

1. identity/capacity · the token client's own core count · Invariant "a modelled run's tokens move exactly as a real
   run's would". **High.** `bga-token` sizes a wrapper's ask and the DTLTO distributor's cap from `cpus()` =
   `sched_getaffinity` (`tools/jobserver/client/token.c:545-552`, used at :1783 and :1967) whenever
   `BST_TRACE_WRAPPER_CAP` is empty, and `tests/jobserver_peak.clean_env` (:91), which `tests/dtlto_arms.py` (:132)
   uses, pops that variable. UX-2277's route (`dtlto_arms.py --model`, not through bst) therefore runs pin and dtlto at
   the container's 4 at every N. Repro `cap/`: pinned make `-jJ --jobserver-style=fifo`, one recipe
   `+bga-token run --tool t --cap "" -- sleep 0.3`; ledger `acquire` rows: J=4 want 4 got 3, J=16 want 4 got 4,
   J=64 want 4 got 4. On a 64-core host the same call wants 64. `cpus()` is a syscall, not an exec, so the sensor
   table's "nproc counted in the raw log" net never sees it. (Under `bga capture`, the tracer sets the cap to the
   ceiling, `bst_native_build_tracer.py:3441`, so the bst route is not hit.) Input for the guard: the modelled dtlto
   arm at N 16 asserts the pin wrapper's `acquire.want` == 16 and the distributor's `--cap` == 16 - slots.
2. mode never run · busy omits every token holder outside a charge · Sensor table "busy cores ... model stat";
   Invariant. **High.** The stat's busy is `min(N, R + B)` with R the payload threads in a charge only. A make job
   holds its token through make's fork, sh, the gcc driver, cc1-real, `as`, collect2/ld and the hook (the Decision's
   own 30-50 ms `c_harness`), none of it in R; a real host's `/proc/stat` counts all of it (UX-857: cc1 is 87-90% of
   the element's CPU). Saturated at N 16 with x64-class 0.35 s units and 40 ms harness, model busy =
   16 x 0.35/0.39 = 14.4; the controller adds on two ticks below `capacity - 1` = 15 (`controller.py:391`, :356),
   where a real host reads 16, in band (:393). The auto arm's pool grows where a real run's holds: the token flow the
   Invariant fixes differs exactly on the arm being predicted. The five harness checks read lateness, not this.
   Input for the guard: a saturated walk (N jobs held, each a charge then a 40 ms uncharged tail) must read busy
   >= N - 1 at the controller, or the row names the under-read and refuses the auto arm.
3. two orders of the same quantity · the walk's conservation check · UX-2271 Invariant "progress == busy integrated"
   and the shared guard's "|integral(busy) - sum(progress)| < 1e-6". **High.** With the stated rate
   `min(1, N/(R+B)) / (1 + alpha min(R+B, N)/N)` and stat busy `min(N, R+B)`, sum(progress) = busy only at alpha = 0
   and B = 0. N 2, one thread, alpha 0.3: progress 0.87/s, busy 1.0/s (diff 0.13 per s, not 1e-6). The closed case
   "B = N halves every rate" (N 2, R 2, B 2, alpha 0): progress 1.0/s, busy 2.0/s. The walk injects tenant edges, so
   the guard cannot be green as written. The resolution that keeps it (busy := payload progress) drops the tenant
   from busy and divides busy by 1 + alpha u, so the controller reads a loaded host as idle (attack 2's add, larger),
   against the Decision's own "tenant ... raise busy and cpu_psi exactly as payload threads do". Input: two checks,
   integral(busy) == integral(min(N, R+B)) and sum(progress) == integral(R min(1, N/(R+B)) / (1 + alpha u)).
4. capacity edge · the alpha cross-check · Calibration "the other pair's CPU ratio is the first check (+/-5 points)";
   the kill rule "the alpha cross-check outside 5 points". **High.** On x64 it cannot fire: alpha comes from cap3
   (peak 3 -> 8), and every other x64 pair runs both arms at peak 8 (readings.md: pairs 8/8, mixed8 8/8, twogiants
   8/8, widechain 8/8), so the predicted CPU ratio is 1.000 for any alpha; measured +2.8% (109 -> 112) and -0.5%
   (210 -> 209) sit inside +/-5 points whatever alpha is. A check with no power is fitting, not prediction. On
   Graviton the linear-in-u form is refuted by the guide's own figures (`docs/guides/jobserver.md:58-60`): alpha 0.47
   from cc1 454 -> 540 at u 0.5 -> 1 predicts the max-jobs-3 pair (u 3/16 -> 1) at 1.47/1.088 = +35.1%; measured host
   CPU 729 -> 841 = +15.4% (20 points). Host-on-host (751 -> 842, alpha 0.27) still predicts +21.0% (5.6 points).
   So Graviton, the only host the Decision reads at 32 and 64, is killed before a run: no 32/64 number can ever print.
   (Assumes 454 -> 540 is the 751 -> 842 pair, as the guide's sentence reads; either attribution misses.) Input:
   a cross-check pair whose widths differ, named per host in `targets.py`, and a slowdown form fitted to both Graviton
   pairs before the lane is built.
5. identity collides · the profile key against the payload key · UX-2272 "key the -dumpbase value"; Calibration
   "keyed by element and the unit's source basename from START's argv". **Medium.** GCC 11+ derives `-dumpbase` from
   `-o`: cmake's `-o CMakeFiles/x.dir/u_007.c.o` gives cc1 `-dumpbase u_007.c.c` (repro `cm/`, host gcc 13.3; the pin is
   gcc 14.3.0, `tools/nix_toolchain.py:48`); the source basename is `u_007.c`. Every unit misses and falls back to the
   element median (small on these uniform generators, but the profile is never read as designed). `CMakeFiles/` reaches
   cc1 only in `-dumpdir` (try-compile: `-dumpdir CMakeFiles/cmTC_9d2d9.dir/ -dumpbase CheckSymbolExists.c.c`), so the
   probe class never matches and a check charges a full unit. The guard's stub ("CMakeFiles/x/CheckSymbolExists.c ->
   key under CMakeFiles") passes a path with no `-dumpbase`, so it is green on the stub and wrong under gcc. Input:
   the payload guard drives the real driver (`gcc -B<payload dir>`) with cmake's `-o` shape and a try-compile.
6. proxy · sigma's numerator · Calibration "sigma = the host's measured cc1 (or host-busy) CPU ... / the profile's".
   **Medium.** x64's readings carry host busy only (readings.md "CPU is host busy seconds"), the profile carries cc1
   utime+stime only, so sigma absorbs bst, cmake, make, as, ld, casd and the hook (10-13%, UX-857) into every cc1
   charge. The lowest-width off arm's CPU is also already inflated by 1 + alpha u_low, and the runtime rate divides by
   it again. Input: sigma divides by (1 + alpha u_low) and uses the same column in numerator and denominator, or the
   row names host-busy as a replaced input.
7. order of two events · PSI's presence is read once · Sensor table "CPU pressure ... model pressure/cpu". **Medium.**
   `PoolController.__init__` sets `psi_present = os.path.exists(path)` once (`controller.py:208`, :210) and `tick`
   reads PSI only when it was true (:381, :383). The wire format writes `pressure/*` "every 2 s of virtual time" and
   lists them apart from the host files written before `listen`; if the first write lands after the controller is
   built, cpu_psi and memory_psi are off for the whole run while the stamp still says `source: accountant`, and
   UX-2140's ranking reads zero withdrawals. Input: verify() refuses unless `stat` and both pressure files exist.
8. capacity edge · AF_UNIX's 108-byte path · wire format `listen <abs path> <nonce>`. **Medium.** The listener's host
   path is `<clone>/.bga/tmp/trace-XXXXXXXX/bind/model/vcpu.sock` (`bst_native_build_tracer.py:3254`, `capture_scratch`
   under the project's `.bga/tmp`), with the clone under the driver's `--out`. Repro: a 122-byte path ->
   `OSError: AF_UNIX path too long`. The format does not say `ok` follows a successful bind; if it follows the bind,
   every arm under a deep `--out` exits 2; if not, the payloads exit 70 mid-build. Input: a 120-byte bind_dir; bind by
   a short path (chdir + relative bind, or a symlinked short dir) and `ok` only after bind.
9. identity collides · arm attribution by time window · UX-2274 Proof "which arm is this?: the accountant's `mark`
   windows". **Medium.** One accountant serves every arm of a (shape, cores); listeners are added per capture and never
   removed; a charge is attributed by when it arrived. A straggler from arm i (a sandbox orphaned by bga's
   `killpg(bst, SIGKILL)`; `buildbox-run` runs `start_new_session=True`, UX-2210 attack 2) keeps its threads in R into
   arm i+1's window and slows it. Input: `listen` returns a listener id, each charge records it, and an arm is refused
   if any charge from an earlier listener is live at its `mark`.
10. mode never run · measured readers · "every measured reader refuses that key (UX-2276)". **Medium.** UX-2276
   touches `owner_reading.py` and UX-2274 `recc_arms.py`; `tools/jobserver_arms.py` (the off/auto pair reader),
   `bga compare`, `bga sweep`/`whatif`/`cache-trend`, `examples/*/check_jobserver_width.py` and `calibrate_width.py`
   read the same capture JSON and plane2 report and are in no row's Files. Input: a list of readers in the guard,
   each refusing a stamped JSON, or the claim narrowed to the two readers that refuse.
11. proxy · kinds with no profile source · "A miss falls back to the element's median for that kind, then the kind's
   class". **Medium.** recc's dependency pass (`gcc -M` -> cc1 `-E -M`, repro `payload.log` line 3) charges `cpp`
   on every hit and miss; the profile is an `off` capture with no `-E` lines, and the cpp class cost is not stated.
   x64 measured that pass at 12.3 s against a 34.66 s arm (readings.md, recc 9800), and the recc rows are calibration
   rows with sign rules. `lld-serial` has no profile source either (`profile.py --dtlto` times backends only). Input:
   a profile row per kind the payload can emit, or the arm refuses on a class fallback for that kind.
12. proxy · replaced inputs not named · Invariant "every replaced input is named in its output". **Medium.** The
   `inputs` dict names sensors only. The real build's `as`, GNU ld through collect2 (not a payload kind: 11/13/19
   link with ld, not lld), cmake configure and make CPU are also replaced, by the 8-line miniature's, and appear
   only in the task file's prose. Input: model.json `inputs` carries each uncharged class with its miniature share.
13. a payload ran free · no detector · the lane's failure mode "a payload ran free". **Medium.** Exit 70 stops a payload
   with no accountant; nothing detects cc1-real running with no payload in front (a driver not rewritten, a cc1 found
   by another prefix, attack 14's exemption). Plane 2 sees it: the payload's exec keeps argv[0] under
   `/bga-model/libexec/`, a direct pin cc1 does not. Input: the arm refuses unless Plane 2's cc1/cc1plus START count
   equals the accountant's charge count for the window, and no cc1 START has an argv[0] outside `/bga-model/`.
14. mode never run · the payload's probe exemptions · UX-2272 "--help, --version, -v, -dumpversion and -print-* exec the
   real tool uncharged". **Low.** The payload sees cc1's argv, not the driver's: `gcc --version` and `gcc -v` alone
   never exec cc1, and `gcc -v -c` passes `-v` and `-version` to cc1 on a real compile (repro `payload.log` line 4:
   cmake's ABI probe). The only cc1 the rule exempts are real compiles.
15. capacity edge · the reference row of the tolerance · "|delta| < 5% must model inside +/-5 points". **Low.** Six of
   thirteen x64 rows (pairs +3.9, mixed8 +3.2, twogiants-b2 +1.1, widechain +2.5, recc-cold/both-cold +2.4, dtlto64
   +1.5) pass a model that predicts 0, and one magnitude miss is allowed: the gate's power rests on seven rows.
16. proxy · Graviton's readings come from older code · kill rule "a sign flip on ... Graviton cap3, pairs, mixed".
   **Low.** The model runs UX-1283/1662/2006, which the readings predate (UX-1662 moved x64's giant peak 13-14 -> 8):
   a sign flip can be the code, not the model, and a match can be luck. Attack 4 already kills Graviton.
17. identity · the stat's age · "older than 0.5 s virtual -> None". **Low.** `t` is accountant-relative and the
   manifest carries no epoch, so `read_sample` can judge age only by mtime (real). State which.
18. signal · SIGSTOP/SIGTSTP of a waiting payload. **Low.** A stopped payload stays in R and its charge progresses; a
   stopped cc1 does not. bst under bga is non-interactive (UX-2210 attack 1), so only a hand-sent stop reaches it.
19. capacity edge · `lld` width 0 = "the host's cores". **Low.** Real lld without `--thinlto-jobs` uses the real host's
   hardware concurrency; the model's 0 is unspecified between 4 and N.
20. failed write · the arm's own exit status. **Low.** The five checks do not include bst's exit status; an accountant
   death mid-arm turns every compile into exit 70 and a short wall, with records possibly unflushed (SIGTERM and
   `stop` flush; a crash does not). The arm refuses on a non-zero capture or a missing records window.

Checked and true: the `-B` route (host gcc 13.3, `gccshim` with the payload prefix first: the payload ran in cc1's
place for `-c`, `-E`, `-M`, `-v -c` and stdin; `-print-prog-name=cc1` names the payload); the trace bind and
`BST_TRACE_LOG` are injected unconditionally (`bwrap_shim.py:893-902`); the controller's host inputs are `cpu_sampler`,
`psi_paths` (cpu, memory, meminfo, cgroup, proc_root) and `_affine_cpus()` only when capacity is None
(`controller.py:203-247`, :270), with `cpu_budget` None under a typed capacity (`bst_native_build_tracer.py:3530`);
`read_cpu_sample` adds affine keys and the controller prefers them (`bst_native_build_tracer.py:1197-1199`, `controller.py:280-282`); controller
timers are real (`time.monotonic`, 0.25 s, `time.time` rows). Not checked (no binary here): recc's local execution
passing the environment through to the compiler; bst's max-jobs rule.

Transitions x classes tried: charge/done/EOF (signal 18, failed write 20, identity 9); listen/verify (capacity 8,
order 7); stat/pressure write and read (order 7, identity 17, scale 2-3); profile lookup (identity 5, proxy 11);
token take by wrappers (capacity 1); controller add/withdraw (mode 2, order 3); calibration judge (capacity 4, 15,
proxy 6, 16); output naming and readers (mode 10, proxy 12-13). Not tried: scale past 1000 concurrent payloads
(13's graph caps concurrency near 200; `ulimit -n` 20000 here), ENOSPC on the records file (the walk names it).

### Pass 2, on Decision v2 (4ca64eb8e)

Read v2 (`/mnt/project-files/sim-lane-226/decision-v2.md`, the branch head) against the code at 4ca64eb8e; ran in
the container (host gcc 13.3, pinned make 4.4.1, this tree's `bga-token`); scratch `/tmp/claude-0/brk2270`
(`t.py`, `pl/{cc1,as,collect2}`, `gccshim`, `payload2.log`). Closed by v2 and checked: 3 (two integrals), 5 (key from
the positional input; as's `-o` less `.o` gives `unit_07.c`, `payload2.log` line 1), 6 (sigma one column), 7, 8 for
listeners, 9 for charges, 11, 13 for the bst route, 14, 15, 17, 19, 20; 1 for the dtlto cap (token.c:1823-1825:
`--cap` bounds the tokens read past `--slots`, and N - width + 1 exceeds the N - width the pool holds, so it does not
bind; the wrapper's ask is BST_TRACE_WRAPPER_CAP = N). The -B prefix reaches `as` and `collect2` too (`payload2.log`).
"new" below means v2 introduced it or v1's answer does not close it.

1. capacity edge · the saturation probe's population · v2 (2) "once the pool is full must read busy >= capacity - 1
   in >= 90% of ticks, else every auto and patched arm at that N is refused". **High, new.** "Pool full" is not
   "saturated": once the pool reaches ceiling - 1 it stays there through the giant's drain, the link and the
   install, where a correct model reads busy far below capacity - 1. examples/11's giant is 256 equal units: at N
   width the compile phase is 256/N unit-times and the drain about one, plus the link (one collect2 charge) and the
   install. At A72 cost (1.6 s), N 16: 16 waves = 25.6 s, drain 1.6 s plus link and install ~2 s -> ~12% of
   full-pool ticks under capacity - 1; N 32: 8 waves, ~22%; N 64: 4 waves, ~36%. The probe refuses every auto and
   patched arm at 16, 32 and 64 on a model whose busy is right, so no 16-64 auto number can print. Input: judge only
   ticks where the vault is empty (every token held, `_count_tokens == 0`, `controller.py:433`) and the records'
   R + B + T >= N; a correct model passes, a charges-only busy (v1) still fails at 14.4.
2. proxy · the contention band at an unmeasured N · v2 (4) "every arm runs twice, s = 1 and s = the nearest host's
   s(1)". **High, new.** A constant s stretches every charged second of both arms alike, so it cancels in the arm
   delta, which is the number the lane predicts: a compute-bound wall is s x CPU / width, and
   (s W_auto)/(s W_off) = W_auto/W_off. The band's width on a delta is only the unscaled real share (T, the
   uncharged classes), a few points, while the effect it exists for is the slope of s between the arms' widths:
   cap3 at N 32 runs off at u 3/32 and auto at u 1; Graviton's own table gives s(0.09) = 1.0, s(1) = 1.155, a
   15.5-point shift in the delta that neither edge contains. The output then prints a narrow band around a
   delta that is wrong without saying so. Input: the band's edges are s(u) = 1 everywhere and s(u) = the nearest
   host's table at each arm's own u (or its slope scaled to N), and model_reading prints the delta at both.
3. proxy · T is runnable, not running · v2 (2) "T = the real runnable count from /proc/loadavg less the accountant".
   **Medium, new.** Measured (`t.py`, 200 reads at 10 ms): idle T = 0 (199/200); with 12 spinners on this 4-CPU
   container T = 12 (192/200), though 4 run. T counts the container's run queue as modelled cores: when the real
   CPUs saturate, the queued harness both lasts longer (real speed /3 here) and is counted in full in busy, in the
   payloads' share `N/(R+B+T)`, and in PSI's `R+B+T > N`. The after-run refusal allows real busy >= 0.9 x real CPUs
   in 10% of samples; ten clustered 100 ms samples fill one 2 s PSI window (pct 1.0 -> avg10 +18 > 10), so a burst
   reaches `cpu_psi` withdrawals (`controller.py:381`, :386). Input: T = min(running, real CPUs) scaled by the
   real-speed ratio, or refuse a window whose PSI rise coincides with real saturation.
4. identity collides · `drop` ends charges, not processes · v2 (9). **Medium, new.** `drop` EOFs the charges, but a
   straggler past its payload (cc1-real, ld, a configure, a spinning recipe in a sandbox orphaned by
   `killpg(bst, SIGKILL)`, UX-2210 attack 2) keeps running, and T, VM-wide, now counts it as busy in the next arm
   (v1 had no T, so this route is new). `mark`'s live check reads charges only. Input: `mark` refuses until T
   reads 0 over 1 s, or the driver reaps bst's descendants as a subreaper before `mark`.
5. capacity edge · the control socket's path · v1 attack 8, not closed. **Medium.** The fchdir bind covers listeners;
   `<model_dir>/control.sock` is bound and connected by absolute path (the accountant at start, `verify` in the
   tracer, the driver), with `model_dir` under `--out`. Repro as pass 1: a 122-byte path -> `AF_UNIX path too
   long`. Input: the 120-byte case for the control socket, bound the same way and connected by a short path.
6. mode never run · the wrap's escapes · v2 (10) "only tools/vcpu/unwrap() reads inside". **Medium, not closed.** The
   tracer writes measured content outside `args.output`: `write_resource_profile` beside it for the run store's
   aggregate (`bst_native_build_tracer.py:12582-12585`), the `--run-dir` extraction with the jobserver block
   (:12587-12614, and the Decision's arms pass `--run-dir`), a second `json.dump(report)` to `args.output`
   (:12626) that a wrap.write at :12574 alone misses, `--json` and the text report on stdout (:12628-12631), and the
   `.jobserver_ledger.jsonl` and `.jobserver_status.json` side files. Input: the guard lists every file a modelled
   capture leaves and asserts each is wrapped or carries the stamp, and the second dump goes through wrap.write.
7. mode never run · readers.py's grep · v2 (1) "a guard reds on an unlisted one". **Medium, not closed.** The patterns
   (Python `os.cpu_count`, `sched_getaffinity`, `cpu_count(`; C `sched_getaffinity`, `_SC_NPROCESSORS`; shell
   `nproc`, `getconf`) miss core counts read today: `read_cpu_sample` counting `cpuN` lines of /proc/stat
   (`bst_native_build_tracer.py:1195-1196`); sysfs topology (`tools/_run_context_common.py:48`,
   `tools/bga_snapshot.py:78`), which feeds `host_manifest` and `physical_cores` into the capture
   (`_run_context_common.py:177`, `bga/hostinfo.py:184-185`); `/proc/cpuinfo` (`examples/20-forced-width/check_gate.py:117`);
   Python's `os.sysconf("SC_NPROCESSORS_ONLN")` (no leading underscore). A modelled capture's header says 4 cores
   and nothing names it. Input: the grep adds `cpu[0-9]`/`startswith("cpu")`, `devices/system/cpu`, `cpuinfo` and
   `SC_NPROCESSORS`, and the mutation plants one of each.
8. proxy · the `link` row reads collect2's own CPU · v1 attack 12, not closed. **Medium.** collect2 forks ld and waits;
   the hook's END `utime + stime` (self) for collect2 holds none of ld's work, and ld is not a payload kind. The
   giant's real link (256 objects of 9800 lines) is charged at collect2's milliseconds and runs at the miniature's
   cost. Input: the link row sums collect2's END and its ld child's END, keyed by the collect2 `-o`.
9. capacity edge · the validator's floor · v2 (15)/(4) "x64 at 8 is the only validator"; "rows a code change moved are
   dropped". **Medium, new.** Six powered rows, one miss allowed, and no floor on what the researcher's drop leaves
   (twogiants-b1's +47.7% was the builders floor UX-2006 since changed, so it is a candidate). After three drops the
   model passes on two of three powered rows. Input: the judge refuses with fewer than five powered rows left, and
   the allowed miss is one per five.
10. identity · `as` key for a one-step compile and link · v2 (5). **Low, new.** `gcc m.c -o giant` hands as
    `-o /tmp/ccXXXXXX.o` (`payload2.log` line 2): the key is random per run and always misses (cmake's compiler
    identification compiles this way). Harmless on these fixtures (falls to the element's median); state it.
11. a payload ran free · UX-2277's route has no Plane 2 · v2 (13). **Low, new.** `dtlto_arms.py --model` runs outside
    `bga capture`, so there is no hook and no START count; its guard counts charges in a stub run only.
12. proxy · s(u) from host-busy columns applied to cc1-only charges · v2 contention table. **Low, new.** Graviton's
    pairs read cc1 454 -> 540 (1.189) against host 751 -> 842 (1.121); the table's s(1)/s(0.5) = 1.121 under-stretches
    cc1. x64's s(1) = 1.168 also carries the pool's own CPU (pairs at equal u: +2.8%), which the model's real wrappers
    add again in T.
13. proxy · T counts the miniature's tool hops on top of full charges · v2 (2). **Low, new.** After `done`, cc1-real
    and as-real run on 8 lines (real, in T) after their full cost was charged: a small over-read of busy per unit.
14. signal · the paused-peer rule and the spine · v2 (18). **Low, new.** `/proc/<pid>/stat` reads `t` in a ptrace stop
    (the optional spine) and `T` when stopped; say which pauses.

Transitions x classes tried: saturation probe (capacity 1); band at unmeasured N (proxy 2); T sampling (capacity 3,
measured; proxy 13); listen/mark/drop (identity 4, capacity 5); capture writes (mode 6); core-count readers (mode 7,
grepped); profile rows (proxy 8, identity 10); judge (capacity 9, proxy 12); free-run (11); peer state (signal 14).
Not tried: SO_PEERCRED across a real bwrap pid namespace (no bst or bwrap build here); the pinned gcc 14.3's
`--with-as` (not staged in this container; if it is set, gcc ignores -B for as and the as payload never runs).

### Pass 3, on Decision v3 (cfbaf1049)

Read v3 (`/mnt/project-files/sim-lane-226/decision-v3.md`, the branch head) against the code at cfbaf1049; ran in the
container (host gcc 13.3, GNU make 4.3, 4 CPUs); scratch `/tmp/claude-0/brk2270/h` (a 256-unit 8-line make tree
through `-B` with a payload that sleeps its cost, `samp.py` reading `/proc/loadavg` every 10 ms). Checked and closed:
P2-5 (control under /tmp, <= 100 bytes), P2-7 (the grep now names every site pass 2 listed), P2-8, P2-9, P2-10,
P2-11, P2-12's x64 arithmetic (1.168 / 1.028 = 1.136), P2-13, P2-14, Pre-2; the derived names under P2-6
(`f"{args.output}.jobserver_ledger.jsonl"`, `.jobserver_status.json`, `.diagnostics.jsonl`,
`bst_native_build_tracer.py:12293-12310`; `plane2-resource.json`, `bga/run_store.py:94`, is fixed-named and v3 wraps
it). "new" means v3 introduced it or did not close it.

1. proxy · the 32/64 ordering and its "lower bound" · P2-2 "an ordering prints only when both edges, s = 1 and the
   nearer host's table at live u, give the same order with a gap >= 5%"; owner note "an ordering only where it holds
   with and without contention". **High, new.** (a) At 32 and 64 the upper edge is Graviton's 16-core curve, which v3's
   own Rejected line calls "an assumption, not a measurement" when used as a bound. Edges that do not bracket the
   true contention at 64 cores certify nothing: if the real s(1) at 64 is above 1.225 (64 jobs on shared memory
   bandwidth), auto's high-u work stretches further while off's low-u work does not, and an auto-first order that
   held at both edges can flip outside them. (b) The 5% gap is inside the error the validator admits: a model passes
   with each powered delta off by max(5 points, 25%), one miss per five, and every wall within +/-15%, so a 5% gap
   between two modelled walls is below the resolution of the model that passed. (c) "Lower bound (contention only
   slows)" holds only inside the model: the s = 1 wall carries the same +/-15% wall error, and list scheduling under
   a feedback controller is not monotone in task length (Graham's anomalies), so a longer charge can shorten a
   modelled wall. The output then prints "order holds" and "lower bound" where neither is established. Input: at
   32/64 print walls labelled "s = 1, modelled", no bound; an ordering only when the gap exceeds the validator's
   tolerance (>= max(5 points, 25%) plus the wall tolerance) at s = 1 and at an s(1) named as assumed, both stated.
2. capacity edge · the 2% runnable refusal against the harness · P2-3 "refused when real runnable exceeds real CPUs in
   > 2% of 10 ms samples". **Medium, new.** Measured on the emulated harness (make, sh, the gcc driver, a sh payload
   sleeping its cost, cc1 and as on 8-line units; no bst, casd or hook): steady state, after a 3 s warm-up, runnable
   > 4 in 2.2% of 1160 samples at -j8 with 0.35 s units (x64 at 8, the validator) and 3.4% of 1155 at -j16 with 1.6 s
   (A72 at 16), max 8 and 16; whole run including start 3.9% and 3.6%. Both arms sit far inside the before-run bound
   (need 8 x 0.04 / 0.35 = 0.9 and 16 x 0.04 / 1.6 = 0.4 of 2.0). Equal sleeps keep the emulation's jobs in step,
   which overstates the bursts; real per-unit costs vary a few percent. Even so, a Poisson harness at mean 1.6
   runnable (64 cores, A72) exceeds 4 in 2.35% of samples. The 2% bound does not follow from the before-run bound,
   so an admitted calibration arm can be refused and the model killed ("no calibration arm refused"). Input: derive
   the after-run bound from the before-run need (or the reverse), and measure the real harness's share at x64 8 in
   UX-2274 before fixing either number.
3. identity collides · the subreaper's "no child" rule and the accountant · P2-4 "mark for the next arm is refused
   until the driver has no child", "SIGKILLs every remaining child". **Medium, new.** The driver starts one accountant
   per (shape, cores, edge) and keeps it across arms; it is the driver's child (a double fork only re-parents it to
   the same subreaper). As written, either the post-capture sweep SIGKILLs the accountant (the next `mark` meets a dead
   control socket: refused) or the accountant keeps the child list non-empty (every `mark` refused). Input: the sweep
   and the mark check exclude the accountant's pid, recorded at spawn; the guard's orphan case runs with a live
   accountant child beside the orphan.
4. mode never run · Pre-1's folded `as` against the free-run count · Pre-1 "the as kind is folded into cc1"; harness
   "the free-run count: payload STARTs == real cc1/cc1plus/as/collect2 STARTs == charges". **Medium, new.** Folded
   means as runs the pin's own binary with no payload in front, so every unit adds a real `as` START with no payload
   START: the count refuses every arm on a `--with-as` toolchain, the case Pre-1 exists for. Input: under
   `as: folded` the count drops `as` from the real side and the charges side, and the guard's --with-as stub runs
   the count.
5. proxy · Graviton's s(1) abscissa · v3 contention table "(1.0, 1.225, cc1 over 0.5)" from pairs auto. **Medium,
   present in v2, not raised in pass 2.** The Graviton readings (2026-09-25) predate UX-1662. On x64 the same arm's
   giant peaked at 13-14 on 8 usable CPUs before the fix (readings.md, run 47395108396), so pre-fix Graviton auto
   likely ran with u above 1. The 18.9% cc1 rise then includes oversubscription cost and belongs at u > 1, while the
   model's u is capped at 1 (`min(R+B+T, N)/N`). Placing it at 1.0 over-stretches every saturated charge at 16, where
   deltas print. Input: the Graviton pairs-auto giant peak from its run, and the point at u = peak/16 (flat past 1 is
   then a lower edge), or the point dropped and 16 printed like 32.
6. proxy · user-named capture files · P2-6 "every file the tracer derives from it carries `.modelled.`". **Low, new.**
   `--raw-log`, `--wrapped-log`, `--invocation-log` and `--cpu-samples` write where the caller names them
   (`bst_native_build_tracer.py:11348`, :11369), not derived from the output, and the free-run count needs the raw log
   kept. The guard lists the files of a stub capture with the flags it passes. Input: under the model each of these is
   refused or must also end `.modelled.<ext>`.
7. capacity edge · the quiet-T gate is VM-wide · P2-4 "until ... T's 1 s mean < 0.5". **Low, new.** `/proc/loadavg`
   counts every process in the VM; any other workload in the container keeps T up and `mark` waits with no timeout.
   Input: a bounded wait, then `refused: host not quiet`, with T's reading in the row.
8. proxy · sensor drift is plumbing only · P2-1. **Low, new.** It compares the controller's busy with the accountant's
   own min(N, R+B+T), so it passes whenever the seam works, whatever a real host would read. Since the probe's cut,
   fidelity of the busy band rests on x64 at 8 alone; say so in the harness section. `read_sample`'s extrapolation
   also keeps a stalled accountant's last rate for up to 0.5 s (the lateness check covers it).
9. proxy · the hook preloaded into dtlto_arms --model · P2-11. **Low, new.** x64's dtlto rows were measured without
   the hook (the capture overhead row reads +5.6 to +8.5%). Its cost lands in T, real; name it beside the row.

Transitions x classes tried: the 32/64 print rule (proxy 1); after-run refusal (capacity 2, measured); arm sweep and
mark (identity 3, capacity 7); folded staging against the free-run count (mode 4); contention points (proxy 5);
capture file names (mode 6); drift check (proxy 8); dtlto route (proxy 9). Live contention at instantaneous u stays a
payload-duration substitution (the controller code is unchanged, only charge lengths move), and between measured
points it is read only by interpolation, flat outside them. Not tried: the real harness with bst, casd and the hook
(no bst here), so finding 2's shares are an emulation, not the product's.

### Pass 4, on Decision v4 (e07b66cb1)

Read v4 (`/mnt/project-files/sim-lane-226/decision-v4.md`, the branch head) against the code at e07b66cb1, from the
re-scoped purpose (corner cases, per-tool cost, topologies; no speed claims). Ran in the container: host gcc 13.3,
ninja, this tree's `bga-token`, and `acct(2)` as root. Scratch is `/tmp/claude-0/brk2270`: `payload2.log`,
`payload3.log` (a logging `lto1` payload under `-B`) and `acct.bin`. Checked and moot under the cut: P1-4, P2-1, P2-2,
P3-1 and the calibration Mediums. P1-2 and P1-3 stay closed. "new" means v4 introduced it or left it open.

1. checker passes on a broken invariant · C5 "no tool sized to the real host"; Highs "P1-1 ... is now caught as a
   class by checker C5". **High, new.** C5 would not catch the bga-token affinity class on either route.
   (a) On the bst route the tracer always sets `BST_TRACE_WRAPPER_CAP` to the ceiling
   (`bst_native_build_tracer.py:3441`), so `cpus()` is never reached and an acquire row can never read `want 4`. The
   setup excludes the defect, and C5's case is a synthetic fixture.
   (b) On the dtlto route there are no acquire rows: `tests/dtlto_arms.py` and `jobserver_peak.clean_env` set no
   `BST_TRACE_JOBSERVER_LEDGER` (token.c:157 writes nothing without it). bga-token is static (`file`: "statically
   linked"; `tools/native_trace/prebuilt.py:319-320`), so the hook writes no START for it. The hook's `execve`
   wrapper (hook.c:1377-1381) does not log the target's argv. bga-token's `--cap`/`--slots` therefore appear in no
   fact. v4 also sets the cap to N on that route, which masks the class there too.
   (c) The class is a tool that reads the CPU count itself, and C5 reads only numbers bga prints:
   - ninja with no `-j` runs nproc + 2 (`ninja --help`: "default=6 on this system");
   - real lld threads by hardware concurrency (named, never checked);
   - make with a bare `-j`, and gcc `-flto=auto`.
   None puts K in argv, and C5 matches only "== real CPUs", so a 6 or an 8 passes.
   (d) START lines are cut at 8192 bytes (hook.c:883 `char line[8192]`, `argv=cut`). A fanin link of 4096 objects
   hides every flag after the cut.
   Input for the guard: plant a sized defect in one sandbox (a tool that reads `sched_getaffinity` and runs that many
   children, with no flag in its argv). C5 must red from facts the hook writes: each pid's peak concurrent children
   (Plane 2 ppid overlap) equal to real CPUs where the topology at N 13 allows more.
2. generator cannot reach its shapes · v4 wire formats "a kind or step missing from it `err nokind` (payload exit
   70)"; generator families `cmake-make`, `cmake-ninja`, `lto`. **Medium, new (v4 re-opens P2-10, whose answer rested
   on the median fallback v4 removed).** Some steps have keys no generator can declare:
   - cmake's compiler identification compiles and links in one step, so its `as` gets `-o /tmp/ccXXXXXX.o`
     (`payload2.log` line 2: a random key);
   - try-compile `as` and `collect2` keys are `-o` basenames with the `CMakeFiles/` component gone, and the probe rule
     covers cc1 only;
   - `lto1` LTRANS has `-o /tmp/ccXXXXXX.s` with input `/tmp/ccXXXXXX.ltransK.o`, and WPA `lto1` has no `-o` at all
     (`payload3.log`: `-flto=2 -flto-partition=max` gave four LTRANS lines, every `-o` a fresh `/tmp/cc*.s`).
   So every lto link exits 70. cmake's compiler identification fails, and cmake either aborts or continues as
   "unknown compiler" without GNU depfile flags, which is not the real tools' path.
   Input: steps under /tmp or a CMakeFiles/ directory charge a declared probe class (0 s), and LTRANS is keyed by
   partition index (`ltransK`).
3. proxy · C1 and C3 read the product's own verdict · C1 "the ledger's final row (`balanced`),
   `jobserver_pool.conservation`"; C3 "`leaks_by_cause`, the final row's debt, `jobserver_tokens_unmapped`". **Medium,
   new.** These are the controller's and the report's conclusions, so a defect in that accounting is agreed with,
   never found. That defeats a lab whose job is corner cases in the product. Input: an independent count. Read the
   vault (FIONREAD) at stop against seed + adds − withdraws from the control rows, and pair acquire and release rows
   per holder from the raw ledger and the `.acquires` file.
4. checker fails a correct run · C4 "bst exits 0 before 3 x the topology's critical path in virtual seconds + 120 s".
   **Medium, new.** A build at N takes at least total work / N, so a critical-path-only deadline fails wide graphs at
   small N. Example: `wide`, W 128, each element 256 units of 1 s at max-jobs 8. The element takes 32 s (CP 32 s, so
   the deadline is 216 s), but the work is 32768 s, which is ~2520 s at N 13 and 512 s at N 64. C4 reports a hang
   that is not one. Input: deadline = 3 x max(CP, W/N + CP) + 120 s (Graham's bound), with the guard's `wide` case
   at N 4.
5. observable marked insensitive · token-flow table "C1-C6 verdicts: no", "conservation verdict, leak count, escapes:
   no". **Medium, new.** A property checked at every instant is still sensitive when the defects behind it are races,
   because whether a violating instant occurs depends on the interleaving. UX-2210 pass 1 measured a release-then-reserve
   race taken 54-58 of 60 times with no loop work between, and 0 of 60 with 5-20 ms of it. A pass at s = 1 is one
   interleaving. Input: mark the verdicts "sensitive (race-dependent)", and run each checker over seeds with jitter on.
6. tool cost reads a proxy · the hook row "500 execs of a small dynamic binary with and without the hook ... times the
   build's traced execs". **Medium, new.** The hook's cost per process is not constant:
   - it writes START with up to 8 KiB of argv (hook.c:883) and an END with rusage;
   - it wraps exec and fork;
   - so its cost scales with argv length and with what a process does (a 4096-object link, a make forking hundreds of
     jobs), which is the topologies the lab adds.
   The tool rows also still hold the hook's CPU, so adding a hook row counts it twice. Input: the A/B on each tool
   class at the topology's own argv sizes, and the tool rows printed net of it.
7. tool cost reads a proxy · acct v3 resolution · (c) "per invocation (count, sum, p50, p95)". **Medium, new.**
   Measured: with `acct()` on, 200 of 200 `sh -c true` records carry utime + stime = 0. The kernel truncates to AHZ
   100 ticks, so per-invocation p50/p95 of short host processes read 0, and sums run low by up to one tick per process.
   The guard decodes `comp_t` but never meets truncation. Input: the bias stated per row (count x up to 10 ms), and
   p50/p95 suppressed below 2 ticks.
8. tool cost reads a parameter · whole-build rows for the tracer and bst. **Medium, new.** Part of their CPU is per
   second, not per job (the controller's 4 Hz tick, the 1 Hz audit, HostSampler, bst's loop). Wall is set by the
   topology's declared virtual seconds, so the row moves with an input the generator chose. Input: per-job and
   per-second components split, or the row normalised by wall beside its sum.
9. saturation unjudged · v3.1's `start_lag` kept as the harness's saturation check, with T capped at real CPUs. **Medium,
   open (v3.1, not attacked before).** `t0` is taken at the payload's `main()`, after exec and ld.so, so `start_lag`
   times only the connect/write window. A queued harness beyond 4 runnable is dropped from T, and so from busy and the
   controller, while CFS keeps a new task's wait at a few ms with ~18 runnable on 4 CPUs. Pass 3's emulation saw bursts
   of 16-18 runnable in 2.2-3.4% of samples. Busy under-reads in those bursts, and the controller-moves observable
   moves with no refusal. Input: `t0` from the parent's fork (the gcc driver's START ts in Plane 2), or the burst share
   judged again with its bound derived from the admitted need.


Lows, all new:

- (a) `topo-<sha8>` hashes run-plan parameters (`cores`, `arms`, `tenant`) with the project's: one project gets many
  names. The toolchain pins are not in the hash, and sha8 is 32 bits.
- (b) The `lto` family says "-flto=jobserver through the wrapper". Under `BST_TRACE_FLTO_ACTIVE` the wrapper strips the
  auth and pins a static `-flto=N` (`_common.sh:158-208`). State which runs, and C5's `-flto=K` expectation follows.
- (c) C2 has no held count for clients that join the pool with no ledger row (a recursive make, lto-wrapper's make, a
  bare `-j`).
- (d) fanin-libs' `ar` and `ranlib` are neither charged nor named in the cost table's tool list.
- (e) "peak builder holds (patched): first pass not sensitive" is too strong: bst's first pass interleaves with real-time
  cache-query and pull jobs, whose completions run `_sched`.
- (f) The harness bounds are fixed from one `chain` N 4 run at 2x its p99, with no repeat.


Transitions x classes tried:

- checkers C1-C6 (proxy 3; mode 1, 4; scale 1d, 4);
- payload keys under the strict lookup (identity 2, measured);
- observables (order 5);
- cost table (proxy 6, 7 measured, 8);
- harness (capacity 9);
- generator naming (Low a).

Not tried: a real bst lab run (no bst here); acct across a bwrap pid namespace (the kernel walks parent namespaces,
read but not run).

### Pass 5, on Decision v4.1 (b9689ad1a)

Read v4.1 (`/mnt/project-files/sim-lane-226/decision-v4.1.md`, the branch head) against the code at b9689ad1a and
attacked only what v4.1 changed. Ran in the container: host gcc 13.3 with logging payloads for `as` and `lto1` under
`-B`, `taskset`, ninja, a C++ `hardware_concurrency` probe and cmake 3.28. Scratch is `/tmp/claude-0/brk2270`:
`payload2.log`, `payload3.log`, `hc`.

Checked and closed:

- P4-2 for cmake's compiler identification (the `/tmp/cc*` and `CMakeFiles/` probe rule, `ltrans<K>` and `wpa` keys).
- P4-4's form.
- P4-8's split.
- The DTLTO worked case. With the cap popped, the distributor runs `slots + min(cpus(), free)` children; `slots` is
  itself the wrapper's `cpus()`-sized grant. That is 2c (8, then 4), which is in the c-form set, so C5 names it.

"new" means v4.1 introduced it or left it open.

1. checker passes on a broken invariant · C5's pair changes affinity only (P4-1: "sched_setaffinity on the lab ...
   plus a child cgroup's cpuset.cpus"). **High, new.** The kernel limits the affinity mask, not the online CPU count.
   Readers of the online count do not move between the pair. Measured under `taskset -c 0-3` then `-c 0-1`:

   | Reader | 0-3 | 0-1 |
   |---|---|---|
   | `nproc` | 4 | 2 |
   | `os.sched_getaffinity` | 4 | 2 |
   | ninja's default `-j` | 6 | 3 |
   | `getconf _NPROCESSORS_ONLN` | 4 | 4 |
   | Python 3.13 `os.cpu_count()` | 4 | 4 |
   | C++ `std::thread::hardware_concurrency()` (glibc `get_nprocs`) | 4 | 4 |

   A tool sized by `sysconf(_SC_NPROCESSORS_ONLN)`, `get_nprocs`, `std::thread::hardware_concurrency`, `os.cpu_count`
   or `multiprocessing.cpu_count`, or by `/proc/cpuinfo`, reads 4 in both runs. "Moves between the pair" is then false,
   so C5 passes while the tool is sized to the real host. These are the readers a C++ daemon or a Python pool uses;
   cpuset leaves them unchanged too (`/sys/devices/system/cpu/online` is global).
   Input: the half run must also shrink what the online-count readers see. Bind a 2-CPU
   `/sys/devices/system/cpu/online`, `/proc/cpuinfo` and `/proc/stat` into each sandbox through the bwrap shim, and
   on the host side run bst under the same binds in a mount namespace. The guard plants a tool sized by
   `sysconf(_SC_NPROCESSORS_ONLN)` beside the affinity one, and both must red.
2. checker flags a correct tool · C5's differential is confounded by the meter. **Medium, new.** The pair is meant to
   change "only the real CPUs the run can see", but the meter's T is `min(runnable - 1, real CPUs)`. On half the CPUs,
   T's cap halves and the harness runs at half speed. busy, the controller's adds and the interleavings all move
   systematically, so any pool-limited width moves between the pair. The c-form set at c = 4 and c = 2 is
   {2, 3, 4, 5, 6, 8}, which covers most small widths. The default max-jobs at N 13 is min(13, 8) = 8 = 2c at c 4, and
   a pool-limited 4 or 3 in the half run is a c-form at c 2. A correct make reading 8 then 4 is flagged. The guard's
   wobble case (13 vs 12) sits outside the set and cannot see this.
   Input: hold the meter's real-CPU figure (T's cap) at the full run's value in the half run. Require the flagged value
   to track c in both directions (a third run at c = 3: {3, 4, 5, 6}). The guard adds a make -j8 whose half-run peak is
   4 from pool starvation.
3. harness refuses every run · P4-9 exec lag "the charge's arrival less its parent gcc driver's START ts (p99 <= 30 ms)".
   **Medium, new.** The gcc driver runs cc1 and then `as` in sequence: `as`'s arrival minus the driver's START includes
   cc1's whole charge, the topology's declared seconds. `collect2` after an LTO `lto-wrapper` likewise waits on its
   siblings. Every compile step therefore puts one `as` charge at seconds of exec lag, p99 exceeds 30 ms, and every run
   is refused. Input: lag from the previous sibling's END under the same parent (or the parent's fork ts, from the
   hook's fork wrapper). The guard has a cc1 of 2 s followed by `as`.
4. checker without facts · C1 and C3 in the `fixed` arm. **Medium, new.** The lab's arms include `fixed`, but the
   tracer names a ledger only under `--jobserver-pool dynamic` (`bst_native_build_tracer.py:12302-12304`), and `fixed`
   starts no PoolController. There are then no control rows, no final row, no FIONREAD reading and no acquire rows. C1
   and C3 reckon from nothing in exactly the arm UX-2210 pass 1 found has no way home for a SIGTERMed bst's tokens.
   Input: under the model the tracer writes a final vault reading and the wrappers' ledger in `fixed` too, or C1 and C3
   read `no facts (fixed)`, never pass.
5. tool cost reads a proxy · P4-6 per-class hook A/B. **Medium, new.**
   - The A/B still runs a synthetic binary per class. It covers argv length and fork count, but not the jobserver gate
     preload that jobserver sandboxes add beside the hook (`preload_list(..., _gated(jobserver, bind_src))`,
     `bwrap_shim.py:900`).
   - The guard checks an identity (net rows + hook row = the measured total), which holds for any estimate.
   - An exact measurement exists: acct records every process, hooked or not, so the same topology and seed run once
     with the hook preloaded and once without gives each class's hook cost by comm, kernel-counted.
   Input: one hook-off run per (topology, N) for costs only (C2-C5 need the hook; the costs do not), with the A/B kept
   only where acct is unavailable.
6. generator cannot reach its shape · the `lto` family's `partitions`. **Medium, open (v4, not raised in pass 4).**
   - On 8-line miniatures GCC partitions by code size. Measured: `-flto=8` gave 1 LTRANS. `--param lto-partitions=8
     --param lto-min-partition=1` still gave 1. Only `-flto-partition=max` split, one partition per function (4 for 4
     functions). The declared `partitions` never appear, so the LTO link's parallel phase is not the topology's.
   - Each LTRANS partition's assembly is `as -o /tmp/ccXXXX.ltransK.ltrans.o` (`payload2.log` lines 10-15). It is
     under `/tmp/cc*`, so P4-2 charges it the probe class, 0 s.
   Input: the generator emits P functions per LTO element and links with `-flto-partition=max` (or one-to-one), the
   guard asserts P `ltrans<K>` charges, and LTRANS `as` is keyed `ltrans<K>` like its lto1.

Lows, all new:

- (a) acct's bound: utime and stime are truncated to AHZ ticks separately, so the floor is count x 20 ms, not 10 ms.
  comp_t also rounds to 8 ticks past 81.9 s and 64 ticks past 655 s, either way, so long-lived bst, casd and tracer
  records can read below their CPU.
- (b) "no failure in k of k" (k 3): with 95% confidence it excludes only races that fail in more than
  1 - 0.05^(1/3) = 63% of runs. Print that bound beside the verdict.
- (c) C4's deadline has no per-element real-overhead term (bst scheduling, sandbox setup, staging, configure). A
  64-deep chain of small units sits near the 120 s slack. Use the reference run's measured per-element overhead x the
  elements on CP.
- (d) The 50 ms /proc sampler cannot see children shorter than 50 ms, so short-child sizing is invisible to C5. Its own
  CPU (every pid's status at 20 Hz) runs in T and in no cost row.
- (e) At high N a busy topology may have no 100 ms window with "no element transition and no new process". The idle
  rate is then undefined, and the residual with it; say so.
- (f) The DTLTO pair cannot reuse "the normal run": normal `--model` runs set the cap to N, and the pair pops it, so
  both runs of the pair are extra.

Transitions x classes tried:

- C5 pair: mode (1, measured), order (2);
- exec lag: order (3);
- fixed arm: mode (4);
- hook A/B: proxy (5);
- lto generator: capacity (6, measured);
- acct, k-of-k, C4, sampler, idle rate (Lows).

Not tried: a real bst lab run (no bst here); which external daemon (casd) reads the online count (no buildbox binary
here).

### Pass 6, on Decision v4.2 (43f8ab9f8)

Scoped to what v4.2 changed: P5-1 to P5-6, the folded Lows and the open question. Read against the code at
43f8ab9f8; ran in the container (host gcc 13.3 with logging payloads under `-B`, `taskset`). Scratch is
`/tmp/claude-0/brk2270` (`payload3.log`, `l*.c`).

Checked and closed:

- C5a's three points filter pool starvation: the guard's 8, 4, 8 follows no single c-form.
- The DTLTO worked case reads 8, 4, 6 = 2c.
- C5b's suspect rule and the "what C5 cannot see" list are honest about what C5 is: suspects are never a pass, and
  "a suspect can be a coincidence" is said beside every verdict. A reader cannot take C5 for a proof.
- P5-6's ordering (the ltrans pattern before the /tmp/cc* probe) and LTRANS `as` keyed `ltrans<K>`.

**Open question, answered from the code: no existing mode drops only the hook.**

- graviton_arms' overhead `capture` arm (`examples/11-serial-giant/graviton_arms.sh:241`) is
  `bga snapshot --no-trace-opens`. The hook stays preloaded, and only open-recording is off. `none` (:240) is plain
  bst with no capture at all.
- The tracer's `--no-inject` (help at `bst_native_build_tracer.py:12104-12107`, env at :3376) passes BuildStream's
  bwrap argv through untouched. That means no bind, no LD_PRELOAD, no BST_TRACE_LOG, no jobserver env and no
  wrappers, so a payload cannot find its socket and exits 70.
- The model-only `--model-no-hook` of UX-2273 is therefore needed, and finding 1 bounds what it may be.

1. invariant broken · P5-5 "one more run with the hook left out of LD_PRELOAD and everything else ... unchanged; the
   cost table is that run's acct records (net of the hook by construction), the hook row is on - off". **High, new
   (code-cited).** The hook is an input to the controller. The no-plan MemoryGate takes finished peaks from the hook's
   END lines in trace.log (`tools/jobserver/memory.py:181-194`, `_end_fields`). Its `_measure` returns None with
   `_unsettled` set whenever a live sandbox's rss exceeds that element's finished peak (:248-254), which is every
   element when no END line ever arrives. `withhold` then returns `rss_unsettled` (:264-266), and
   `_handle_underload` holds on it (`controller.py:361-363`). The MemoryGate is armed under the model (no plan:
   `bst_native_build_tracer.py:3544-3548`). So under `auto` and `patched` the hook-off run's pool never grows past its
   seed. Its make, ninja, wrapper and bga-token CPU then belongs to a narrower build. "on - off per class" mixes the
   hook's cost with a token-flow change, and the cost table is read from a run whose tokens did not move as the hook-on
   run's did. Only the `off` arm (no controller) gives a clean pair. Input: run hook-off cost builds on `off` arms only,
   or keep finished peaks flowing without the hook (the sampler's per-element max rss written in END format). The guard
   asserts the hook-off run's control rows match the hook-on run's adds within one token.
2. claim about the code false · P5-3 "the payload pid's fork ts when the hook's fork wrapper records it". **Medium, open
   (P4-9 not closed).** The hook's `fork` wrapper records no timestamp. It sets `g_forked` only, and only when opens are
   recorded (`tools/native_trace/hook.c:1324-1333`). It wraps `fork` alone, while gcc's driver spawns by `vfork`
   (`nm -D /usr/bin/gcc`: `U vfork`) and GNU make by `posix_spawn` (`nm -D /usr/bin/make`). So exec lag always falls
   back to the payload's START ts, which the constructor writes after exec and ld.so: v3.1's `start_lag` under another
   name. The queue time between the parent's spawn and the payload's exec stays unmeasured. Input: the hook wraps
   `vfork` and `posix_spawn{,p}` and writes the spawn ts into the child's START (a `spawn_ts=` field), and the guard's
   2 s cc1 case asserts the source is `spawn_ts`.
3. checker silenced · P5-4 "under `fixed` (no PoolController, no ledger) C1 and C3 read `not applicable`". **Medium,
   new.** The wrappers' ledger exists under `fixed`. Every wrapper mount sets `BST_TRACE_JOBSERVER_LEDGER` to the bind's
   `jobserver_ledger.jsonl` (`tools/native_trace/bwrap_shim.py:557-561`), whatever the pool mode. The tracer discards it
   only because its copy to the output is dynamic-only (`bst_native_build_tracer.py:3630-3632`, with the path set at
   :12302-12304). C3's acquire/release pairing has its facts in exactly the arm UX-2210 found leaks tokens, and C1 needs
   only a final FIONREAD at the Pool's close. Input: under the model, copy the bind ledger in every pool mode and read
   the vault at close. C1 and C3 judge `fixed` and print `no controller` beside.
4. generator cannot reach its shape · P5-6 "`partitions` = P exactly" with `-flto-partition=max`. **Medium, new
   (reproduced).** `max` gives one LTRANS per surviving symbol, and at -O2 GCC inlines small callees at WPA. Measured:
   - objects compiled without `-O`: `-flto=8 -flto-partition=max` gave 4 LTRANS for g1, g2, g3 and main;
   - the same sources compiled `-O2 -flto`: 1 LTRANS;
   - the same `-O2` objects linked at `-O0`: still 1 LTRANS.
   Generated 8-line functions called once are inlined, and `partitions` collapses to 1 (plus main and globals as extra
   partitions when not inlined, so P + 1, not P). Input: the generator marks each LTO function
   `__attribute__((noinline, used))`, declares `ltrans<P>` for main, and the guard compiles at -O2 and asserts P + 1
   LTRANS charges.

Lows, all new:

- (a) Holding `t_cap` at 4 while affinity gives 2 real CPUs lets T count up to 4 runnable on 2 CPUs. That is queued
  work read as cores, the class P2-3 measured (12 read on 4). busy and the controller still move between C5a's
  points, so "only the real CPUs move" overstates. The three-point filter makes a false flag unlikely; state it.
- (b) The "cannot see" list omits:
  - tools sized by a cgroup CPU quota (ninja 1.12+, Go's GOMAXPROCS, Rust's `available_parallelism`), which the cpuset
    leaves unchanged;
  - load-limited tools (`make -l`, `ninja -l`), whose width follows the VM-wide loadavg rather than N;
  - C5a runs only at N 13 on the first seed of each (family, arm).

Transitions x classes tried:

- hook-off cost run: mode (1, code);
- exec lag: identity of the spawn call (2, code + `nm`);
- `fixed` arm: mode (3, code);
- LTO partitioning: capacity (4, reproduced);
- C5a held meter, C5's list: Lows.

Not run: a bst lab (no bst here).

## Out of Scope

Modelling contention, cache or memory-bandwidth effects beyond a stated slowdown term; replacing the owner's 16-core
run; the upstream BuildStream proposal (`UX-2219`).

## Acceptance Test

The Decision names Files, a Guard, a Mutation and a `Proof:` per route row, and `dev_breaker_due.py --design`
reads the lane's `## Attacks` with no open High (container).
