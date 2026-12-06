# UX-1930: a pilot has no preflight for the project it will build, only for the pool it is in

**Priority:** High | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the jobserver readiness overview of 2026-12-06 (`/mnt/project-files/backlog-overview-2026-12-06/backlog-overview-jobserver-readiness.md`, pilot step 3) | **Serves:** R4, R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — not started; the Acceptance Test names the guard to write

## Motivation

The first real-project pilot of `--jobserver auto` has a half-hour manual preflight: one make per make
element's sandbox and no older make by absolute path (`UX-1856`'s residual: a make before 4.4 stops on
`fifo:` with rc 2), recipes that write `MAKEFLAGS=`, `GNUMAKEFLAGS`, `--eval` or their own `make -jN`
(the escape rows 1843..1849, 1710/1711, and `UX-1797`), a width past the relay's cap (`UX-1850`), `ulimit -n`
under `--plan` (`UX-1464`), about 3x the baseline's peak memory free, and the CPUs the job may use
(`UX-1662`). `bga jobserver doctor` (`UX-1516`) answers a different question: whether a pool already
inherited reaches a tool. Nothing reads the project before the first capture, so each item is a grep by hand.

## Decomposition

surfaces: `bga/cli.py` (a subcommand or a mode of `jobserver doctor`), a reader of the project's elements and sandboxes
guards: one fixture project per finding; a clean project; a host check per resource
gap: the preflight is a list in a document
track: judgement — what it reads (the `.bst` text, `bst show`, the staged sandbox) and what each finding says

## Required Fix

One command, run before the first capture, reads the project and the host and names each pilot hazard with
the row that owns it and the workaround (`--jobserver-auth fd`, `--jobserver-auth-override`, `--jobserver-capacity`),
or says the project is clear. It takes no token and starts no build.

## Out of Scope

Fixing the hazards it names; a project whose commands are generated at build time.

## Acceptance Test

A fixture project with one element per hazard: each named once with its row; a clean fixture: clear, rc 0.
Mutation: drop one detector (red).
