# UX-2671: four of 1600 patched walk seeds red on a dead bst's last count

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** UX-2670's sweep (round 250), 2026-12-22 | **Serves:** R5 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_a_killed_trees_unseen_loss_reads_null.py`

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

## Decision

```text
Route:     The harness is wrong in all four, and in the two seeds red on main today (1089, 1630); the product's counts hold.
           Three (and both of today's): a ledger cut while bst is alive erases the acquire row of a token it still holds,
           and it then dies. No row names that token, so it is in `unseen`; the harness counted only the tokens of a bst
           already dead at the cut. It now counts what the ledger's present rows do not name.
           Seed 511: bst dies, is reaped between the audit's kill and its stat, and another process, dead too, has its pid
           by the second kill. The audit says "cannot tell" for one look; the harness called that judged alive. A kill
           asked again after the stat has gone that meets another process is no longer held against it; one that meets the same zombie still is.
Rejected:  one more red seed in the committed walk alone: any draw added to the walk moves it.
Files:     tests/jobserver_harness.py tests/unit/test_a_killed_trees_unseen_loss_reads_null.py
Guard:     scripted cells for both, and seeds 1089 and 1630 in the walk
Mutation:  the oracle counts a bst dead at the cut alone; the second kill is counted, or always dropped
Class:     product (R5)
Invariant: `unseen` in a `final` row equals the tokens lost with no row, for every death the walk makes.
Proof:     1. "Which side is wrong?" the token's own history: taken, its row landed, the row cut, bst dead with it held.
Modes:     the patched walk
Question:  none
Model:     sonnet high
```

### Reproduce

```text
main 64df99f03, scheduler=True, seeds 0-1599     4 red (372, 425, 446, 511); with this harness 0
main c8243efc6, the same seeds                   1 red (1089), 1630 past them; with this harness 0 of 0-2799
```

## Attacks

Round 261. High: the new count took the name of another method, and every broker surplus in the plain walk failed: 170 of
1600 seeds red without `scheduler`; renamed, 0 of 3000. Low: a second kill dropped the zombie without asking whether the pid
had changed hands: with a product that never finds a stat, 23 of 200 seeds red against 100; it asks now.

## Required Fix

Say which side is wrong for each seed, and fix that side.

**Invariant:** `unseen` in a `final` row equals the tokens lost with no row, for every death the walk makes.

## Out of Scope

The scheduler's floor (`UX-2670`): the same seeds red with and without it.

## Acceptance Test

`sweep` over seeds 0-1599 reads 0 red, and the four seeds join the committed walk; mutation: undo the fix and one of
them reds (container).

## Outcome (round 261, 2026-12-23) — 🟢 Done

**Premise:** held; the harness is wrong in every seed, the product in none.

### The gap and the close, measured

```text
scheduler walk                                   before                    here
main 64df99f03, seeds 0-1599                     4 red (372 425 446 511)   0
main c8243efc6, seeds 0-1699                     2 red (1089 1630)         0; 0 of 0-2999
plain walk (a broker), seeds 0-2999              0 of 0-799                0
```

`unseen` was right each time: a cut had taken the acquire row of a token `bst` held while alive. Seed 511 is a reused pid.

### Mutations verified red and reverted

Each red on its scripted cell: only a bst dead at the cut counted; the rows still there not read; the second kill counted;
the second kill always dropped.

### Deviation from the Required Fix

The four seeds do not join the walk: the harness's draws moved since `64df99f03`, and none is red on today's main. 1089 and
1630, red there, join it, beside a scripted cell for each cause. Seed 3471 of the wider sweep is `UX-2612`.
