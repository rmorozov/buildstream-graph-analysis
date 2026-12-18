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

v2 (architect, 2026-12-18), answering breaker pass 1.

Replaces v1. Read at ecc8217c5 as v1 was, plus `tools/jobserver/client/token.c` (:540-552, :1775-1800, :1800-1870,
:1960-1972), `tools/jobserver/client/wrappers/_common.sh` (:192-205, :855-870, :1043), `tests/jobserver_peak.py`
(:88-100), `tests/dtlto_arms.py` (:120-140), `tools/bst_native_build_tracer.py` (:3436-3446) and
`/mnt/project-files/sim-lane-226/attacks-pass1.md`.


```text
Revised:   v1 -> v2, every finding of pass 1:
           (1) every core count a token client or wrapper reads is a named input: tools/vcpu/readers.py lists
           each reader in the tree (token.c cpus() at :545 behind --cap/BST_TRACE_WRAPPER_CAP, _common.sh:200's
           nproc behind BST_TRACE_LTO_CAP, the controller, the tracer, bga/cli) with its disposition, a guard reds
           on an unlisted one, and dtlto_arms --model sets BST_TRACE_WRAPPER_CAP=N after clean_env, as every bga
           capture already does (:3441); the guard asserts acquire.want == N and the distributor's --cap (2);
           (2) busy counts every running build process, not charges only: T = the real runnable count from
           /proc/loadavg less the accountant, sampled every 10 ms; busy = min(N, R + B + T), and T takes its
           processor share too; as and collect2 become payload kinds, so a unit's whole compile is charged and
           T is only fork, exec and the miniature's real work; a saturation probe refuses the auto arms when the
           controller reads below capacity - 1 on a saturated build;
           (3) two checks replace the one that could not hold: integral(stat busy) == integral(min(N, R+B+T))
           and sum(progress) == integral(R x rate), rate = min(1, N/(R+B+T)) / s(u);
           (4) contention is not predicted: s(u) is a measured, piecewise-linear table per host, interpolated,
           never extrapolated; alpha and its cross-check are cut; 32-64 print a band, s = 1 and s = the host's
           full-width reading; Graviton validates nothing (its CPU columns are spent on sigma and s(u), its walls
           predate UX-1283/1662/2006) and is printed beside as context; x64 at 8 is the only validator;
           (5) one key function, the positional input's basename (as and collect2: the -o's, less .o), in C and
           Python, cross-checked on one argv table; probe = a CMakeFiles/ component in the input or -dumpdir; the
           guard drives the real host gcc -B through cmake's -o shape and a try-compile;
           (6) sigma uses one column on both sides (host-busy over host-busy, cc1 over cc1), each divided by
           s(u) at its width; (7) the accountant writes stat and both pressure files before the manifest, and
           verify refuses unless all three exist; (8) the accountant binds by fchdir and a relative name, and
           answers ok only after bind; the guard uses a 120-byte bind_dir; (9) listen returns a listener id each
           charge carries; `drop <id>` at an arm's end closes its listener and its live charges (EOF: their
           payloads exit 70), and the next arm is refused while any is live; (10) a modelled capture is written
           wrapped, {"schema": "bga-modelled-capture/1", "modelled", "capture"}, so no reader finds a measured
           field at its usual key; only tools/vcpu/unwrap() reads inside; (11) a profile row per kind the
           payload emits (cpp from a recc-cold capture, lld-serial from lld's self CPU under the hook); a kind
           with no row refuses the arm, never a class guess; (12) model.json names each uncharged class (cmake,
           make, sh, bst, casd, recc's hashing, the hook) with its full-size and miniature real CPU;
           (13) per window, payload STARTs == real cc1/cc1plus/as/collect2 STARTs == charges, else refused;
           (14) cc1, as and collect2 are always charged (-v and -version reach cc1 on real compiles); only
           ld.lld and clang with a lone --help, --version or -v pass uncharged; (15) a model must beat the
           zero-delta null by half its summed error, and every arm's absolute wall is judged, not only off;
           (16) Graviton context only (with 4); (17) stat carries CLOCK_MONOTONIC, the clock every process on
           the host shares, and age is judged on it; (18) a peer in state T (SO_PEERCRED pid, valid while its
           connection is open) is paused out of R; (19) width 0 is N, the modelled host's hardware
           concurrency; real lld's 4 threads named; (20) an arm is refused on a non-zero capture exit, a
           control-socket EOF, or a records window without its closing row; records are appended a row a write.
Cut:       Graviton as a validator; the alpha form and its cross-check; any 32-64 number without its contention
           band; recc remote execution and time dilation stay deferred (UX-2278, UX-2279)
Route:     real bst, bga, pool, controller, shim, wrappers, make, cmake, recc, lld and bga-token build a miniature
           of each fixture (every generated unit 8 lines: real objects, symbols, depfiles); a C payload placed
           ahead of cc1, cc1plus, as and collect2 by one extra gcc -B prefix charges each step's profiled CPU to a
           host-side accountant running N virtual cores by processor sharing with every real running process
           counted beside the payloads; the controller's busy and PSI come from that accountant through the
           sampler and path seams it already has, behind a hidden flag whose nonce a live accountant answers;
           the output is wrapped so no measured reader can read it. Virtual time = real time; a run whose harness
           could not keep time is refused. x64 at 8 cores validates; 16-64 are predictions with a contention band.
Rejected:  v1's list, plus: busy from charges only (attack 2: the pool grows where a real one holds); counting
           held tokens as busy (off holds none); a BGA_TOKEN_CPUS override in token.c (a product input that a real
           capture could inherit); LD_PRELOAD on sched_getaffinity for bga-token (static: no preload); any
           two-parameter contention curve fitted to Graviton's two pairs (fits exactly, predicts nothing);
           refusing in each reader (attack 10's list is open-ended: the wrap makes every reader miss at once)
Files:     tools/vcpu/{__init__.py,accountant.py,payload.c,stage.py,profile.py,targets.py,readers.py,wrap.py},
           tools/jobserver/model_sensors.py, tools/bst_native_build_tracer.py, bga/cli.py, tools/toolchain_params.py,
           tools/model_arms.py, tools/model_reading.py, tools/recc_arms.py, tools/owner_reading.py,
           tests/dtlto_arms.py, docs/design/jobserver-protocol.md, docs/guides/jobserver.md, 8 guards
Size:      ~3600 over 7 rows (below); 2 deferred
Guard:     one per row; the shared one is test_the_accountant_never_runs_more_than_n_virtual_cores.py
Mutation:  per row
Class:     product (R4, R5)
Invariant: a modelled run's tokens move as a real run's: the same binaries and code move every token; replaced, and
           each named in the output from the one dict or table that replaced it: the profiled CPU of cc1, cpp,
           as, link, backend, lld, lld-serial and burn steps; the controller's busy, cpu_psi, memory_psi,
           capacity, ceiling cores, opening share and mem_available; every core count readers.py lists; the
           miniature's real CPU for each uncharged class. Accountant: payload rates sum to at most
           N x R / (R+B+T) <= N; integral(stat busy) == integral(min(N, R+B+T)); sum(progress) ==
           integral(R x rate); one end per charge (done xor EOF xor drop); R == live unpaused threads with work
           left. Seeded walk: UX-2271's guard.
Proof:     per row; every answer is a connection's EOF or a peer's kernel state (the kernel), the accountant's
           loop state, or a nonce only the live accountant holds
Split:     breaker pass 2 on this v2 first (UX-1904). Then UX-2271 || UX-2272 || UX-2273; UX-2274 after all three;
           then UX-2275 || UX-2276 || UX-2277. Researcher before UX-2275: the commits between the x64 readings'
           heads (79354e74 + PR #407; run 47990286182's) and HEAD that change an x64 arm's token flow
Question:  none blocking; owner calls at the end
```

