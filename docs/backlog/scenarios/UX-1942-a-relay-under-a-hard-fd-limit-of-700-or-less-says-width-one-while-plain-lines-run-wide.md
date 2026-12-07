# UX-1942: a relay under a hard fd limit of 700 or less says plain lines run at width 1 while they run wide, and the doctor reads ready

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the steward's brk402 finding 3 on PR #402 head c388a190 (`/mnt/project-files/steward-breaker-2026-12-04/brk402/REPORT.md`, `h.py`); new in round 209 | **Serves:** R1 | **Topic:** capture | **Area:** tools | **Shape:** bounded | **Reading:** container

**Guard:** none — not started; the Acceptance Test names the guard to write

## Motivation

UX-1797 offers the sub-pool on fd 700 (`SUBPOOL_FD`). At `ulimit -n 700` the dup fails and the relay prints
`the sub-pool cannot be offered as fifo (Invalid argument): make's plain lines run at width 1`, then the plain lines
run at 8: peak 24 on pool 4 (ulimit 24, 64, 700: 3/3). The escape itself is main's (24 there too); the message is
false. `bga doctor --jobserver` exits 0 there: `jobserver-fds` compares the hard limit with elements + `SPARE_FDS`,
never with fd 700. A soft limit at or under 701 under a high hard limit (soft 512, hard 20000) is silent too.

## Decomposition

surfaces: the relay's fallback message in `tools/jobserver/client/token.c`; `host_checks` in `tools/jobserver_preflight.py`
guards: the relay's stderr under `ulimit -n 700`; the preflight with a stubbed hard and soft limit
gap: a message and a check that read the wrong bound
track: bounded

## Required Fix

In `tools/jobserver/client/token.c`, the fallback message states what plain lines get (the pair's `-2,-2`, or the width they run at); in `tools/jobserver_preflight.py`, `jobserver-fds` warns when the soft or hard limit is at or under 701.

## Out of Scope

the plain-line escape itself (main's, UX-1932's neighbourhood).

## Acceptance Test

`ulimit -n 700`: the relay's line names no width it does not enforce; the preflight at hard 700 and at soft 512 / hard 20000 names `jobserver-fds`. Mutation: the 701 bound removed (red).
