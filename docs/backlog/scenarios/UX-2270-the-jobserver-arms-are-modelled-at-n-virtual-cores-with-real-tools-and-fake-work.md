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

v3.1 (architect, 2026-12-18), amending v3 for breaker pass 3. Awaiting the owner's call on scope before route rows are filed.

An amendment, not a re-architecture: v3's route, rows and formats stand except where the Amended block and the
edited sections say otherwise. Also read: `/mnt/project-files/sim-lane-226/attacks-pass3.md`. v3 replaced v2. Read as v2 was, plus `/mnt/project-files/sim-lane-226/attacks-pass2.md` and
`tools/bst_native_build_tracer.py` (:12302, :12379-12384, :12570-12632).


```text
Amended:   v3 -> v3.1, one line per finding of pass 3:
  P3-1     at core counts no host measured a curve for (4, 16, 32, 64) nothing about time prints: no wall, delta,
           ordering or bound. The model prints only "token flow at N virtual cores, no time claim": observables
           that are counts or maxima the token flow sets, classified contention-insensitive before any run, each
           with its reason (section "Token flow at N" below): the giant's peak width on 11; the patched pool's
           peak builder holds on 13; whether DTLTO's backends widened past the pin, and their peak, alone
           (burners 0); the ledger's conservation verdict and leak count. Dropped as contention-sensitive:
           tokens-idle and tokens-starved shares (tick-weighted), 13's and 19's giant peak (narrows' and the
           neighbour's overlap moves with charge length), warm recc's returned tokens taken by the neighbour
           (overlap), DTLTO with burners (fixed burn_s against scaled backends), builder hold-seconds. Every
           arm still runs at both edges (s = 1; the nearer host's table at live u, named assumed); an observable
           that differs between them was misclassified and is refused for that run, never printed. The edges
           certify nothing; they only catch a wrong classification
  P3-2     the raw-runnable refusal is cut (an emulation read 2.2-3.4% on admitted arms). Its effect is measured
           instead: each charge line carries the payload's CLOCK_MONOTONIC at main(), and start_lag = arrival -
           that; p99 <= 20 ms. Runnable share is recorded, not judged. Every after-run bound (lateness, start_lag,
           done-to-EOF, tick spacing, no_sample) is provisional until UX-2274's first x64-8 run reads the real
           harness; they are then fixed in targets.py at twice that run's p99, before the judge reads any wall. A
           refused calibration arm makes the calibration unjudgeable (a harness finding), not killed
  P3-3     the accountant's pid, recorded at spawn, is exempt from the sweep and from mark's no-child rule; the
           guard's orphan case runs beside a live accountant child, and the next mark reaches its control socket
  P3-4     under `as: folded` the free-run count drops `as` from both the real STARTs and the charges, stamped;
           the guard's --with-as stub runs the count
  P3-5     the 16-core A72 delta is dropped: Graviton's s(1) point may sit at u > 1 (its readings predate
           UX-1662; x64's pre-fix giant peaked 13-14 on 8). Graviton's table is kept only as the assumed edge of
           P3-1's classification check. x64 at 8 is the only core count that prints time: calibration rows, and
           at the same N the arms it did not measure (patched, pressure, off-wide variants), as deltas
  P3-6     under the model --raw-log, --wrapped-log, --invocation-log and --cpu-samples must each end
           `.modelled.<ext>` or the capture exits 2; the guard's listing passes them
  P3-7     mark waits at most 30 s for T's 1 s mean < 0.5, then `refused: host not quiet` with T in the row
  P3-8     said in the harness section: sensor drift checks the seam only; the busy band's fidelity rests on x64
           at 8 alone; a stalled accountant's extrapolated rate (<= 0.5 s) is the lateness check's to catch
  P3-9     dtlto_arms --model preloads the hook on repeat 1 only (the free-run count); repeats 2 and 3 run
           without it and are the ones judged, as x64's dtlto rows were measured without it
Revised:   v2 -> v3. One line per finding; "closed in v2" is the breaker's own pass 2 reading.
  P2-1     the saturation probe is cut. busy = min(N, R+B+T) holds by construction (UX-2271's walk: T 2 at N 16
           reads 16), so a live probe tests a tautology plus plumbing. The plumbing gets a population-free check
           on every arm instead: each control row's busy_cores against the accountant's own min(N, R+B+T) over
           that row's 250 ms, within max(0.5, 0.05 N) cores on >= 95% of ticks, else `refused: sensor drift`;
           read_sample extrapolates the stat to the read instant (stat carries busy and total rates), so the
           comparison is exact up to the row's write delay
  P2-2     (superseded by P3-1 and P3-5) the constant band is cut. Contention runs live: every charge's rate uses s(u) at that instant's u, so
           each arm meets the curve at its own width. Per N: at a core count a host measured (x64 8, Graviton
           16) the arm runs on that host's table and deltas print. At 32 and 64 no curve is measured, so no
           delta and no magnitude prints (nor at 4): each arm prints its wall at s = 1, labelled a lower bound
           (contention only slows), and model_reading prints an ordering only when both edges, s = 1 and the
           nearer host's table at live u, give the same order with a gap >= 5%; otherwise "order unknown:
           contention unmeasured at N"
  P2-3     (its refusal superseded by P3-2) T = min(runnable - 1, real CPUs): queued work is not counted as cores; an arm is refused when real
           runnable exceeds real CPUs in > 2% of 10 ms samples (was 10% of 100 ms busy samples), so a queued
           harness cannot reach the pressure file
  P2-4     the driver is PR_SET_CHILD_SUBREAPER; after each capture it SIGKILLs every remaining child (orphaned
           sandboxes re-parent to it; a bwrap pid-1's death ends its namespace) and reaps them; `mark` for the
           next arm is refused until the driver has no child and T's 1 s mean < 0.5
  P2-5     the control socket lives in a short directory, mkdtemp under the literal /tmp (never TMPDIR), path
           <= 100 bytes or the accountant exits 2; the guard's 120-byte model_dir case covers it
  P2-6     the wrap is replaced by a name and two refusals: under --model-manifest the output must end in
           `.modelled.json` (exit 2 otherwise), so every file the tracer derives from it (the ledger copy,
           .jobserver_status.json, .admission_status.json, the resource profile) carries `.modelled.`; the
           output and the resource profile are wrapped JSON; --run-dir (the run store, and the second dump at
           :12626) and --json to stdout are refused; the text report's first line is the modelled banner. The
           guard lists every file a stub-bst modelled capture leaves and checks each
  P2-7     readers.py's grep adds `cpu[0-9]`, `startswith("cpu")`, `devices/system/cpu`, `cpuinfo`,
           `SC_NPROCESSORS` (either spelling), `hardware_concurrency`, `CPU_COUNT`; read_cpu_sample's cpuN count,
           the sysfs topology behind host_manifest and physical_cores, and check_gate.py's cpuinfo get rows:
           `real, the header reads the container; modelled.cores is N`; the mutation plants one of each
  P2-8     the link row is collect2's END self CPU plus its ld child's END self CPU, keyed by collect2's -o
  P2-9     the judge needs >= 5 powered x64 rows after drops, else `unjudgeable` (no prediction prints); one miss
           allowed per five powered rows
  P2-10    stated: a one-step compile and link hands as a random -o (/tmp/ccXXXXXX.o); it falls to the element's
           median (only cmake's compiler identification does this here)
  P2-11    dtlto_arms --model preloads the hook (BST_TRACE_LOG to a scratch log) and applies the same free-run
           count: payload STARTs == clang-real and ld.lld-real STARTs == charges
  P2-12    s(u) points are cc1 over cc1 where a host has both (Graviton pairs 454 -> 540), host busy elsewhere,
           each point naming its column; x64's s(1) divides out the pool's own +2.8% at equal u (pairs 109 -> 112),
           since the model's real wrappers add it again through T: 1.168 / 1.028 = 1.136
  P2-13    named in `uncharged`: the 8-line cc1-real and as-real run after their full cost was charged, a small
           over-read of T per unit (measured per run as their summed real CPU over the wall)
  P2-14    the paused-peer rule is cut (P1-18): a stopped payload keeps progressing; bst under bga is
           non-interactive, so only a hand-sent stop reaches one; named. SO_PEERCRED now feeds records only
  Pre-1    precondition, probed: stage.py runs the model gcc's -print-prog-name for cc1, cc1plus, as and collect2
           and needs each to name /bga-model/libexec/<name>; a gcc built --with-as answers its own as: then the
           as kind is folded into cc1 (cc1's charge = cc1 + as for that key, stamped `as: folded`), never skipped
  Pre-2    precondition, retired: SO_PEERCRED across bwrap's pid namespace no longer decides anything (P2-14 cut
           the only reader; P2-4 identifies arm processes by the subreaper's child list)
  P1-1, 3, 5, 6, 7, 11, 14, 15, 17, 19, 20, and P1-8 for listeners, P1-9 for charges, P1-13 for the bst route:
           closed in v2
  P1-2     closed in v2 (T in busy); refined by P2-1 and P2-3
  P1-4     closed in v2 for alpha; the band by P2-2
  P1-8     control socket: P2-5;  P1-9 processes: P2-4;  P1-10: P2-6;  P1-12: P2-8 and P2-13;
  P1-13    the dtlto route: P2-11;  P1-16: Graviton context only, unchanged;  P1-18: cut (P2-14)
Cut:       v2's cuts, plus: the saturation probe; the constant contention band; the paused-peer rule; --run-dir and
           --json under the model; and in v3.1 every time claim at 4, 16, 32 and 64 (walls, deltas, orderings,
           bounds), the 16-core A72 delta, the raw-runnable refusal, and the contention-sensitive observables
Route:     real bst, bga, pool, controller, shim, wrappers, make, cmake, recc, lld and bga-token build a miniature
           of each fixture; a C payload ahead of cc1, cc1plus, as and collect2 (one extra gcc -B prefix) charges
           each step's profiled CPU to a host-side accountant running N virtual cores by processor sharing, with
           the real running processes (at most the real CPUs) counted beside the payloads; the controller reads
           busy and PSI from it through the seams it has, behind a hidden flag and a live nonce; outputs carry
           `.modelled.` and wrapped JSON. x64 at 8 validates and is the only core count that prints time; 4, 16,
           32 and 64 print contention-insensitive token-flow observables only, no time claim.
Rejected:  v2's list, plus: a saturation-gated probe (its passing population is defined by the quantity it
           checks); a constant contention band (cancels in a delta); extrapolating Graviton's 16-core curve to
           32-64 as a bound (it is an assumption, not a measurement); runnable count as cores (P2-3's 12 on 4);
           wrapping each output separately (an open list: the name rule covers every derived file at once)
Files:     tools/vcpu/{__init__.py,accountant.py,payload.c,stage.py,profile.py,targets.py,readers.py,wrap.py},
           tools/jobserver/model_sensors.py, tools/bst_native_build_tracer.py, bga/cli.py, tools/toolchain_params.py,
           tools/model_arms.py, tools/model_reading.py, tools/recc_arms.py, tools/owner_reading.py,
           tests/dtlto_arms.py, docs/design/jobserver-protocol.md, docs/guides/jobserver.md, 8 guards
Size:      ~3650 over 7 rows (below); 2 deferred
Guard:     one per row; the shared one is test_the_accountant_never_runs_more_than_n_virtual_cores.py
Mutation:  per row
Class:     product (R4, R5)
Invariant: a modelled run's tokens move as a real run's: the same binaries and code move every token; replaced,
           each named from the one dict or table that replaced it: the profiled CPU of cc1, cpp, as (or folded),
           link, backend, lld, lld-serial and burn steps; the controller's busy, cpu_psi, memory_psi, capacity,
           ceiling cores, opening share and mem_available; every core count readers.py lists; the miniature's
           real CPU per uncharged class. Accountant: payload rates sum to at most N x R / (R+B+T) <= N;
           integral(stat busy) == integral(min(N, R+B+T)); sum(progress) == integral(R x rate); one end per
           charge (done xor EOF xor drop); R == live threads with work left; T <= real CPUs. Arms: no process
           of arm i is alive at arm i+1's mark. Seeded walk: UX-2271's guard.
Proof:     per row: a connection's EOF (the kernel), the subreaper's child list (the kernel re-parents orphans to
           it), the accountant's loop state, a nonce only the live accountant holds
Split:     breaker pass 4 on v3.1, an amendment (UX-1904). Then
           UX-2271 || UX-2272 || UX-2273; UX-2274; then UX-2275 || UX-2276 || UX-2277. Researcher before UX-2275:
           the commits since the x64 readings' heads that change an x64 arm's token flow
Question:  none blocking; owner calls at the end
```

