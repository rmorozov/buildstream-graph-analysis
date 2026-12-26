# UX-4001: a band read from a tree of bundles unpacks every bundle to use ten

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 337, reading the store at the owner's daily load ([`UX-3743`](UX-3743-the-store-is-not-read-at-hundreds-of-builds-a-day.md)) | **Serves:** R4, R5 | **Topic:** store | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** none — open, no guard named yet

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

## Acceptance Test

The two commands on 40 whole bundles and on 300, before and after, with the scratch they used. The answers equal today's on a tree within the window.
