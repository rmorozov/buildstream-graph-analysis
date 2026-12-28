# UX-4001: a band read from a tree of bundles unpacks every bundle to use ten

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** round 337, reading the store at the owner's daily load ([`UX-3743`](UX-3743-the-store-is-not-read-at-hundreds-of-builds-a-day.md)) | **Serves:** R4, R5 | **Topic:** store | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_tree_of_bundles_is_read_as_far_as_the_answer.py`

**Raises:** `bga/bundle.py`

## Motivation

`--bundles DIR` checks and then unpacks the whole tree into a temporary store, on every call. A real capture's bundle is 30 MB with its raw log
(`UX-3743`'s fixture), and each costs 0.92 s and 39 MB of scratch:

```text
                                          300 bundles, no Plane 2 (30 MB)    40 whole bundles (1.2 GB)
snapshot --list --bundles                 7.6 s                              36.6 s
compare --band-from-class --bundles       7.6 s                              37.7 s
```

At that rate a day of 300 whole bundles is about 4.6 minutes and 11.7 GB of scratch for each review's gate, and ten days 46 minutes and 117 GB (from the 40, not run). The band
needs one 28 KB member of each of ten bundles. Nothing says that a tree without Plane 2 answers the gate as well.

## Decomposition

surfaces: `bga/bundle.py` (`load_tree`), `bga/cli.py` (`_resolve_band_from_class`), `tools/bga_snapshot.py` (`_read_bundles`), `docs/guides/cli.md`
inputs: a tree larger than its window; two classes and hosts in one tree; a cut bundle inside and outside the window; whole and `--no-plane2` bundles
track: judgement

## Required Fix

A reader that needs a few members of a few bundles unpacks no more than that. Whether a cut bundle outside the window still refuses the call is the Decision's question.

## Out of Scope

Loading a tree into a project (`bga bundle --load`), which keeps what it writes.

## Decision

A damaged bundle refuses the gate only where the answer reads it. Each bundle's manifest is read first, and one that cannot be read refuses the call, since nothing says which build it is.
Then bundles are opened newest first until the band is full, each checked to its end, also one that is passed over: damage may be what makes it look like another build. To refuse for a bundle nobody asked about would cost the whole tree's reading and stop a review over a build of last month.
`--list`, `--aggregate`, `--capacity` and `bga release-trend` are about every bundle and still check each.

## Acceptance Test

The two commands on 40 whole bundles and on 300, before and after, with the scratch they used. The answers equal today's on a tree within the window.

## Outcome (round 340, 2026-12-27)

**Premise:** held. Bundles made by [`plant_bundles.py`](../../audits/data/round-340/plant_bundles.py), read by
[`tree_readings.sh`](../../audits/data/round-340/tree_readings.sh); before is rounds 338 and 340 joined:

```text
                                     40 whole bundles (1.1 GB)              300 bundles, no Plane 2
                                     before            after                before            after
snapshot --list --bundles            5.69 s  1332 MB   1.29 s   29 MB       3.81 s  218 MB    1.55 s  218 MB
compare --band-from-class            5.99 s  1365 MB   1.72 s   28 MB       4.21 s  217 MB    1.54 s   73 MB
compare @class --band-from-class     5.46 s  1388 MB   1.29 s   62 MB       4.27 s  218 MB    1.48 s   82 MB
```

The JSON answers and exit codes are the same before and after on both trees, but for `UX-4005`'s `age_exact`. On 300 whole bundles (8.2 GB), a day of the owner's load, the listing takes
7.5 to 9.5 s and 218 MB; the gate opens as many there as on 40, since it stops at a full band. The earlier tree was not run there. This host reads a whole bundle in 0.15 s, round 337's took 0.92 s.

**How:** a bundle is a stream, so what the answer needs is written as it passes, and it is read to its end, so its sums are checked. The raw log and the Plane 2 report become empty files of the right size: the readers of a tree ask for their size only.

**What a user will see:** the gate's answer sooner, and no refusal for a damaged bundle older than the band. A bundle whose manifest is no JSON is refused by name, where every reader ended in a traceback.

**The verifier** broke the first version with one stamp in two files of the same sizes and other contents, a damaged build that then looked like one of another class, and a changed bit in the
manifest. Each was answered and is refused now. Left as it was: an archive made by hand with one file in it twice is accepted, and the last one is read.

**Mutations:** 15 red: the end of the archive, or a missing file, not checked; a name outside the snapshot accepted; a stand-in without its size;
the raw log written; a manifest that differs from its bundle's; the analysis not written; a build read twice; two files of one stamp not compared, compared where they are the same, or a cut
one of the two accepted; a refusal without its bundle's name; a manifest that is no JSON, no text, or not the first file.
