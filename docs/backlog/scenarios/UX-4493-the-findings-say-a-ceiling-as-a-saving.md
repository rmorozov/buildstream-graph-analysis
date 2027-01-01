# UX-4493: the findings say what a fix saves, and it is a ceiling

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** UX-4486 | **Found by:** the review of pull request 613, 2026-12-30 | **Serves:** R1, R3 | **Topic:** analysis | **Area:** bga | **Shape:** judgement | **Reading:** container

**Lows:** `report` · message

**Guard:** `tests/unit/test_one_saving_per_element.py`
**Raises:** `bga/findings.py` - two longer sentences wrap.

## Motivation

A saving is a replay with the element at no time at all, so no fix saves more. The page's own words say "saves up to" since round 362. The sentences the analysis writes do not, and the page and the terminal both print them:

```text
bga/findings.py     "-> fixing it saves 5.9 min (5.8% of the build)", "-> fixing it shortens the path by 5.9 min"
bga/findings.py     "22.8 min (22.3% of the build) is what these 3 are worth together"
bga/findings.py     "components/gtk3.bst is the first thing to fix, worth 5.9 min"
bga/correlate.py    "fixing it is worth 4.6 min (4.5% of the build)", "fixing it shortens the path by 4.6 min"
```

## Decomposition

surfaces: `bga/findings.py`, `bga/correlate.py`, `bga/schemas.py`, the pasted blocks of `docs/guides/`, `tests/fixtures/golden/`
inputs: a chain-bound run, one priced at its builders, one with a CPU floor that caps the saving, a joint saving that compounds
track: judgement

## Required Fix

In `bga/findings.py` and `bga/correlate.py` a saving is said as "up to", and the published descriptions of `saving_us` and `joint_saving_us` in `bga/schemas.py` say that it assumes no time at all.

## Out of Scope

The figures, and the page's own words.

## Acceptance Test

`tests/unit/test_one_saving_per_element.py`: no sentence of a report states a saving without "up to". Mutation: one of them back to "saves".

## Outcome (round 383, 2027-01-01)

**Premise:** held. Left out of the filing and the same: the title of `below-granted-width`, the ranking where the builders set the length, and the next step that follows an edge.

```text
$ python3 tools/dev_refresh_analysis.py --write && git diff tests/fixtures/with_timeline/analyze.json     (cut)
-  core.bst     19.1 s (44.1% of path)  -> fixing it saves 12.1 s (26.1% of the build)
+  core.bst     19.1 s (44.1% of path)  -> fixing it saves up to 12.1 s (26.1% of the build)
-  23.1 s (50.0% of the build) is what these 3 are worth together
+  23.1 s at most (50.0% of the build) is what these 3 are worth together
-  core.bst is the first thing to fix, worth 12.1 s: the longest thing on the critical path at 19.1 s, 44.1% of it.
+  core.bst is the first thing to fix, worth up to 12.1 s: the longest thing on the critical path at 19.1 s, 44.1% of it.
```

`bga correlate` says "fixing it is worth up to" and "shortens the path by up to"; where the CPU floor caps the figure it says "at most", as before. So do the two titles that open with the figure, as a title does (`UX-1248`): they first read "Up to", and CI found it.
In `bga/schemas.py` three descriptions say that the figure is with the element at no time. No figure moves: the two fixtures differ in these sentences alone.

### Mutations verified red and reverted (12)

| # | mutation | reddened |
|---|---|---|
| M1 to M8 | each of the eight sentences of `bga/findings.py` back to the bare figure | `test_one_saving_per_element.py`, and for M1 and M4 the tests of the run priced at its builders and of the width left unused |
| M9 to M11 | each of the three of `bga/correlate.py` | the same file, `test_a_pins_worth_stops_at_the_cpu_floor.py` |
| M12 | the pattern that takes the figure out of a step at the CPU floor reads the old words | `test_where_the_cpu_fills_the_build_a_step_that_prices_the_path_loses_its_figure`, new: nothing read it |

### Deviation from the Required Fix

The pasted blocks of README and `real-project.md` are kept runs, as they printed, and stay so. The edges step ("is worth 5.9 min: as a runtime edge") is a replay of the exact change and gets no "up to".
