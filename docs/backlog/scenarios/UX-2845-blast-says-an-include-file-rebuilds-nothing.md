# UX-2845: `bga blast` says an include file, `project.conf` or a misspelt path rebuilds nothing

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the outsider walk's round 5, 2026-12-23 (`/mnt/project-files/outsider-walk-2026-12-23/`) | **Serves:** R2, R3 | **Topic:** analysis | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_blast_names_what_an_include_rebuilds.py`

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

## Outcome (round 264, 2026-12-23)

Where no source stages the target, blast reads the project's own files with churn's reader (`ProjectGraph.fed_by`). An
include answers as `include` with the elements that read it. Every other miss publishes one sentence, `miss`, which the
command prints and the served page shows in place of its rows of zeros. `blast/v2` gains that one key.

`python3 -m bga.cli blast TARGET /root/walk5/F/run --no-cost` in the clone beside the capture, a 126-element run:

```text
elements/include/git.yml    Read by 1 element: components/_private/git-minimal.bst
                            Rebuilds 4 elements of 126 in this build
elements/include/linux.yml  4 elements of the project read elements/include/linux.yml, none of them in this graph.
project.conf                A change to project.conf can re-key every element, and bga does not judge which ones.
nosuch/typo.yml             nosuch/typo.yml was not found: no file, element or source here has that name. Check the spelling.
elements/nosuch.bst         elements/nosuch.bst was not found: ...
outside the project         A run holds no include and no project.conf, so it cannot say what elements/include/git.yml
                            re-keys. In the project's checkout, `echo elements/include/git.yml | bga churn --diff -` answers it.
```

All five read "Touching it rebuilds nothing here." before.

`python3 -m pytest -q -n0 tests/unit/test_blast_names_what_an_include_rebuilds.py` prints `8 passed`; under each mutation:

| mutation | output |
|---|---|
| the shared sentence is restored | 7 failed, 1 passed |
| the page draws its rows of zeros | 6 failed, 2 passed |
| an include is not read | 1 failed, 7 passed |
| `project.conf` is treated as any file | 1 failed, 7 passed |

Deviation: the include is read as the project is now, not as it was when the run was captured, and the guide says so.

After review: the include reader took `project.conf`'s defaults whatever the build passed. It now takes the build's own
`--option` from the graph's record, and `read_under` names every value and whose it is. The file prints `17 passed`
beside the 19 of `UX-2850`'s; reading with the defaults again: 5 failed; saying nothing of an unrecorded option: 4 failed.

A file the reader could not read (`ProjectGraph.unreadable`) is named in `read_under` too, and no answer then says that
a change re-keys nothing; without it: 4 failed.

After the fourth review: a file can be a source, an element, an include and a part of `project.conf` at once, and blast
answered with the first of them. It now adds every reader, asks for a directory's files too, and refuses exactly where
churn does: 44 tests over 21 targets; source answers alone again: 7 failed; a directory as one name: 4 failed.
