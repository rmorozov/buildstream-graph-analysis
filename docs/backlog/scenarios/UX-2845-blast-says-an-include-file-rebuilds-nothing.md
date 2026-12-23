# UX-2845: `bga blast` says an include file, `project.conf` or a misspelt path rebuilds nothing

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the outsider walk's round 5, 2026-12-23 (`/mnt/project-files/outsider-walk-2026-12-23/`) | **Serves:** R2, R3 | **Topic:** analysis | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

On a freedesktop-sdk capture and its clone:

```text
path                           bga blast            bga churn --diff
elements/include/git.yml       "rebuilds nothing"     616 elements
elements/include/linux.yml     "rebuilds nothing"     262
elements/include/python3.yml   "rebuilds nothing"   1,045
```

The sentence is "Nothing in this run sources it. Touching it rebuilds nothing here." `project.conf` gets it, and so do
`nosuch/typo.yml` and `elements/nosuch.bst`, which exist nowhere; a bare `nosuch.bst` is refused properly. The served
page's search shows "Rebuilds 0" for `project.conf` and for `nosuch.bst`. `UX-1321` removed the same claim for a
junction and `UX-178` for an element.

## Decomposition

surfaces: `bga/blast.py`'s no-match answer, the served page's search
inputs: an include, `project.conf`, a path that does not exist, an element file, a source file, a run with no project beside it
journey: what will this change rebuild; extends `UX-1321`
gap: a false zero is given for the files with the widest reach

## Required Fix

With the project beside the run, an include or `project.conf` is answered with churn's reader. Without it the answer
is that the run cannot say, naming `bga churn --diff`. A path that exists nowhere is reported as not found.

## Out of Scope

Rewriting blast on churn's graph.

## Acceptance Test

Each of the four inputs above gets its own answer on a small project, on the command line and on the served page, and
none contains "rebuilds nothing". Restoring the shared sentence reddens it.
