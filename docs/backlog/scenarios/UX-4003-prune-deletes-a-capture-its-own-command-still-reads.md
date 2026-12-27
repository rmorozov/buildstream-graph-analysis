# UX-4003: `prune` deletes a capture, or its baseline, while `bga snapshot` is still reading it

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** round 337, reading the store at the owner's daily load ([`UX-3743`](UX-3743-the-store-is-not-read-at-hundreds-of-builds-a-day.md)) | **Serves:** R4, R5 | **Topic:** store | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_capture_is_in_use_until_its_command_ends.py`

**Raises:** `tools/bga_snapshot.py`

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
  pid names nothing, and the kernel drops it when the command is killed. An older bga still reads the pid. A newline after it says that the writer had the lock,
  so a free lock is a dead writer even where somebody else has that pid now.
- **One rule names the baseline, and the comparison and `prune` both ask it**: the last healthy run that started before this one and has ended. The answer can
  only move to a newer run while the capture is in progress, so what `prune` kept is there at the end. `prune` keeps it for both kinds of capture, one that
  builds and one that builds nothing, since it cannot know yet.
- **A baseline deleted by other means is replaced** by that rule's next answer, and the report says so.

## Outcome (round 340, 2026-12-27)

**Premise:** held, on `main` at `0d14e8ad7`, and in a third cell: a prune in another container deletes both as well.

**Real builds**, BuildStream 2.8.2, `prune --keep 2` while a capture is held and two newer ones have ended
([`store_beside_captures.sh`](../../audits/data/round-340/store_beside_captures.sh)):

```text
                                                 main                                    this tree
held before its analysis                         capture gone, baseline gone, exit 0     both kept, compared
held in its extraction                           capture kept, baseline gone, no compare both kept, compared
held before its analysis, prune elsewhere (*)    capture gone, baseline gone, exit 0     both kept, compared
an older build ends while this one is held       capture gone, baseline gone, exit 0     both kept, compared with that older build
the baseline removed by hand, no other run       Error: baseline directory does not      No comparison: ..., the baseline when this build
                                                 exist                                   started, was deleted since, and no other is left.
(*) `unshare --pid --mount-proc`; no marker is left in any cell
```

**The verifier held the first version**: it kept the baseline of `prune`'s own reckoning, and the comparison used the list of when the build started, so with
overlapping builds the run that was compared was still deleted. It named a gap of `main`'s too, a prune between the directory and its marker, closed here for a
directory under 10 s old. It also found that a killed container's marker, whose pid was 1, read as in progress for ever.

**Mutations** (27 tests, green before and after):

```text
mark ends with the build                     10 red     deleted not said                              5 red
two readers see a writer                      1 red     newline without the lock                     26 red
kept only as if it builds                     2 red     a lock refusal is fatal                       1 red
the runs of when the build started            7 red     newest earlier run kept, healthy or not       3 red
every empty one is spared                     1 red     later builds stand in                        15 red
marker left behind                           10 red     said though a newer run is taken              1 red
signals raise before the gzip                 1 red     writer gives up when a reader looks           1 red
no lock                                       3 red     baseline not kept                            15 red
free lock, the pid still asked                2 red     budget ignores baselines                      6 red
kept only as if it builds nothing             1 red     a new directory is a husk                     1 red
a run in progress is a baseline               2 red     said of the other kind                        2 red
the budget before the kept are taken out      2 red
```

**Codex** on PR 579, one P2: with `--keep` or `--older-than` beside `--max-store`, a baseline that the first rule named was taken out of the budget and then kept, so the
store stayed over its size with a run left to delete. The kept ones are taken out before the budget is counted.

**Joined with round 338**, the baseline is the newest run of the candidate's class, host and kind, and those are recorded only when a capture ends. `prune` keeps the last finished
run of each for a capture in progress (`counted.population`), and "was deleted since" is said only of a run the build would have been compared with. 13 mutations of that, all red;
without it 15 cells are red.

**What a user will see:** `prune` keeps, for each capture in progress, the last finished run of each class, host and kind before it. A build that overlaps an older one is compared with that one if it has
ended by then, where it was compared with the last to have ended at its start.

**Deviation:** `prune` spares the baseline too, where the row asked only for its replacement: a comparison with an older run is a worse answer than the one the build
was started for. `test_a_ctrl_c_between_the_capture_and_its_gzip_keeps_the_archive` sent its signal at the marker's removal, which has moved; it sends it at the
capture's return now, and is red without the hold it is about.