### Route rows (round 226)

| Id | Title | Priority | Files | Model |
|---|---|---|---|---|
| UX-2271 | the vCPU accountant runs N virtual cores by processor sharing, the real running processes counted | High | tools/vcpu/{__init__,accountant}.py, walk guard | sonnet high |
| UX-2272 | a payload charges each compile step's virtual CPU, then runs the real tool | High | tools/vcpu/{payload.c,stage.py}, tools/toolchain_params.py, guard | sonnet high |
| UX-2273 | a modelled capture reads its sensors from the accountant, only under a live manifest, and every file it leaves says modelled | High | tools/jobserver/model_sensors.py, tools/vcpu/{readers,wrap}.py, tools/bst_native_build_tracer.py, bga/cli.py, docs/design/jobserver-protocol.md, 2 guards | sonnet high |
| UX-2274 | the model arms run at N virtual cores, reap every arm, and refuse an overrun, a free run or a sensor drift | High | tools/model_arms.py, tools/recc_arms.py, guard | sonnet high |
| UX-2275 | the model is read only after it reproduces x64; Graviton is printed beside | High | tools/vcpu/{profile,targets}.py, tools/model_arms.py, guard | sonnet high |
| UX-2276 | a modelled reading prints time only at the validated 8 cores, token flow elsewhere, and never enters the measured table | Medium | tools/model_reading.py, tools/owner_reading.py, docs/guides/jobserver.md, guard | sonnet high |
| UX-2277 | dtlto against pin is timed at 8 virtual cores and its widening read at 16, 32 and 64 | Medium | tests/dtlto_arms.py, tools/vcpu/profile.py, guard | sonnet high |
| UX-2278 | recc remote execution on a remote virtual pool of its own (deferred) | Low | researcher first | - |
| UX-2279 | modelled memory, and a time scale behind a k-invariance check (deferred) | Low | - | - |

