# UX-3340: `design/directions.md` is 20,841 words, so nobody can read what was decided

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** Ruslan, 2026-12-24: "overgrown and hard to understand" | **Serves:** R1..R8, contributors | **Topic:** docs | **Area:** unassigned | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_the_directions_are_in_order.py`

## Motivation

```text
$ git show 3958633f6:docs/design/directions.md | wc
   2460   20841  134983
```

`UX-1293` moved the round history out and left each argument whole. A reader who wants to know what was decided reads the
measurements, the rejected options, the filing lists and the later corrections to find it.

## Required Fix

`docs/design/directions.md` keeps one short section per Direction: the problem, the decision, the rules that hold, what was turned
down. A map at the top lists all 21. The old text moves word for word to `docs/audits/directions-arguments.md`.

## Out of Scope

Changing any decision, a Direction's number, or a status other than how it is worded.

## Acceptance Test

`tests/unit/test_the_directions_are_in_order.py`: no section over 450 words, the map lists each Direction once, and the archive
holds all 21. Mutations: an old section pasted back, a map row dropped, an archived Direction dropped.

## Outcome (round 294, 2026-12-24) — 🟢 Done

**Premise:** held.

### The gap, measured

The command above: 2,460 lines, 20,841 words. The longest section, Direction 20's, was 1,969 words.

### After

```text
$ wc docs/design/directions.md
  604  4606 27717
$ tail -n +9 docs/audits/directions-arguments.md | diff - <(the old text, its relative links rebased)
0a1        one blank line; every word of the old page is kept
```

Every Direction keeps its number, its `Serves:` roles and its status word. The numbered rules that code comments cite (Direction 15's
seven, Direction 20's six) keep their numbers.

```text
$ python -m pytest -q tests/unit/test_the_directions_are_in_order.py \
    tests/unit/test_every_direction_names_its_reader.py \
    tests/unit/test_the_real_core_reading_cites_a_reproducible_run.py
33 passed in 1.30s
$ make push-check
6813 passed, 45 skipped, 7 warnings in 153.25s (0:02:33)
```

### Mutations verified red and reverted (3)

| # | mutation | reddened |
|---|---|---|
| A1 | Direction 19's old section pasted back | `test_no_section_grows_back_into_its_argument`, 1 failed |
| A2 | Direction 14's row dropped from the map | `test_the_map_lists_every_direction_once`, 1 failed |
| A3 | Direction 9 renamed in the archive | `test_the_arguments_that_left_are_still_kept`, 1 failed |

### Deviation from the Required Fix

Eight `analyze/v7` keys were named by no document but the old page, in passing; `docs/guides/cli.md` now describes them.
Codex on #512 (comment on `cli.md:750`) was right that `is_potentially_deferrable` reads reachability from the targets, not waiting:
`LeafAnalysis.__post_init__`. The table had copied the schema's own wrong description, so both are corrected.
The dated phrase `four of six canned queries` left with the old text, so its entry in `HISTORICAL` is dropped
(`test_a_counted_figure_is_derived.py`): that sweep does not read `docs/audits/`.
