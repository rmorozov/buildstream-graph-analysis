# UX-1805: no reading says which source subtrees an element's build opened, so a subtree-keyed source cannot be sized

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** Ruslan's element-splitting thread, 2026-12-05 ([graph-narrowing.md](../../design/graph-narrowing.md); prototype in /mnt/project-files/element-splitting-2026-12-05/) | **Serves:** R3, R2 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

One repository feeding several elements narrows nothing today: `git_repo` keys on `{ref}`. A source keyed on the git tree ids of declared paths would, if the build reads only those paths. The kernel's `headers_install` reads `Makefile`, `scripts/` and generated tables as well as `include/uapi`, so an honest subtree key may move almost as often as the ref. Plane 2 records every open under the source directory; `UX-1573` attributes compiler CPU by path, not opens by subtree.

## Decomposition

Surfaces: the Plane 2 open reader; the element's source staging directory from the build log; a published per-element subtree table. Input classes: opens under the staged source; opens under the build directory of an out-of-tree build, which count against no subtree and are reported as one build-directory line; a file opened only by a configure probe; a symlinked source path.

## Required Fix

Per element, the set of top-level and second-level source subtrees its build opened, with open counts, and the subtrees staged but never opened.

## Out of Scope

Writing the subtree-keyed source plugin. Mapping subtrees to git tree ids.

## Acceptance Test

On a `bst-examples` capture of a multi-directory source, the table names the opened subtrees and the unopened ones; an out-of-tree build reads its generated files on the build-directory line and not under any source subtree; a mutation that attributes build-directory opens to the source root reddens it.
