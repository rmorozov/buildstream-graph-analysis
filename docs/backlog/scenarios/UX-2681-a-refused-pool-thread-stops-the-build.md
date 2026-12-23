# UX-2681: a refused pool thread stops the build before it runs

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 251's breaker (attack 18), 2026-12-22, by reading | **Serves:** R1, R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Low:** `tools/jobserver/controller.py` · capacity

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

With `--jobserver`, `PoolController.start` (its own thread and the audit's), the broker and the admission queue each
call `Thread.start()` unguarded (`tools/jobserver/controller.py`, `broker.py`, `admission.py`). On a host at its thread
limit that raises `RuntimeError: can't start new thread` before the build starts, where the two samplers now print a
line and go on (`UX-2650`). The host samples' header also says `available: true` when its thread never ran.

## Decomposition

surfaces: the three `start` methods above and `tools/jobserver/lifecycle.py`; `HostSampler`'s header
inputs: `Thread.start` raises at each of the four starts
gap: a pool that cannot run is a refusal with a traceback, not a decision

## Required Fix

A pool whose thread cannot start either runs the build without the pool and says so, or refuses in one sentence; and a
host series with no thread is not called available.

## Out of Scope

The samplers' own starts (`UX-2650`).

## Acceptance Test

`Thread.start` patched to raise at each start in turn: the capture ends as the Required Fix says, with no traceback. A
mutation that lets the error out reddens it.
