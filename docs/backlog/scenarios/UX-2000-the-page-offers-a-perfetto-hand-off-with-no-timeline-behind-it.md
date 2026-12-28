# UX-2000: the page offers a Perfetto hand-off with no timeline behind it

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** walk seed 8 (2026-12-07) | **Serves:** R6 | **Topic:** viewer | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** none — read again on `e9256cf33` and gone; no code changed here

## Decomposition

Input classes: export with a trace, without one. Journey: extends walk seed 7's perfetto class.

## Motivation

On an export of `tests/fixtures/same_build_twice_incremental/run` (census `trace: none`, the export notice "No Perfetto timeline in it"):
the button "Open timeline in Perfetto" is enabled with no title and a click changes nothing (URL, height, nodes, text);
the census counts 64 `a` "ui.perfetto.dev" links and the one titled "Open ui.perfetto.dev on this trace, if the tab-to-tab
hand-off did not" has `href="#"`. Seed 7 saw the same on `macro_micro` (210 links).

## Required Fix

With no timeline, the hand-off controls are absent or disabled with a reason a reader can see.

## Out of Scope

Building a timeline from Plane 1 alone.

## Acceptance Test

The export above carries no enabled Perfetto control that does nothing; one with a trace keeps them. A mutation that
always renders them reddens it.

## Outcome (round 325, 2026-12-26) — 🟢 Done

No longer happens on main. No code changed in this round, so no mutation.

Read again on `e9256cf33` (gone): Exported same_build_twice_incremental and probed it in headless Chrome: the actions block is hidden, no visible Perfetto control (app.js:988 gates on has_timeline).

```text
has_timeline: false
PROBE {"disabled":false,"visible":false,"actionsHidden":true,"otherVisible":[]}
```

Control: none - the export at the row's filing commit 284266505 reads the same (hidden); the row's census counted hidden DOM nodes
