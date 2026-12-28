# What a release costs to build, and what moved since the last one

Designed 2026-12-26 (round 337, [`UX-3746`](../backlog/scenarios/UX-3746-no-answer-says-how-build-cost-moved-across-releases.md)). The owner chose the mark
on 2026-12-27; `UX-4007` built it, and `UX-4008` the command. Built as designed, with what section 8 says besides.

**Serves:** R7, who owns the dates, and R8, who decides where effort goes ([roles](roles.md)). They ask: did our builds become dearer since the last release, and in what?

A picture: a store of captures is a box of till receipts. `bga snapshot --aggregate` says what a usual receipt comes to, `bga compare` lays two receipts side by
side. Nobody can say what this year's shopping costs against last year's, because no receipt says which year it is from, and a snack and a week's groceries lie in one box.

## 1. The answer, drawn from a synthetic store

132 captures cut from one real freedesktop-sdk capture: three releases, and one critical fix built after the third had begun, a night to every two reviews. Planted: doxygen 40% dearer in
27.1.0; in 28.0.0 icu 30% cheaper, `which` gone and `rust-stage1` new. [Script](../audits/data/round-337/release_trend_proto.py), its output:

```text
Release cost: class night, on AMD EPYC 9V45 96-Core Processor · 4 cores · 16 GiB
  the last 10 finished builds of each release; time is the median

  release   builds       time   longest   element time   against the release before
  27.0.0     10     37.9 m    38.4 m        58.4 m
  27.1.0     10     39.3 m    39.5 m        60.5 m   +1.4 min (+4%)
  27.1.1      2   too few to compare: 3 are needed
  28.0.0     10     46.0 m    46.2 m        70.7 m   +6.6 min (+17%)

  27.0.0 -> 27.1.0: element time +2.1 min
      +2.1 min  components/doxygen.bst  5.3 -> 7.4 min
      -0.0 min  the rest: 0 more that moved, and all that stayed inside their noise

  27.1.0 -> 28.0.0: element time +10.2 min
     +11.7 min  components/rust-stage1.bst  new
      -1.4 min  components/icu.bst  4.7 -> 3.3 min
      -0.1 min  components/which.bst  gone
      -0.0 min  the rest: 0 more that moved, and all that stayed inside their noise

  left out: 88 another build class, 2 not finished
```

It names the four planted changes and nothing else. The rows and the rest add up to the difference, so no part of it goes unsaid.

## 2. What marks a release

A capture records the project's commit, its class and its host. None of them names a release.

| Mark | For | Against |
|---|---|---|
| **A name the pipeline declares**, `BGA_RELEASE=27.1.0` or `--release 27.1.0`, kept in the capture | the pipeline knows it already, as the build number without its last part (below); it travels with a bundle | captures taken before it have none |
| The nearest git tag at capture | nothing to declare | a CI's shallow clone has no tags; a tag marks the release's end, so its own builds would carry the name before |
| Dates given to the command | works on every capture there is | two branches built side by side share the dates; each reader types them again |
| A dimension of the variant, `release=27.1.0` | works today | the variant is part of the class, and two classes are never compared: the mark would forbid the question, and restart every noise band at each release |

**Chosen: the declared name** (Ruslan, 2026-12-27), free text like the build type and read the same way: exact, never folded. It stands beside the build class and is not part of it. A run that declares none,
such as a developer's own, is counted and left out. For captures that exist already, dates on the command line can follow as a second slice.

**The owner's numbers** (2026-12-27) are `major.minor.fix.build`, so the pipeline declares `${BUILD_NUMBER%.*}`:

| Build number | What it is | Mark |
|---|---|---|
| `27.0.0.986` | the night that became the major release | `27.0.0` |
| `27.1.0.200` | the night that became the first minor release; it ends the support of 27.0 | `27.1.0` |
| `27.1.1.35` | critical fixes alone, for 27.1 | `27.1.1` |
| `27.1.999.6005` | a review for 27.1 | `27.1.999`: another build type, so never in a release's figures |

