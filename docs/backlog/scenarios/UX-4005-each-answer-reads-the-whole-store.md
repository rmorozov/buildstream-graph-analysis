# UX-4005: every analysis, comparison and page reads each run in the store

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** round 337, reading the store at the owner's daily load ([`UX-3743`](UX-3743-the-store-is-not-read-at-hundreds-of-builds-a-day.md)) | **Serves:** R3, R4 | **Topic:** store | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_store_reader_reads_only_its_window.py`

**Raises:** `bga/compare.py`, `bga/store_aggregate.py`

## Motivation

`element_history` builds the whole store's listing to use the last 12 runs, on every `bga analyze` of a stored run; `compare` does so for each side; the page also
builds a band from every earlier run and asks each for its findings (`findings_diff`). `_mark_verdicts` sorts a growing list once per run. The same capture, one host:

```text
                                  outside a store   300 runs   3,000 runs
bga analyze @last                 0.4 s             0.8 s      3.9 s
bga compare @prev @last           -                 1.2 s      7.1 s
bga view --export (no raw log)    -                 3.3 s      23.9 s
```

Of the listing's 4.9 s at 3,000 under a profile, 2.5 s is `_mark_verdicts`; of the page's 30.8 s, 13.4 s is `findings_diff` and 11.8 s two listings.

## Decomposition

surfaces: `bga/store_aggregate.py` (`element_history`), `tools/bga_snapshot.py` (`store_listing`, `_mark_verdicts`), `bga/compare.py` (`_earlier_ids`), `tools/bga_view.py` (`history`)
inputs: 300 and 3,000 runs; a window filled by the newest runs, and one whose class is rare
track: judgement

## Required Fix

A reader that shows the last N runs reads about N, newest first. The listing itself stays O(N), and its verdicts are not quadratic.

## Out of Scope

`--list` and `--aggregate`, which are about the whole store: 3 to 4 s at 3,000.

## Decision

A run is judged by the last 100 earlier runs that count for it (`STORE_BAND_WINDOW`), in the page's band and in the store's trend. They took all of them, which
is what made both read the store. On 3,000 equal builds the trend called 114 of them faster or slower with a window of 10, 15 with 100, and 8 with all.
A finding's age is "at least" where the runs that were read end before the store does. An element's history is looked for in 100 builds too, since a slice names the slowest elements only;
a run that built or timed nothing is not one of them.

## Acceptance Test

The table at 3,000 is within a stated distance of the one at 300, and the documents are equal to today's where `UX-4004` does not change them.

## Outcome (round 340, 2026-12-27)

**Premise:** held. Clones of one real freedesktop-sdk capture at 300 a day, planted by round 337's
[`plant_store.py`](../../audits/data/round-337/plant_store.py) and read by [`store_readings.sh`](../../audits/data/round-340/store_readings.sh); before is rounds 338 and 340 joined:

```text
                                           300 runs            3,000 runs
                                           before   after      before   after
snapshot --list                            0.34 s   0.34 s     2.05 s   1.51 s
bga analyze @last                          0.61 s   0.57 s     2.70 s   1.30 s
bga compare @prev @last                    0.86 s   0.76 s     4.80 s   1.47 s
bga compare ... --band-from-class          0.89 s   0.82 s     4.71 s   1.56 s
bga view @last --export                    1.20 s   1.20 s     6.14 s   2.35 s
```

What still grows with the store is its size, which adds up one small file for each run, and `list`, which is about the whole store.

**The documents** at 300 runs equal the earlier ones but for one field: `--band-from-class` said that an age was exact when the band's ten runs ended before the store did, and says
`age_exact: false` now. At 3,000 the page's band and its ages come from the last 100 runs, and 13 of the listing's 3,000 verdicts differ.

**What a user will see:** with more than 100 earlier runs that count, a page or a trend that follows a slow drift, where all runs of the past held it to the oldest.

**The verifier** found two faults in the first version: a history that stopped at 48 runs lost elements which only older slices name, and an age was called exact where the baseline was
older than the runs that were read, or where only the candidate may be judged by an older one. Both have a guard now.

**Codex** on PR 584: a hundred fully cached runs hid the measured builds before them from an element's history. They take no place in its window now; a store of nothing else is read whole.
The other readers go by `counted`, which passes over such a run unless the one judged built nothing itself.

**Mutations:** 22 red: the page's window dropped, or the trend's one too long; the whole listing built for a page; older runs not read, or read after every row has its runs; a build that
built nothing judging one that did not; a size, or a run cut short, left out of a window; an age called exact with a run unread, with one that cannot be read, by the baseline's rule and not the candidate's (in the walk and at its call), from the wrong end of the store, or never; an element's
history without its limit, its length, its order, at 48 runs, or with a run that built nothing, or timed nothing, or either, in a build's place.
