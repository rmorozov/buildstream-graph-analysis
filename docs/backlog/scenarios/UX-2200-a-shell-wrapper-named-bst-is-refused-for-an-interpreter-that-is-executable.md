# UX-2200: a shell wrapper named `bst` is refused for an interpreter that is executable

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** walk seed 11, finding 5 (2026-12-16) | **Serves:** R2 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write (`test_a_refused_bst_names_why.py`)

## Motivation

`--bst-patch` refuses a `#!/bin/sh` wrapper named `bst` with "(its interpreter is not an executable path); name the
venv's bin/bst after --". `/bin/sh` is an executable path; the refusal is right and its reason is not. A wrapper
under any other name gets only "needs `bst` itself after --, not a wrapper command", with no remedy, while the
not-found, `#!`-with-arguments and ELF refusals all carry it.

## Decomposition

Input classes: a POSIX shell wrapper; a wrapper not named `bst`; a nix wrapper. Journey: `bga capture run ...
--bst-patch jobserver -- <wrapper>`.

## Required Fix

Each refusal says what it read (a shell script, not BuildStream's console script) and names the venv's `bin/bst`.

## Out of Scope

Accepting wrappers; the launcher refuses them by design (`UX-2212`).

## Acceptance Test

A `/bin/sh` wrapper named `bst`, and one named otherwise, are refused naming the shell and the remedy (container).
