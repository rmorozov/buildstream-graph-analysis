# UX-2270: the jobserver arms are modelled at N virtual cores with real tools and fake work

**Priority:** High | **Status:** 🟡 In Progress | **Depends on:** — | **Found by:** Ruslan, 2026-12-14 and 2026-12-18 (the backlog overview thread: "model such situation with artificial payload tasks and simulation of n times of cores", then "let's file this and start design") | **Serves:** R4, R5 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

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

v1 (architect, 2026-12-18), before the breaker's design pass.

Read at 171879904 (main 3f39e7b10 + the filing commit): `tools/jobserver/controller.py` (:124-129, :175-247,
:269-304, :373-415), `memory.py` (:89-118, :133-150, :166-280), `_io.py` (:548-563), `tools/bst_native_build_tracer.py`
(:1168-1212, :3294-3297, :3520-3555, :4827-4858, :12340-12362, :12546), `bga/cli.py` (:3662-3702),
`tools/native_trace/bwrap_shim.py` (:813-920, :1960-1990), `examples/stage_cpp_toolchain.sh` (:1-60, :165-200),
`examples/11-serial-giant/graviton_arms.sh`, `examples/{11,13,19}/elements`, `tools/dev_track_model.py`,
`tools/owner_reading.py` (:30-90), `tools/recc_arms.py` (:1-30), `tests/dtlto_arms.py` (:1-30),
`tests/jobserver_harness.py` (:1-30), `docs/guides/jobserver.md` (:1-66, :206-312),
`/mnt/project-files/codspeed-x64-2026-12-07/readings.md`, PR #425's `tools/patched_arms.py` (:1-40), UX-2140, UX-2210.


```text
Route:     real bst, bga, pool, controller, shim, wrappers, make, cmake, recc, lld and bga-token build a *miniature*
           of each fixture (every generated unit 8 lines: real objects, real symbols, real depfiles), and a C
           payload placed ahead of cc1 by one extra gcc -B prefix charges each unit's profiled CPU to a host-side
           accountant that runs N virtual cores by processor sharing; the controller's busy and PSI come from that
           accountant through the sampler and path seams it already has, enabled only by a hidden argv flag whose
           manifest nonce a live accountant must answer. Virtual time = real time (scale 1): the pool's own timers
           stay true, and a run whose harness could not keep time is refused, never read.
Rejected:  a sleep payload (oversubscription costs nothing: off with an escape and --builders past the cores run
           free); a shared-memory run-queue counter in the bind (a SIGKILLed payload inflates R for the rest of the
           run, and a sandbox's pid namespace cannot judge another's liveness); the payload as the gcc driver
           (cmake's compiler-id and ABI probes parse the driver's -v output and binaries: a surface with no end);
           the payload as CMAKE_C_COMPILER_LAUNCHER (recc owns the slot, and a launcher before recc charges cache
           hits); a real CPU spin under cpu.max (cannot exceed 4 real cores); a /proc/stat-format file through
           read_cpu_sample (its affinity filter keeps cpu0-3: busy over 4 cores, controller.py:280-282); an env var
           switch (leaks into a real capture by inheritance); time dilation in the MVP (the 0.25 s tick, the
           2-tick hysteresis, 750 ms gate freshness and the 1 s audit do not dilate: deferred to UX-2279 behind a
           k-invariance check); bga/replay as the model (replays the scheduler's arithmetic, not the product's
           token flow); editing fixtures in-tree (13's 24 narrows hard-code 1800 lines, 11's giant_lines is an
           enum); LD_PRELOAD-faking sched_getaffinity for bst and bga; modelled rss into the MemoryGate now (needs
           a modelled view of host pids under /proc: deferred, UX-2279).
Files:     per row below; union: tools/vcpu/{__init__.py,accountant.py,payload.c,stage.py,profile.py,targets.py},
           tools/jobserver/model_sensors.py, tools/bst_native_build_tracer.py, bga/cli.py, tools/toolchain_params.py,
           tools/model_arms.py, tools/model_reading.py, tools/recc_arms.py, tools/owner_reading.py,
           tests/dtlto_arms.py, docs/design/jobserver-protocol.md, docs/guides/jobserver.md, 7 guards
Size:      ~3100 over 7 rows (below); 2 rows deferred
Guard:     one per row; the shared one is test_the_accountant_never_runs_more_than_n_virtual_cores.py
Mutation:  per row
Class:     product (R4, R5)
Invariant: a modelled run's tokens move as a real run's: the same binaries and code move every token; only (a) the
           profiled CPU of cc1/cpp/backend/lld/burn jobs and (b) the controller's busy, cpu_psi, memory_psi,
           capacity, ceiling cores, opening share and mem_available are replaced, each named in the output from
           the same dict that replaced it. Accountant: sum of thread rates <= N at every instant; progress
           integrated over threads == busy integrated over time; each charge ends once, by `done` or by EOF, and
           an EOF'd charge is never advanced again. Seeded walk: UX-2271's guard (faults below).
Proof:     per row; every answer is a connection's EOF (kernel), state only the accountant's loop changes, or a
           nonce only the live accountant holds
Split:     breaker on this Decision first (UX-1904). Then UX-2271 || UX-2272 || UX-2273 (the wire formats below fix
           their seams); UX-2274 after all three; then UX-2275 || UX-2276 || UX-2277
Question:  none blocking; two owner calls under "For the owner" at the end
```

