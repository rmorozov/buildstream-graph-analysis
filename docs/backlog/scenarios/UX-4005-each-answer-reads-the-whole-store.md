# UX-4005: every analysis, comparison and page reads each run in the store

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 337, reading the store at the owner's daily load ([`UX-3743`](UX-3743-the-store-is-not-read-at-hundreds-of-builds-a-day.md)) | **Serves:** R3, R4 | **Topic:** store | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** none — open, no guard named yet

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

## Acceptance Test

The table at 3,000 is within a stated distance of the one at 300, and the documents are equal to today's where `UX-4004` does not change them.