### Route rows (round 226)

| Id | Title | Priority | Files | Model |
|---|---|---|---|---|
| UX-2271 | the vCPU accountant runs N virtual cores by processor sharing, every running process counted | High | tools/vcpu/{__init__,accountant}.py, walk guard | sonnet high |
| UX-2272 | a payload charges each compile step's virtual CPU, then runs the real tool; the model toolchain runs it ahead of cc1, as and collect2 | High | tools/vcpu/{payload.c,stage.py}, tools/toolchain_params.py, guard | sonnet high |
| UX-2273 | a modelled capture reads the controller's sensors from the accountant, only under a live manifest, and is written wrapped | High | tools/jobserver/model_sensors.py, tools/vcpu/{readers,wrap}.py, tools/bst_native_build_tracer.py, bga/cli.py, docs/design/jobserver-protocol.md, 2 guards | sonnet high |
| UX-2274 | the model arms run off, auto, patched, cap3, mixed and recc at N virtual cores, and refuse an overrun, a free run or an under-read | High | tools/model_arms.py, tools/recc_arms.py, guard | sonnet high |
| UX-2275 | the model is read only after it reproduces x64; Graviton is printed beside | High | tools/vcpu/{profile,targets}.py, tools/model_arms.py, guard | sonnet high |
| UX-2276 | a modelled reading has its own JSON and reader, and never enters the measured table | Medium | tools/model_reading.py, tools/owner_reading.py, docs/guides/jobserver.md, guard | sonnet high |
| UX-2277 | dtlto against pin is modelled at 16, 32 and 64 virtual cores | Medium | tests/dtlto_arms.py, tools/vcpu/profile.py, guard | sonnet high |
| UX-2278 | recc remote execution on a remote virtual pool of its own (deferred: no local execution service) | Low | researcher first | - |
| UX-2279 | modelled memory, and a time scale behind a k-invariance check (deferred) | Low | - | - |

All product; none bookkeeping. The breaker is due (a named Invariant; files under tools/jobserver/ and the tracer).

#### Wire formats

