# UX-3332: architecture.md sends a reader to directions.md for an argument that moved

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** UX-3340 | **Found by:** architecture review 65, 2026-12-24 | **Serves:** a reader of the design pages | **Topic:** docs | **Area:** unassigned | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_docs_links_and_commands.py`

## Motivation

`UX-3340` moved the arguments out of `directions.md` into `directions-arguments.md`. Two sentences of `architecture.md` still sent
a reader to the short page for one: what the page looked like before Direction 12, and what is argued for the two usage scenarios.

```text
$ git grep -n "looked like before the rule\|argued separately" 27e71ade2 -- docs/design/architecture.md
27e71ade2:docs/design/architecture.md:269:  argument, and what the page looked like before the rule, is
27e71ade2:docs/design/architecture.md:419:- **`docs/design/directions.md`** — where the tool should go next, argued separately for its two real usage scenarios (local optimization helper, and CI analytics/gate). Reading order: `architecture.md` (what it is) → `real-project.md` (what that felt like) → `directions.md` (what to do about it).
```

## Required Fix

Each sentence names the page that holds the argument.

## Out of Scope

The short page's own text.

## Acceptance Test

Both links resolve, by the guard over the documents' links.

## Outcome

Both name `directions-arguments.md`, the first at Direction 12's heading there.

| mutation | reddened |
|---|---|
| the link names a page that does not exist | the link guard |
| the heading's anchor loses a word | none: no guard reads a heading in another page; both were checked by hand |
