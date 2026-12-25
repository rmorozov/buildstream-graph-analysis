# UX-3430: a sandbox nothing names leaves its element's dependencies "never read"

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** `UX-3088`'s breaker, round 299, 2026-12-24, pre-existing | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_an_element_that_may_own_a_nameless_sandbox_is_not_judged.py`

## Motivation

`UX-3088` withholds declared against used from an element that may own a nameless sandbox of a reused shim pid. A nameless sandbox with a pid of
its own does the same harm. a.bst ran two sandboxes under a project-wide build root; the second, which alone read dep.bst, logged no commands and
two elements were building:

```text
invocation_correlation.ambiguous   ["8"]
by_element                         {"buildstream-build": 4, "a.bst": 3}
unused_candidates                  a.bst: 0 of 4 files staged by dep.bst were opened during a.bst's build
uncovered_elements                 []
```

## Decomposition

surfaces: `_doubt_the_opens` and its caller in `tools/bst_native_build_tracer.py`
inputs: a sandbox ambiguous, unmatched, or ruled out by the logs; one with commands and one without; no sandbox unnamed
journey: read "never read" on a project with one build root, and drop the edge
gap: the correlation counts what it could not name, and the verdict beside it does not ask
track: judgement

## Decision

`Route:` a sandbox is nameless when nothing resolved it and its `dir_tag` is not one element's alone. Each element that may own one (`_could_be`:
building when it began, less those whose whole logs hold other commands) is uncovered, whatever the pid. Measured first, as asked: a real capture of
freedesktop-sdk (107 sandboxes, 103 elements, one `build-root`) withholds none, since all are named; with one element's log lost, 0 to 2 at the median and
20 at most; with one sandbox's commands unrecorded, 6 at the median and 15 at most; the true owner is always among them.
`Files:` `tools/bst_native_build_tracer.py`
`Guard:` `tests/unit/test_an_element_that_may_own_a_nameless_sandbox_is_not_judged.py`
`Mutation:` ask only the reused pids; take any tag for a name; doubt every element
`Class:` product
`Invariant:` no dependency is offered as never read for an element that may own a sandbox whose opened paths stand under no element's name
`Proof:` over the real captures, for each sandbox left nameless its owner is among the doubted

## Attacks

- High: a plugin runs a sandbox with no label, so no log holds its commands and every whole log rules its own element out; nobody was doubted. Taken: all
  that were building then. Asking whose logged commands no sandbox carried picks a wrong one when a row is lost.
- High: integration sandboxes have no `--dir`; elements that start together over one base share their commands, and every one would be uncovered. Taken:
  they withhold only the dependencies whose files such a sandbox opened.
- Medium: a tag that spells a junction's element, or one with a `command-subdir`, names its owner. Taken: that element alone is doubted,
  whether the run lists it or not; one that spells the tail of a listed name is that element's.
- Medium: with no Plane 1 no element is known. Taken: a `.bst` tag is a name there.
- High: a sandbox whose program the hook never entered opened paths nobody saw. Taken: such a sandbox withholds the element, not only the paths.
  Its cost: an integration sandbox that nothing names and that ran the static `ldconfig` withholds each element building then. `ldconfig` reads the
  libraries it indexes, so that is right.
- Medium: a sandbox no log describes is named after the one element beside it whose log was cut. `UX-1399`'s rule, so not this row's: filed as `UX-3581`.
- High: a short tag that is one element's whole name and the tail of another's names the first. Older than this row: filed as `UX-3582`.
- High: a sandbox that is named and left no trace record, or left records and no row. Not this row's: filed as `UX-3580`.

## Required Fix

An element that may own a sandbox no name was found for, whatever its pid, is listed as uncovered. Measure first how many elements that withholds on a real
project-wide capture: one nameless sandbox in a wide build may doubt every element building beside it.

## Out of Scope

Naming more sandboxes.

## Acceptance Test

The capture above lists a.bst as uncovered and proposes no dependency; with the second sandbox named it is judged. Asking only the reused pids reddens it.

## Outcome

Closed in round 310, 2026-12-25. Measured first, as asked: a whole real capture withholds no element; one log or digest lost withholds 0 to 6 at the median
and 30 at most of 103, and the true owner is always among them (`docs/audits/data/round-310/who_owns_it.py`). The capture above, main then this row:

```text
never read   a.bst, c.bst       -> none
uncovered    none               -> a.bst, b.bst, c.bst
```

21 mutations, each red: the reused pids only; any tag a name, or none; every element doubted, or none, when no log holds the commands; whole logs not asked;
the tail of a name taken for a name, or any tail; a spelled tag ignored, or an unlisted one any element's, or nameless; coverage not told, or partial taken
for whole; a sandbox with no `--dir` withholds all, is whole when cut short, or is asked with a reused pid; what it opened not asked; no tag, or every tag,
trusted without Plane 1; the reused pid always the reason, or when one has it.

Deviation: a pinned cell of `UX-3088` named one owner when no log held the commands. That picked a wrong one when a row was lost, and is now every element
that was building. Filed: `UX-3580`, `UX-3581`, `UX-3582`.