### Route rows (round 226)

| Id | Title | Priority | Files | Model |
|---|---|---|---|---|
| UX-2271 | the vCPU accountant runs N virtual cores by processor sharing | High | tools/vcpu/{__init__,accountant}.py, its walk guard | sonnet high |
| UX-2272 | a payload charges a unit's virtual CPU, then runs the real tool; the model toolchain runs it as cc1 | High | tools/vcpu/{payload.c,stage.py}, tools/toolchain_params.py, guard | sonnet high |
| UX-2273 | a modelled capture reads the controller's sensors from the accountant, and only under a live manifest | High | tools/jobserver/model_sensors.py, tools/bst_native_build_tracer.py, bga/cli.py, docs/design/jobserver-protocol.md, guard | sonnet high |
| UX-2274 | the model arms run off, auto, patched, cap3, mixed and recc at N virtual cores, and refuse an overrun | High | tools/model_arms.py, tools/recc_arms.py, guard | sonnet high |
| UX-2275 | the model is read only after it reproduces x64 and Graviton | High | tools/vcpu/{profile,targets}.py, tools/model_arms.py, guard | sonnet high |
| UX-2276 | a modelled reading has its own JSON and reader, and never enters the measured table | Medium | tools/model_reading.py, tools/owner_reading.py, docs/guides/jobserver.md, guard | sonnet high |
| UX-2277 | dtlto against pin is modelled at 16, 32 and 64 virtual cores | Medium | tests/dtlto_arms.py, tools/vcpu/profile.py, guard | sonnet high |
| UX-2278 | recc remote execution is modelled on a remote virtual pool of its own (deferred: no local execution service) | Low | researcher first | - |
| UX-2279 | modelled memory and a time scale behind a k-invariance check (deferred) | Low | - | - |

Order: breaker on this Decision; then 2271 || 2272 || 2273; then 2274; then 2275 || 2276 || 2277. Class: all product;
none bookkeeping, so the 40% cap is not touched. The breaker is due (a named Invariant, files under tools/jobserver/
and the tracer: UX-1904).

#### Wire formats (fixed here so three rows run in parallel)

```text
manifest   <model_dir>/manifest.json, mode 0600, written by the accountant before it listens:
           {"schema": "bga-vcpu-manifest/1", "cores": N, "ram_kb": int, "alpha": float, "sigma": float,
            "scale": 1, "seed": int, "tenant": [[t0_s, t1_s, cores, mem_psi], ...],
            "profile": {"path": str, "sha256": str}, "control": "<model_dir>/control.sock",
            "nonce": "<32 hex from os.urandom(16)>", "dir": "<model_dir>"}
control    AF_UNIX SOCK_STREAM, one line each way: `listen <abs path> <nonce>` -> `ok <nonce>` (adds a payload
           listener there; a wrong nonce -> `err nonce`, connection closed); `mark <label>` -> `ok`;
           `stop` -> records written, `ok`, the accountant exits 0
charge     AF_UNIX SOCK_STREAM, payload -> `charge <kind> <element> <key> <width>\n` (<= 4096 bytes, fields
           %-escaped: space, %, newline; kind in cc1 cpp backend lld lld-serial burn; width 0 = the host's
           cores, burn's key = its seconds) -> `done <virtual_ns> <cpu_ns>\n` or `err <reason>\n`
stat       <model_dir>/stat, os.replace every 25 ms and on every event:
           {"cpu_busy_jiffies": int, "cpu_total_jiffies": int, "cores": N, "t": virtual_s} (HZ 100;
           busy = min(N, R + B) cores, total = N cores; no affine keys, ever)
pressure   <model_dir>/pressure/{cpu,memory}, kernel format (`some avg10=.. avg60=.. avg300=.. total=..` then
           `full ...`); avg10 updated every 2 s of virtual time as the kernel does:
           a = a*exp(-2/10) + pct*(1 - exp(-2/10)), pct = share of the window with R + B > N (cpu), the
           tenant's mem_psi (memory)
host files <model_dir>/meminfo (MemTotal = MemAvailable = ram_kb), <model_dir>/cgroup/ (empty: no cap),
           <model_dir>/self_cgroup (`0::/\n`)
records    <model_dir>/records.jsonl: per charge {kind, element, key, width, cost_s, arrive, done | eof,
           peer_pid (SO_PEERCRED, record only)}; per 100 ms {R, B, busy, real_busy, real_cpus, lateness_ms}
```

