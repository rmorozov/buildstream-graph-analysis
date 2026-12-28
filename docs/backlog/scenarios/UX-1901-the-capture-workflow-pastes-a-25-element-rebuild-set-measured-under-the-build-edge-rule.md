# UX-1901: `capture-workflow.md` and the capture workflow's header paste a 25-element rebuild set counted with `wc -l`, measured under the build-edge rule `UX-1688` replaced

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** architecture review 47, 2026-12-06 | **Serves:** a reader sizing the weekly capture's cut, and the sentence "the 25 elements span 9 dependency levels" | **Topic:** docs | **Area:** unassigned | **Shape:** judgement | **Reading:** container

**Guard:** none — joined into UX-3764; the guard is that row's

## Motivation

`UX-1688` changed the closure from "every element reached over `build` edges" to "every element whose cache key covers a
cut" and edited the sentences around the block, not the block:

```text
$ sed -n 136,137p docs/design/capture-workflow.md
    --cut components/ninja.bst --cut components/libxml2.bst | wc -l
25
$ grep -n "The 25 elements\|default cut set is 25" docs/design/capture-workflow.md .github/workflows/real-project-capture.yml
docs/design/capture-workflow.md:145:it. The 25 elements span 9 dependency levels and six element kinds
.github/workflows/real-project-capture.yml:43:# The default cut set is 25 elements over 9 levels spanning six element
$ grep -rln "python3-flit-core" --include=*.json --include=*.txt . | grep -v "^./docs/backlog\|^./.git/"
$                                          # no graph to re-run it on
```

The rule changes a count whenever a cut's runtime dependent is itself a build dependency of something (a hand-built
`lib -runtime-> app -build-> top`, cut at `lib`, old module from `0cb93d01` against the tree's):

```text
old ['lib.bst']
new ['lib.bst', 'top.bst']
```

Whether the nine fdsdk cuts' set grew is not measured anywhere: `UX-1688`'s Outcome re-ran only the synthetic cases, and the
capture workflow's own `wc -l < capture/rebuild-set.txt` (`real-project-capture.yml:357`) prints the number on each run.

## Decomposition

surfaces: `docs/design/capture-workflow.md:127-145`, `.github/workflows/real-project-capture.yml:43`
guards: none reads the 25
gap: a pasted figure with no date, derived from a rule that has since changed
track: judgement — the number comes from a capture's `rebuild-set.txt`, so it needs a run this repository does not hold

## Required Fix

The block and the two sentences carry the count from the first capture after `UX-1688` (its `rebuild-set.txt` line
count, and the dependency levels re-read from it), dated; or are marked as measured under the build-edge rule on a named
date. A guard reads the `25` in the doc against the workflow comment so the two copies cannot differ.

## Out of Scope

Re-deriving the cut set the workflow should use; the rule itself (`UX-1688`).

## Acceptance Test

`grep -n "25" docs/design/capture-workflow.md .github/workflows/real-project-capture.yml` names a count that a dated
capture's `rebuild-set.txt` reads, or names the rule it was measured under.

## Outcome (round 325, 2026-12-26) — 🟢 Done

Joined into [`UX-3764`](UX-3764-design-pages-and-round-history-say-what-is-no-longer-so.md), which carries the common cause (`UX-3751`). No code changed, so no mutation.

Read again on `e9256cf33` (stands-read): grep of the document and workflow header; no newer count or date added.

```text
capture-workflow.md: ... | wc -l  -> 25 ; :145 The 25 elements span 9 dependency levels
real-project-capture.yml:43  # The default cut set is 25 elements over 9 levels
```
