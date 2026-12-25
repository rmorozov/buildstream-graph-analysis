# UX-3425: a regression in a few elements drowns in the build's total

**Priority:** Medium | **Status:** 🟢 Done | **Found by:** the advisor's review of PR 531, 2026-12-24 | **Serves:** R1, R3 | **Topic:** cli | **Area:** bga | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_the_changed_elements_are_judged_by_themselves.py`

## Motivation

`compare` reads the whole build's total against the range of the unchanged elements (UX-3415). In a build of 300 elements where
ten were re-keyed, those ten are a few percent of the total, so what they did is inside the range. The advisor's simulation,
100 pairs with log-normal times: a +25% on the ten re-keyed elements was named in 3, and on the single longest one in 26, with 3
called `improved`. That script is not committed; the figures are to be measured again before the design.

## Decomposition

surfaces: `decide` in `bga/shift.py`, `_total_kind` and `_straddles` in `bga/compare.py`, the page's compare chapter
inputs: many elements and few re-keyed; the re-keyed one the longest; heavy-tailed noise; five controls
journey: R1 changed one element and asks whether it got slower
gap: the elements that the change reached are never judged by themselves

## Required Fix

The re-keyed elements' summed time, their own noise included, is judged against the unchanged elements' range and said beside the
total's verdict.

## Decision

Files: bga/shift.py, bga/compare.py, bga/schemas.py, bga/report/text.py, bga/report/ci_comment.py, bga/viewer/chapters.js, docs/guides/cli.md, tests/unit/test_the_changed_elements_are_judged_by_themselves.py
Guard: `tests/unit/test_the_changed_elements_are_judged_by_themselves.py`
Mutation: the total judged alone; the group's own noise left out; the gate not told

- **Statistic:** the re-keyed elements' summed time over what the unchanged elements' ratio predicts. Its noise is the unchanged elements'
  scatter carried to the changed ones' lengths, by time or by its root, the wider; 3 errors, times n/(n-1) for few unchanged ones.
  Never under what whole-second times round off, start and end each read down.
- By time alone it names up to 12% of builds that changed nothing, among short elements; by the root alone up to 11%, few unchanged; as taken, 4%.
- **It settles, it does not replace:** the total at the ratio still has to be over 1% (or the threshold). Only where the range of
  the unchanged elements leaves its direction open do the changed ones give it, to the verdict and the gate alike.
- **It has to account for the total:** by half of what that moved, or the unchanged elements' noise did it. Not on two hosts, where unlike
  processors slow the changed kind of element more.
- Said under every verdict where it was measured, with the size of change that would not show.
- An element whose key a run does not know is in neither group.

## Out of Scope

The rule of UX-3424, where nothing re-keyed was timed.

## Acceptance Test

On seeded pairs of 300 elements with ten re-keyed, a planted +25% is named in most, and nothing changed gives a direction in at
most 5 of 100, with a heavy-tailed cell among them; judging the total alone reddens it.

## Outcome (round 309, 2026-12-25)

Gap and close, `PYTHONPATH=. python3 docs/audits/data/round-309/rekeyed_power.py 300`, % of simulated pairs, equal hosts, the default 1%. `total` is
the total alone, `range` round 306, `known` the total with the host's true speed taken out, which no gate can know:

```text
unchanged + re-keyed, noise   change   named by themselves   gate: total  range  now  known
290 + 10, ~15 s, 2%           none                   0               0      0    0      0
                              +10%                  98               7      2    3      7
                              +25%                 100              36     11   28     36
290 + 10, 5% and far outliers none                   0              19      0    0     19
                              +25%                  80              38      1   25     38
30 + 5, ~15 s, 2%             none                   0              25      0    0     25
                              +10%                  73              57      9   27     57
                              +25%                  99              75     32   70     75
60 + 5, ~3 s, 2%              none                   0              32      0    0     32
                              +25%                  58              66      2   37     66
6 + 5, ~15 s, 2%              none                   1              36      1    1     36
                              +25%                  99              83     57   68     83
```

On a host 15% slower `now` reads the same within 4 points; the total alone fails every pair there. Over all 80 cells with nothing changed, at most 6% are
named and at most 5% fail. The row's own ten of 300: the gate fails 28%, since the build got 1% longer in 36%; the line under the verdict names it in all.

`python3 -m pytest -q tests/unit/test_the_changed_elements_are_judged_by_themselves.py`: 67 passed.

| mutation | failed |
|---|---|
| the total judged alone / the group's own noise left out / the ratio's | 19 / 21 / 4 |
| noise by time alone / by the root alone / not widened for few / rounding left out | 4 / 1 / 1 / 1 |
| under 1% named / an unknown key counted as changed / the direction swapped | 1 / 3 / 18 |
| the verdict not settled / the gate not / a gate on the band not | 2 / 4 / 1 |
| the gate not asking the total / any movement settles / half of the total not asked | 1 / 2 / 1 |
| two hosts settle / a failed build is told / `None` printed | 1 / 1 / 1 |
| the line missing in text / comment / stderr / why / page; the other size said too | 1 / 3 / 1 / 2 / 2 / 1 |

The verifier held it: rounding named 8 to 14% of short unchanged elements, a failed build was told its elements got faster, `None` stood in a gate's
sentence, a small change was blamed for the noise of others, and two unlike hosts failed 52% where 20% did. All fixed.

Changed on purpose in older guards: `UX-3415`'s "nothing here shows what the change did" is said of the total only, and `UX-2850`'s table loses two cells
that a machine shift hid and the changed element now settles.

An element that grew beside the critical path settled a total it did not lengthen until `UX-3601`, which `now` includes. Real captures were not read.
