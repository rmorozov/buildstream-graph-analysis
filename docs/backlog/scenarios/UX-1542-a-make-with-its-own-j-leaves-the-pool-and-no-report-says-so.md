# UX-1542: a make with its own -j leaves the pool and no report says so

**Priority:** High | **Status:** 🔴 Not Started | **Depends on:** `UX-843` | **Found by:** Ruslan's field reports, 2026-12-02 (the round-183 thread) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — not started; the Acceptance Test names the guard to write

## Motivation

`UX-843` scrubs the `-jN` BuildStream composes (`MAKEFLAGS`, `JOBS`), but a build command that spells its own width
(`sh -c -e "make -j8"`, `$(MAKE) -j8` in a recipe, `MAKEFLAGS += -j8` in a Makefile) is inside the script, where
`bwrap_shim` never looks. make then finds our `--jobserver-auth` and its own `-j8`, prints
`warning: -j8 forced in submake: resetting jobserver mode`, drops the auth and runs a private pool of 8 while the
sandbox holds one pool token. Ruslan has seen it in field reports. Today nothing says so: no file under `tools/`,
`bga/` or `tests/` matches `resetting`, and `docs/design/continuous-build-improvement.md` lists recursive make as
unexamined.

## Decomposition

surfaces: `tools/native_trace/hook.c` START line; the Plane 2 reader in `tools/bst_native_build_tracer.py`; a finding
in `bga/findings.py`; the jobserver summary in the report
guards: a capture of an element whose script runs `make -j8` names the element, the make, its width and the pool it
left
gap: a build command or Makefile that sets its own width under an injected auth
track: judgement (the signal is a decision: argv or auth)

## Required Fix

Read the escape from the auth, not from argv: argv misses `MAKEFLAGS += -jN` and any tool that starts its own pool.
The hook's START line gains one field, the `--jobserver-auth` its process inherited in `MAKEFLAGS` (absent when
none, no other environment). A process whose auth differs from its sandbox's injected one, or a make whose `cmd=`
carries `-jN` (N > 1) beside an inherited auth, is a **pool escape**. The report names, per element: the escaping
process, its width (`-jN` when argv has it, else "unknown"), its parent, and the descendants that ran under the
foreign auth with their CPU seconds. `bga analyze` emits one finding per element.

Measure the warning's wording on both pinned makes (4.2.1, 4.4.1) and record it; the finding does not read stderr.

## Out of Scope

Keeping the make in the pool (`UX-1543`); ninja's own `-j` (its wrapper already caps, `UX-1480..1487`).

## Acceptance Test

An example element whose build command is `sh -c -e "make -j8"` and one whose Makefile says `MAKEFLAGS += -j4`,
captured under `--jobserver auto`: the report names both elements as pool escapes with widths 8 and unknown; a plain
`make` element is not named. Mutations: compare argv only (the Makefile case goes unreported, red); drop the auth
field from the START line (red).

## Outcome
