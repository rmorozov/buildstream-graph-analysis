# UX-1807: no reading counts rebuilds whose artifact came out identical under a new key, so early cutoff has no price

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** Ruslan's element-splitting thread, 2026-12-05 ([graph-narrowing.md](../../design/graph-narrowing.md); prototype in /mnt/project-files/element-splitting-2026-12-05/) | **Serves:** R3, R5 | **Topic:** analysis | **Area:** bga | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_an_unchanged_rebuild_is_priced.py`

## Motivation

BuildStream's strict key hashes the dependencies' keys, never their output, so a rebuild with byte-identical output still re-keys everything above it. On fdsdk's year an ideal cutoff one level below every change removes 59.7% of re-keyed builds; on build tools alone 26.9%, on interfaces alone 0.8%. Whether real artifacts come out identical is what decides between a snapshot import, hash equivalence, or nothing. `bga/artifact_weight.py` (`UX-907`) already walks an artifact's CAS tree.

## Decomposition

Surfaces: `bga/artifact_weight.py`'s CAS reader; two caches or two captures of the same project; a published per-element cutoff table. Input classes: same element, different keys, identical `files` digest; identical files with different metadata; different files; an element present in one cache only.

## Required Fix

For two artifact caches publish per element whose key differs: whether the `files` tree digest is identical, and the build seconds above it that an identical one would have saved, by the trigger rule.

## Out of Scope

Making builds reproducible. Implementing cutoff in BuildStream.

## Acceptance Test

On two `bst-examples` builds differing by a same-line comment edit (no line shifts, built without `-g`) in a leaf's dependency, that dependency reads identical-under-new-key and its consumers' seconds are counted; a real code change reads different. A mutation comparing the artifact proto rather than the files tree reddens it.

## Decision

Route:     a new question, `bga cutoff BASELINE CANDIDATE` (`cutoff/v1`): both builds' outputs exist, so the skipped set
           is replayed over them. In dependency order a re-keyed element rebuilds when its own inputs moved or something
           in its build scope changed; otherwise the baseline's artifact is kept and its build time is saved.
Evidence:  the `Artifact` proto alone answers all three questions, one file of under 1 KB per element and no CAS walk:
           `files` + `public_data` (what a consumer reads), and `weak_key`, which moves with the element's own inputs
           and the shape of its dependencies, never their content (`element.py`, `__update_cache_keys`).
Recorded:  at capture, as `run-context/v9`'s `artifact_outputs`, so a later eviction or another machine does not lose
           it. An older capture falls back to the cache directory it names.
Edge:      `graph/v9` calls a both-type edge `build` and drops the runtime half, which a build scope runs through, so
           build edges gain `also_runtime`. Without it every build edge is taken to be both: fewer savings, never more.
Drift:     an element whose inputs were all the same is not rebuilt, so an output that failed to repeat is not
           spread: the baseline's artifact stays.
Unread:    absent, failed, workspaced (its tree carries mtimes) or a new element counts as changed and is named.
Rejected:  a `compare` section (a gate; this is a question); "everything above an identical element" (wrong when a second
           change reaches the same consumer, and misses the next level); comparing protos (they carry keys and log names).
Files:     bga/cutoff.py, bga/artifact_weight.py, bga/graph/edg.py, bga/cli.py, bga/schemas.py, bga/disclosure.py,
           bga/ingest/, tools/_run_context_common.py, tools/bst_extract_run.py, tools/bst_show_to_graph.py
Size:      about 450 lines
Guard:     tests/unit/test_an_unchanged_rebuild_is_priced.py
Mutation:  compare the artifact proto rather than the files tree
Class:     product
Invariant: none; the row shares no state
Proof:     none
Split:     one track
Question:  none

## Outcome (round 244, 2026-12-22) — 🟢 Done

**Premise:** held. BuildStream 2.8.2, `examples/07-declared-vs-used-dependencies` with a `compose` over `user.bst`,
three builds on one cache in this container (`tests/fixtures/cutoff_pair`).

### The gap, measured

```text
base.bst        key 8642f006 -> e42a5b0d   weak 3179fd8a -> 063b0711   files 758549ca -> 758549ca
user.bst        key 20b7424b -> 1c7acc58   weak 0ab18da4 -> 0ab18da4   files aab6e6ae -> aab6e6ae
```

A comment on `base.cpp`'s own line re-keyed five elements and changed no byte of any; nothing in bga said so.

### After

```text
$ cd tests/fixtures/cutoff_pair && bga cutoff before comment          # excerpt
  Skipped: 4 of 5 re-keyed elements, 1.1s of 1.1s build time
  Came out identical - where a cutoff stops (rows overlap; the total above does not):
         1.1s saved above  base.bst
$ bga cutoff before code          # return 42 -> return 43
  Skipped: 2 of 5 re-keyed elements, 0.0s of 1.3s build time
  Came out different - the most an identical output would have saved:
         1.3s re-keyed above  base.bst
```

The code change reads different, `user.bst` and `unrelated.bst` rebuild and come out the same, and the two above them
stop. A 6,000-element synthetic chain-and-fan graph prices in 0.31 s (`cutoff.project` timed alone); `read_outputs` over 1,104 refs (the pair's six, repeated) takes 0.02 s and adds 150 bytes per
element.

### Mutations verified red and reverted (29)

The replay, 11: compare the proto rather than the files tree (3 red: the real pair among them); ignore public data (1);
spread a change through the whole key reach (3); treat an unread output as unchanged (6); keep a failed baseline (1);
ignore the element's own edit (8); read an unrecorded runtime half as absent (1); sum the rows (2); compare a workspace
build (1); spread a skipped element's output (1); answer an ambiguous prefix (1).

Fifteen from the review below, one red each and three for the damaged row: extraction not recording; a failed build's
seconds; an unread weak key read as unmoved; a same-key drift not counted (twice: the replay, reproducibility);
question marks read as a key; a damaged row trusted; a new element caused by a dependency; each of five printed lines
dropped; a number read as a digest; an unwritable `-o`. Three more for Codex's finding: its old test back in (3), its
printed line dropped (1), unread listed as different (3).

### What the verifier held

- An unmoved key whose recorded output did move (an eviction and an irreproducible rebuild) spread nothing, so its
  consumers read as skipped: a saving that was not there. It counts as changed now and is listed.
- `bst show`'s `????????` for an unresolved key compared equal to itself. It is unknown now.
- The text said "pulled" and "rebuilt" of elements that were neither; a damaged record gave a traceback.
- A dependency's environment reaches its integration commands and is not compared. It is a printed assumption
  (`environment_not_compared`): reading it needs the metadata blob, not the ref.
- Codex, on #449: an unmoved key with an output unread on one side was still taken as unchanged. It counts as changed
  and is listed (`same_key_unread`).
- Codex, on #452: a truncated digest inside a ref was a traceback, and at capture lost every row. It is `incomplete`
  now, for that element alone; the weight walk refuses a damaged tree the same way. On the old reader 7 new tests red.
- `extract_run`'s own call was unguarded: deleting it left the suite green.

### Deviation from the Required Fix

It asked for the seconds above each identical element. That is `saved_us` per row; the total is the replay's, because
rows overlap. Added beyond it: `irreproducible`, since whether output repeats is what decides hash equivalence. The
Motivation's 59.7% is the prototype's upper bound; no freedesktop-sdk pair is read here (its cache drops a commit's
artifacts within weeks). `UX-2590` was in the way and is closed beside this; `UX-2591` and `UX-2592` are filed.
