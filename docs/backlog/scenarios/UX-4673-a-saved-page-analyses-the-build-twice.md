# UX-4673: a saved page analyses the build twice

**Priority:** High | **Status:** 🟢 Done | **Depends on:** UX-4664, UX-4662 | **Found by:** the timing run 53154127076 at `e69333d4c`, 2027-01-01, read by the merge steward | **Serves:** R1, R4 | **Topic:** viewer | **Area:** bga | **Shape:** bounded | **Reading:** container

**Guard:** `tests/unit/test_rebuilt_for_nothing_is_cutoffs_answer.py`
**Raises:** `bga/analyzer.py` - a run read without its findings.

## Motivation

The pages of `UX-4664` and `UX-4662` read when each element ran and the graph. To get these they ran the whole analysis, once for the recipes and twice for what was rebuilt for nothing, beside the one that the report is made of.

```text
$ python3 -m bga.cli gen-synthetic RUN --seed 1 --layers 20 --width 200     # 4,000 elements
$ /usr/bin/time -f %e python3 -m bga.cli view --export page.html RUN        # two runs each
eb0b996be, before the new pages      9.2, 9.0 s
2597e6e99, with them                16.7, 16.9 s
e69333d4c, main                     16.9, 16.8 s
```

## Decomposition

surfaces: `read` in `bga/recipes.py`, `pair` in `bga/other_builds.py`, `bga/analyzer.py`
inputs: a run alone, a run with an earlier one that recorded what its builds made
track: bounded

## Required Fix

Both load the run and normalize its trace, and analyse nothing. What they answer stays the same.

## Out of Scope

`bga cutoff` at the command line, which also analyses two runs in full; the two analyses of `bga compare` in a page that has an earlier build.

## Acceptance Test

One export of a run with an earlier one makes three analyses: the report's and the comparison's two. The exported pages of real captures are the same. Mutation: either of the two readers analyses again.

## Outcome (round 382, 2027-01-01) — 🟢 Done

**Premise:** held, and the second reader had the same fault: the page of a run with an earlier build paid for it twice more.

```text
4,000 elements, one machine                       main e69333d4c    this change
view --export, two runs                           16.9, 16.8 s      9.9, 10.1 s
other_builds.pair(RUN, RUN), one run              14.4 s            0.3 s
```

The second left over the time before the new pages is theirs: `recipes.read` takes 1.3 s under the profiler, 0.8 s of it on what ran beside each element.

The pages are the same. Left is `e69333d4c`, right this change; the sum is taken with each gzip block replaced by the md5 of what it holds, since a gzip header carries the time it was written. `2a2675bb`, `255c7c61`, `efeb09ef` are the arms of round 358, `798668ba` the build of round 352, `cap8` one of `255c7c61`, the named ones round 360's.

```text
$ PYTHONPATH=<tree> python3 -m bga.cli view --export page.html <capture>
798668ba                      fbffa2abd82c  fbffa2abd82c
255c7c61/arms/1-4x8           9fbcb0f34cab  9fbcb0f34cab
255c7c61/arms/2-4x8+pool      2bf2384f6381  2bf2384f6381
255c7c61/arms/3-4x4           0a25da287f0d  0a25da287f0d
255c7c61/arms/7-4x8           7b9f6f630629  7b9f6f630629
2a2675barms/1-4x8             48c11166e13d  48c11166e13d
2a2675barms/2-4x8+pool        f2d1d9717587  f2d1d9717587
2a2675barms/3-4x4             ffb0bbc30dd7  ffb0bbc30dd7
2a2675barms/4-4x4+pool        206814d82b88  206814d82b88
2a2675barms/7-4x8             11b543dd27c9  11b543dd27c9
cap8                          313473ac1953  313473ac1953
efeb09ef/arms/1-4x8           aae051e7da75  aae051e7da75
efeb09ef/arms/2-4x8+pool      0ecf1f2d2633  0ecf1f2d2633
efeb09ef/arms/3-4x4           10935aa83870  10935aa83870
efeb09ef/arms/4-4x4+pool      5be282769299  5be282769299
efeb09ef/arms/5-2x8+pool      aef80aff0c40  aef80aff0c40
efeb09ef/arms/7-4x8           e3f5bf8461f1  e3f5bf8461f1
above-libxml2-pool            2a42d6970e67  2a42d6970e67
above-libxml2                 a0ebf862fdd0  a0ebf862fdd0
giants-llvm                   8184c1344864  8184c1344864
giants-mixed                  2d421ce48e0a  2d421ce48e0a
giants-rust                   42dd908bab10  42dd908bab10
the-rest                      83419cc3571d  83419cc3571d
```

`recipes.read` of each of these 23 and `other_builds.pair` of each with the next one in this order, as sorted JSON, give the same 45 sums on both trees too.

### Mutations verified red and reverted (2)

| # | mutation | reddened |
|---|---|---|
| M1 | `recipes.read` analyses | `test_what_a_saved_page_carries_beside_the_report_analyses_nothing_again`: 4 for 3 |
| M2 | `other_builds.pair` analyses | the same: 5 for 3 |

### Deviation from the Required Fix

None. The guard counts analyses, not seconds (`UX-418`).
