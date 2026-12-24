# UX-3451: `bga blast --no-cost` reads the `.bst` files where `bst` is missing

**Priority:** Medium | **Status:** ⚪ Not Started | **Found by:** the documentation walk of 2026-12-24 | **Serves:** R1, R2 | **Topic:** analysis | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_blast_reads_the_files_where_bst_is_missing.py`

## Motivation

With no snapshot, `bga blast ELEMENT --no-cost` runs `bst show` and refuses where `bst` is not installed. `bga churn`
reads the same graph from the `.bst` files on the same machine.

## Decomposition

surfaces: `bga blast` text and JSON (`read_from`), its help, `docs/guides/cli.md`, `docs/guides/json-contracts.md`
inputs: an element, a path, an include, a link, a junction, an element behind one, a path in its checkout; options;
an unreadable dependency; `--target`
journey: a developer on a laptop without BuildStream asks what a change rebuilds
gap: the reader exists (`UX-1800`) and `blast` does not use it

## Required Fix

Where no snapshot exists and `bst` is not on PATH, answer from `ProjectGraph`; say so, say that it is an upper bound and
why, and name what could not be read. `read_from` is `files`.

## Out of Scope

A project that `bst` is there for and cannot load: that error is the answer. Elements behind a junction: not read.

## Acceptance Test

Each input class against the set it rebuilds. On random projects, no element whose real cache key moves when a file or
a ref is edited is missing from the answer, unless the answer says that one can be (`docs/audits/data/round-300/`).
Mutations: the fallback removed; the junction's users not counted; the bound not said.
