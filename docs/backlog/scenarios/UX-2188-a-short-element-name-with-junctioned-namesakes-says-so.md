# UX-2188: a short element name with junctioned namesakes says so

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** junction docs audit (2026-12-15) | **Serves:** R1, R3 | **Topic:** analysis | **Area:** bga | **Shape:** judgement | **Reading:** container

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
