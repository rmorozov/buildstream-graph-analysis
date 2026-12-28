# UX-2590: `--artifact-weights` finds no artifact on a real capture, because the graph carries the abbreviated key

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** UX-1807, round 244, 2026-12-22 | **Serves:** R2, R5 | **Topic:** capture | **Area:** bga | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_an_abbreviated_key_finds_its_artifact.py`

## Motivation

`bga/artifact_weight.py` joins `graph.json`'s `cache_key` to `artifacts/refs/<project>/<element>/<key>` exactly.
`graph.json` holds `%{key}`, which BuildStream abbreviates to 8 characters, and the ref is named by all 64. So every
element reads `ref_absent`, the block publishes nothing, and the `artifact-weight` finding (`UX-907`) cannot fire on a
real capture. Its own fixture passes full keys, so its guard never saw one.

## Decomposition

surfaces: `bga/artifact_weight.py`
input classes: a full key; an abbreviated one; two refs under one prefix; a junctioned element; no project name
guards: every element of a real capture finds its ref

## Required Fix

Resolve the ref by prefix in `bga/artifact_weight.py`, and read two refs under one prefix as none. Find a junctioned
element under its own project's name.

## Out of Scope

Putting the full key in `graph.json`.

## Acceptance Test

`tests/unit/test_an_abbreviated_key_finds_its_artifact.py` finds every ref of a real capture from its own `graph.json`;
a mutation back to the exact join reddens it.

## Outcome (round 244, 2026-12-22) — 🟢 Done

**Premise:** held, on BuildStream 2.8.2 in this container.

### The gap, measured

```text
$ bga extract --artifact-weights --format wrapped . build.log out    # tests/fixtures/cutoff_pair/before, live cache
  every element  {"files_bytes": null, "source": "ref_absent"}, run_unique_bytes 0
```

### After

```text
$ the same command
toolchain.bst 448038153 cas_walk    base.bst 1809 cas_walk    user.bst 1758 cas_walk
unrelated.bst 1633 cas_walk         run_unique_bytes 448043353, 768 directories read
```

### Mutations verified red and reverted (3)

| mutation | reddened |
|---|---|
| the exact join back in `find_ref` | 6 |
| `weigh_elements` back on `ref_path` | 1 |
| an ambiguous prefix answers with its first ref | 1 |

### Deviation from the Required Fix

No capture records a junction's own project name, so every project is tried for a junctioned element. Two that hold a
match read as none, never as a guess.
