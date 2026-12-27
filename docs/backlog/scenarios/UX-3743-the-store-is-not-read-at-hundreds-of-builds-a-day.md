# UX-3743: the snapshot store is not read at hundreds of builds a day

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the state overview of 2026-11-22; the triage of proposals never filed, 2026-12-26 (Ruslan's choice; round 324) | **Serves:** R4, R5 | **Topic:** store | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** none — a reading; its findings are rows with their own

## Motivation

The owner's load is several hundred review builds a day. `UX-0528` bounded the page's store section and `UX-1306` documented pruning, but no reading says what a
store or a bundle tree of that size weighs, what a comparison band costs to read from it, or how long a prune takes. The perf audit of 2026-09-28 also
lists two captures ending at once in one store as not measured: one may take the other's half-written snapshot as its baseline.

## Decomposition

surfaces: `bga/run_store.py`, `tools/bga_snapshot.py`, `gen-synthetic --store`
inputs: 300 and 3,000 snapshots, a store and a tree of bundles; two captures that end together
track: judgement: read first, file what the reading finds

## Required Fix

A pasted reading of size, `compare --band-from-class`, `snapshot --list` and `prune` at both sizes, and of two captures ending together. What is slow or wrong becomes rows.

## Out of Scope

Fixing what the reading finds: each finding is a row of its own.

## Acceptance Test

The table is in the Outcome with its commands and fixture; the pair is run with the first capture held between making its snapshot and finishing it.

## Outcome (round 337, 2026-12-26)

**Premise:** held. Nothing had been read past 100 runs, and the reading found seven faults, the first of them a wrong verdict of the gate.

**Fixture:** one real freedesktop-sdk capture (`components/libxml2.bst`, 126 elements, 4 CPUs, branch `captures/fdsdk/a5eb956a-incremental_jsauto-b4j4-51992599427`) cloned 300 a
day by [`plant_store.py`](../../audits/data/round-337/plant_store.py), nine reviews to a night, two hosts. Its raw log is the published 4 MB head repeated to the
316 MB the capture had. The report and the log are hard links, since no read below opens them. `gen-synthetic --store` was not used: it has no such sizes.

**Size:** 39 MB a capture, 81% of it the raw log: 11.6 GB for 300, 114 GB for 3,000.

```text
$ OUTSIDE=<a run in no store> python3 docs/audits/data/round-337/read_store.py STORE     4 CPUs, files in the page cache
                                       300 snapshots     3,000 snapshots
snapshot --list                        0.4 s    42 MB    3.2 s    58 MB     5.8 s with the page cache dropped
snapshot --aggregate, --capacity       0.4 s    42 MB    3.2 s    59 MB
analyze, a run in no store             0.4 s    44 MB    0.4 s    44 MB
analyze @last                          0.8 s    75 MB    3.9 s    77 MB
compare @prev @last                    1.2 s    92 MB    7.1 s   102 MB
compare --band-from-class              1.3 s    92 MB    7.4 s    96 MB
view @last --export, no raw log        3.3 s   119 MB   23.9 s   121 MB
prune --keep 200 --dry-run             0.3 s    41 MB    0.4 s    42 MB
prune, 98 captures of 39 MB deleted    1.5 s (a store of 100, --copy)

a tree of bundles                      300 with --no-plane2, 30 MB     40 whole, 1.2 GB
snapshot --list --bundles              7.6 s                           36.6 s
compare --band-from-class --bundles    7.6 s                           37.7 s
```

**Two captures that end together:** real BuildStream 2.8.2 builds of three small elements, the first stopped with `SIGSTOP`, the second run from start to end meanwhile, then the first let go
([`race.sh`](../../audits/data/round-337/race.sh)):

```text
first stopped     what the second compares with     first, when let go     the store after
extracting        the finished run before both      the run before both    three runs, sizes right
before analyze    the first, whole                  the run before both    three runs, sizes right
```

A half-written run is never a baseline: extraction builds the run directory elsewhere and renames it. What does go wrong beside it is `prune` (`UX-4003`) and the listing (`UX-4006`).

**Filed:** `UX-4000` (High: a class's band takes failed builds), `UX-4001` (a band from bundles unpacks them all), `UX-4002` (`--older-than` reads the directory's date), `UX-4003`,
`UX-4004` (nights and reviews judged as one), `UX-4005` (each answer reads the whole store), `UX-4006` (Low).

No code changed, so no mutation.

**Deviation:** the store of bundles was read at 40 whole bundles, not 300: 12 GB twice over for a figure that is linear in the bundles.