```text
manifest   <model_dir>/manifest.json, 0600, written after stat, pressure/cpu, pressure/memory and the host files
           exist: {"schema": "bga-vcpu-manifest/2", "cores": N, "ram_kb": int, "sigma": float,
            "contention": [[u, s], ...] (s(0) = 1, piecewise-linear, held flat past the last u),
            "scale": 1, "seed": int, "tenant": [[t0_s, t1_s, cores, mem_psi], ...],
            "profile": {"path", "sha256"}, "control": "<model_dir>/control.sock",
            "nonce": "<32 hex, os.urandom(16)>", "dir": "<model_dir>", "mono0": CLOCK_MONOTONIC at start}
control    AF_UNIX SOCK_STREAM, one line each way. `listen <abs dir> <nonce>` -> the accountant opens the dir,
           fchdir()s into it, binds `vcpu.sock` relative, fchdir()s back (one thread: nothing else runs between),
           then `ok <id> <nonce>`; a bind failure -> `err bind <errno>`; a wrong nonce -> `err nonce`, closed.
           `mark <label>` -> `ok`, or `err live <id> <n>` while an earlier listener has live charges;
           `drop <id>` -> closes that listener and every connection it accepted, `ok <n dropped>`;
           `stop` -> records flushed, listeners unlinked, `ok`, exit 0
charge     payload -> `charge <kind> <element> <key> <width>\n` (<= 4096 bytes, %-escaped; kind in cc1 cpp as
           link backend lld lld-serial burn; width 0 = N; burn's key = its seconds) -> `done <virtual_ns>
           <cpu_ns>\n` or `err <reason>\n`
stat       <model_dir>/stat, os.replace every 25 ms and on each event: {"cpu_busy_jiffies", "cpu_total_jiffies",
           "cores": N, "mono": CLOCK_MONOTONIC s}; busy = min(N, R+B+T) cores at HZ 100; never affine keys
pressure   <model_dir>/pressure/{cpu,memory}, kernel format; avg10 every 2 s: a = a e^-0.2 + pct (1 - e^-0.2),
           pct = share of the window with R+B+T > N (cpu), the tenant's mem_psi (memory)
host files <model_dir>/meminfo (MemTotal = MemAvailable = ram_kb), cgroup/ (empty), self_cgroup (`0::/\n`)
records    <model_dir>/records.jsonl, one row a write: per charge {kind, element, key, width, cost_s, listener,
           arrive, done | eof | drop, paused_s, peer_pid}; per 100 ms {R, B, T, busy, real_busy, real_cpus,
           lateness_ms}; `mark` and `drop` rows; a closing row at `stop`
```

Processor sharing, exact and event-driven. T = mean over the last 100 ms of (running field of `/proc/loadavg` - 1,
the accountant reading it), sampled every 10 ms: the real processes running now (make, sh, drivers, the miniature's
real tools, bst, casd, bga), which a real host's `/proc/stat` also counts. Each payload thread's rate is
`min(1, N / (R + B + T)) / s(u)`, u = min(R + B + T, N) / N, s from the manifest's table; a width-w charge is w
threads, its costs dealt greedily in key order. Real processes in T are not slowed (named). Cost =
profile[kind][element][key] x sigma x jitter(seed, kind, element, key) (lognormal, 0 by default): deterministic per
seed, independent of arrival order. A miss falls back to the element's median for that kind; a kind with no row in
the profile is `err nokind`, the payload exits 70 and the arm fails.

#### The sensors and core counts, every host input

| Input | Reader | Real source | Under `--model-manifest` | `source` |
|---|---|---|---|---|
| busy cores | `_sample_busy_cores` via `controller.cpu_sampler` (tracer :1212) | `/proc/stat` affine | `bind_cpu_sampler(read_sample)`: model `stat`, key `cpu`, cores N; `time.monotonic() - mono > 0.5` -> `None` | accountant |
| CPU / memory pressure | `tick` :381, :383 | `/proc/pressure/*` | model `pressure/*` (exist before the controller is built: verify checks) | accountant |
| capacity | `pool_capacity` :4857 | `usable_cpus()` | `--jobserver-capacity N`, `cpu_budget` None | manifest |
| ceiling and seed cores | `resolve_jobserver_ceiling` cli :3691 | `os.cpu_count()` | `cpu_count=N`; mode stays `auto` | manifest |
| wrapper and distributor cap | `token.c` `cpus()` :545 (:1783, :1967) behind `--cap` | `sched_getaffinity` | `BST_TRACE_WRAPPER_CAP` = ceiling = N (the tracer, :3441; dtlto_arms --model sets it) | manifest |
| gcc -flto cap | `_common.sh:200` `nproc` behind `BST_TRACE_LTO_CAP` | `nproc` | not reached: no -flto in 11/13/19; readers.py says so | not reached |
| opening share | tracer :12354 | meminfo + cgroup | model files -> 1.0 | manifest |
| mem_available | `controller.py` :231 | meminfo + cgroup | model meminfo | manifest |
| live rss, finished peaks | `MemoryGate` | `/proc`, trace.log END | unchanged (miniature) | real |
| bst max-jobs | bst `_context` | affinity, cap 8 | the driver types min(N, 8) or the arm's 3 | driver |
| host series | `HostSampler` | `/proc` | unchanged | real |
| a recipe's `nproc` | the recipe | 4 | unchanged; execs counted from the raw log | real |

`tools/vcpu/readers.py` holds this table's core-count rows as data, one per reader site (file, function, the call it
makes, disposition); `model_sensors.replaced(M)` builds the overrides and the stamp from it, and its guard greps the
tree (Python `os.cpu_count`, `sched_getaffinity`, `cpu_count(`; C `sched_getaffinity`, `_SC_NPROCESSORS`; shell
`nproc`, `getconf`) and reds on a site the table does not list.

