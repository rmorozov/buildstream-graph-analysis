# UX-3943: an element whose ninja runs beside the pool reads "drew"

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** round 334, reading the capture of run 52081362811 | **Serves:** R4, R5 | **Topic:** analysis | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_tool_beside_the_pool_is_told_from_one_that_drew.py`

**Raises:** `bga/correlate.py`, `bga/disclosure.py`, `tools/jobserver/slots.py`

## Motivation

`components/ninja.bst` builds itself with `./ninja.bootstrap` (`configure.py --bootstrap`). No wrapper and no counter knows a ninja of that name, so it runs at its own width: 12 processes at once over `max-jobs` 4.
The pool table says `yes`, `12/4`, `drew`, with no slots beside it: a peak over `max-jobs` reads as slots drawn. They were not: what the named clients held (7,854 slot-s) is all that was out of the pool (7,856) in a build
where this element ran for 99 s. All five freedesktop-sdk captures of `a5eb956a` say the same.

## Decomposition

surfaces: `bga/correlate.py` (`jobserver_verdict`); `tools/jobserver/client/jsgate.c` (the name test)
inputs: a wide element with no client in a capture that counts them; the same beside a cargo or rustc that keeps no count; an old capture; a ninja under another name
track: judgement: when the slots that no one named are too few to be this element's, and whether a ninja by another name can join

## Decision

```text
Route:     a wide element with no client that held a slot drew only if the slots no one
           named could have been its own: its CPU past one core must fit in `held - named` plus the ceiling for each gap and what the ticks can miss. It
           does not fit: "outside the pool". It could: no verdict, a killed client's element too. A capture in which nothing counted
           itself, an older one or one with no gate, keeps "drew" where the slots do not rule it out
Rejected:  the peak alone: that is the row. The unnamed sum alone: it is never exactly nought, so every element would be unknown
           a ninja by another name counted too: `ninja.bootstrap` is ninja's own half-built self; its width is the element's
Files:     bga/correlate.py
           bga/schemas.py
           docs/guides/json-contracts.md
           tests/fixtures/ninja_beside_the_pool/report.json (new)
           tests/unit/test_a_tool_beside_the_pool_is_told_from_one_that_drew.py (new)
           tests/unit/test_the_slots_an_element_held_are_named.py
Size:      about 50 lines, 150 of tests
Guard:     the new file: the capture of run 52081362811, cut down; an unread client; a capture with no counter
Mutation:  the peak alone decides; the margin of a tick left out
Class:     product
Question:  the merge is the owner's: a verdict of the pool table changes
```

## Required Fix

Where the ledger accounts for every slot that was out, an element with no client that ran wider than `max-jobs` reads "outside the pool". Where some slots are unnamed, its verdict is not known.

## Out of Scope

The width of such a tool: that is the element's to set.

## Acceptance Test

The capture above reads "outside the pool" for `components/ninja.bst` and keeps its other 12 `drew`. An element whose cargo held unnamed slots does not read "outside the pool". Mutation: the peak alone decides (red).

## Outcome (round 341, 2026-12-27) — 🟢 Done

```text
$ python3 -m pytest -q -p no:xdist tests/unit/test_a_tool_beside_the_pool_is_told_from_one_that_drew.py
20 passed in 1.37s
$ # mutation: the peak alone decides
(at 14 tests) 11 failed, 3 passed in 0.99s
```

**The gap, measured.** Run 52081362811 on main: `components/ninja.bst yes 12/4 drew`, no slots beside it.

**The close, measured.** The same capture, its slots counted again from its own ledger so that `gap_us` is there: `components/ninja.bst` `outside the pool`, 12 `drew`, 10 `offered, not drawn`. It used 128.4 s of CPU
in 99.4 s, 29.0 s more than one core gives; 7,855.97 slot-s were out, 7,853.60 are named, which leaves 2.37. The report as that run wrote it lacks `gap_us` and reads `null`.
Run 51992599427, from before clients were counted, reads as before: 12 `drew`.

What supports it: strike the row of any of the 12 counted elements, as if its tool kept no count, and the slots then unnamed cover its CPU; a test does that for each.

| mutation | reds |
|---|---|
| the peak alone decides | 11 of 14 |
| no gap and no second allowed for | 2 of 14 |
| any wide element with no client is outside | 8 of 14 |
| an older capture reads `null`, not `drew` | 2 of 14 |
| only where something counted itself | 1 of 14 |

**The verifiers' findings.** The element built alone, the others cached, still read `drew`: nothing counted itself there. The rule no longer asks for that. An element whose client was killed read `drew` at a wide
peak where the documents said `null`; it reads `null`.

**Codex's finding (PR 581), true and repaired.** What was out of the pool is sampled, so a cargo's short jobs may lie between the ticks; one second at the ceiling did not cover that. A capture now says how far apart its ticks
were (`idle.tick_us`) and one deviation of the count they make (`idle.held_error_us`), both additive. The rule allows three deviations of what such ticks can miss, `sqrt(tick * ceiling * CPU beyond one core + held_error^2)`,
in place of the second. On the run above: ticks 0.283 s apart, an error of 2.5 slot-s, 18.8 allowed, so 21.2 against 29.0, still outside. A capture without the two keys reads `null`.
An attack on the first repair, which kept the second, found 12 of 200 simulated cargos called outside beside 2,630 short jobs of a neighbour (72 of 200 before it); the capture's own error in place of the second makes it 0 of 200.
Where the ticks stop or slow under one element alone the rule can still err: UX-4080. Declined: Codex's example, 40 jobs in a row that each fall between two ticks, needs a tool in step with the controller's clock; no count from ticks can exclude that, and the contract says "as far as the pool's samples tell".

| mutation of the repair | reds |
|---|---|
| no deviations allowed for | 4 of 20 |
| the count's own error left out | 2 of 20 |
| only the count's own error | 2 of 20 |
| `tick_us` the plain mean of the ticks | 1 of 62 (`test_the_slots_an_element_held_are_named.py`) |

**What a comparison says.** `bga compare` never reads the pool's verdicts, so an old capture beside a new one compares as before. Two `bga analyze` reports side by side can show `drew` and `outside the pool`
for one build.

**Deviation from the Required Fix.** "Accounts for every slot" is read as "leaves too few unnamed for this element's CPU": the ledger's sums never agree to the last microsecond. A ninja by another name still joins no
pool: its width is the element's. The verdict changes, so the merge is the owner's.
