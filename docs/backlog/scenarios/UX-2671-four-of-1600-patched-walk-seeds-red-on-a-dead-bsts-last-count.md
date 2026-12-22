# UX-2671: four of 1600 patched walk seeds red on a dead bst's last count

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** UX-2670's sweep (round 250), 2026-12-22 | **Serves:** R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

The committed walk runs 20 seeds. On main `64df99f03`, `walk(..., scheduler=True)` over seeds 0-1599 reds four:

```text
372            a controller final row names 0 of a 3 shortfall
425, 446, ...  final row reads unseen 6, its rowless loss X + W is 5      (4 red of 800; 0 red of seeds 800-1599)
```

Either the `final` row miscounts a tree that did not end clean, or the harness's own count of the loss is off by one.
Nothing has been read past the message.

## Decomposition

surfaces: `tools/jobserver/controller.py` (`_unseen`, `_write_final`), `tests/jobserver_harness.py`
guards: the walk at the named seeds
gap: which of the two counts is wrong
track: one, systems

## Required Fix

Say which side is wrong for each seed, and fix that side.

**Invariant:** `unseen` in a `final` row equals the tokens lost with no row, for every death the walk makes.

## Out of Scope

The scheduler's floor (`UX-2670`): the same seeds red with and without it.

## Acceptance Test

`sweep` over seeds 0-1599 reads 0 red, and the four seeds join the committed walk; mutation: undo the fix and one of
them reds (container).
