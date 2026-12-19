# UX-2280: the graph-only replay is checked against a lab run of the same graph and durations

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** UX-2275 | **Found by:** Ruslan, 2026-12-18 (the scenario lab thread: "can this also be handy in our what-if analysis scenarios?", then "yes, let's file new rows") | **Serves:** R4, R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

The scenario lab (UX-2270) runs real tools with fake work at N virtual cores. Here it serves what-if analysis:
bga's graph-only what-if (`bga/replay/scheduler.py`, printed at `bga/cli.py:957-970` as "not a recommendation") schedules the recorded graph on paper at K builders and is checked against nothing. The lab models no contention either, so a lab run of the same graph and declared durations at N = K differs from the replay only by real orchestration: controller holds, serial points, bst's own overhead, a tool sizing itself wrong.

## Decomposition

surfaces: tools/vcpu/ (a replay-vs-lab reader), bga/replay/scheduler.py (read only)
guards: none yet; the architect names them
gap: no check of this what-if against a run of the real tools
track: an architect shapes it after UX-2275 lands

## Required Fix

The replay's makespan at K beside the lab's wall at N = K per (topology, arm), the gap split by cause where the capture names one; a gap over a bound the Decision sets is a finding, not a pass. The architect's Decision names the files, the guard, the mutation and the bound.

## Out of Scope

Speed claims and calibration to a real host (UX-2270); contention, which fake work cannot model.

## Acceptance Test

A lab run whose wall is under the replay's makespan by more than the meter's tick bound is refused as a broken model; the guard goes red under the Decision's mutation.
