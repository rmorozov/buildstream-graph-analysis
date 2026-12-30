# UX-2282: blast radius is checked against what real bst rebuilds after one touched element

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** UX-2275 | **Found by:** Ruslan, 2026-12-18 (the scenario lab thread: "can this also be handy in our what-if analysis scenarios?", then "yes, let's file new rows") | **Serves:** R4, R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_blast_is_what_buildstream_rekeyed.py`

## Motivation

The scenario lab (UX-2270) runs real tools with fake work at N virtual cores. Here it serves what-if analysis:
`bga blast` (`bga/blast.py`) says what rebuilds if an element, path or url is touched. The lab can touch one element of a generated project, rebuild with real bst, and read what bst actually rebuilt, so bga's blast set is checked against BuildStream's own cache keys.

## Decomposition

surfaces: tools/vcpu/lab.py (a touch-and-rebuild step), bga/blast.py (read only)
guards: none yet; the architect names them
gap: no check of this what-if against a run of the real tools
track: an architect shapes it after UX-2275 lands

## Required Fix

Per touched element, bga's blast set beside bst's rebuilt set, any difference named in both directions. The architect's Decision names the files, the guard, the mutation and the bound.

## Out of Scope

Speed claims and calibration to a real host (UX-2270); contention, which fake work cannot model.

## Acceptance Test

On a `layered` topology, touching one mid-layer element gives a rebuilt set equal to `bga blast`'s closure; the guard goes red under the Decision's mutation.

## Decision

```text
Route:     real commits in place of a generated project. The rehearsals of rounds 344, 348 and 352 built 73 commits of
           freedesktop-sdk, and each job printed the elements whose key BuildStream moved, by `bst show` before and after.
           `bga blast` is asked with each file of the commit; the union of its answers is held against that list
Files:     docs/audits/data/round-358/blast_by_commit.py; tests/fixtures/blast_on_real_reviews.json (two graphs, 73
           commits); docs/cases/what-a-change-rebuilds.md; tests/unit/test_a_case_carries_both_captures.py takes the page
Guard:     tests/unit/test_blast_is_what_buildstream_rekeyed.py - the closure of each commit's elements is BuildStream's list,
           but for three commits named with their sizes; the page's numbers are the fixture's
Mutation:  `compute_rekeyed` follows a runtime-only edge as a rebuild; it stops at the first level
Rejected:  the lab's `layered` topology: a graph we generate asks only what we thought of, and has no filters, no runtime-only
           edges in odd places, no includes. The real ones have them
```

## Outcome (round 358, 2026-12-30)

```text
$ PYTHONPATH=. python3 docs/audits/data/round-358/blast_by_commit.py FDSDK BUNDLES
348 a56f991a 66 58 too many [8 elements] missed []
352 efeb09ef 41 39 too many [2 elements] missed []
352 ebf39077 4 4 too many [] missed [] not judged: [project.conf and three files it includes]
352 aa15c039 10 11 too many [] missed ['components/vim.bst']
73 reviews, exact in 69; re-keyed 4 to 131

$ python3 -m pytest -q tests/unit/test_blast_is_what_buildstream_rekeyed.py tests/unit/test_a_case_carries_both_captures.py
5 passed
```

71 of the 73 built to the end, and each built exactly the elements BuildStream had re-keyed. The four that differ: an edit of runtime dependencies alone, a new download address for the same version, `project.conf`, which `bga blast` refuses to judge, and an element that came into the graph with the change.

| mutation | red |
|---|---|
| a runtime-only edge counts as a rebuild (`compute_rekeyed`) | 45 more commits differ |
| only the first level is followed | nearly every commit differs |
| the page's `**Built:**` line dropped | the case guard |

**Deviation:** the Acceptance Test asked for a generated `layered` project in the lab. Real commits ask more: includes, filters, and edges that count at run time only. The lab step is not built.