Processor sharing, exact and event-driven: each thread's rate is `min(1, N / (R + B)) / (1 + alpha * min(R + B, N) / N)`,
R the live payload threads (a width-w charge is w threads, its costs dealt greedily in key order), B the tenant's
runnable cores from the manifest schedule. At each event (arrival, completion, EOF, tenant edge) every live thread's
remaining work falls by rate x dt; the loop sleeps to the next completion or event. Cost = profile[element][key]
x sigma x jitter(seed, element, key) (lognormal, sigma_j from the manifest, 0 by default): deterministic per seed,
independent of arrival order. A miss falls back to the element's median for that kind, then the kind's class
(probe for a key under CMakeFiles/); each fallback is counted in the records.

#### The sensors, every host input the controller reads

| Input | Reader | Real source | Under `--model-manifest` | Stamp `source` |
|---|---|---|---|---|
| busy cores | `PoolController._sample_busy_cores` via `controller.cpu_sampler` (bound tracer :1212) | `/proc/stat`, affine CPUs | `bind_cpu_sampler(model_sensors.read_sample)`: model `stat`, key `cpu`, cores N; older than 0.5 s virtual -> `None` (`no_sample`) | accountant |
| CPU pressure | `tick` :381, `psi_paths["cpu"]` | `/proc/pressure/cpu` | model `pressure/cpu` | accountant |
| memory pressure | `tick` :383, `psi_paths["memory"]` | `/proc/pressure/memory` | model `pressure/memory` (tenant only) | accountant |
| capacity | `pool_capacity` :4857 / `_affine_cpus` :124 | `usable_cpus()` | `--jobserver-capacity N`, `cpu_budget` None | manifest |
| ceiling and seed cores | `resolve_jobserver_ceiling` cli :3691 | `os.cpu_count()` | `cpu_count=N` (mode stays `auto`, so `opening_seed`'s auto clamp, :556, runs) | manifest |
| opening share | tracer :12354 `opening_share()` | `/proc/meminfo` + cgroup | model meminfo, cgroup, self_cgroup -> 1.0 | manifest |
| mem_available | `controller.py` :231 `read_build_memory` | meminfo + cgroup | model meminfo (ram_kb, never falls) | manifest |
| live rss | `MemoryGate._measure` over `proc_root` | `/proc/*/stat` | unchanged (real; miniature work, MBs) | real |
| finished peaks | `MemoryGate._read_finished`, trace.log END `maxrss_kb` | the hook | unchanged (real) | real |
| bst max-jobs | bst `_context` (affinity, cap 8) | 4 | the driver types `build: max-jobs: min(N, 8)` (bst's own rule at N), or the arm's 3 | driver |
| host series | `HostSampler`, `read_host_sample` | `/proc` | unchanged | real |
| nproc in a sandbox | a recipe's own `nproc` | 4 | unchanged; the driver counts `nproc`/`getconf` execs in the raw log and stamps the count | real |

The pressure the payloads did not create is the manifest's `tenant`: B virtual cores runnable over [t0, t1) (they take
their processor share, raise busy and cpu_psi exactly as payload threads do) and a memory PSI level. UX-2140's
outside-load case is `tenant: [[20, 1e9, N/4, 0]]` on examples/13 at the safe builders: what `cpu_psi` withdrawals
cost the giant under load the pool does not own, against off under the same tenant.

Never by accident: no environment variable reads any of it; the flag is `argparse.SUPPRESS`ed on `bga capture run`
and the tracer; with it absent `model_sensors` is never imported; with it present the capture exits 2 before the pool
opens unless the manifest's control socket answers `ok <nonce>` within 5 s; the payload exits 70 without a live
accountant, so a model toolchain staged into a real project fails its first compile; every output it writes carries
`modelled`, and every measured reader refuses that key (UX-2276).

#### Time and the harness bound

Scale 1 keeps the product's timers honest; the cost is the real harness: per unit, make's fork, sh, the gcc driver,
the payload, cc1-real on 8 lines, as and the hook, about 30-50 ms of real CPU (UX-2274 measures it as `c_harness`
on the calibration runs). Jobs per second = N / mean unit cost, so the harness needs N x c_harness / cost real CPUs:
at A72 speed (~1.6 s a 9800-line unit: Graviton cc1 454 s over ~280 units, UX-905) 64 cores need ~1.6 of 4; at
Zen 5 speed (~0.35 s: x64 cap3 95 s host CPU) 64 cores need ~7: impossible. So the driver predicts each arm's need
before running and refuses above 0.5 x real CPUs; and after running refuses (`verdict: refused`, no wall printed)
when any of: completion lateness p99 > 10 ms or max > 100 ms; real busy >= 0.9 x real CPUs in > 10% of the 100 ms
samples; the ledger's control-row spacing p99 > 0.30 s (the controller itself fell behind its 0.25 s); payload
done-to-EOF p99 > 20 ms; `no_sample` in > 2% of ticks.

#### Calibration and what kills the model

Profile: `tools/vcpu/profile.py` reads one real `off` capture per shape on the container at one job per physical core
(`--builders 1`, `max-jobs 2`: no SMT sharing), its raw trace log's cc1 END lines (`utime + stime`, `maxrss_kb`)
keyed by element and the unit's source basename from START's argv; `-E` passes as `cpp`; CMakeFiles/ keys as `probe`.
DTLTO's backends: each real backend of a `--funcs 400` fixture timed alone by getrusage. The profile JSON names its
capture, sha256 and lines. Two parameters per host, fitted on CPU columns only, so every wall is a prediction:
sigma = the host's measured cc1 (or host-busy) CPU of its lowest-width `off` arm / the profile's; alpha from one
pair's CPU ratio at two widths (Graviton cc1 454 -> 540 s, u 0.5 -> 1: alpha ~0.47; x64 cap3 95 -> 111 s, u 3/8 -> 1:
alpha ~0.30); the other pair's CPU ratio is the first check (+/-5 points).

