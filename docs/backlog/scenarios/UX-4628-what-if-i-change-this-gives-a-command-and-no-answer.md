# UX-4628: "what if I change this" gives a command and no answer

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** UX-4624 | **Found by:** the seventh review of the two-plane page, 2026-12-31, chosen by the owner | **Serves:** R2 | **Topic:** viewer | **Area:** bga/viewer | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_the_page_answers_what_to_fix_and_change.py`

## Motivation

The chapter's rows are a sentence on one repository and "Copy a command that asks it of an element". The page holds the reach and the build work of every element, and a reader has to leave it to learn one.

## Decomposition

surfaces: `renderRebuilds` in `bga/viewer/views.js`, `gatherUnder` in `bga/viewer/chapters.js`, `captureView` and `applyView` in `bga/viewer/viewstate.js`, `bga/viewer/app.js`, styleguide §3s
inputs: an element that rebuilds none, one and many; a name that is none, a part of one or of many; no shared source; no top action; a copied link
track: mechanical

## Required Fix

In `bga/viewer/views.js` a box takes an element's name and the page says how many others rebuild and what that work took, from the published counts, with the widest element and source under it.

## Out of Scope

A path or a git address, which `bga blast` resolves.

## Acceptance Test

`tests/unit/test_the_page_answers_what_to_fix_and_change.py`: the answer is the published count and work of the element in the box, a name that is none or many says so, and a link keeps it. Mutation: the count of another field.

## Outcome (round 373, 2026-12-31) — 🟢 Done

How: `python3 -m tools.bga_view RUN --export page.html` on round 372's page and on this change. The build is `fdsdk@798668ba` of round 352, 131
elements built, a copy of which the tree does not carry.

```text
fdsdk@798668ba                                        before    after
what one element rebuilds, read on the page             none    487 of 487 elements
rows of the chapter, open                                  3        2
```

The box opens on the first fix, gtk3: 11 other elements, 18.2 minutes of measured build work. The names are written into the page's list only when a
reader is at the box, so the page does not hold each of them once more.

| mutation | reddened |
|---|---|
| the box opens on the widest element | `test_the_page_answers_what_to_fix_and_change.py`, its published reach |
| the bar is full for every element | the same |
| a part of many names picks the first | the same, none or many |
| a name that is none says nothing | the same |
| the widest source is lost | the same, the widest |
| the rest stands loose | the same, one fold |
| a link does not carry the name | the same, a link |
| a link's name is not read | the same |
| paper does not name the element | the same, paper |
| the widest source of an empty list | the same, shares no source |

On paper the box prints nothing, so *11 other elements rebuild* did not say of which. The sentence now starts with the name there.

The last was found in review of the pull request: a build no two elements of which share a source publishes `resource_blast.rows` empty, and reducing it left a
reader with *Could not load this run* and no page.

**Deviation from the Required Fix:** none.
