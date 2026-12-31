# UX-4465: `bga analyze` prints one line of 11,451 characters when hundreds of elements were asked for

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** `UX-4460`'s build of 389 freedesktop-sdk elements, 2026-12-30 | **Serves:** R1, R2 | **Topic:** analysis | **Area:** bga | **Shape:** judgement | **Reading:** container

**Lows:** `report` · message

**Guard:** `tests/unit/test_cache_effectiveness.py`

**Raises:** `bga/findings.py`: the cut and its constant.

## Motivation

The third finding of a report about 389 elements buries the ones below it:

```text
$ awk 'length>1500{print FNR": "length}' the-rest/analyze.txt
29: 11451        "-> for components/_private/apparmor-base.bst, components/_private/bpf.bst, ... own closure it is"
276: 11157       the command to run the build again
```

The second is a command to copy and must hold them all.

## Decomposition

surfaces: the `cache-hit-ratio` finding in `bga/findings.py`
inputs: one target; three; hundreds

## Decision

```text
Route:     up to three targets are named as before; of more, three are named and all are counted
Rejected:  the count alone: a reader could not tell which build this is
```

## Required Fix

The line names a few targets and counts the rest, as the other lists of elements do.

## Out of Scope

The command of line 276. Declined: it is pasted, because a cut one would build something else.

## Acceptance Test

A run with 389 targets has a line under 400 characters and says 389. Mutation: the cut taken out.

## Outcome (round 367, 2026-12-30)

**The gap and the close**, on the same capture:

```text
$ bga analyze the-rest/snapshot/run | awk 'length>1500{print FNR": "length}'
before  29: 11451
after   (none; line 29 has 222 characters)
        -> for the 389 elements asked for (components/_private/apparmor-base.bst, components/_private/bpf.bst,
           components/_private/buildsystem-cmake.bst and 386 more) and what they need, it is 14.9% (68 of 457 elements cached)
```

**Mutation:** the cut taken out, 1 failed of 23.

**Deviation:** none.