| Host, N | Leg | Measured | Read |
|---|---|---|---|
| x64, 8 (primary) | pairs off/auto | +3.9% | magnitude |
| | cap3 off/auto | -21.7% | magnitude, sign |
| | mixed8 off8/auto8 | +3.2% | magnitude |
| | mixed off32/auto32; off4 best | +10.7%; off4 34.22 s | magnitude, sign, order |
| | twogiants builders 1 / 2 | +47.7% / +1.1% | magnitude, sign |
| | widechain | +2.5% | magnitude |
| | recc 9800: js/recc-warm, recc-warm/both-warm, recc-cold/both-cold | -21.3%, +7.4%, +2.4% | magnitude, sign |
| | dtlto alone, 32 / 64 modules | -6.5% / +1.5% | magnitude, sign |
| Graviton, 16 (ordering) | cap3, pairs, mixed (builders 8), noharm | -57%, -19%, -18%, +1.1 s | sign; cap3 the largest gain |

Tolerance: a modelled delta within max(5 points, 25% of the measured delta); on a row whose measured |delta| >= 5% the
sign must match; |delta| < 5% must model inside +/-5 points; an `off` arm's absolute wall within +/-15% of measured
(sigma came from CPU, so this is a prediction). Graviton is read for ordering only: its readings (2026-09-25) predate
UX-1283's opening seed, UX-1662's affinity and UX-2006's builders floor, which the model runs. Killed, and no number at
16/32/64 printed for that host: a sign flip on a core row (x64 cap3, mixed32, twogiants-b1; Graviton cap3, pairs,
mixed); more than one x64 row outside magnitude; an off wall outside 15%; the alpha cross-check outside 5 points; a
calibration arm refused for overrun. Predictions at 32 and 64 are read on the Graviton-class host only (the harness
bound above); x64-class at 8 and 16.

#### The arms (UX-2274)

```text
11 (giant)  off (bst defaults, max-jobs min(N,8)); auto (--jobserver auto); cap3-off, cap3-auto (max-jobs 3);
            patched (--jobserver auto --bst-patch jobserver, --builders N)
13 (mixed)  off4 (bst defaults); off-safe and auto-safe (--builders safe_builder_cap(N, min(N,8)), UX-2006);
            off-wide and auto-wide (--builders 4N; 32 at N=8 is x64's off32/auto32); patched (--builders N);
            pressure: off-safe and auto-safe under tenant N/4 from t=20 s (UX-2140's ranking)
19 (recc)   js, recc-cold, recc-warm, both-cold, both-warm (graviton_arms.sh recc's five; a warm arm keeps the
            cache and deletes giant and neighbour, as KEEP=1 does); giant_lines 9800's profile
dtlto       off, pin, dtlto x burners {0, 2} x modules {32, 64} (tests/dtlto_arms.py --model, UX-2277)
cores       4, 8, 16, 32, 64 virtual; 3 repeats; legs resume like owner_reading.py
```

Each arm is one `bga capture run --model-manifest M --run-dir ... -- bst ...` in a per-run clone of the example:
hardlinks of the tree, with `files/toolchain` replaced by the model toolchain and `files/gen/cmake/generate.sh`
replaced (unlinked, then written: never written through a link) by `exec sh generate-full.sh "$1" "$2" 8`. The
fixture under examples/ is never opened for write. Captures are named `<arm>-<repeat>.json` so `tools/recc_arms.py
--modelled` reads 19's five.

#### Output (UX-2276)

`<out>/model.json`, schema `bga-model/1`, `"modelled": true`: `host` {cores, sigma, alpha, scale, tenant, seed,
real_cpus}; `inputs` {name: {reader, source}} copied from the capture's stamp (the dict that replaced them);
`profile` {path, sha256, capture, fallbacks}; `harness` {c_harness_ms, lateness p99/max, real_busy_share,
tick_p99_s, eof_p99_ms, no_sample_share, verdict}; `calibration` {host, rows, verdict}; `arms` [{shape, arm, cores,
repeat, wall_s, virtual_cpu_s, peak_jobs (the accountant's own count), giant_peak (Plane 2's, a cross-check),
giant_eff_width, jobserver_pool, idle and starved shares, capture}]. Reader `tools/model_reading.py OUT [--beside
owner.json]`: refuses a model.json whose calibration is not `pass` or whose arm is refused; prints medians per (shape,
arm, cores) and, beside an owner_reading JSON, the owner's leg/arm under the same names (pairs, cap3, mixed8,
twogiants, widechain; the 16-core column). The guide gets a "Modelled, not measured" section: what is fake, how to
run it, and rows only from a passing model.json, each citing its sha256 - never in "The extremes".

