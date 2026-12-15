# UX-2188: a short element name with junctioned namesakes says so

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** junction docs audit (2026-12-15) | **Serves:** R1, R3 | **Topic:** analysis | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_short_name_names_its_junctioned_namesakes.py`

## Motivation

On a project where three projects each ship `pkgs/zlib.bst`, `bga blast pkgs/zlib.bst` answers
for the top project's (3 rebuilt) and never says that the bottom project's rebuilds 11. UX-1330
offers the qualified match only when there is no top-level one.

## Decomposition

Input classes: a top-level name with junctioned namesakes; one with none; a qualified name; a short
name only a junction ships (UX-1330's, unchanged). Journey: `bga blast NAME`, `bga whatif --element NAME`.

## Required Fix

When a top-level element name also ends a junction-qualified one, `blast` and `whatif --element`
answer for the name typed and add one line naming the others.

## Out of Scope

Changing which element a typed name resolves to.

## Acceptance Test

A graph with `pkgs/zlib.bst` and `j.bst:pkgs/zlib.bst`: both commands print the namesake line for
`pkgs/zlib.bst`, and none for a name nothing else ends with (container).

## Outcome (round 221, 2026-12-15)

**Gap measured.** `main` at `336d4d30d`: `bga blast pkgs/zlib.bst` on the `make-acme.sh` stand-in answered for the
top project's element with no word of the two junctioned ones; `whatif` the same. The guard's C1 row is that state.

**Close measured.** Same stand-in, bst 2.8.2, this branch:

```text
$ bga blast pkgs/zlib.bst
Blast radius: pkgs/zlib.bst
  This is the top project's; junctions ship the same name too: junctions/platform.bst:junctions/base.bst:pkgs/zlib.bst, junctions/platform.bst:pkgs/zlib.bst
tests/unit/test_a_short_name_names_its_junctioned_namesakes.py: 4 passed
```

| Mutation (`bga/whatif.py`, `bga/blast.py`) | Red |
|---|---|
| C1 `namesakes` returns `[]` | 2 of 4 |
| C2 the name itself counted among its namesakes | 3 |
| C3 blast's line dropped | 1 |
| C4 whatif's line dropped | 1 |
| C5 a qualified name also gets namesakes | 0: equivalent, no qualified uid ends with another qualified uid in the fixture |

Deviation: `namesakes` is a new optional key in both JSON contracts; `json-contracts.md` 658 -> 659 keys.
