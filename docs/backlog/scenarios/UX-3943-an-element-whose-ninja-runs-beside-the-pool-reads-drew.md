# UX-3943: an element whose ninja runs beside the pool reads "drew"

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 334, reading the capture of run 52081362811 | **Serves:** R4, R5 | **Topic:** analysis | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** none — open, no guard named yet

## Motivation

`components/ninja.bst` builds itself with `./ninja.bootstrap` (`configure.py --bootstrap`). No wrapper and no counter knows a ninja of that name, so it runs at its own width: 12 processes at once over `max-jobs` 4.
The pool table says `yes`, `12/4`, `drew`, with no slots beside it: a peak over `max-jobs` reads as slots drawn. They were not: what the named clients held (7,854 slot-s) is all that was out of the pool (7,856) in a build
where this element ran for 99 s. All five freedesktop-sdk captures of `a5eb956a` say the same.

## Decomposition

surfaces: `bga/correlate.py` (`jobserver_verdict`); `tools/jobserver/client/jsgate.c` (the name test)
inputs: a wide element with no client in a capture that counts them; the same beside a cargo or rustc that keeps no count; an old capture; a ninja under another name
track: judgement: when the slots that no one named are too few to be this element's, and whether a ninja by another name can join

## Required Fix

Where the ledger accounts for every slot that was out, an element with no client that ran wider than `max-jobs` reads "outside the pool". Where some slots are unnamed, its verdict is not known.

## Out of Scope

The width of such a tool: that is the element's to set.

## Acceptance Test

The capture above reads "outside the pool" for `components/ninja.bst` and keeps its other 12 `drew`. An element whose cargo held unnamed slots does not read "outside the pool". Mutation: the peak alone decides (red).
