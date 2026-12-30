# UX-4483: the first screen never says how long the build took

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** UX-4481, UX-4482 | **Found by:** the design review of the two-plane page, 2026-12-30, chosen by the owner | **Serves:** R1, R3, R5 | **Topic:** viewer | **Area:** bga/viewer | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_the_build_is_drawn_over_time.py`

## Motivation

On a build of 1 h 42 min the first screen at 1440 x 900 has the diagnosis, two spans of 27 s and 34 s and three elements. The build's length is not
on it, nor that its four cores had more work than they could run for 92% of the time. A third of its width is empty, and the
page's heading is `run`, the name of every bundle's directory.

## Decomposition

surfaces: `renderDecision` and `actionRow` in `bga/viewer/decision.js`, `stampIdentity` in `bga/viewer/app.js`, `bga/viewer/chapters.js`, `DIAGNOSIS_SENTENCES` in `bga/findings.py`, styleguide §4f and §3i, `PAGE_BUDGET_B`
inputs: chain-bound, scheduler-bound, capacity-bound and undecided; a comparison, none, one refused; no host series; no cache block; no targets
track: mechanical

## Required Fix

`bga/viewer/decision.js` opens with the build's length at a size of its own, what was built and on what, the diagnosis and what the cores did, then the
picture (`UX-4482`). Under it stand the fixes, each saving drawn inside what its element took, and beside them the next steps. The
page is headed `Build of` what was built. `Where the time went` moves to the chapter that asks it.

## Out of Scope

The ranking of the fixes and what each is worth. The wording of the findings.

## Acceptance Test

`tests/unit/test_the_build_is_drawn_over_time.py`: the build's length is the one line at the fifth type size, and a run nobody named is headed by its target. Mutation: a second line at that size.

## Outcome (round 361, 2026-12-30) — 🟢 Done

```text
landed page, px at 1440        before    after
131 elements, 1 h 42 min        8,083    3,748
43 elements, 38.6 min           7,579    3,595
page half of the export       167,630  174,976 B     PAGE_BUDGET_B 170,000 -> 178,000
```

The headroom and the scheduling gap left the panel; the `headline` section holds both, and `floors` the first. The three diagnosis sentences are shorter and lead
with what they mean; each still names the line it fell on (`UX-331`), and the terminal prints the same ones.

| mutation | reddened |
|---|---|
| a second line at the hero size | `test_the_build_s_length_is_the_one_line_at_the_hero_size` |
| the heading stays `run` | `test_a_run_nobody_named_is_headed_by_what_it_built` |
| the fixes back at the fifth row | `test_the_picture_stands_above_the_fixes_whatever_is_over_it` |

An older guard found a fault here: a table opened to the full width kept the panel above it, for its new layout outranked the rule that
hides it. In one column the picture stands between the diagnosis and the first Copy, so that journey needs 896 px of wheel where it needed
466 (`macro_micro` at 390 px).

CI found what the push gate leaves to it. Two journeys read at a place the shorter page no longer has, or no longer moves: the narrow rail's
is now 4,000 px down (the page ends at 5,349; it was 6,000), and Forward's at 390 px is `#cpu_time`, which moves 649 px. The names in marks too
narrow for them still took room on a printed page, so they are not laid out.

Review found the fixes held at the page's fifth row. A headline that carries its own `provenance`, which `analyze/v7` never publishes, draws one block
more, and the picture fell under the fixes. They now stand past any number of blocks; no page of a current analysis moved.

**Deviation from the Required Fix:** the page's byte budget moved, and the type scale has a fifth step for one line; the owner chose both.
