# UX-2215: the builder token is held around the sandbox run, not through staging and commit

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** UX-2213 | **Found by:** Ruslan, 2026-12-15 (the BuildStream integration analysis) | **Serves:** R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** owner:CodSpeed x64

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

A 2.8.2 `PROCESS` slot is held for the whole build job: staging, the sandbox run and the artifact commit. The
first two and the last are I/O, so a token held there is a core nobody computes on. Taking it at the sandbox loses
BuildStream's order unless the waiters are ranked in-process; this row measures whether that is worth doing.

## Decomposition

surfaces: the launcher module (a broker that hands vault tokens to waiting sandbox threads in the scheduler's
heap order), `docs/design/jobserver-protocol.md`
guards: the broker grants in queue order; held-token seconds outside sandboxes
gap: the share of held-token time outside any sandbox is unmeasured
track: from UX-2210's Decision; measure first, build only if the share is material

## Required Fix

First the reading: on examples/13 and 11-serial-giant under `UX-2213`, the seconds a builder token is held
outside `_execute_action`. If it is past the Decision's threshold, the broker: builders cap elements in flight,
and a token is taken at `_execute_action` entry and returned at its exit, granted in heap order.

## Out of Scope

Critical-path priority beyond BuildStream's own depth order (`UX-2140`'s neighbourhood).

## Acceptance Test

The held-outside-sandbox share is pasted per example with its run id (CodSpeed x64); if the broker is built,
`tests/unit/test_the_sandbox_broker_grants_in_queue_order.py` with mutation: grant FIFO, and the order case reds.

## Outcome (round 225, 2026-12-19) — 🟢 Done

**Premise:** held, and small — a builder slot spends 1.6% to 6.7% of its seconds outside `Running commands` on
both examples; the broker is filed as `UX-2251` and not built.

A slot is a build job's span (`START` to `SUCCESS` of its log line) and the sandbox its `Running commands`
span, both from bst's own `%{wallclock-us}` stamp: bst's stdout reaches a pipe batched, so a pipe stamp read
every line of a 4-core build at one instant (5.811 s). The share is a lower bound, since the slot is taken before
the job's first message and returned after its last. Run 50434144593 (CodSpeed x64, 8 CPUs), medians of three:

```text
example arm      builders  outside share
giant   off             2           1.7%
giant   auto            2           1.6%
giant   patched         8           4.0%
mixed   off             2           1.6%
mixed   auto            2           1.6%
mixed   patched         8           6.7%
```

The share grows with builders: eight jobs stage and commit at once against one CAS. Below the 10% bar put to
Ruslan for the broker (`UX-2210`'s Decision named none), so `UX-2251` stays Low until a 16-core or real-project
reading says otherwise.

| Mutation (`test_the_patched_reading_counts_slot_seconds_outside_the_sandbox.py`) | Reddened |
|---|---|
| `Running commands` not subtracted from the slot | 3 of 4 |
| an unstamped log accepted | 1 |

### Deviation from the Required Fix

The broker is filed, not built, as the round's brief asked; the guard named for it moves with it to `UX-2251`.
