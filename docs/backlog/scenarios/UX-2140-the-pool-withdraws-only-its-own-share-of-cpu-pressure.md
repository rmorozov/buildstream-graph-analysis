# UX-2140: the pool withdraws only its own share of CPU pressure

**Priority:** High | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** UX-2016's Decision (round 217, 2026-12-11) | **Serves:** R4, R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** owner:CodSpeed x64

**Guard:** none — open; the Acceptance Test names the guard to write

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

## Required Fix

UX-2016's Route with its `Amended:` line: a CPU cause withdraws only while own > target (own = pool + live joined
sandboxes, target = min(capacity, sum of their max_jobs)), else holds `outside_load`; with no Broker, a vault read of 0
and own < target, `own_demand` adds through the unchanged `MemoryGate`. own unknown takes today's path.

## Out of Scope

The opening seed; grant order between token clients (`UX-2141`, `UX-2142`); `cpu.max` quotas.

## Acceptance Test

The `mixed` leg on x64 (8 CPUs, 3 repeats): median `auto32 <= off32`, giant effective width >= 6.5, and the notice
counts `outside_load` > 0 and `own_demand` > 0. The `noharm` leg reads at or below today's auto and still shows CPU
withdrawals. The seeded walk, 20 seeds, keeps the books whole and every transition check passes.
Mutation: drop the own > target check (the mixed case and the walk red).

## Outcome