### The rows, shaped

```text
UX-2271    the vCPU accountant runs N virtual cores by processor sharing
Files:     tools/vcpu/__init__.py, tools/vcpu/accountant.py,
           tests/unit/test_the_accountant_never_runs_more_than_n_virtual_cores.py
Size:      ~560 (accountant ~300, walk and cases ~260)
Route:     `python3 -m tools.vcpu.accountant --manifest-out DIR --cores N --profile P [--alpha --sigma --seed
           --tenant JSON --ram-kb]`: writes the host files and the manifest, then one thread, one selectors loop
           over the control listener, payload listeners (added by `listen`), and their connections; the PS rule,
           cost lookup, stat/pressure writes and records above. A connection's request is read to its newline
           (<= 4096 bytes, else `err long` and close); a torn request at EOF is dropped unrecorded. Reply `done`
           once, then stop reading that connection; on EOF before `done` the threads leave R in that same event.
           Sensor and record writes swallow OSError and count it (`write_errors` in records' last row); the
           loop never raises past a connection. SIGTERM or `stop`: records flushed, listeners unlinked, exit 0.
           Real busy sampled from /proc/stat over the affinity every 100 ms, beside each lateness reading.
Guard:     the guard file: a seeded walk (20 seeds x 400 steps) drives Accountant.step() on a virtual clock and
           socketpairs - arrivals of width 1-4, tenant edges, payload death at each site (mid-request, waiting,
           after done before close), ENOSPC on each stat, pressure and records write, a 4097-byte request, an
           unknown kind, a profile miss - checking at every step sum(rate) <= N and |integral(busy) -
           sum(progress)| < 1e-6, and after each EOF that the dead threads are out of R and never replied to;
           closed-form cases: N=1, costs 1 and 2 arriving together end at 2 and 3; N=2, three costs of 1 end at
           1.5; width-4 at N=2 alone ends at cost/2 per thread; B=N halves every rate; pressure avg10 after 10 s
           fully oversubscribed matches the kernel's recurrence to 0.01; one real socket path case end to end.
Mutation:  count connections, not threads, in R (the width-4 case and the walk's sum(rate) <= N red); also: keep
           an EOF'd charge until its scheduled finish (the death cases red), leave B out of the rate (tenant red)
Class:     product
Invariant: sum of rates <= min(N, R + B) at every instant; progress == busy integrated; one end per charge
           (done xor EOF); R == live threads with work left. Seeded walk: this row's guard, faults above.
Proof:     "has payload X left?": EOF/POLLHUP on its connection, set only by the kernel when its last fd closes
           (the payload opens SOCK_CLOEXEC and execs after `done`, so no child holds it). "is this charge mine?":
           the connection object; a peer pid is recorded, never keyed (sandbox pid namespaces collide). "how much
           is left?": remaining, written only by the loop thread at an event.
Model:     sonnet high (dev_track_model.py: a written Decision, no CONCURRENT path)
```

