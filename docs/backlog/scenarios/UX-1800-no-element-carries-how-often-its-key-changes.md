# UX-1800: no element carries how often its key changes, so blast is priced as if every element changed equally often

**Priority:** High | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** Ruslan's element-splitting thread, 2026-12-05 ([graph-narrowing.md](../../design/graph-narrowing.md); prototype in /mnt/project-files/element-splitting-2026-12-05/) | **Serves:** R3, R8 | **Topic:** analysis | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

`bga blast` and `exposure` (`UX-1578`) rank by how far a change reaches, never by how often one comes. On freedesktop-sdk's last year the widest-reaching elements were not the costly ones: interface elements re-keyed half the project in 13 of 224 such commits, build tools in 136 (Direction 21). The prototype `churn.py` replays a project's git log per commit: each changed file maps to the elements whose key it feeds (the `.bst`, its `(@)` includes, its `local` and `patch` paths), and the commit re-keys the union of their trigger sets. On fdsdk `cc867253` since 2025-12-05: 2,610 non-merge commits read, 12 tree-wide set apart, 2,598 replayed, 2,482 keying at least one element, 224 re-keying at least half of 1,102 elements, 451,818 re-keyed builds. Its first draft dropped `(>)` list directives and read `cmake-stage1`'s blast as 0 instead of 757.

## Decomposition

Surfaces: a new history reader in `bga/` beside `bga/sources.py`; the file-to-element map from `tools.bst_extract_run.build_source_inventory` plus the include files it does not cover; `compute_rebuild_triggers` (`bga/graph/edg.py`); a `bga` subcommand or a `blast` flag, the architect's call. Input classes: a `.bst` edit; an `(@)` include shared by several elements; `(>)`, `(<)`, `(=)` list directives; a `(?)` conditional on the target arch; a `local` or `patch` path; a tree-wide commit (`project.conf`, or over 400 files); a merge commit.

## Required Fix

Given a project checkout and a revision window, publish per element: commits that touched its key directly, commits that re-keyed it through the trigger rule, and the window's length; and per commit: the elements it re-keyed. Tree-wide commits are counted and set apart, never dropped silently. The graph is today's, applied to the window, and the output says so. The same map run on one diff prints its re-keyed set as a target list, so a review build can resolve and build only that set (the per-invocation tax of Direction 21).

## Out of Scope

Per-commit graph reconstruction (the graph as of each commit). Durations, which `UX-1801` joins. Mapping upstream source repositories' history, which `UX-1804` reads.

## Acceptance Test

On fdsdk at `cc867253`, window since 2025-12-05, x86_64: 2,610 non-merge commits read, 12 tree-wide set apart, 2,598 replayed, 2,482 keying an element, 224 re-keying at least 551 elements, 451,818 re-keyed builds, `components/_private/cmake-stage1.bst` reaches 757. A committed three-commit fixture project in `tests/unit/` holds an include shared by two elements and a `(>)` list; a mutation that ignores `(>)` reddens it, and the fixture's last diff prints the two sharing elements and their trigger set as its target list.
