# UX-3751: repeated and related Lows are not grouped, and a repeat is promoted only to a Low

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the owner, on the same triage; the triage of proposals never filed, 2026-12-26 (Ruslan's choice; round 324) | **Serves:** whoever plans a round | **Topic:** guards | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_breaker_low_is_one_line_until_seen_twice.py`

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

## Decision

A group is a part of the tool and an effect on the user, not a path and a class. The part is read from the line's path; the effect is one word of eleven
(`dev_lows.py --effects`), written on the line. The tool is `tools/dev_lows.py`; `dev_breaker_due.py --lows` is gone.

The bar: **High** where an ordinary build with common tools can meet it and it stops, hangs, leaves the pool, loses data or gives a wrong answer. **Medium** where a
user can meet it and it was seen twice or shares a cause. **Low** where it was seen once, or no user meets it (`ours`). A priority that the owner set stands.

A row carries its groups in its header, so a new line of a group with an open row needs no edit of that row. A line ends in `docs/backlog/low-ends/round-N.md`,
a file for each round that ends any: its round document does not change and lanes share no file. Closing a row ends no line by itself; what it did not end comes
back as a group with no row, and `--check` reds. Rounds before 330 and rows before `UX-3840` may lack the effect, since lanes were open when it came in.

Refused: keys of the lines typed into each row (an edit for each new line), and a fourth ledger.

## Required Fix

1. A Low line names its effect on the user from a short closed list, such as a stopped build, a hang, a wrong figure, a wrong element, lost or mixed files, slowness, a message. The 182 lines get theirs once.
2. One command lists what waits of all three kinds, grouped by part of the tool and effect, largest group first. The weekly retro reads that and not the documents.
3. A group that repeats or is related becomes one row for its common cause, Medium at least; High where an ordinary build can meet it and it breaks the build or gives a wrong answer. The bar is in the Decision.
4. A Low ends as part of such a row, as fixed, or as dropped with a reason, never by age alone.

## Out of Scope

Moving the Low lines into one file: lanes would collide on it again (`UX-2413`). Giving a Low the ledger's three-sweep limit: `UX-2414` rejected it, as it drops a fault nobody saw twice.

## Acceptance Test

The command lists the open line of round 174 and the Lows with no end, in one screen of groups; the lines of `UX-3752` are one group; a repeated group with only a Low row reds the check; a Low marked dropped leaves the list and its round document is unchanged.

## Outcome (round 325, 2026-12-26) — 🟢 Done

**Premise:** held. The gap on `e9256cf33` and the close:

```text
                                         before     after
Low lines with an effect                      0       182
lines ended                                   0        42   (21 fixed by a row that was closed already, 21 dropped with a reason)
open rows                                   226       111
open Low rows                               134        17
repeated groups with only a Low row          28         0
```

`python3 tools/dev_lows.py` prints 159 waiting Lows in 57 groups on 51 lines, the ledger's open line of round 174 among them. The nine lines of `UX-3752` are in one
group, `tracer mixed-files`, with the two leftovers of the same extraction.

The rows filed before 2026-12-13 were read again first: 117 of 122, five being held by another thread. 21 no longer happen and are closed with their
reading; 113 rows, old and new, are joined into twenty new rows or four old ones. The table is in `docs/audits/round-325.md`.

### Mutations verified red and reverted (13)

| mutation | failed |
|---|---|
| a class groups, not the effect | 7 |
| a Low row carries a repeat; `ours` needs a row above Low | 2; 2 |
| an ended line still waits; a closed row carries | 2; 1 |
| a drop with no reason; an end of no line; a fix by no row | 2; 1; 1 |
| an effect may be missing; a Low row without a group | 1; 1 |
| a breaker's first sighting is a row | 1 |
| two sightings are not enough | 3 |
| the ledger is left out | 1 |

### Deviation from the Required Fix

The ideas of `parked.md` are one count at the end of the list, not groups: they have no effect on a user yet. A joined row's own file is closed as joined, so its
case is read there and not copied.
