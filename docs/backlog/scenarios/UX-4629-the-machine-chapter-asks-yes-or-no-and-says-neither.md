# UX-4629: the machine's chapter asks yes or no and says neither

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** UX-4624 | **Found by:** the seventh review of the two-plane page, 2026-12-31, chosen by the owner | **Serves:** R4, R5 | **Topic:** viewer | **Area:** bga/viewer | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_the_page_answers_what_to_fix_and_change.py`

## Motivation

*Was the machine used well?* says "overcommitted" four times and how long a core was idle three times, and neither yes nor no.

## Decomposition

surfaces: `CHAPTERS` and `gatherUnder` in `bga/viewer/chapters.js`, `foldFigures` in `bga/viewer/sections.js`, styleguide §3s
inputs: a host sampled and not; idle for a tenth, more, half; overcommitted; pages written to swap; no recommendation; no core ever idle
track: mechanical

## Required Fix

In `bga/viewer/chapters.js` the chapter's sentence starts with yes, mostly or no from the published share of idle cores, the cores over time stand first, and what repeats them is one line.

## Out of Scope

What the envelope and the recommendation say.

## Acceptance Test

`tests/unit/test_the_page_answers_what_to_fix_and_change.py`: the sentence at each bound, the drawing first with its longest wait of a core. Mutation: the bound moved.

## Outcome (round 373, 2026-12-31) — 🟢 Done

How: `python3 -m tools.bga_view RUN --export page.html` on round 372's page and on this change. The build is `fdsdk@798668ba` of round 352, 131
elements built, a copy of which the tree does not carry.

```text
fdsdk@798668ba, px of the chapter, open               before    after
1200                                                   1,247    1,107
```

It read *The host was overcommitted for 91.8% of the sampled build, and a core stood idle for 7.5%*. It reads *Yes: 3.8 of 4 cores were busy on
average, and more builders would only wait for one. Keep 4 builders.* The bounds are this page's own: at most 10% idle is yes, under half is mostly.

| mutation | reddened |
|---|---|
| the bound of a yes at 20% | `test_the_page_answers_what_to_fix_and_change.py`, a yes or a no |
| the bound of a no at 90% | the same |
| pages moved to and from swap go unsaid | the same |
| the drawing stands where it stood | the same, opens on its drawing |
| the figures stand loose | the same |
| the longest wait of a core is lost | the same |

Limits: the page's own half of an export, 208,000 to 213,000 bytes, 212,699 read, for all three tasks of the round.

**Deviation from the Required Fix:** none.
