# UX-2431: the build's buildbox-casd outlives the capture after the grace escalation

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 235 (lane F), the breaker's signal pass on UX-2354, 2026-12-20 (`/tmp/claude-0/brk235m-s/res-h2.txt`, uncommitted) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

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
