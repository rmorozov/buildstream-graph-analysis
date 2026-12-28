# UX-2064: a gated sub-make warns that its -j resets the jobserver where plain make is silent

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** UX-2059 | **Found by:** round 219 breaker build pass 7 on 7938cc2a0, 2026-12-13 (/tmp/claude-0/b3.zdzi/runfull.py, runpipe.py); pre-existing on 2b044134f and 8ac247273 | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — not started

## Motivation

Outer `make -j8 -Orecurse` with two `+make -f in.mk -j8` lines, pool 4, stdout and stderr on `/dev/full`: gated
4.2.1, 4.3 and 4.4.1 end rc 1 (`make: write error: stdout`), 12 of 12 cells; plain make ends rc 0, 12 of 12. With
stdout a pipe whose reader closed, gated 4.3 ends rc -13 and plain rc 0. Only the gated make prints
`make: warning: -j8 forced in submake: resetting jobserver mode.` (3 times); plain prints nothing. Tokens hold
(vault 3/3, peak 4). J3': no build fails that plain make completes.

2026-12-23, since `UX-2758`: 54 cells (three makes; no `-O`, `-Orecurse`, `-Otarget`; both ends `/dev/full` or open; wrapped or not)
end with plain make's status and print its count of this line, vault 3 of 3. Plain make itself does not end 0 there, so the
Acceptance Test needs a new wording before this closes.

## Decomposition

surfaces: what the gate or wrapper hands a sub-make with its own `-jN` (MAKEFLAGS, argv), make's warning path
input classes: make 4.2.1, 4.3, 4.4.1; stdout/stderr writable, `/dev/full`, closed-reader pipe; `-O` modes
guards: the probe topology with stdout on `/dev/full`, gated against plain, gate verified loaded
track: judgement - keep J5' (explicit -jN kept) without a diagnostic plain make does not print

## Required Fix

A gated sub-make that keeps its own `-jN` writes nothing to stdout or stderr that plain make would not, so a build
whose output cannot be written ends as plain make does.

## Out of Scope

- Plain make's own write errors: declined, the build is make's to fail.

## Acceptance Test

The probe topology with stdout and stderr on `/dev/full` ends rc 0 gated, as plain, on 4.2.1, 4.3 and 4.4.1, with
the vault back to its seed and peak 4.
