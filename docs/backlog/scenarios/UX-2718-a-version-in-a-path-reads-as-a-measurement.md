# UX-2718: a version directory refuses the anonymized export when a measurement has the same digits

**Priority:** High | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the real-snapshot test, round 253, 2026-12-22 | **Serves:** R5 | **Topic:** capture | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_name_spelled_like_a_build_word_exports.py`

## Motivation

The residue scan looks for every original with its separators stripped too, so `gcc/14.3.0` in a path is looked for as `1430`.
A capture with `"wall_us": 1430` is then refused: `the residue scan found original names ... capture/tail.json: 14.3.0`.
The same goes for a directory `3.13` and a duration of 3.13 s.

## Decomposition

surfaces: `bga/bundle.py`'s `residue_dictionary` and `_residue_index`
input classes: a two-part version, a three-part one, a date, a name with letters
journey: `capture` -> `bundle --anonymize`
guards: a version's digits in a measurement do not refuse; the version itself, and a compact date, still do

## Decision

`residue_dictionary` already leaves out an original that is digits alone, because a number names nothing. A decimal and a
separator-stripped form of fewer than eight digits are the same case. Eight keeps a compact date (`UX-2714`).

## Required Fix

Leave both out of the scan; a three-part version is still looked for in every spelling that has its separators.

## Out of Scope

A name with any letter in it.

## Acceptance Test

A capture with `/usr/lib/gcc/14.3.0`, `/opt/python/3.13` and measurements of 1430 and 3.13 exports; `14.3.0` left in a member refuses.

## Outcome (round 253, 2026-12-22)

```text
before   test_a_snapshot_of_a_real_build_exports_and_names_nothing[off]: residue scan ... capture/tail.json: 14.3.0
         (tail.json holds "wall_us": 1430)
after    4 runs of that test, 8 exports, none refused
```

A small capture's export holds 160 to 246 distinct four-digit numbers of 9,000, so each such version refused about one export
in forty, and a long build's far more. Mutations: scanning the short digit form, dropping every digit form, scanning decimals and
dropping three-part versions each redden the guard. Deviation: none.