```text
UX-2272    a payload charges a unit's virtual CPU, then runs the real tool; the model toolchain runs it as cc1
Files:     tools/vcpu/payload.c, tools/vcpu/stage.py, tools/toolchain_params.py,
           tests/unit/test_the_payload_charges_then_runs_the_real_compiler.py
Size:      ~470 (payload ~170, stage ~110, toolchain_params ~15, guard ~175)
Route:     payload.c, built by stage.py with the host cc (dynamic, against the runtime axis's own glibc, which
           the sandbox carries at the same /usr paths), REAL_DIR baked as /bga-model/libexec. argv[0]'s basename
           is the kind: cc1 and cc1plus -> `cpp` when -E is present, else `cc1`, key the -dumpbase value, else the
           last non-option argument's basename; clang (DTLTO's remote compiler) -> `backend`, key the -x ir
           input's basename; ld.lld -> `lld-serial` with --thinlto-distributor= present, else `lld` at the
           --thinlto-jobs= value (0 when absent: the host's cores); bga-burn SECONDS -> `burn`. --help,
           --version, -v, -dumpversion and -print-* exec the real tool uncharged (the wrappers' host probes).
           Element is BST_TRACE_ELEMENT, else `-`. Socket: BGA_VCPU_SOCK, else dirname(BST_TRACE_LOG) +
           /model/vcpu.sock (the bind every sandbox has, bwrap_shim :895, at /tmp/.bst-native-trace); neither, or
           connect fails, or EOF without `done`, or `err`: one stderr line `bga-vcpu: no accountant at <path>; a
           modelled toolchain never runs free` and exit 70. After `done`, close, then execv(REAL_DIR/<name>-real,
           argv): one pid, no overlapping pair for Plane 2's width, the real tool's status is the job's. No
           signal handlers: a SIGTERM while waiting kills it, and the EOF ends the charge. stage.py: hardlink-
           clones examples/05's staged toolchain to OUT, adds bga-model/libexec/{cc1, cc1plus} (payload),
           {cc1, cc1plus}-real (symlinks to sysroot_manifest.helper_path's pinned paths), and rewrites the four
           driver shims through toolchain_params --shim --extra-prefix /bga-model/libexec/ (one leading -B: gcc
           takes the first prefix holding cc1, and as, collect2 and ld fall through to the pin's).
Guard:     the guard file: the payload built in tmp_path against a listener on a tmp socket and a stub
           cc1-real that writes its -o and -MF: argv passes unchanged, both files exist, the request line names
           kind, element and key; -E -> cpp; CMakeFiles/x/CheckSymbolExists.c -> key under CMakeFiles; no socket
           env -> exit 70 and the line; the listener closing without done -> 70; --version -> no request;
           ld.lld with --thinlto-jobs=6 -> width 6, with a distributor -> lld-serial. Where the pinned toolchain
           is staged (skipped elsewhere): the model toolchain's gcc compiles an 8-line unit to an ELF object with
           its symbol, through the payload, and cmake's compiler identification passes.
Mutation:  charge and exit without exec'ing cc1-real (the ELF and output cases red); also: run free when no
           accountant answers (the exit-70 cases red), charge the -E pass as cc1 (the cpp case reds)
Class:     product
Invariant: none of its own: one connection per process, ended by `done` or by its death; the accountant's walk
           (UX-2271) holds the shared state
Proof:     "is my charge over?": the `done` line on my own connection, read before close; EOF without it is the
           accountant's death, and the job fails (70), never runs free
Model:     sonnet high (dev_track_model.py: a written Decision)
```

```text
UX-2273    a modelled capture reads the controller's sensors from the accountant, and only under a live manifest
Files:     tools/jobserver/model_sensors.py, tools/bst_native_build_tracer.py, bga/cli.py,
           docs/design/jobserver-protocol.md,
           tests/unit/test_a_modelled_capture_reads_only_the_accountants_sensors.py
Size:      ~420 (model_sensors ~130, tracer ~50, cli ~30, protocol ~10, guard ~200)
Route:     `bga capture run --model-manifest M` (SUPPRESSed) reads M once: resolve_jobserver_ceiling(...,
           cpu_count=M.cores); `--jobserver-capacity M.cores` to the tracer unless typed; the flag passed down.
           Tracer, before the pool opens: model_sensors.verify(M, bind_dir) sends `listen
           <bind_dir>/model/vcpu.sock <nonce>`, wants `ok <nonce>` in 5 s, else exit 2 `bga: --model-manifest:
           no live accountant at <control>; nothing captured`; --plan and BGA_ADMISSION=1 are refused (exit 2:
           their brokers read sensors this row does not model). Then bind_cpu_sampler(read_sample(M.dir/stat));
           controller_paths gains cpu, memory, meminfo, cgroup_root, self_cgroup from M.dir and cpu_budget None;
           opening_share at :12354 reads the same three paths. One dict, model_sensors.replaced(M), builds those
           overrides and the stamp: capture JSON and plane2.json gain `modelled` {manifest sha256, cores, nonce
           hash, inputs: the sensor table's rows with reader and source}. Without the flag: no import, no line
           runs. controller.py and memory.py are not edited.
Guard:     the guard file, through main's seam as test_the_patched_pool_seeds_its_full_width.py does (the
           seed and controller_paths run_traced_build receives), with a stub accountant on a tmp control socket:
           flag + live -> --builders 1 seeds 15 at cpu_count 16, then 7 after opening_seed's auto clamp at
           max-jobs 8; capacity 16, cpu_budget None, the paths under M.dir, the bound sampler; a
           PoolController built from those paths ticks busy 12.0 from a scripted stat (cores 16, no affine keys)
           and withdraws `cpu_psi` from a scripted pressure file at 50; a stat older than 0.5 s -> `no_sample`;
           the stamp names every input in the table; dead socket -> exit 2, no capture JSON; wrong nonce -> exit 2;
           --plan with the flag -> exit 2; no flag with BGA_* model-looking env set -> read_cpu_sample and /proc
           paths (identity), no `modelled` key.
Mutation:  read_sample keeps the real affinity keys (busy over 4 cores: the 12.0 case reds); also: skip verify
           (the dead-socket case reds), leave opening_share on the host paths (a scripted cgroup cap clamps the
           patched seed: reds)
Class:     product
Invariant: no token moved by this row's code; the controller's decision code is byte-identical, so
           tests/jobserver_harness.py's walk (which scripts the same three inputs) covers the flow unchanged
Proof:     "is this capture modelled?": the nonce answered on the manifest's control socket by the accountant
           before the pool opens; only that process holds it (0600 manifest, 128-bit). "which inputs were
           replaced?": model_sensors.replaced(M), built once in main; the overrides and the stamp are both read
           from it, so neither can name what the other did not do.
Model:     sonnet high (dev_track_model.py: a written Decision)
```

