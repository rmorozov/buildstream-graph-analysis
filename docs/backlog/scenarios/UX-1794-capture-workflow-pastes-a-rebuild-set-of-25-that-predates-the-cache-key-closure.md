# UX-1794: `capture-workflow.md` pastes a rebuild set of 25 elements, nine levels and six kinds, drawn before `UX-1688`'s cache-key closure, with no date

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** round 203's review pass, 2026-12-05 | **Serves:** a reader choosing cuts for a capture from the document's example | **Topic:** docs | **Area:** unassigned | **Shape:** judgement | **Reading:** container

**Guard:** none — joined into UX-3764; the guard is that row's

## Motivation

`docs/design/capture-workflow.md:131-137` pastes `bga rebuild-set graph.json --cut ... | wc -l` printing `25`, and
`:145` says "the 25 elements span 9 dependency levels and six element kinds" with a named chain. `UX-1688` changed
the closure from build edges only to every path whose last edge is `build`: the new set contains the old one and can
only be larger. Its Outcome re-ran the toy graphs and the doc's prose, and not this block.

```text
$ git grep -l "components/libxml2.bst" -- '*.json' '*.txt'
$
$ git grep -n "^25$" -- docs/design/capture-workflow.md
docs/design/capture-workflow.md:137:25
```

The freedesktop-sdk `graph.json` the block was drawn from is in no file of the tree (a capture ref holds `run/graph.json`;
this review did not fetch one, so the new count was not measured). The block carries no date, so it reads as a
claim and not as a record (`review` skill, section 2).

## Decomposition

surfaces: `docs/design/capture-workflow.md:131-150`
guards: none
gap: the block is a measurement on an input the tree does not hold
track: judgement — re-run on a fetched capture ref, or date the block as the pre-`UX-1688` record

## Required Fix

The block re-run on the newest `captures/` ref's `run/graph.json` with its figures (count, levels, kinds, the chain)
re-read; or labelled "before `UX-1688`, 2026-12-05" with the set's growth said.

## Out of Scope

The cuts chosen; re-capturing anything.

## Acceptance Test

The block's `wc -l` equals the count from `bga rebuild-set` on a named graph, or the block carries a date and names
`UX-1688`.

## Outcome (round 325, 2026-12-26) — 🟢 Done

Joined into [`UX-3764`](UX-3764-design-pages-and-round-history-say-what-is-no-longer-so.md), which carries the common cause (`UX-3751`). No code changed, so no mutation.

Read again on `e9256cf33` (duplicate UX-1901): same pasted block as UX-1901, which also covers the workflow header.

```text
... --cut components/ninja.bst --cut components/libxml2.bst | wc -l
25
The 25 elements span 9 dependency levels and six element kinds
```