The pressure the payloads did not create is `tenant`: B runnable cores over [t0, t1) and a memory PSI level. UX-2140's
case is `tenant: [[20, 1e9, N/4, 0]]` on examples/13 at the safe builders, auto against off.

Never by accident: no environment variable enables it; the flag is SUPPRESSed; absent, `model_sensors` is never
imported; present, the capture exits 2 before the pool opens unless the control socket answers `ok <id> <nonce>`
in 5 s and stat and both pressure files exist; the payload exits 70 without a live accountant; the outputs are
wrapped (`bga-modelled-capture/1`), so a measured reader finds none of its keys.

#### Time and the harness bound

Scale 1. Per unit the harness is make's fork, sh, the driver, three payload hops and their real tools on 8 lines and
the hook, ~30-50 ms real CPU (estimate; UX-2274 measures `c_harness`). Need = N x c_harness / mean unit cost real
CPUs: at A72 unit cost (~1.6 s, Graviton cc1 454 s over ~280 units) 64 cores need ~1.6 of 4; at Zen 5 (~0.35 s)
~7. Refused before running above 0.5 x real CPUs; refused after (no wall printed) on: lateness p99 > 10 ms or max >
100 ms; real busy >= 0.9 x real CPUs in > 10% of samples; control-row spacing p99 > 0.30 s; done-to-EOF p99 > 20 ms;
`no_sample` > 2% of ticks; a non-zero capture exit; a control-socket EOF; a window without its closing row; the
free-run count (13); the saturation probe (2).

#### Contention, calibration, and what kills the model

Contention is an input, not a prediction. Per host, s(u) through the measured CPU columns, u = width / cores:

| Host | Points (u, s) | Source |
|---|---|---|
| x64, 8 | (0.375, 1.0), (1.0, 1.168) | cap3 off 95 s -> auto 111 s host busy (readings.md) |
| Graviton, 16 | (0.1875, 1.0), (0.5, 1.030), (1.0, 1.155) | cap3 off 729 s, pairs off 751 s, pairs auto 842 s host CPU (guide :58-60) |
| profile capture | s = 1 | one job per physical core, by construction |

The x64 pairs (both arms at u 1) cannot test s; nothing on either host is left to: s is fitted, stated, and spent.
At a core count no host measured, every arm runs twice, s = 1 and s = the nearest host's s(1), and both print.

