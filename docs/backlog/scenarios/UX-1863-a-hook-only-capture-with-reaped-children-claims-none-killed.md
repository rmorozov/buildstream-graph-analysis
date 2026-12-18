# UX-1863: a hook-only capture with reaped children claims "none killed"

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the steward's breaker on #393 (`fb13c96b`, F1), 2026-12-05 (`/mnt/project-files/steward-breaker-2026-12-04/brk-c13/REPORT.md`) | **Serves:** R1 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_real_dtlto_capture_credits_its_backends_to_the_link.py::test_a_hook_only_capture_with_reaped_children_reports_outcomes_unavailable`

## Motivation

`UX-1658`'s `src=reap` END carries `exit=`, which `_end_fields` copies to `exit_status`, and `_ProcessOutcomes` counts
it. A capture with no spine then reads `available: true`, "1 exited 0, none killed", beside a SIGKILLed `dash` the
reaper never saw (20/20; main 973fd4d6 reads unavailable). `UX-378`'s rule: unavailable is not zero, and the note
credits the spine.

## Decomposition

surfaces: `_ProcessOutcomes.add` in `tools/bst_native_build_tracer.py`
guards: a hook-only capture with a reaped child and a killed unreaped one; a spine capture (unchanged)
track: judgement — which readers of `exit_status` a reaper's status may reach

## Required Fix

The process-outcomes block counts only the spine's statuses; a reaper's status stays on its record.

## Out of Scope

The timeline's failed category, which reads a record's own status and is right for a reaped killed child.

## Acceptance Test

A hook START closed by a reap END beside an open hook START: `available` False, `unknown` 2. Mutation: the reap
condition removed (red).

## Decision

`_ProcessOutcomes.add` reads a record with `end_source == "reap"` as unknown, rather than renaming the field: the
reaper's status is a true kernel read the timeline should keep, but it covers only a wrapper's children, so it cannot
answer the block's "was anything killed".

## Outcome

Gap and close, the guard's input through `compute_process_outcomes` (scratch `gap1863.py`):

```text
main b95fb342  {'available': True, 'exited_zero': 1, 'killed': 0, 'unknown': 1}
this branch    {'available': False, 'exited_zero': None, 'killed': None, 'unknown': 2}
```

The guard file: 19 passed.

| # | mutation | reddened |
|---|---|---|
| M1 | `add` counts a reaped record's status | the guard: 1 failed |

### Deviation from the Required Fix

None.
