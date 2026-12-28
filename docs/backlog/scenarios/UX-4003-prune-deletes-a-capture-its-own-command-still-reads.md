# UX-4003: `prune` deletes a capture, or its baseline, while `bga snapshot` is still reading it

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 337, reading the store at the owner's daily load ([`UX-3743`](UX-3743-the-store-is-not-read-at-hundreds-of-builds-a-day.md)) | **Serves:** R4, R5 | **Topic:** store | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open, no guard named yet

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