Profile (`tools/vcpu/profile.py`), one row per kind: cc1, as, link from one real `off` capture per shape on the
container at one job per physical core (`--builders 1`, max-jobs 2), the hook's END `utime + stime` (self) keyed by
key(); probe rows from the same captures' CMakeFiles/ steps; cpp from a real recc-cold capture of 19 (its `-E -M`
steps); backend and lld-serial from a real DTLTO link of the `--funcs 400` fixture with the hook preloaded (lld's
END self CPU is its serial part; each backend's own END); lld = lld-serial plus that list of backends; burn from
argv. The profile records its captures, sha256, host-busy and cc1 totals.

sigma, one column on both sides: Graviton cc1 over cc1 (pairs off 454 s / the profile's cc1 for the same shape and
lines, divided by s(0.5)); x64 host busy over host busy (pairs off 109 s / the profile capture's host busy, divided by
s(1.0)). Walls are never fitted, so every wall is a prediction.

| x64 leg (N 8) | Measured | Has power |
|---|---|---|
| cap3 off/auto | -21.7% | sign, magnitude |
| mixed off32/auto32; off4 best | +10.7%; 34.22 s | sign, magnitude, order |
| twogiants builders 1 | +47.7% | sign, magnitude |
| recc 9800 js/recc-warm; recc-warm/both-warm | -21.3%; +7.4% | sign, magnitude |
| dtlto 32 modules alone | -6.5% | sign, magnitude |
| pairs +3.9, mixed8 +3.2, twogiants-b2 +1.1, widechain +2.5, recc-cold/both-cold +2.4, dtlto 64 +1.5 | small | inside +/-5 points |
| every arm above | its median wall | absolute, +/-15% |

Pass needs all of: each sign on a powered row; each powered delta within max(5 points, 25%), one miss allowed; each
small row inside +/-5 points; every arm's absolute wall within 15%; the model's summed |delta error| at most half
the zero-delta null's over the same rows; no calibration arm refused. Any failure kills the model: no number at any
other N prints. Rows a code change since the readings moved (the researcher's list) are dropped from the judge and
named. Graviton (cap3 -57%, pairs -19%, mixed -18%, noharm +1.1 s) is run and printed beside, never judged: its CPU
columns are spent on sigma and s, its walls predate UX-1283, UX-1662 and UX-2006.

16-64 are predictions of the x64-validated model at A72 unit cost (Graviton's sigma: cc1 CPU, not the jobserver
code, sets it), with the contention band; x64-class unit cost at 8 and 16 only (the harness bound).

#### The arms (UX-2274)

```text
11 (giant)  off; auto; cap3-off, cap3-auto (max-jobs 3); patched (--bst-patch jobserver, --builders N)
13 (mixed)  off4; off-safe, auto-safe (--builders safe_builder_cap(N, min(N, 8))); off-wide, auto-wide (--builders
            4N: 32 at N 8 is x64's off32/auto32); patched (--builders N); pressure: off-safe, auto-safe, tenant N/4
19 (recc)   js, recc-cold, recc-warm, both-cold, both-warm (warm keeps the cache, deletes giant and neighbour)
dtlto       off, pin, dtlto x burners {0, 2} x modules {32, 64} (UX-2277)
probe       saturation: examples/11's giant alone, auto at N; the ledger's control rows once the pool is full
            must read busy >= capacity - 1 in >= 90% of ticks, else every auto and patched arm at that N is
            refused `busy under-read`
cores       4, 8, 16, 32, 64; 3 repeats; legs resume like owner_reading.py
```

Each arm: a per-run clone of the example (hardlinks; `files/toolchain` replaced by the model toolchain;
`files/gen/cmake/generate.sh` unlinked, then written as `exec sh generate-full.sh "$1" "$2" 8`), XDG config with
max-jobs, caches cleared unless warm, `mark`, `bga capture run --model-manifest M ...`, `drop <id>`, the readings.

#### Output (UX-2276)

`<out>/model.json`, `bga-model/2`: `host` {cores, sigma, contention, scale, tenant, seed, real_cpus}; `inputs` (the
sensor table's rows, from `replaced(M)`); `core_counts` (readers.py's rows); `uncharged` {class: {full_cpu_s,
miniature_cpu_s}} (cmake, make, sh, bst, casd, recc, hook: the profile capture's Plane 2 `binary_cost` against the
modelled capture's); `profile` {path, sha256, captures, fallbacks by kind}; `harness` (every check, its value, its
bound, verdict); `calibration` {rows, null error, verdict}; `arms` [{shape, arm, cores, s, repeat, wall_s,
virtual_cpu_s, peak_jobs, giant_peak, giant_eff_width, jobserver_pool, shares, capture}]. Reader `tools/model_reading.py
OUT [--beside owner.json]`. The guide's "Modelled, not measured" section; never "The extremes".

### The rows, shaped

```text
UX-2271    the vCPU accountant runs N virtual cores by processor sharing, every running process counted
Files:     tools/vcpu/__init__.py, tools/vcpu/accountant.py,
           tests/unit/test_the_accountant_never_runs_more_than_n_virtual_cores.py
Size:      ~640 (accountant ~350, walk and cases ~290)
Route:     `python3 -m tools.vcpu.accountant --manifest-out DIR --cores N --profile P [--sigma --contention
           --seed --tenant --ram-kb]`: writes stat, both pressure files and the host files, then the manifest,
           then one thread, one selectors loop: control, payload listeners by id, their connections; T sampled
           every 10 ms; the PS rule, lookup, writes and records above. A request read to its newline (<= 4096,
           else `err long`, closed); a torn request at EOF dropped unrecorded. `done` once; EOF or `drop` before
           it ends the charge in that event. Every 100 ms each live charge's peer (SO_PEERCRED, read at accept) is
           read from /proc/<pid>/stat: state T pauses its threads out of R until it leaves T. Writes swallow
           OSError and count it; the loop never raises past a connection. SIGTERM or `stop`: closing row, exit 0.
Guard:     the guard file: a seeded walk (20 seeds x 400 steps) drives Accountant.step() on a virtual clock,
           socketpairs and a scripted T and peer-state reader: arrivals of width 1-4, tenant edges, T steps,
           payload death at each site (mid-request, waiting, after done before close), a peer stopped and
           continued, drop of a listener with live charges, ENOSPC on every write, a 4097-byte request, an
           unknown kind; every step: payload rates sum <= N x R/(R+B+T), integral(stat busy) ==
           integral(min(N, R+B+T)) to a jiffy, sum(progress) == integral(R x rate) to 1e-9, after each EOF or
           drop the threads are out of R and never replied to; closed forms: N 1, costs 1 and 2 together end at 2
           and 3; N 2, three of cost 1 end at 1.5; B = N halves every rate; s(1) = 1.2 at u 1 stretches a
           saturated run by 1.2 and leaves busy at N; saturated with T = 2 at N 16 (14 jobs charging, 2 in
           tails) the stat reads 16, not 14; pressure avg10 after 10 s oversubscribed matches the recurrence to
           0.01; a real 120-byte directory: listen binds, `ok` carries its id; a peer in T leaves R.
Mutation:  busy from R + B alone (the T = 2 saturation case reds: 14); also count connections not threads (the
           walk's rate bound reds), keep an EOF'd charge until its finish (the death cases red), bind by the
           absolute path (the 120-byte case reds), `ok` before bind (a failed bind still answers ok: reds)
Class:     product
Invariant: as the Decision's: rates bounded, both integrals, one end per charge, R == live unpaused threads.
           Seeded walk: this guard.
Proof:     "has payload X left?": EOF/POLLHUP on its connection, set only by the kernel when its last fd closes
           (SOCK_CLOEXEC; the payload execs after `done`). "is it running?": its kernel state, read at the pid
           SO_PEERCRED gave at accept, which names that process while the connection is open (no other holder).
           "is this charge mine, and whose arm?": the connection and the listener id it came through, both the
           loop's own objects; pids are never keys. "how much is left?": remaining, written only by the loop.
Model:     sonnet high (dev_track_model.py: a written Decision, no CONCURRENT path)
```

```text
UX-2272    a payload charges each compile step's virtual CPU, then runs the real tool
Files:     tools/vcpu/payload.c, tools/vcpu/stage.py, tools/toolchain_params.py,
           tests/unit/test_the_payload_charges_then_runs_the_real_compiler.py
Size:      ~540 (payload ~200, stage ~120, toolchain_params ~15, guard ~205)
Route:     payload.c, built by stage.py with the host cc against the runtime axis's own glibc; REAL_DIR
           /bga-model/libexec baked. argv[0]'s basename is the kind: cc1, cc1plus -> `cpp` with -E, else `cc1`;
           as -> `as`; collect2 -> `link`; clang -> `backend`; ld.lld -> `lld-serial` with
           --thinlto-distributor=, else `lld` at --thinlto-jobs= (0 when absent = N); bga-burn SECONDS ->
           `burn`. key(): cc1/cpp the basename of the positional input (`-` for stdin), probe when the input
           or -dumpdir has a CMakeFiles/ component; as and collect2 the basename of -o less a trailing .o;
           backend the -x ir input's basename. Only ld.lld and clang with exactly one of --help, --version, -v
           exec uncharged. Element: BST_TRACE_ELEMENT, else `-`. Socket: BGA_VCPU_SOCK, else
           dirname(BST_TRACE_LOG)/model/vcpu.sock; no socket, a failed connect, EOF without done, or `err`: one
           stderr line and exit 70. After `done`: close, execv(REAL_DIR/<name>-real, argv). No signal handlers.
           stage.py: hardlink-clones examples/05's toolchain, adds bga-model/libexec/{cc1, cc1plus, as,
           collect2} (payload) and their -real symlinks to the pinned helpers, and rewrites the four driver shims
           with toolchain_params --shim --extra-prefix /bga-model/libexec/. The Python key() lives in
           profile.py; the guard runs both on one argv table.
Guard:     the guard file: the payload built in tmp_path against a listener on a tmp socket. With the host gcc
           and `-B <payload dir>` (skipped without gcc): cmake's shape `gcc -c u_007.c -o
           CMakeFiles/x.dir/u_007.c.o -MD -MF ...` -> charges cc1 key u_007.c, as key u_007.c, a real ELF object
           with its symbol and the depfile; `gcc -E -M` -> cpp; a try-compile source under CMakeFiles/CMakeScratch
           -> probe; `gcc -v -c` -> charged; a link -> `link` key the -o's; -print-prog-name=as names the
           payload. Without gcc: a stub -real for each kind. No socket -> 70 and the line; close without done ->
           70; ld.lld --version -> no request; --thinlto-jobs=6 -> width 6; none -> width 0; a distributor ->
           lld-serial. key() in C and in profile.py agree on the 14-row argv table.
Mutation:  key from -dumpbase (cmake's shape charges u_007.c.c: reds); also exit without exec (the ELF case
           reds), run free with no accountant (the 70 cases red), exempt -v (the -v -c case reds)
Class:     product
Invariant: none of its own: one connection per process, ended by done, its death, or drop
Proof:     "is my charge over?": the `done` line on my own connection; EOF or `err` is the accountant's end or a
           refusal, and the step fails (70), never runs free
Model:     sonnet high (dev_track_model.py: a written Decision)
```

```text
UX-2273    a modelled capture reads its sensors from the accountant, only under a live manifest, and is wrapped
Files:     tools/jobserver/model_sensors.py, tools/vcpu/readers.py, tools/vcpu/wrap.py,
           tools/bst_native_build_tracer.py, bga/cli.py, docs/design/jobserver-protocol.md,
           tests/unit/test_a_modelled_capture_reads_only_the_accountants_sensors.py,
           tests/unit/test_every_core_count_reader_is_named_by_the_model.py
Size:      ~560 (model_sensors ~140, readers ~60, wrap ~40, tracer ~55, cli ~30, protocol ~10, guards ~225)
Route:     `bga capture run --model-manifest M` (SUPPRESSed) reads M once: cpu_count=M.cores into
           resolve_jobserver_ceiling, `--jobserver-capacity M.cores` unless typed, the flag passed down. Tracer,
           before the pool opens: verify(M, bind_dir): stat, pressure/cpu and pressure/memory exist under M.dir,
           then `listen <bind_dir>/model <nonce>` answered `ok <id> <nonce>` in 5 s, else exit 2 naming which;
           --plan and BGA_ADMISSION=1 refused. bind_cpu_sampler(read_sample(M.dir/stat)); controller_paths and
           opening_share get the model paths, cpu_budget None; BST_TRACE_WRAPPER_CAP is the ceiling already
           (:3441). replaced(M) builds overrides and stamp from the sensor table and readers.py. The capture's
           final writes (the output JSON and plane2.json) go through wrap.write: {"schema":
           "bga-modelled-capture/1", "modelled": stamp, "capture": the object}; wrap.unwrap(path) refuses an
           unwrapped file and is the one way in. Without the flag nothing here runs.
Guard:     test_a_modelled_capture_...: through main's seam with a stub accountant: --builders 1 at cpu_count 16
           seeds 15, then 7 after opening_seed's clamp at max-jobs 8; capacity 16; cpu_budget None; the bound
           sampler; a PoolController from those paths ticks busy 12.0 from a scripted stat (cores 16, no affine
           keys) and withdraws cpu_psi at 50; a stat with mono 0.6 s old -> no_sample; pressure files absent ->
           exit 2; dead socket -> exit 2; wrong nonce -> exit 2; a stub bst capture's output has exactly schema,
           modelled and capture at its top, and jobserver_arms.py, recc_arms.py, owner_reading.py,
           check_jobserver_width.py and bga compare each find no measured key in it; no flag -> read_cpu_sample,
           /proc paths, no wrap. test_every_core_count_reader_...: the grep finds exactly readers.py's sites.
Mutation:  read_sample keeps affine keys (the 12.0 case reds); also: verify skips the pressure check (reds),
           write the capture unwrapped with a `modelled` key beside (the readers case reds), add a
           `len(os.sched_getaffinity(0))` to tools/ unlisted (the readers guard reds)
Class:     product
Invariant: no token moved by this row's code; controller.py and memory.py byte-identical, so
           tests/jobserver_harness.py's walk covers the flow unchanged
Proof:     "is this capture modelled?": the nonce answered by the accountant before the pool opens (0600,
           128-bit). "which inputs were replaced?": replaced(M), from the table and readers.py, the only source
           of both the overrides and the stamp. "can a reader take it for measured?": only unwrap() opens it.
Model:     sonnet high (dev_track_model.py: a written Decision)
```

```text
UX-2274    the model arms run at N virtual cores, and refuse an overrun, a free run or an under-read
Files:     tools/model_arms.py, tools/recc_arms.py,
           tests/unit/test_a_modelled_arm_is_refused_when_its_harness_lagged.py
Size:      ~680 (model_arms ~460, recc_arms --modelled ~20, guard ~200)
Route:     `python3 -m tools.model_arms --cores ... --shapes 11,13,19 --host graviton|x64 --out DIR [--repeats
           --tenant --plan --only --calibrating]`: per (shape, cores, s) one accountant; per arm the clone,
           config, `mark` (refused on `err live`), the capture, `drop <id>`, then the readings (wall, the records'
           window, the unwrapped capture's pool, shares, peak and effective width) and the refusals: the
           harness checks, the free-run count (payload STARTs == real cc1/cc1plus/as/collect2 STARTs == charges,
           per kind, in Plane 2's raw log for the window), the saturation probe, a non-zero exit, a control EOF,
           a window without its closing row. `uncharged` from both captures' binary_cost. recc_arms.py
           --modelled reads through unwrap.
Guard:     the guard file: synthetic records, ledgers and raw logs in tmp_path: each check refuses alone at its
           bound and passes under it; a cc1-real START with no payload START before it in its pid refuses
           `free run`; a probe whose saturated ticks read busy 14.4 at capacity 16 refuses the auto arms; an arm
           marked while the last listener has a live charge is refused; the predicted bound refuses 64 cores at
           0.35 s units and passes 1.6 s; a clone leaves every fixture inode unchanged; 13's safe arm at N 16 is
           --builders 8 and its wide arm at N 8 is 32.
Mutation:  drop the free-run count (its case reds); also drop the probe (reds), write generate.sh through the
           link (the inode case reds), mark without the live check (reds)
Class:     product
Invariant: none new (drives processes; the accountant holds the shared state)
Proof:     "did the harness keep time?": the accountant's lateness and T (its loop), the controller's row t_us (its
           thread), real /proc/stat (the kernel). "did any step run free?": Plane 2's STARTs, written by the hook
           in each process, against the accountant's charges. "which arm?": the listener id, set at listen.
Model:     sonnet high (dev_track_model.py: a written Decision)
```

```text
UX-2275    the model is read only after it reproduces x64; Graviton is printed beside
Files:     tools/vcpu/profile.py, tools/vcpu/targets.py, tools/model_arms.py,
           tests/unit/test_the_model_is_read_only_after_it_reproduces_x64.py
Size:      ~520 (profile ~190, targets ~70, calibrate ~90, guard ~170)
Route:     profile.py: the rows per kind above, key() shared with the payload's table. targets.py: the x64 rows
           with run ids, the s(u) points with their sources, the researcher's dropped rows with the commit that
           dropped each, Graviton's rows marked context. `--calibrate x64` fits sigma, runs the legs, judges by
           the pass rule; `--calibrate graviton` fits sigma, runs, prints, judges nothing.
Guard:     the guard file: synthetic arm medians against targets.py: pass inside every rule; a cap3 sign flip ->
           killed; two powered magnitude misses -> killed, one -> pass; one arm's absolute wall 16% out ->
           killed; a model predicting every delta 0 with right walls -> killed by the null rule; a refused arm ->
           killed; a dropped row ignored; Graviton never judged; sigma from one column: a profile without
           host-busy refuses the x64 fit; profile.py on a raw-log fixture yields a row per kind and refuses a
           shape whose capture has no cpp lines when a recc arm needs it.
Mutation:  drop the null rule (the all-zero model passes: reds); also judge only off walls (the 16% non-off arm
           passes: reds), mix columns in sigma (the host-busy case reds)
Class:     product
Invariant: none (reads files)
Proof:     none outside systems code
Model:     sonnet high (dev_track_model.py: a written Decision)
```

```text
UX-2276    a modelled reading has its own JSON and reader, and never enters the measured table
Files:     tools/model_reading.py, tools/owner_reading.py, docs/guides/jobserver.md,
           tests/unit/test_a_modelled_reading_never_enters_the_measured_table.py
Size:      ~330 (model_reading ~160, owner_reading ~10, guide ~40, guard ~120)
Route:     model_reading.py: refuses a killed calibration and refused arms; per (shape, arm, cores) medians, both s
           values side by side at an unmeasured core count; --beside an owner_reading JSON under the same leg
           names. owner_reading.py refuses a wrapped leg file by name. The guide's "Modelled, not measured":
           what is fake (the sensor table's sources, the uncharged classes), the contention band, the kill rules,
           rows only from a passing model.json with its sha256.
Guard:     the guard file: model_reading refuses killed and refused input, prints both s columns; --beside lines
           up a synthetic owner JSON; owner_reading names a wrapped file and refuses it; no line of "The
           extremes", nor outside the modelled section, cites a model.json or a printed model sha256.
Mutation:  print a killed calibration's arms (reds); also a single s column at 32 cores (reds)
Class:     product
Invariant: none
Proof:     none outside systems code
Model:     sonnet high (dev_track_model.py: a written Decision)
```

```text
UX-2277    dtlto against pin is modelled at 16, 32 and 64 virtual cores
Files:     tests/dtlto_arms.py, tools/vcpu/profile.py,
           tests/unit/test_the_modelled_dtlto_arm_charges_each_backend_once.py
Size:      ~280 (dtlto_arms ~90, profile ~60, guard ~130)
Route:     dtlto_arms.py --model MANIFEST: after clean_env, BST_TRACE_WRAPPER_CAP=N (the cap every bga capture
           sets, and the value cpus() returns on an N-core host: the wrapper's ask is N either way; the
           distributor's --cap becomes N - width + 1 where cpus() would be N, and under make -jN the pool bounds
           its reads to N - width first, so neither cap binds); BGA_VCPU_SOCK under a short /tmp directory;
           --funcs 4 real; --clang and --lld name a dir of payloads whose -real links are the pinned tools; the
           burners are `bga-burn <burn-s>` recipes. profile.py --dtlto: the --funcs 400 link once with the hook
           preloaded; lld's END self CPU is lld-serial, each backend's END its row.
Guard:     the guard file at N 16 with a stub-timed profile: the pin wrapper's acquire want == 16; the
           distributor's argv carries --cap=16 - width + 1; pin charges one `lld` of width = --thinlto-jobs
           holding every backend; dtlto one `backend` per module plus one `lld-serial`; virtual CPU equal across
           the two within 1%; two `burn` charges; one output sha across arms; without --model, BST_TRACE_WRAPPER_CAP
           stays popped.
Mutation:  leave the cap popped under --model (want reads 4 on this container: reds); also charge `lld` with a
           distributor present (backends twice: the 1% case reds)
Class:     product
Invariant: none new (the accountant's)
Proof:     "how many tokens does the wrapper ask for?": BST_TRACE_WRAPPER_CAP, set by the arm before make
           starts; token.c reads cpus() only when it is empty. "who pays for a backend?": the kind the payload
           reads from its own argv, so each backend is charged by one process
Model:     sonnet high (dev_track_model.py: a written Decision)
```

**Deferred** (filed, not shaped): `UX-2278` recc remote execution on a remote virtual pool (no local REAPI execution
service in the tree; a researcher on buildbox-worker + buildbox-run-bubblewrap against casd first). `UX-2279`
modelled memory (per-charge rss into `MemoryGate` through a proc view keyed by SO_PEERCRED pids) and `--time-scale k`
behind a k-invariance check (N 8 at k 1 and 2, every arm delta within 2 points), which would open 32-64 at Zen 5
unit cost. ninja, cc1plus fixtures, lto1 and 17's late peak. A `bga analyze` banner (it cannot open a wrapped file).

**Where the Invariant can still break, each named in model.json:** T's processes run at container speed and are not
slowed by virtual load; cmake, make, sh, bst, casd, recc's hashing and the hook are the miniature's real CPU (the
`uncharged` block); s(u) is fitted, not predicted, and flat past the last measured u; PSI is the kernel's recurrence
over R + B + T > N, not IO or irq; memory never binds; a recipe's `nproc` reads 4 (counted); real lld spawns 4
threads where width 0 charges N; /proc/loadavg is the VM's, so anything else running in the container is in T.

#### For the owner

1. The only validator is x64 at 8 cores. Graviton cannot validate (its readings predate today's seed, affinity and
   builders-floor code, and its CPU columns are spent fitting speed and contention), so 16-64 are extrapolations of
   an 8-core fit, printed with a contention band, at A72 unit cost. A Graviton or 16-core rerun on today's code
   (UX-2017's run) would be the first reading able to test them.
2. Fast-core 32/64 needs UX-2279's time dilation, which must pass its own check first.
3. recc remote execution (UX-2278) needs a local execution service the tree does not have.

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

## Out of Scope

Modelling contention, cache or memory-bandwidth effects beyond a stated slowdown term; replacing the owner's 16-core
run; the upstream BuildStream proposal (`UX-2219`).

## Acceptance Test

The Decision names Files, a Guard, a Mutation and a `Proof:` per route row, and `dev_breaker_due.py --design`
reads the lane's `## Attacks` with no open High (container).