**Order is the version's, not the calendar's.** 27.1.1 can be built while 28.0.0 is under way, and by date it would be compared with 28.0.0. Marks that are all dotted numbers are ordered as
numbers; if one is not, all are ordered by their first capture.

## 3. Which builds may be compared

- **One class and one host at a time**: the build type, the variant and the machine, as `--band-from-class` and `--aggregate` have it. Where no machine built both releases there
  is no difference to print, and the answer says so.
- **A class that builds the same thing each time.** A review builds what its change re-keyed, so its time says what people worked on, not what the release costs. The reader names the
  class (`--type night`). Without one the command lists the classes the store holds, with their builds, and compares none.
- **Finished builds of one kind**: failed, interrupted and fully cached builds are left out and counted, and a cold build is not put beside a cached one. This is `UX-4000`'s rule, and one
  function should hold it.
- **The last 10 of each release**, as the band takes them: what the release cost when it was left, and a bounded read. **Under 3**, the release is named and gets no figure, and the next is compared
  with the one before it: a critical fix may have a night or two.

## 4. What is reported

| For a release | For each pair of neighbours |
|---|---|
| builds read, the median and the longest time, the sum of the elements' own median times; core-hours beside it, by the rule `analyze` uses | the change in time, and whether it is inside the earlier release's noise; the elements that are new, gone, or outside their own noise, dearest first; the sum of all the others |

Two sums because they answer two roles. The time moves only with the critical path, and it is what a date depends on. The elements' time moves with every element, and it is what machines are bought for.
An element counts where more than half of a release's builds built it.

## 5. Its own command, not more of `--aggregate`

`bga release-trend [--type T] [--bundles DIR] [--format json]`, beside `cache-trend`, with a contract of its own. `--aggregate` answers "how widely do our builds spread" over a whole store,
refuses a store of two classes, and has one row per class. This answer is about pairs, and its largest part is a table of elements.

## 6. The store does not live as long as a release

At the owner's load the two pull apart. A capture of this size takes 39 MB, 81% of it the raw log, so 300 a day are 11.6 GB, and a store kept under 20 GB holds not quite two days. A release takes months.
What this answer reads is small: a bundle made with `--no-plane2` is 0.1 MB, and 300 of them are read in 7.6 s ([`UX-3743`](../backlog/scenarios/UX-3743-the-store-is-not-read-at-hundreds-of-builds-a-day.md)).

So the pipeline keeps one such bundle of each night, in a tree that is not pruned, and the command reads it with `--bundles`. A year of nights is about 40 MB. No new store format is needed.

## 7. Order

1. **The mark**: `release` in `run-context/v9`, from `BGA_RELEASE` on any capture, or `--release` on `extract` and `run-context`, as the build type is (`UX-4007`). First, because every day without it is a day no later version can read.
2. **The command**, on a store and on a tree of bundles, after `UX-4000` (`UX-4008`).
3. The page's drawing of it, and dates for old captures, if somebody asks.

**Not doing:** a forecast of the next release; a figure across two machines; comparing projects, since a store holds one; a gate, since a release is not a change that somebody can send back.

## 8. What building it settled

- **Noise is judged from both sides.** An element moved when its median left the noise of the earlier release *and* the earlier median is outside the later one's. By the earlier release alone, 500
  elements that did not change (3% spread, simulated) give 81 false rows from 3 nights a side, 18 from 5 and 1 from 10; from both sides 22, 3 and 0. So under 5 builds the answer says that a small
  move may be chance.
- **`new` and `gone` ask the graph.** An element that the other release held and mostly took from its cache is said to be built in so many of so many builds, and is not called new.
- **Core-hours are the median time by the CPUs `analyze` prices a build at**, one figure a release: the elements' time by the CPUs would count the machine once for every element built side by side.
- **A cold build and a cached one are two tables**, as two machines are, so neither is thrown away on a guess about which is usual.
