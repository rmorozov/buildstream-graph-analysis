# UX-2592: `bga bundle --anonymize` refuses a current capture, on value paths the policy never learned

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** UX-1807, round 244, 2026-12-22 | **Serves:** R4, R5 | **Topic:** capture | **Area:** bga | **Shape:** bounded | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

On a snapshot taken by this tree (BuildStream 2.8.2, six elements, jobserver off):

```text
$ bga bundle --export @last --anonymize -o x.bundle
Error: 18 value paths the disclosure policy does not clear, so nothing was written:
  run/graph.json: cache_fingerprint: not named by the policy
  plane2.json: cache_key_set, jobserver, jobserver_seed, jobserver_auth, jobserver_pool, jobserver_gate, ...
  host-samples.jsonl: affine_busy_jiffies, affine_total_jiffies, affine_cores
```

It fails closed, so nothing leaks, but the flag is unusable. `test_every_exported_value_path_declares_what_it_discloses.py`
reads committed fixtures, and none carries these keys: each was added to a producer after its fixture was taken.

## Decomposition

surfaces: `bga/disclosure.py`, the policy guard
input classes: each document of a snapshot this tree writes, jobserver on and off, with and without Plane 2
guards: the policy names every path the current producers write

## Required Fix

Name the 18 paths in `bga/disclosure.py`, and give the guard a population the producers write: a capture made by the
tree under test, not a fixture frozen before the key existed.

## Out of Scope

Changing what the policy keeps for a path it already names.

## Acceptance Test

`tests/unit/test_every_exported_value_path_declares_what_it_discloses.py` reads documents the current producers write,
and reddens when a producer gains a key `bga/disclosure.py` does not name. A real snapshot exports with `--anonymize`.
