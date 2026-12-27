# UX-4003: `prune` deletes a capture, or its baseline, while `bga snapshot` is still reading it

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** round 337, reading the store at the owner's daily load ([`UX-3743`](UX-3743-the-store-is-not-read-at-hundreds-of-builds-a-day.md)) | **Serves:** R4, R5 | **Topic:** store | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_capture_is_in_use_until_its_command_ends.py`

## Motivation

`prune` spares a capture whose `capture.pid` names a live process, and that file goes when the capture ends, before `bga snapshot` analyzes, compares and weighs it.
The baseline is chosen before the build and nothing marks it. Real BuildStream 2.8.2 builds, the first capture stopped at the named point while two newer ones
ended and `prune --keep 2` ran ([`prune_race.sh`](../../audits/data/round-337/prune_race.sh)):

```text
stopped before its analysis    prune deletes the capture and its baseline; the command says "This snapshot: 0B" and exits 0; nothing is kept
stopped in its extraction      prune spares it, deletes its baseline: "Error: baseline directory does not exist", no comparison, exit 0
```

It needs a capture that ends after newer ones, which is any long build among several hundred short ones, and a `prune` in the seconds after it.

## Decomposition

surfaces: `tools/bga_snapshot.py` (`_run_capture`, `_prune`, `_baseline_for`), `docs/guides/cli.md`
inputs: a prune in each phase after the build; a baseline pruned during the build; a command killed in that tail; a store shared by containers, where the pid means nothing
track: judgement

## Required Fix

A capture is in use until its command ends. A baseline that is gone at the comparison is replaced by the next healthy one, and the sentence says so.

## Out of Scope

A store on a network disk written from several hosts.

## Acceptance Test

The two cells above: the capture is kept, and the comparison is made against a run that is there. Mutation: the mark goes at the end of the build.

## Decision

- **The mark is the file it was, `capture.pid`, kept until the command ends**, and locked. A lock is seen from another container on the same host, where the
  pid names nothing, and the kernel drops it when the command is killed. The file holds the pid alone, so an older bga reads it as before.
- **`prune` works out the baseline, it is not written down**: for each capture in progress, the last run before it that finished, and also the last one that is
  whole even if it built nothing, since what this capture will build is not known.
- **A baseline deleted by other means is replaced** from the runs of when the build started, then from builds that started before this one and ended since. Never
  from one that started after it.

## Outcome (round 340, 2026-12-27)

**Premise:** held, on `main` at `0d14e8ad7`, and a third cell: a prune in another container deletes both as well.

**Real builds**, BuildStream 2.8.2, `prune --keep 2` while the first capture is held and two newer ones have ended
([`store_beside_captures.sh`](../../audits/data/round-340/store_beside_captures.sh)):

```text
                                                 main                                    this tree
held before its analysis                         capture gone, baseline gone, exit 0     both kept, compared
held in its extraction                           capture kept, baseline gone, no compare both kept, compared
held before its analysis, prune elsewhere (*)    capture gone, baseline gone, exit 0     both kept, compared
the baseline removed by hand, no other run       Error: baseline directory does not      No comparison: ..., the baseline when this build
                                                 exist                                   started, was deleted since, and no other is left.
(*) `unshare --pid --mount-proc`; after each, no marker is left
```

**Mutations** (18 tests, green before and after):

```text
the mark ends with the build      9 red     the deleted baseline not replaced    4 red
no lock                           2 red     no earlier build stands in           1 red
a refused lock is fatal           1 red     a later build stands in             11 red
the baseline not kept            10 red     the deletion not said                3 red
the run before kept, failed too   1 red     the marker left behind              16 red
the budget counts it as freed     1 red
```

**Deviation:** `prune` spares the baseline too, where the row asked only for its replacement: a comparison with an older run is a worse answer than the one the build
was started for. `test_a_ctrl_c_between_the_capture_and_its_gzip_keeps_the_archive` sent its signal at the marker's removal, which has moved; it sends it at the
capture's return now, and is red without the hold it is about.
