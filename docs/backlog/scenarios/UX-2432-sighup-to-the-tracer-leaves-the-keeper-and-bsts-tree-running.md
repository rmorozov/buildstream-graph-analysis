# UX-2432: SIGHUP to the tracer leaves the keeper and bst's tree running

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 235 (lane F), the breaker's signal pass on UX-2354, 2026-12-20 (`/tmp/claude-0/brk235m-s/out-hup7.txt`, uncommitted) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

`run` turns SIGTERM into the Ctrl-C unwind (`bst_native_build_tracer.py` ~404) and a modelled capture does the same for
HUP and QUIT (`_model_signals`, UX-2273). An ordinary capture keeps SIGHUP's default, so a closed terminal kills the
tracer outright: no `finally` runs, and the keeper and bst's tree run on with no one to read them.

## Decomposition

surfaces: `tools/bst_native_build_tracer.py` (the SIGTERM handler, `_model_signals`)
input classes: HUP inherited ignored (nohup), HUP default, HUP during the show
guards: a HUP to a capture unwinds as TERM does, and an inherited SIG_IGN is kept

## Decision

UX-1931's Decision (round 241) carries this row; its Guard names this row's cells.

## Required Fix

Treat HUP like TERM in an ordinary capture, unless it was inherited ignored.

## Out of Scope

QUIT, and a modelled capture's existing handlers.

## Acceptance Test

A capture of a fake `bst` sent SIGHUP returns 129 with its keeper and fake bst gone and its scratch removed; under
`nohup` the HUP is ignored. Dropping the handler reddens the first (container).
