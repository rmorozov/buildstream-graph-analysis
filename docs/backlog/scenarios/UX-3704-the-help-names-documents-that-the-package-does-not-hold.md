# UX-3704: twelve help pages and ten messages name a document by a path that the installed package does not hold

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the question test of 2026-12-25 (round 318) | **Serves:** anyone who installed the wheel | **Topic:** docs | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** tests/unit/test_the_help_names_no_file_the_package_lacks.py

## Motivation

`pip install` of the wheel holds no `.md`. Of the help pages of its commands, twelve say "docs/guides/..." or name a backlog task file, and so do ten
refusals of `compare`, `extract` and others. A reader with the package alone, or a model in its sandbox, looks for a file that is not there.

## Decomposition

surfaces: `bga/cli.py`, `bga/needs.py`, `bga/recc_findings.py`, `HELP` in eight modules of `tools/`
gap: the text was written for a checkout
track: bounded

## Required Fix

What is printed names a guide by an address that opens, or no document at all. Task files and audit rounds are not named. `bga wrap --help` says what it does instead of why it was written.

## Out of Scope

Shipping the guides in the package; docstrings and comments.

## Acceptance Test

No string of `bga/` or `tools/` outside a docstring holds `docs/` but in the project's address, and each address names a file of this tree. A path put back, or a page that is gone, reddens it.

## Outcome (round 318, 2026-12-25)

**Premise:** held; the wheel holds no `.md`.

**After:** no printed string of `bga/` or `tools/` holds a repository path. The guides that are named have their address on GitHub (`needs.DOCS`), and task
files and audit rounds are gone from help and messages, `bga cross-check --help` last.

**Mutations** (`test_the_help_names_no_file_the_package_lacks.py`): a path put back 1 failed, a page that is gone 1, the watch page 1, another address 2.
The third stayed green until the guard read f-strings too.

**Deviation:** none.
