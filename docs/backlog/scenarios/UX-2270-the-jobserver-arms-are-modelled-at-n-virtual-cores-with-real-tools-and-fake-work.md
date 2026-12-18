# UX-2270: the jobserver arms are modelled at N virtual cores with real tools and fake work

**Priority:** High | **Status:** 🟡 In Progress | **Depends on:** — | **Found by:** Ruslan, 2026-12-14 and 2026-12-18 (the backlog overview thread: "model such situation with artificial payload tasks and simulation of n times of cores", then "let's file this and start design") | **Serves:** R4, R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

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

Pending: the architect's.

## Out of Scope

Modelling contention, cache or memory-bandwidth effects beyond a stated slowdown term; replacing the owner's 16-core
run; the upstream BuildStream proposal (`UX-2219`).

## Acceptance Test

The Decision names Files, a Guard, a Mutation and a `Proof:` per route row, and `dev_breaker_due.py --design`
reads the lane's `## Attacks` with no open High (container).