All product; none bookkeeping. The breaker is due.

#### Wire formats

```text
manifest   <model_dir>/manifest.json, 0600, written after stat, both pressure files and the host files exist:
           {"schema": "bga-vcpu-manifest/3", "cores": N, "ram_kb", "sigma", "contention": [[u, s, column],
            ...] or [] (s = 1), "scale": 1, "seed", "tenant": [[t0_s, t1_s, cores, mem_psi], ...],
            "profile": {"path", "sha256"}, "control": "/tmp/bga-vcpu-XXXXXXXX/c.sock" (<= 100 bytes),
            "nonce": "<32 hex>", "dir", "mono0"}
control    `listen <abs dir> <nonce>` -> fchdir, bind `vcpu.sock` relative, fchdir back, then `ok <id> <nonce>`
           (`err bind <errno>`, `err nonce`); `mark <label>` -> `ok` or `err live <id> <n>`; `drop <id>` -> closes
           that listener and its connections, `ok <n>`; `stop` -> closing row, `ok`, exit 0
charge     `charge <kind> <element> <key> <width> <t0_ns>\n` (<= 4096, %-escaped; kind in cc1 cpp as link backend
           lld lld-serial burn; width 0 = N; t0_ns the payload's CLOCK_MONOTONIC at main(), for start_lag) -> `done <virtual_ns> <cpu_ns>\n` | `err <reason>\n`
stat       <model_dir>/stat, os.replace on each event and every 25 ms: {"cpu_busy_jiffies", "cpu_total_jiffies",
           "busy_rate", "cores": N, "mono"}; read_sample returns busy + busy_rate x (now - mono) x HZ and total
           + N x (now - mono) x HZ, None when now - mono > 0.5 s; never affine keys
pressure   <model_dir>/pressure/{cpu,memory}, kernel format; avg10 every 2 s: a = a e^-0.2 + pct (1 - e^-0.2),
           pct = share of the window with R+B+T > N (cpu), the tenant's mem_psi (memory)
host files <model_dir>/meminfo (MemTotal = MemAvailable = ram_kb), cgroup/ (empty), self_cgroup (`0::/\n`)
records    <model_dir>/records.jsonl, a row a write: per charge {kind, element, key, width, cost_s, listener,
           arrive, done | eof | drop, peer_pid}; per 100 ms {mono, wall, R, B, T, runnable, busy, real_cpus,
           lateness_ms}; mark, drop and closing rows
```

