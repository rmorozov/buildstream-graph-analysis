# UX-3747: no shell script is linted, the wrappers in the user's sandbox included

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the quality gates audit of 2026-09-29, draft G3; the triage of proposals never filed, 2026-12-26 (Ruslan's choice; round 324) | **Serves:** R4 | **Topic:** guards | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open, no guard named yet

## Motivation

bga puts shell wrappers for `make`, `ninja`, `ctest`, the compilers and the linkers into the user's sandbox (`tools/jobserver/client/wrappers/`). `make lint` runs ruff and
PyMarkdown; no workflow or make target names `shellcheck`, and faults in these scripts are still found by attack passes.

## Decomposition

surfaces: `Makefile` `lint`, `pyproject.toml`'s dev extra and the lock, the wrappers
inputs: `sh` scripts with no suffix; sourced `_common.sh`; bash scripts under `tools/`
track: judgement: which findings hold for dash and bash and which are switched off, with a reason each

## Required Fix

`make lint` runs a pinned `shellcheck` over the shipped wrappers and `tools/*.sh`, each switched-off code with its reason.

## Out of Scope

The examples' and audits' scripts and the workflow files: they run on no user's host.

## Acceptance Test

An unquoted variable planted in `make`'s wrapper turns `make lint` red; the tree is clean; a new wrapper without a suffix is covered without editing a list.
