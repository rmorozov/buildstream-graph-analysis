# UX-1944: the doctor reads `--max-jobs 64` but not `--max-jobs=64`

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the steward's brk402 finding 5 on PR #402 head c388a190 (`/mnt/project-files/steward-breaker-2026-12-04/brk402/REPORT.md`, `h.py`); new in round 209 | **Serves:** R1 | **Topic:** capture | **Area:** tools | **Shape:** bounded | **Reading:** container

**Guard:** none — not started; the Acceptance Test names the guard to write

## Motivation

`_max_jobs` in the preflight looks for the word `--max-jobs` and takes the next one. `-- bst --max-jobs=64 build
a.bst` on 4 CPUs reads "at max-jobs 4 (the default, host CPUs ...)" and gives no `jobserver-cpus` warn; `--max-jobs 64`
gives it (1/1 each, `preflight()` with a stubbed show). Click accepts both spellings.

## Decomposition

surfaces: `_max_jobs` in `tools/jobserver_preflight.py`
guards: the preflight's summary under both spellings
gap: one spelling of one option
track: bounded

## Required Fix

In `tools/jobserver_preflight.py`, `_max_jobs` reads `--max-jobs=N` as it reads `--max-jobs N`.

## Out of Scope

other bst options' `=` spellings.

## Acceptance Test

`--max-jobs=64` on 4 CPUs: the summary reads max-jobs 64 (the capture's) and `jobserver-cpus` warns. Mutation: the `=` split removed (red).
