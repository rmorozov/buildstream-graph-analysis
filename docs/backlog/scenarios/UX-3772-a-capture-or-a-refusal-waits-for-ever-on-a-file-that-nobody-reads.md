# UX-3772: a capture or a refusal waits for ever on a file that nobody reads

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 325, joining Lows of one cause by the owner's rule of 2026-12-26 (`UX-3751`) | **Serves:** R1, R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Lows:** `tracer` · hangs, `capture` · hangs, `report` · hangs

**Guard:** none — open, no guard named yet

## Motivation

`UX-3230` bounded the wait on a full stderr. The same wait is left at the samples file, at a FIFO with no reader, at a wrapper's own stderr and in `bga/refusal.py`. Each needs an output that somebody opened and stopped reading, such as a stopped `less`.

The lines that wait with it: `dev_lows.py --group tracer hangs`, `dev_lows.py --group capture hangs`, `dev_lows.py --group report hangs`.

## Decomposition

surfaces: the samples and report writers in `tools/bst_native_build_tracer.py`, `tools/stdio_sink.py`, `bga/refusal.py`
inputs: each joined row's case and each line of the group
track: judgement: one cause, so one design first; a case that turns out to have another cause leaves the row

## Required Fix

One bounded write for every output that a user may name, and a Ctrl-C ends it.

## Out of Scope

A case that only a contrived program meets: it ends as dropped with that reason (`dev_lows.py --end`).

## Acceptance Test

Each case of the group ends within the stated bound and says which output was cut. Mutation: a blocking open.