Processor sharing, exact and event-driven. T = min(runnable - 1, real CPUs), runnable the running field of
`/proc/loadavg`, sampled every 10 ms, averaged over 100 ms. Each payload thread's rate is `min(1, N / (R + B + T)) /
s(u)`, u = min(R + B + T, N) / N, s interpolated from the manifest's table and held flat past its last point; a
width-w charge is w threads, costs dealt greedily in key order. Real processes are not slowed (named). Cost =
profile[kind][element][key] x sigma x jitter(seed, kind, element, key) (0 by default): deterministic per seed. A
miss falls to the element's median for the kind; a kind with no row is `err nokind` (payload exit 70).

#### The sensors and core counts

| Input | Reader | Real source | Under `--model-manifest` | `source` |
|---|---|---|---|---|
| busy cores | `_sample_busy_cores` via `controller.cpu_sampler` (tracer :1212) | `/proc/stat` affine | `bind_cpu_sampler(read_sample)`, extrapolated to the read instant | accountant |
| CPU / memory pressure | `tick` :381, :383 | `/proc/pressure/*` | model files, present before the controller is built (verify) | accountant |
| capacity | `pool_capacity` :4857 | `usable_cpus()` | `--jobserver-capacity N`, `cpu_budget` None | manifest |
| ceiling and seed cores | cli :3691 | `os.cpu_count()` | `cpu_count=N`; mode stays `auto` | manifest |
| wrapper and distributor cap | `token.c` `cpus()` :545 behind `--cap` | `sched_getaffinity` | `BST_TRACE_WRAPPER_CAP` = N (tracer :3441; dtlto_arms --model) | manifest |
| gcc -flto cap | `_common.sh:200` behind `BST_TRACE_LTO_CAP` | `nproc` | not reached (no -flto in 11/13/19) | not reached |
| opening share, mem_available | tracer :12354, `controller.py` :231 | meminfo + cgroup | model files | manifest |
| live rss, finished peaks | `MemoryGate` | `/proc`, trace.log | unchanged (miniature) | real |
| bst max-jobs | bst `_context` | affinity, cap 8 | the driver types min(N, 8) or 3 | driver |
| host header: cores, physical_cores, host_manifest | `read_cpu_sample` cpuN count (:1195), sysfs topology (`_run_context_common.py:48`, `bga_snapshot.py:78`, `hostinfo.py:184`) | the container | unchanged; `modelled.cores` carries N | real |
| a recipe's `nproc` | the recipe | 4 | unchanged; execs counted | real |

`tools/vcpu/readers.py` holds one row per core-count reader site (file, function, call, disposition);
`model_sensors.replaced(M)` builds the overrides and the stamp from it and the table; its guard greps tools/, bga/,
examples/ and tests/ helpers for `os.cpu_count`, `cpu_count(`, `sched_getaffinity`, `CPU_COUNT`, `SC_NPROCESSORS`,
`_SC_NPROCESSORS`, `hardware_concurrency`, `nproc`, `getconf`, `cpu[0-9]`, `startswith("cpu")`,
`devices/system/cpu`, `cpuinfo` and reds on an unlisted site.

The pressure the payloads did not create is `tenant`. UX-2140's case: `tenant: [[20, 1e9, N/4, 0]]` on examples/13
at the safe builders, auto against off; printed at 8 only (a time claim).

Never by accident: no environment variable enables it; the flag is SUPPRESSed; absent, `model_sensors` is never
imported; present, the capture exits 2 before the pool opens unless the output ends `.modelled.json`, --run-dir and
--json are absent, stat and both pressure files exist, and the control socket answers `ok <id> <nonce>` in 5 s; the
payload exits 70 without a live accountant.

#### Time and the harness bound

Scale 1. Need = N x c_harness / mean unit cost real CPUs (c_harness ~30-50 ms, measured by UX-2274): ~1.6 of 4 at
A72 cost and 64 cores, ~7 at Zen 5 cost. Refused before running above 0.5 x real CPUs. Refused after, no wall
printed, on: lateness p99 > 10 ms or max > 100 ms; start_lag p99 > 20 ms; control-row spacing p99 > 0.30 s;
done-to-EOF p99 > 20 ms; `no_sample` > 2% of ticks; sensor drift (P2-1); a non-zero capture exit; a control-socket
EOF; a window without its closing row; the free-run count (as dropped when folded). The five timing bounds are
provisional until UX-2274's first x64-8 run; then twice its p99, fixed in targets.py before any wall is judged.
Real runnable share is recorded, never judged. Sensor drift checks the seam, not fidelity: the busy band's fidelity
rests on x64 at 8 alone.

#### Contention, calibration, and what kills the model

| Host | Points (u, s, column) | Source |
|---|---|---|
| x64, 8 | (0.375, 1.0, host), (1.0, 1.136, host less the pool's +2.8%) | cap3 off 95 -> auto 111 s; pairs 109 -> 112 at equal u |
| Graviton, 16 | (0.1875, 1.0, host), (0.5, 1.030, host), (1.0, 1.225, cc1 over 0.5) | cap3 off 729, pairs off 751 (host); pairs cc1 454 -> 540 |
| profile capture | s = 1 | one job per physical core |

Fitted, stated, spent: no column on either host is left to test s. Time prints only at x64-class unit cost and 8
cores, on x64's table. Graviton's table is the assumed edge of the token-flow classification check below, nothing
else (its u = 1 point may belong at u > 1: its readings predate UX-1662).

#### Token flow at N virtual cores, no time claim (4, 16, 32, 64)

Each arm runs at A72 unit cost (Graviton's sigma; the harness bound allows 64) at two edges: s = 1, and the nearer
host's table at live u (named assumed). No wall, delta, ordering or bound prints. Printed, each a count or maximum the
token flow sets, classified before any run:

| Observable | Shape, arms | Why contention cannot move it |
|---|---|---|
| giant peak width | 11: off, auto, cap3-off, cap3-auto, patched | 256 equal units, nothing else ready: the peak is min(ceiling or max-jobs, ready units), reached once the pool fills |
| peak builder holds | 13: patched | set in the first scheduling pass, 25 elements ready, before any charge ends: min(seed, ready - 1) |
| backends widened past the pin, and their peak | dtlto alone (burners 0): pin, dtlto | no other client: the distributor reads what the pool holds, whatever the backends cost |
| conservation verdict, leak count | every arm | the ledger's final row: tokens home, whatever the durations |

Dropped as contention-sensitive: tokens-idle and tokens-starved shares (tick-weighted); 13's and 19's giant peak (the
narrows' and the neighbour's overlap with the giant scales with charge length, and with it cpu_psi withdrawals);
warm recc's returned tokens taken by the neighbour (overlap); DTLTO with burners (burn_s is fixed, backends scale);
builder hold-seconds. An observable that differs between the two edges was misclassified: it is refused for that run
and the classification goes back to the architect. The edges certify nothing; they catch a wrong row.

Profile, one row per kind: cc1, as, link (collect2 self + its ld child self, keyed by collect2's -o) from one real
`off` capture per shape at one job per physical core; probe rows from the same captures' CMakeFiles/ steps; cpp from a
real recc-cold capture of 19; backend and lld-serial from a real `--funcs 400` DTLTO link with the hook preloaded;
lld = lld-serial plus its backends; burn from argv. sigma: Graviton cc1 over cc1 (pairs off 454 s over the profile's,
divided by s(0.5)); x64 host busy over host busy (pairs off 109 s over the profile capture's, divided by s(1)).

| x64 leg (N 8) | Measured | Power |
|---|---|---|
| cap3 off/auto | -21.7% | sign, magnitude |
| mixed off32/auto32; off4 best | +10.7%; 34.22 s | sign, magnitude, order |
| twogiants builders 1 | +47.7% | sign, magnitude (a drop candidate: UX-2006 changed the floor) |
| recc 9800 js/recc-warm; recc-warm/both-warm | -21.3%; +7.4% | sign, magnitude |
| dtlto 32 modules alone | -6.5% | sign, magnitude |
| pairs +3.9, mixed8 +3.2, twogiants-b2 +1.1, widechain +2.5, recc-cold/both-cold +2.4, dtlto 64 +1.5 | small | inside +/-5 points |
| every arm above | its median wall | absolute, +/-15% |

Pass needs all of: >= 5 powered rows left after the researcher's drops (else `unjudgeable`); each powered sign;
each powered delta within max(5 points, 25%), one miss per five powered rows; each small row inside +/-5 points;
every arm's wall within 15%; summed |delta error| at most half the zero-delta null's. Any failure kills the model:
nothing at another N prints. A refused calibration arm makes it unjudgeable (fix the harness), not killed. Graviton (cap3 -57%, pairs -19%, mixed -18%, noharm +1.1 s)
runs and prints beside, never judged.

#### The arms (UX-2274)

```text
11 (giant)  off; auto; cap3-off, cap3-auto (max-jobs 3); patched (--bst-patch jobserver, --builders N)
13 (mixed)  off4; off-safe, auto-safe (--builders safe_builder_cap(N, min(N, 8))); off-wide, auto-wide (--builders
            4N); patched (--builders N); pressure: off-safe, auto-safe under tenant N/4 (8 only: a time claim)
19 (recc)   js, recc-cold, recc-warm, both-cold, both-warm
dtlto       off, pin, dtlto x burners {0, 2} x modules {32, 64} (UX-2277)
cores       8 (x64 cost): walls and deltas; 4, 16, 32, 64 (A72 cost, two edges): token flow only; 3 repeats
```

Each arm: the clone (hardlinks; model toolchain; generate.sh unlinked and rewritten to 8 lines), XDG config, `mark`,
`bga capture run --model-manifest M ... <arm>-<i>.modelled.json -- bst ...` under the subreaper driver, `drop <id>`,
kill and reap the driver's remaining children except the accountant (pid recorded at spawn), then the readings and
refusals.

#### Output (UX-2276)

`<out>/model.json`, `bga-model/3`: `host` {cores, sigma, contention, scale, tenant, seed, real_cpus}; `inputs`;
`core_counts`; `uncharged` {class: {full_cpu_s, miniature_cpu_s}} including the post-charge 8-line hops; `profile`
{path, sha256, captures, fallbacks by kind, as folded or not}; `harness` (each check, value, bound, verdict);
`calibration` {rows, dropped, powered_left, null error, verdict}; `arms` [{shape, arm, cores, edge (measured | s1 |
assumed-curve), repeat, capture, and either {wall_s, virtual_cpu_s, deltas, peak_jobs, giant_eff_width,
jobserver_pool, shares} at 8 cores, or {token_flow: the table's observables, edges_agree} elsewhere - an arm off 8
cores carries no wall_s, no shares, no virtual_cpu_s}]. `tools/model_reading.py OUT [--beside owner.json]`: at 8
cores medians and deltas; elsewhere the token-flow table under the heading "token flow at N virtual cores, no time
claim", refused observables named.

### The rows, shaped

```text
UX-2271    the vCPU accountant runs N virtual cores by processor sharing, the real running processes counted
Files:     tools/vcpu/__init__.py, tools/vcpu/accountant.py,
           tests/unit/test_the_accountant_never_runs_more_than_n_virtual_cores.py
Size:      ~600 (accountant ~330, walk and cases ~270)
Route:     `python3 -m tools.vcpu.accountant --manifest-out DIR --cores N --profile P [--sigma --contention
           --seed --tenant --ram-kb]`: mkdtemp the control dir under /tmp (exit 2 past 100 bytes), write stat,
           pressure and host files, then the manifest; one thread, one selectors loop over control, listeners
           by id and their connections; T every 10 ms; the PS rule, extrapolating stat, pressure, records. A
           request read to its newline (<= 4096 or `err long`); a torn request at EOF dropped unrecorded; `done`
           once; EOF or `drop` ends the charge in that event. Writes swallow OSError and count it. SIGTERM or
           `stop`: closing row, exit 0.
Guard:     the guard file: a seeded walk (20 seeds x 400 steps) on a virtual clock, socketpairs and a scripted
           runnable reader: arrivals of width 1-4, tenant edges, runnable steps (including runnable 12 on 4
           real CPUs), payload death at each site, drop with live charges, mark with an earlier listener live,
           ENOSPC on every write, a 4097-byte request, an unknown kind; every step: rates sum <= N x
           R/(R+B+T), T <= real CPUs, integral(stat busy) == integral(min(N, R+B+T)) to a jiffy, sum(progress)
           == integral(R x rate) to 1e-9, an EOF'd or dropped charge out of R and never replied to; closed
           forms: N 1, costs 1 and 2 end at 2 and 3; N 2, three of 1 end at 1.5; B = N halves every rate; a table
           with s(1) = 1.2 stretches a saturated run by 1.2 and leaves busy at N, and a narrow arm at u 0.1 by
           1.0; runnable 3 at N 16 with 14 charging reads busy 16; runnable 13 on 4 real CPUs gives T 4; an
           extrapolated read between writes equals the integral; avg10 after 10 s oversubscribed matches the
           recurrence to 0.01; a 120-byte model dir: control under /tmp, listen binds, `ok` carries the id; each
           charge row records start_lag = arrival - t0_ns.
Mutation:  T = runnable - 1 uncapped (the runnable-13 case reads T 12: reds); also busy from R + B alone (the
           saturation case reads 14), a constant s (the u 0.1 case stretches: reds), read_sample without
           extrapolation (the between-writes case reds), control bound under model_dir (120-byte case reds)
Class:     product
Invariant: as the Decision's accountant clauses. Seeded walk: this guard.
Proof:     "has payload X left?": EOF/POLLHUP on its connection, set only by the kernel when its last fd closes
           (SOCK_CLOEXEC; exec after `done`). "whose charge, which arm?": the connection and its listener id,
           the loop's own objects; pids are never keys. "how much is left?": remaining, written by the loop only.
Model:     sonnet high (dev_track_model.py: a written Decision, no CONCURRENT path)
```

```text
UX-2272    a payload charges each compile step's virtual CPU, then runs the real tool
Files:     tools/vcpu/payload.c, tools/vcpu/stage.py, tools/toolchain_params.py,
           tests/unit/test_the_payload_charges_then_runs_the_real_compiler.py
Size:      ~560 (payload ~200, stage ~135, toolchain_params ~15, guard ~210)
Route:     as v2: kinds from argv[0] (cc1, cc1plus -> cpp with -E else cc1; as; collect2 -> link; clang ->
           backend; ld.lld -> lld-serial with a distributor else lld at --thinlto-jobs, 0 = N; bga-burn);
           key(): the positional input's basename (probe under a CMakeFiles/ component of the input or -dumpdir),
           as and collect2 the -o's basename less .o, backend the -x ir input's; only ld.lld and clang with a lone
           --help, --version or -v pass uncharged; socket from BGA_VCPU_SOCK or dirname(BST_TRACE_LOG); exit 70
           on any failure to charge; the request carries t0_ns, CLOCK_MONOTONIC read first in main(); execv(REAL_DIR/<name>-real)
           after done. stage.py: the clone, the payload
           at cc1, cc1plus, as, collect2, their -real links, the shims with --extra-prefix; then Pre-1: the model
           gcc's -print-prog-name for each of the four must name /bga-model/libexec/<name>; as alone answering
           elsewhere (--with-as) writes `as: folded` into the toolchain's stamp file, and profile.py and the
           accountant then add as's row into cc1's for the same key; any other miss exits 2.
Guard:     the guard file, as v2 (host gcc -B with cmake's -o shape, -E -M, a try-compile under CMakeScratch,
           -v -c, a link; the stubs without gcc; 70 cases; ld.lld width cases; key() parity on the 14-row table),
           plus: a one-step `gcc m.c -o giant` charges as with a /tmp/cc*.o key and the lookup falls to the
           median; a stub gcc whose -print-prog-name=as names another path makes stage.py write `as: folded`
           and a stub whose cc1 answers elsewhere makes it exit 2.
Mutation:  key from -dumpbase (reds); also exit without exec, run free with no accountant, exempt -v, and stage
           without the Pre-1 probe (the --with-as stub stages an as payload that never runs: reds)
Class:     product
Invariant: none of its own: one connection per process, ended by done, its death, or drop
Proof:     "is my charge over?": the `done` line on my own connection; EOF or `err` fails the step (70)
Model:     sonnet high (dev_track_model.py: a written Decision)
```

```text
UX-2273    a modelled capture reads its sensors from the accountant, only under a live manifest, and says so
Files:     tools/jobserver/model_sensors.py, tools/vcpu/readers.py, tools/vcpu/wrap.py,
           tools/bst_native_build_tracer.py, bga/cli.py, docs/design/jobserver-protocol.md,
           tests/unit/test_a_modelled_capture_reads_only_the_accountants_sensors.py,
           tests/unit/test_every_core_count_reader_is_named_by_the_model.py
Size:      ~580 (model_sensors ~150, readers ~70, wrap ~40, tracer ~60, cli ~35, protocol ~10, guards ~215)
Route:     bga cli (SUPPRESSed --model-manifest): cpu_count=M.cores, --jobserver-capacity M.cores unless typed;
           exit 2 unless the output ends `.modelled.json`, each of --raw-log, --wrapped-log, --invocation-log and
           --cpu-samples given ends `.modelled.<ext>`, and --run-dir and --json are absent. Tracer before
           the pool opens: verify (stat and both pressure files exist; `listen <bind_dir>/model <nonce>` ->
           `ok <id> <nonce>` in 5 s), --plan and BGA_ADMISSION=1 refused; bind_cpu_sampler(read_sample);
           controller_paths and opening_share on the model files; cpu_budget None. replaced(M) builds overrides
           and stamp from the sensor table and readers.py. wrap.write for the output and the resource profile
           ({"schema": "bga-modelled-capture/1", "modelled", "capture"}); every other derived file already
           carries `.modelled.` through the output's name; the text report's first line is the banner.
           wrap.unwrap(path) refuses an unwrapped file.
Guard:     test_a_modelled_capture_...: v2's seam cases (seed 15 -> 7, capacity 16, busy 12.0, cpu_psi at 50,
           mono 0.6 s -> no_sample, no pressure files / dead socket / wrong nonce -> exit 2, no flag -> host
           paths), plus: output without `.modelled.json` -> exit 2; --raw-log raw.log -> exit 2; --run-dir -> exit
           2; --json -> exit 2; a stub-bst modelled capture with all four log flags, its directory listed whole: every file's name carries `.modelled.` or lies
           under the scratch, the output and resource profile are wrapped, and jobserver_arms.py, recc_arms.py,
           owner_reading.py, check_jobserver_width.py and bga compare find no measured key in either.
           test_every_core_count_reader_...: the grep finds exactly readers.py's sites.
Mutation:  read_sample keeps affine keys (12.0 case reds); also accept --run-dir (reds), drop the name rule
           (the listing case finds `<out>.jobserver_status.json`: reds), plant each of `cpu[0-9]`, a
           devices/system/cpu read, `SC_NPROCESSORS_ONLN` and a cpuinfo read unlisted (the grep guard reds each)
Class:     product
Invariant: no token moved by this row's code; controller.py and memory.py byte-identical, so
           tests/jobserver_harness.py's walk covers the flow
Proof:     "is this capture modelled?": the nonce answered before the pool opens (0600, 128-bit). "which inputs
           were replaced?": replaced(M), the only source of overrides and stamp. "could a file pass for
           measured?": each derives its name from an output that must end `.modelled.json`, checked before
           anything is written; the two JSON reports open only through unwrap()
Model:     sonnet high (dev_track_model.py: a written Decision)
```

```text
UX-2274    the model arms run at N virtual cores, reap every arm, and refuse an overrun, a free run or a drift
Files:     tools/model_arms.py, tools/recc_arms.py,
           tests/unit/test_a_modelled_arm_is_refused_when_its_harness_lagged.py
Size:      ~680 (model_arms ~470, recc_arms --modelled ~20, guard ~190)
Route:     `python3 -m tools.model_arms --cores ... --shapes 11,13,19 --host graviton|x64 --out DIR [--repeats
           --tenant --plan --only --calibrating]`: prctl(PR_SET_CHILD_SUBREAPER) at start; per (shape, cores,
           edge) one accountant, its pid recorded at spawn; per arm the clone, config, `mark` (refused on `err
           live`, on a live child other than the accountant, or after 30 s without T's 1 s mean < 0.5: `host not
           quiet`), the capture, `drop <id>`, SIGKILL then waitpid every remaining child but the accountant, the
           readings (time at 8 cores only; the token-flow table elsewhere, both edges compared) and the refusals
           of the harness section (start_lag in place of raw runnable; bounds from targets.py once fixed), including sensor drift (each control row's
           busy_cores against the records' min(N, R+B+T) over that row's 250 ms by wall time, within max(0.5,
           0.05 N) on >= 95% of ticks) and the free-run count. recc_arms.py --modelled reads through unwrap.
Guard:     the guard file: synthetic records, ledgers and raw logs: each check refuses alone at its bound and
           passes under it; start_lag p99 25 ms refuses and runnable 5 on 4 CPUs in 3% of samples alone does not;
           a token-flow observable that differs between edges is refused for that run; under `as: folded` a run
           with real as STARTs and no as charges passes the free-run count; a control row reading 10.0
           where the records integrate 16 on 6% of ticks refuses `sensor drift`; a cc1-real START with no payload
           START in its pid refuses `free run`; with a real subprocess tree in tmp_path (a child that forks a
           grandchild into its own session and exits) beside a live accountant child, the driver reaps the
           orphan, spares the accountant, the next mark reaches its control socket, and a mark with the orphan
           alive is refused; a T held at 1 for 30 s refuses `host not quiet`; the predicted bound refuses 64 cores at 0.35 s and passes 1.6 s; the
           clone leaves fixture inodes unchanged; 13's safe arm at N 16 is --builders 8.
Mutation:  skip the reap (the orphan case: mark proceeds with it alive: reds); also sweep the accountant
           too (the next mark meets a dead socket: reds), drop the drift check (reds), print a wall at 16 cores
           (reds), keep `as` in a folded count (reds)
Class:     product
Invariant: no process of arm i is alive at arm i+1's mark; the driver's subreaper walk is this guard's orphan case
Proof:     "has arm i left?": the driver's child list, which the kernel fills with every orphan below it
           (subreaper), empty after waitpid; T's quiet second for anything outside the driver's tree. "did the
           harness keep time?": lateness and start_lag (the accountant's loop against each payload's own clock),
           row t_us (the controller's thread). "did a step run free?": Plane 2's STARTs against the charges.
Model:     sonnet high (dev_track_model.py: a written Decision)
```

```text
UX-2275    the model is read only after it reproduces x64; Graviton is printed beside
Files:     tools/vcpu/profile.py, tools/vcpu/targets.py, tools/model_arms.py,
           tests/unit/test_the_model_is_read_only_after_it_reproduces_x64.py
Size:      ~540 (profile ~200, targets ~80, calibrate ~90, guard ~170)
Route:     profile.py: the rows per kind above (link = collect2 self + its ld child self), key() shared with the
           payload's table, `as: folded` honoured. targets.py: the x64 rows with run ids, the s(u) points with
           column and source, the researcher's drops with their commits, Graviton's rows marked context.
           `--calibrate x64` fits sigma, runs, judges by the pass rule; `--calibrate graviton` fits, runs, prints.
Guard:     the guard file: v2's judge cases (sign flip, magnitude misses, a 16% wall, the all-zero null,
           Graviton unjudged, sigma columns), a refused calibration arm -> unjudgeable not killed, timing bounds
           written to targets.py from a harness reading before walls are read, plus: three drops leaving four powered rows ->
           unjudgeable; ten powered rows allow two misses, five allow one; profile.py on a raw-log fixture sums a
           collect2 and its ld child into one link row, and refuses a recc arm's profile without cpp lines.
Mutation:  judge with any number of rows (four left passes: reds); also link from collect2 alone (the sum case
           reds), drop the null rule (reds)
Class:     product
Invariant: none (reads files)
Proof:     none outside systems code
Model:     sonnet high (dev_track_model.py: a written Decision)
```

```text
UX-2276    a modelled reading prints time only at the validated 8 cores, token flow elsewhere, and never enters the
           measured table
Files:     tools/model_reading.py, tools/owner_reading.py, docs/guides/jobserver.md,
           tests/unit/test_a_modelled_reading_never_enters_the_measured_table.py
Size:      ~340 (model_reading ~170, owner_reading ~10, guide ~40, guard ~120)
Route:     model_reading.py refuses killed or unjudgeable calibration and refused arms; prints per core count as
           in Output; --beside an owner_reading JSON under the same leg names. owner_reading.py refuses a file
           named `.modelled.` or wrapped. The guide's "Modelled, not measured": what is fake, the contention rule
           per core count, the kill rules; rows only from a passing model.json with its sha256.
Guard:     the guard file: refusals; at 4, 16, 32 and 64 cores no wall, delta, ordering or bound prints, only
           the token-flow table under its heading, a refused observable named; a model.json arm off 8 cores
           carrying wall_s is refused as malformed; --beside lines up; owner_reading refuses both forms; no line of "The extremes",
           nor outside the modelled section, cites a model.json or its sha256.
Mutation:  print a wall at 32 cores (reds); also print a shares column off 8 cores (reds)
Class:     product
Invariant: none
Proof:     none outside systems code
Model:     sonnet high (dev_track_model.py: a written Decision)
```

```text
UX-2277    dtlto against pin is timed at 8 virtual cores and its widening read at 16, 32 and 64
Files:     tests/dtlto_arms.py, tools/vcpu/profile.py,
           tests/unit/test_the_modelled_dtlto_arm_charges_each_backend_once.py
Size:      ~300 (dtlto_arms ~100, profile ~60, guard ~140)
Route:     v2's (BST_TRACE_WRAPPER_CAP=N after clean_env; BGA_VCPU_SOCK in the short control dir; --funcs 4;
           payload clang and ld.lld; bga-burn burners), plus the hook preloaded on repeat 1 only, BST_TRACE_LOG to a
           scratch log, and the free-run count over it (repeats 2 and 3 run hookless and are the ones timed at
           8); at 16, 32 and 64 only burners 0 runs, read for widened-past-pin and peak backends: payload STARTs == clang-real and ld.lld-real STARTs == charges,
           else the arm is refused. profile.py --dtlto as v2.
Guard:     the guard file at N 16 with a stub-timed profile: want == 16; --cap=16 - width + 1; pin one `lld`,
           dtlto one `backend` per module plus one `lld-serial`, virtual CPU equal within 1%; two `burn`
           charges; one output sha; the cap popped without --model; a clang-real run with no payload START
           before it refuses the arm.
Mutation:  leave the cap popped under --model (want reads 4: reds); also charge `lld` with a distributor
           (reds), skip the count (the direct clang-real case passes: reds)
Class:     product
Invariant: none new (the accountant's)
Proof:     "how many tokens does the wrapper ask for?": BST_TRACE_WRAPPER_CAP, set before make starts; token.c
           reads cpus() only when it is empty. "did a backend run free?": the hook's STARTs against the charges
Model:     sonnet high (dev_track_model.py: a written Decision)
```

**Deferred** (filed, not shaped): `UX-2278` recc remote execution (no local REAPI execution service; a researcher
first). `UX-2279` modelled memory and `--time-scale k` behind a k-invariance check, which would open Zen 5 unit cost
past 16. A measured contention curve at a core count would reopen time claims there; no row can derive one.

**Where the Invariant can still break, each named in model.json:** T's processes run at container speed and are not
slowed by virtual load; the uncharged classes and the post-charge 8-line hops are real CPU; s(u) is fitted and flat
past its last point; PSI is the kernel's recurrence over R + B + T > N; memory never binds; a recipe's `nproc` and
the capture header read the container; real lld spawns 4 threads where width 0 charges N; a stopped payload keeps
progressing; /proc/loadavg is the VM's.

#### For the owner

1. Time is printed only at 8 cores, the one core count x64 validates. At 4, 16, 32 and 64 the model prints token flow
   only (the giant's peak on 11, patched builder holds on 13, DTLTO widening alone, conservation and leaks), most of
   which the configuration already implies; its value there is showing the product's flow stays whole at width, not
   how fast. Any time claim at 16-64 needs a real run at that core count (UX-2017's is the first).
2. Fast-core past 16 needs UX-2279's time dilation; recc remote needs UX-2278's execution service.
3. If the researcher's drops leave fewer than five powered x64 rows, the model is unjudgeable and prints nothing until
   an x64 rerun on today's code (or the owner's UX-2017 run) supplies fresh rows.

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

## Out of Scope

Modelling contention, cache or memory-bandwidth effects beyond a stated slowdown term; replacing the owner's 16-core
run; the upstream BuildStream proposal (`UX-2219`).

## Acceptance Test

The Decision names Files, a Guard, a Mutation and a `Proof:` per route row, and `dev_breaker_due.py --design`
reads the lane's `## Attacks` with no open High (container).
