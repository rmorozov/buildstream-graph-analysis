# UX-2592: `bga bundle --anonymize` refuses a current capture, on value paths the policy never learned

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** UX-1807, round 244, 2026-12-22 | **Serves:** R4, R5 | **Topic:** capture | **Area:** bga | **Shape:** bounded | **Reading:** container

**Guard:** `tests/unit/test_every_exported_value_path_declares_what_it_discloses.py`, `tests/unit/test_a_real_snapshot_exports_anonymized.py`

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

## Outcome (round 253, 2026-12-22)

Six real snapshots taken by this tree on BuildStream 2.8.2: jobserver off, auto, auto with `--bst-patch`, one run to provoke an
escape (the report holds none), one planned and one admitted. `disclosure.gaps` over every member:

```text
before   18 to 30 value paths refused, on all six
after    0 on all six
```

`cache_fingerprint`, `cache_key_set`, `redundant_operations[].element_count`, `cpu_time.per_element_series` and the three
`affine_*` counters are named, each with a class. A target name and a ref are pseudonyms, a cache key is re-keyed.

The guard's population is now `tests/unit/_current_capture.py`: the jobserver block, the fingerprint, the CPU series and the
host samples come from their producers in this tree, and the keys the tracer sets on its report are read from its source. `test_a_real_snapshot_exports_anonymized.py` takes a real snapshot
with and without the jobserver, exports it, and reads the decoded bundle for the project's names (`bst` cell).

All six bundles load on another store, and `bga analyze` finds the same findings on both sides (20, 18, 19, 11, 17, 18).
Naming the paths was not enough to write one: `UX-2710`, `UX-2711` and `UX-2712` are what the real captures showed next.

| mutation | reddens |
|---|---|
| a jobserver key dropped from the policy | policy guard |
| `cache_fingerprint.targets[]` dropped | policy guard |
| `affine_cores` dropped | policy guard |
| an array of any length accepted | policy guard |
| a new key set on the tracer's report | policy guard |

Left open: `UX-2713` (a rename moves the recommended builders), `UX-2714` (the raw logs keep the date), `UX-2715`
(a string at a measurement path travels).

```text
make lint                                  clean
touching selection, 83 files, -n 3         4,066 pass, 7 red (two pins, five without /usr/bin/time)
the 7, and every export file, after        710 pass
the two real snapshots (bst cell)          2 passed in 10.09s
mutations                                  26 of 26 red
```

Deviation: the policy, the shift and the redraw share `bga/bundle.py`, so this round's six rows land in one commit.
