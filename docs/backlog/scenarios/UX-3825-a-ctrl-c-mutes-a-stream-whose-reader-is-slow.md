# UX-3825: a Ctrl-C mutes a stream whose reader is only slow

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 328's breaker, `tools/stdio_sink.py` | **Serves:** a person who stops a capture piped to a slow reader | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

A reader takes 4 KiB every 10 ms, a 4 MB write is under way, and an interrupt comes after 0.25 to 0.35 s: 19 of 20 runs end cut and muted while the
reader still reads, on main and after `UX-3330`. One `poll(0)` on a pipe that is full for a moment reads as a stuck reader.

## Decomposition

surfaces: `tools/stdio_sink.py` `Quiet._write`
inputs: a reader that is slow, stuck, gone; one interrupt and two; stopping or not
track: judgement: how long is stuck

## Required Fix

A reader is stuck when it took nothing for a stated time, not at one look.

## Out of Scope

A reader that is stuck, which must still not hold the stop.

## Acceptance Test

The case above keeps the stream; a reader that reads nothing is muted within the bound.
