# UX-2855: five messages stop the reader without a command that works

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the outsider walk's round 5, 2026-12-23 (`/mnt/project-files/outsider-walk-2026-12-23/`) | **Serves:** R1 | **Topic:** analysis | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

1. `bga whatif RUN` with nothing selected refuses and does not name `--element` or `--drop-edge`.

2. `bga analyze --plane2 REPORT` ends with "Next: bga correlate E/run", which then says the run has no Plane 2 report.

3. `bga doctor` fails on "No package metadata was found for buildstream-plugins" and its remedy is not `pip install
buildstream-plugins`.

4. `bga blast` without a cost prints the whole `bst` log as its error.

5. The pruning question asks the target stack `all.bst` whether it needs `m131.bst`, a member it exists to list.

## Decomposition

surfaces: the five messages' sites in `bga/cli.py`, `bga/findings.py` and the doctor
inputs: each case above
journey: the first hour with the tool
gap: each costs a newcomer a search the tool could have saved

## Required Fix

Each message ends in a command that works from where the reader is. The stack is left out of the question.

## Out of Scope

Rewording other messages.

## Acceptance Test

One case per item runs the printed command and it exits 0, or the wrong question is absent; restoring each old message
reddens its case.
