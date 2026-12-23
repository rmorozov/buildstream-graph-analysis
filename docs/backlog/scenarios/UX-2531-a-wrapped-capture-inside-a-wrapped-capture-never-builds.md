# UX-2531: a wrapped capture inside a wrapped capture never builds

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 241's breaker on UX-1931, 2026-12-22 (`nest.py TREE wrap none`, `lp.py`; `8708e2a9f` does the same) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

`bga capture run -- wrapper.sh`, where `wrapper.sh` itself runs `bga capture run -- sh -c '... bst build x.bst'`, never
builds and spins with no signal and no message. The inner shim's `find_real_bst` leaves out its own directory alone, so
it finds the outer shim; that one reads the inner `BGA_BST_SHIM_DIR`, finds itself and execs itself for ever: no build
within 60 s, and one pid had recorded itself 56 times after 8 s. An inner direct `bst build` works.

## Decomposition

surfaces: `tools/bst_run_wrapped.py` (`find_real_bst`, `shim_main`, the shim's environment)
input classes: wrapped in wrapped; direct in wrapped; three deep; two shims' directories in either PATH order
guards: a wrapped capture in a wrapped one builds once, and each log says what it captured

## Required Fix

A shim never takes another capture's shim for the real `bst`, and never execs itself.

## Out of Scope

What the two captures' numbers mean beside each other.

## Acceptance Test

A wrapped capture of a script that runs a wrapped capture of a fake `bst` ends 0 with one build, within 20 s. Leaving
out only the shim's own directory reddens it (container).