```text
UX-2274    the model arms run off, auto, patched, cap3, mixed and recc at N virtual cores, and refuse an overrun
Files:     tools/model_arms.py, tools/recc_arms.py, tests/unit/test_a_modelled_arm_is_refused_when_its_harness_lagged.py
Size:      ~600 (model_arms ~400, recc_arms --modelled ~15, guard ~185)
Route:     `python3 -m tools.model_arms --cores 4,8,16,32,64 --shapes 11,13,19 --host graviton|x64 --out DIR
           [--repeats 3] [--tenant ...] [--plan] [--only ...]`: per (shape, cores) one accountant (UX-2271) with
           the host's sigma and alpha from DIR/calibration.json (UX-2275; refused without a passing one unless
           --calibrating); per arm the clone (above), XDG buildstream2.conf with cache quota and max-jobs,
           caches cleared unless the arm is warm, `mark <arm>-<i>`, the capture, then the readings: wall
           (/usr/bin/time), the accountant's records for the arm's mark window (virtual CPU, peak jobs,
           lateness, real busy), the capture's jobserver_pool, shares (bga.correlate.compute_jobserver_shares)
           and giant peak and effective width. Before an arm: predicted harness need = N x c_harness / mean cost;
           > 0.5 x real CPUs -> `refused: harness_bound (predicted)`, not run. After: the five checks; any fails
           -> `refused: harness_bound (<check>)`. Legs resume; --plan prints legs, the bound per arm and the
           estimate. recc_arms.py gains --modelled (requires `modelled` on each JSON; without it, refuses one).
Guard:     the guard file: synthetic records and ledgers in tmp_path -> each of the five checks refuses alone at
           its bound and passes just under it; the predicted bound refuses 64 cores at 0.35 s units and 40 ms
           harness and passes them at 1.6 s; a clone leaves every fixture inode's content and mtime unchanged and
           replaces generate.sh by a new inode; the arm table yields --builders 8 for 13's safe arm at N 16 and
           32 at x64's wide arm; recc_arms --modelled refuses an unstamped JSON and plain recc_arms a stamped one.
Mutation:  drop the tick-spacing check (its case reds); also: write the generate.sh wrapper through the hardlink
           (the fixture inode case reds), size the safe builders at the real 4 cores (the N 16 case reds)
Class:     product
Invariant: none new (drives processes; shares no state beyond the accountant's)
Proof:     "did the harness keep time?": the accountant's lateness (its loop only), the controller's control-row
           t_us (its thread only) and real /proc/stat (the kernel); "which arm is this?": the accountant's `mark`
           windows, written by the driver between arms only
Model:     sonnet high (dev_track_model.py: a written Decision)
```

```text
UX-2275    the model is read only after it reproduces x64 and Graviton
Files:     tools/vcpu/profile.py, tools/vcpu/targets.py, tools/model_arms.py,
           tests/unit/test_the_model_is_read_only_after_it_reproduces_both_hosts.py
Size:      ~480 (profile ~150, targets ~60, calibrate ~100, guard ~170)
Route:     profile.py RUN_DIR -> profile JSON (above). targets.py: the measured rows of the calibration table,
           each with its run id and file (the readings are measurements, inputs, not figures the tree derives).
           `model_arms --calibrate x64|graviton`: fits sigma and alpha on CPU columns, writes DIR/calibration.json,
           runs the host's legs at its own N, and judges with the tolerance and kill rules above: verdict pass or
           killed with each failing row named. The x64 dtlto rows join when UX-2277 lands.
Guard:     the guard file: synthetic model arm medians against targets.py -> pass inside tolerance; a sign flip
           on cap3 -> killed; two magnitude misses -> killed; one -> pass; an off wall 16% out -> killed; the
           alpha cross-check 6 points out -> killed; a refused calibration arm -> killed; Graviton judged on sign
           and cap3-largest only (a 30% magnitude miss passes); profile.py on a 6-line raw-log fixture keys cc1 by
           element and unit, cpp by -E, probes by CMakeFiles/.
Mutation:  drop the sign rule (the cap3 flip passes: reds); also: fit sigma on the off wall (the off-wall rule
           can no longer fail: its case reds), judge Graviton at magnitude (its case reds)
Class:     product
Invariant: none (reads files)
Proof:     none outside systems code (a judgement over files)
Model:     sonnet high (dev_track_model.py: a written Decision)
```

