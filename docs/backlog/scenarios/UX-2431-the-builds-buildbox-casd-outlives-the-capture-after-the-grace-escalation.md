# UX-2431: the build's buildbox-casd outlives the capture after the grace escalation

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 235 (lane F), the breaker's signal pass on UX-2354, 2026-12-20 (`/tmp/claude-0/brk235m-s/res-h2.txt`, uncommitted) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_the_kill_step_leaves_no_process_of_the_build.py`

## Motivation

When bst does not stop within the SIGINT grace, `shutdown_build_group` SIGKILLs bst's process group. buildbox-casd
calls `setpgrp` (casdprocessmanager.py 153), so it is in bst's session and not its group, and it survives the capture:

```text
tag=h2 sig=INT delay=3.5 rc=130 wall=63.8
leftover: 28180 .../buildbox/buildbox-casd --bind=unix:/tmp/buildstreamqam1a1_f/cas/casserver-....sock ... cache-h2/buildstream
```

`ShowBeside.kill` already sweeps its own show's session with `session_pids` (UX-2354 v4 item 2); the build has none.

## Decomposition

surfaces: `tools/bst_run_wrapped.py` (`shutdown_build_group`), `tools/bst_show_beside.py` (`session_pids`)
input classes: bst stops within the grace; bst SIGKILLed at the grace; the keeper's kill step
guards: a fake bst whose setpgrp'd child ignores SIGINT is gone after the capture returns

## Decision

UX-1931's Decision (round 241) carries this row; its Guard names this row's cells.

## Required Fix

After the build's group is SIGKILLed and before it is reaped, SIGKILL every pid in its session, as `ShowBeside.kill`
does.

## Out of Scope

A casd bst itself leaves behind on a clean exit.

## Acceptance Test

A guard with a fake `bst` whose setpgrp'd child ignores SIGINT, run under a 1 s grace: no pid of the build's session is
alive after `shutdown_build_group` returns; dropping the sweep reddens it (container).

## Outcome (round 241, 2026-12-22)

**Premise:** held; UX-1931 carries the change and its readings.

### The gap, measured

```text
base, a bst that ignores all three, SIGINT at 0, 1.5 and 3 s: exit 130 at 3.0 s, bst and its casd left
```

### After

```text
the same: exit 130 at 3.1 s, none left; `shutdown_build_group` called directly, no owner: casd gone in both cells
```

Cells: `test_the_builds_casd_goes_with_a_library_callers_escalation` (bst ends at SIGTERM, bst ends at SIGKILL),
`test_three_ctrl_c_end_a_build_that_ignores_them` (direct, dash, `timeout -k 1`). The session is also swept when SIGTERM,
not only SIGKILL, ended bst: the casd ignores both.

### Mutations verified red and reverted (2)

The kill step removed: `...escalation[ends at SIGKILL]` and the main-thread cell. No session end after SIGTERM:
`...escalation[ends at SIGTERM]`.
