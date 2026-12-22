# UX-2231: a refused patched snapshot leaves a run directory naming the version it disproved

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** breaker on round 224's merged head, 2026-12-18 | **Serves:** R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

`take_snapshot(..., bst_patch_version="2.8.2")` with the tracer's preflight reading 2.8.3 refuses ("nothing was
captured", exit 2) yet keeps `.bga/runs/<stamp>/`, holding only `capture-context.txt` ending
`bst_patch: jobserver 2.8.2` - the version the preflight disproved. `bga-snapshot --list` counts it, and snapshot
`main` then prints "Re-run with --diagnose", which records nothing about a version refusal. `UX-1322`'s cleanup
(`tools/bga_snapshot.py` `main`, after `take_snapshot`) removes the directory only for a non-bst command; a bst
command refused before any build has no such path. The path is older than `UX-2223`; the version refusal is its new
trigger.

## Decomposition

surfaces: `tools/bga_snapshot.py` `main`'s post-`take_snapshot` cleanup
input classes: a bst command whose tracer refuses the patch version before any build; a bst command that built
journey: `capture` (`bga-snapshot --bst-patch jobserver`) -> `--list`
guards: the refused run leaves no directory and no `--diagnose` hint; a run that built keeps its directory

## Required Fix

A snapshot whose tracer refused before any `bst build` ran (no wrapped log, the refusal's exit) is removed as
`UX-1322`'s non-bst case is, with the tracer's refusal the last line, not "Re-run with --diagnose".

## Out of Scope

The preflight's version read itself (`UX-2223`); `--diagnose`'s content for a build that did run.

## Acceptance Test

`main` over a stand-in tracer that refuses with `nothing was captured` and exit 2 for a bst command leaves no
directory under `.bga/runs/`, `--list` counts 0, and stderr carries no "Re-run with --diagnose"; a stand-in that
writes the wrapped log keeps its directory.

## Decision

The session's, 2026-12-22, on main 64df99f03 (round 242, lane U).

- `tools/bga_snapshot.py` `main`'s `UX-1322` branch also takes a bst command when no wrapped log exists **and** the
  tracer's status is 2, its own refusal code. `run_wrapped` writes the log's header before it starts bst, so no
  log is no build. An interrupt before the build (130, 143) keeps its directory and its message.
- The branch prints `Nothing was kept: ... was removed.` before the tracer's refusal is lost: the refusal must be the
  last line of stderr, so for a bst command the removal is silent or comes first.

Declined: matching the refusal's text; a status and a missing file are what the tracer already promises.