```text
UX-2276    a modelled reading has its own JSON and reader, and never enters the measured table
Files:     tools/model_reading.py, tools/owner_reading.py, docs/guides/jobserver.md,
           tests/unit/test_a_modelled_reading_never_enters_the_measured_table.py
Size:      ~330 (model_reading ~160, owner_reading ~10, guide ~40, guard ~120)
Route:     model_reading.py as in Output above; owner_reading.py refuses a leg JSON carrying `modelled`; the
           guide's "Modelled, not measured" section (what is fake: the sensor table's sources; how to run; the
           kill rules; rows only from a passing model.json with its sha256).
Guard:     the guard file: model_reading refuses killed calibration and refused arms, prints medians and the
           --beside columns from a synthetic owner JSON; owner_reading refuses a stamped leg; no row of the
           guide's "The extremes" table, nor any line outside its modelled section, cites a model.json or a
           sha256 the model reader printed.
Mutation:  model_reading prints a killed calibration's arms (reds); also: a modelled row pasted into "The
           extremes" (the table case reds)
Class:     product
Invariant: none
Proof:     none outside systems code
Model:     sonnet high (dev_track_model.py: a written Decision)
```

```text
UX-2277    dtlto against pin is modelled at 16, 32 and 64 virtual cores
Files:     tests/dtlto_arms.py, tools/vcpu/profile.py, tests/unit/test_the_modelled_dtlto_arm_charges_each_backend_once.py
Size:      ~260 (dtlto_arms ~80, profile ~50, guard ~130)
Route:     dtlto_arms.py --model MANIFEST: --funcs 4 real, BGA_VCPU_SOCK set, --clang and --lld name a dir of
           payloads (clang, ld.lld) whose -real links are the pinned tools, burners run `bga-burn --burn-s`
           under the same tokens; profile.py --dtlto times each backend of the --funcs 400 fixture alone. The
           wrapper's pin, the distributor and its slots are the product's, unchanged.
Guard:     the guard file, at N 8 with a stub-timed profile: pin charges one `lld` width-8 job holding every
           backend; dtlto charges one `backend` per module plus one `lld-serial`; virtual CPU equal across the
           two within 1%; burners appear as two `burn` charges; one output sha across arms (the arm's own
           assertion, kept).
Mutation:  the ld.lld payload charges `lld` with a distributor present (backends charged twice: the 1% case
           reds)
Class:     product
Invariant: none new (the accountant's)
Proof:     "who pays for a backend?": the kind the payload reads from its own argv - the distributor on lld's
           line makes lld `lld-serial`, so each backend is charged by exactly one process
Model:     sonnet high (dev_track_model.py: a written Decision)
```

**Deferred out of the MVP** (filed, not shaped):

- `UX-2278` recc remote execution with a separate remote virtual pool: the tree has no local REAPI execution service
  (no buildbox-worker or execution server in `tools/nix_buildbox.py` or the examples); the payload side is ready (a
  second accountant, its socket bound into the worker's sandbox, charges `cc1` there). Needs a researcher on
  buildbox-worker + buildbox-run-bubblewrap against casd before a Decision.
- `UX-2279` modelled memory and time dilation: per-charge rss from the profile into `MemoryGate` (a modelled proc
  view keyed by SO_PEERCRED host pids, finished peaks from the records) for shapes 16 and 17; `--time-scale k` only
  behind a k-invariance check (N 8 at k 1 and 2: every arm delta equal within 2 points), which would open 32-64 at
  Zen 5 speed.
- ninja shapes, cc1plus fixtures, lto1 (17's late peak): the payload covers cc1plus already; ninja needs no change
  below the driver; their fixtures are not in 11/13/19.
- `bga analyze` banner on a modelled capture (its CPU, memory and host series are real and miniature).

**Where the Invariant can break, each named in the output:** the miniature's real work (cc1-real on 8 lines, as, ld,
cmake, make, sh, bst, casd staging) runs at container speed on 4 real CPUs and is neither charged nor slowed by virtual
load; R counts payload threads only, so make and the linker never starve on an oversubscribed virtual host;
wall-clock constants hold only at scale 1 and only while the harness keeps time (the tick-spacing check reads it
directly); PSI is the kernel's recurrence over R + B > N, not IO or irq; memory never binds (real miniature rss,
MemAvailable fixed); a sandbox's `nproc` reads 4 (counted); lld's in-process threads are charged at --thinlto-jobs or
N though the real lld spawns 4; Graviton's readings come from older code; recc's own hashing and casd I/O are real.

#### For the owner

1. 32 and 64 cores are read for a Graviton-class (slow-core) host only: at Zen 5 speed the harness needs ~7 real CPUs
   at 64 cores. Opening fast-core 32/64 is UX-2279's time dilation, which has to pass its own check first.
2. recc remote execution (UX-2278) needs a local execution service the tree does not have yet; the MVP models recc
   cold and warm (cache-only), as x64 measured them.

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

## Out of Scope

Modelling contention, cache or memory-bandwidth effects beyond a stated slowdown term; replacing the owner's 16-core
run; the upstream BuildStream proposal (`UX-2219`).

## Acceptance Test

The Decision names Files, a Guard, a Mutation and a `Proof:` per route row, and `dev_breaker_due.py --design`
reads the lane's `## Attacks` with no open High (container).
