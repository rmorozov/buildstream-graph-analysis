# UX-3751: repeated and related Lows are not grouped, and a repeat is promoted only to a Low

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the owner, on the same triage; the triage of proposals never filed, 2026-12-26 (Ruslan's choice; round 324) | **Serves:** whoever plans a round | **Topic:** guards | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open, no guard named yet

## Motivation

A small finding waits in one of three places: `docs/backlog/bookkeeping.md` (a drift, `UX-998`), a `- low ·` line in a round document (a breaker's Low, `UX-2414`)
and `docs/backlog/parked.md` (an idea). Nothing lists them together. On `415f9cee5` the ledger's newest line is from round 174, 2026-10-12, and is still open.

The owner, 2026-12-26: triage of the Lows must be cheap, and Lows that repeat or are related should become a Medium or a High. Neither holds, on `415f9cee5`:

```text
Low lines                                  182, in 43 round documents
groups by the key, path and class           91
groups seen in two or more rounds           29, each with a row
of those, with a row above Low               1  (UX-3294)
```

So a repeat becomes a Low row, and `--open` parks Low rows out of the overview. The key also groups badly: `hook.c · capacity` holds seven faults with little in common, while
files left or mixed after a capture that did not finish (`UX-3752`) are one fault under four classes.

## Decomposition

surfaces: `tools/dev_breaker_due.py` `low_sightings`, `tools/_close_task_checks.py` `low_problems`, `tools/dev_bookkeeping.py`, the breaker's line shape, the retro skill
inputs: lines of one effect under several classes; unlike faults under one class; an open, a resolved and a promoted line; two lanes that each add a line
track: judgement: the closed list of effects, the bar for each priority, and where a Low's end is written

## Required Fix

1. A Low line names its effect on the user from a short closed list, such as a stopped build, a hang, a wrong figure, a wrong element, lost or mixed files, slowness, a message. The 182 lines get theirs once.
2. One command lists what waits of all three kinds, grouped by part of the tool and effect, largest group first. The weekly retro reads that and not the documents.
3. A group that repeats or is related becomes one row for its common cause, Medium at least; High where an ordinary build can meet it and it breaks the build or gives a wrong answer. The bar is in the Decision.
4. A Low ends as part of such a row, as fixed, or as dropped with a reason, never by age alone.

## Out of Scope

Moving the Low lines into one file: lanes would collide on it again (`UX-2413`). Giving a Low the ledger's three-sweep limit: `UX-2414` rejected it, as it drops a fault nobody saw twice.

## Acceptance Test

The command lists the open line of round 174 and the Lows with no end, in one screen of groups; the lines of `UX-3752` are one group; a repeated group with only a Low row reds the check; a Low marked dropped leaves the list and its round document is unchanged.
