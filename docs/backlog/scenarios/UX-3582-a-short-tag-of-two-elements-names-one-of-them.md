# UX-3582: a short tag that two elements share is taken for the name of one

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** `UX-3430`'s breaker, round 310, 2026-12-25, pre-existing | **Serves:** R1, R2 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_tag_two_elements_share_names_neither.py`

## Motivation

With `build-root: /build/%{element-name}` the shim keeps the last segment alone, so `a.bst` and `sub/a.bst` are both tagged `a.bst`. The tag is a.bst's
whole name, so a sandbox of `sub/a.bst` that nothing resolves is counted under a.bst:

```text
sub/a.bst   offered dep.bst as never read, which that sandbox alone opened
a.bst       4 processes of sub/a.bst counted as its own
```

Medium: it needs a root of the project's own and two elements with one file name.

## Decomposition

surfaces: `sole` and `_nameless_sandboxes` in `tools/bst_native_build_tracer.py`; `element_from_build_root` in the shim
inputs: a default root, where the tag is the whole name; a root of its own, one file name or two; a tag the run does not list
journey: read declared against used in a project that sets its own build root
gap: a tag is matched to whole names only, whatever root it came from
track: judgement

## Decision

`Route:` one function says whether a row's tag is one element's name. With a `project` the tag is a whole name: it is one listed element's, junctions counted. With none
it may be a name's last segments: exactly one listed name ends in it. A tag that two listed names end in names nobody, and its processes go under `unknown`,
since the shim wrote the one's whole name on them. Under a `project` a tag that ends a listed name but is not one is an unlisted element's own.
`Files:` `tools/bst_native_build_tracer.py`
`Guard:` `tests/unit/test_a_tag_two_elements_share_names_neither.py`
`Mutation:` count whole spellings alone; ignore the project; leave the processes under the tag
`Class:` product
`Invariant:` a tag names an element only when no other listed element's name could have left it
`Proof:` every pair of names of up to three segments over two spellings, under both kinds of root, against the shim's own `element_from_build_root`

## Attacks

Breaker, on the design (opus, 2026-12-26; 22 findings over the round's five rows), **new Highs: 0**. The design answers them.

1. **Medium · proxy** - a project called `buildstream` with a root of its own, `/buildstream/%{element-name}`, has a row whose `project` is an element's first directory. A: the
   project is believed only where `<project>/<tag>` spells no listed name.
2. **Medium** - a tag that is the end of one listed name alone, under a root of the project's own. A: it stays nameless, as `UX-3430` left it: an unlisted element can have it.
3. **Low · ordering** - the nameless were counted after the relabel took their tags. A: before.
4. **Medium · scale**, on the code - each sandbox was compared with every element: 17.6 s at 8,000 by 10,000. A: an index of endings, made once; 0.08 s at 8,000 by 100,000.

## Required Fix

A tag from a root that need not hold the whole name is one element's alone only when no other listed name ends in it. The row's `project` tells the two
roots apart: it is set only for `/buildstream/<project>/`. The same check spares a listed `sub/b.bst` the doubt of an unlisted `b.bst` under default roots.

## Out of Scope

What the shim records as the element's name.

## Acceptance Test

The capture above names the sandbox after neither and withholds both. Counting whole spellings alone reddens it.

## Outcome

Closed in round 327, 2026-12-26. The capture of the Motivation, main then this row:

```text
sub/a.bst   offered dep.bst as never read   -> uncovered, with a.bst
a.bst       4 processes of sub/a.bst        -> under unknown
```

The guard also spells every pair of names of up to three segments under both kinds of root through the shim's own `element_from_build_root`.

6 mutations, each red over a green baseline: rows are made up where no log of them was kept; whole spellings alone counted; the project ignored; the project believed always; the processes left under the tag; a unique end taken for
a name.

Deviation: `test_plane2_keys_a_junctioned_element_by_its_full_name.py` merged three projects' `pkgs/zlib.bst` under the short name when the log has no project. They are `unknown` now.
