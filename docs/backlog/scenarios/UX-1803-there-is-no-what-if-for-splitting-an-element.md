# UX-1803: the what-if can drop an edge but cannot split an element into interface and implementation

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** `UX-1800`, `UX-1802` | **Found by:** Ruslan's element-splitting thread, 2026-12-05 ([graph-narrowing.md](../../design/graph-narrowing.md); prototype in /mnt/project-files/element-splitting-2026-12-05/) | **Serves:** R3 | **Topic:** analysis | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_split_moves_only_the_consumers_that_read_the_interface.py`

## Motivation

`bga whatif --drop-edge` (`UX-1357`) answers whether an edge is worth removing. The split question is a rewrite: the consumers that read only e's interface move to a new element `e-abi`, with its own (short) duration and its own change rate, and the rebuild cost and the critical path are re-derived. Without it, a split costs a plugin, a recipe and a capture before anyone knows whether it beats decoupling an include.

## Decomposition

Surfaces: `bga/edge_whatif.py` and the `whatif` subcommand; `UX-1802`'s interface-only edges; `UX-1800`'s rates. Input classes: a consumer that reads interface only; one that also links; a consumer reaching e only through a stack; an interface element given a runtime edge back to e; e with no measured duration.

## Decision

Shaped 2026-12-24 by the session.

```text
Route:     `bga whatif --split E`: the graph rewritten with `E-abi`, a build edge from it to each consumer `UX-1802` calls
           `interface_only`, and E's edge to them kept only as the run-time half it has. `compute_rekeyed` over both graphs
           prices a change to E; `edge_whatif`'s gates and the scheduler price the full build. No third replay.
Rate:      relative: the share of E's changes that touch the interface too. The filed "E's rate" is a share of 1, at which a
           split only adds its own build, so the answer prints both ends and the share under which it pays.
Half:      an edge that does not record its run-time half is taken to have one, and that is said: it re-keys more.
Rejected:  dropping E's edge outright, as `--drop-edge` does (what stages a moved consumer still gets E at run time);
           the yearly rate from `bga churn` (needs the checkout and a history, and scales both arms alike);
           asking it with `--element` or `--drop-edge` (two rewrites, one baseline).
Contract:  additive `split` on `whatif/v1`; no bump.
Guard:     tests/unit/test_a_split_moves_only_the_consumers_that_read_the_interface.py - each figure worked by hand
Mutation:  move every consumer; move a doubted one; lose or always keep the run-time half
Class:     product
```

## Required Fix

A `whatif` mode that splits a named element: interface-only consumers re-pointed at a synthetic `e-abi` of a given duration and a given rate (default: e's rate, stated as an assumption), reporting the change in expected rebuild cost and in the critical path, and refusing with a sentence when the split would leave a runtime edge from `e-abi` to e.

## Out of Scope

Writing the recipes. The interface element's own build-tool closure, which `UX-1806` lints.

## Acceptance Test

On a fixture graph with one waist and three consumers, two interface-only, the what-if moves exactly the two and reports a lower rebuild cost at a lower rate; with a runtime edge declared back to e it refuses. A mutation that moves every consumer reddens it.

## Outcome

**The gap, measured.** `bga whatif` had `--element` and `--drop-edge`; neither says who would move, and dropping the edge prunes.

**The close, measured** on a BuildStream 2.8.1 build of one library and three consumers (gcc 14.3.0 in the sandbox, `UX-1802`'s
project), `bga snapshot --fresh-cache --trace-opens --trace-spine off -- bst --builders 2 build all.bst`, then
`bga whatif @last --split libfoo.bst`:

```text
What if libfoo.bst were split, libfoo-abi.bst holding its headers and .pc files
  Moves to libfoo-abi.bst: 1 consumer: header.bst
  Stays on libfoo.bst: copier.bst (it read more than the interface: 1 other file)
  Stays on libfoo.bst: linker.bst (it read more than the interface: 1 shared library linked)
  Builds after a change to libfoo.bst that spares its interface: 100 ms -> 100 ms, 5 -> 4 elements.
  This run measured 0 ms for 1 element it spares, so it shows no saving.
```

The sample is too small to price: `header.bst` built in under a millisecond, and the answer says that instead of a verdict. An
independent review replayed 4,000 random graphs against its own model with no figure apart, and found two consumers judged wrongly
on real builds, both guarded now: one whose build failed before its link moved, and one that takes the library through a stack was not named.

The Acceptance Test's waist (base 5 s, waist 10 s, consumers 20, 30 and 4 s, the last one links, app 1 s) reads, by hand and by the command:

```text
one change to the waist      today 65 s    spares the interface 15 s    touches it 66 s    pays under 98%
the full build, 4 builders   critical path 46 s -> 32 s;   on 1 builder 70 s -> 71 s
```

With the spine on, as `bga snapshot` runs by default, the same project moves nobody: its sandbox's `mkdir` and `cp` are static, so no
consumer's reads are known whole, and each line says so.

### Mutations verified red and reverted (44)

| # | mutation | failed of 45 |
|---|---|---|
| M1..M3 | every consumer moves; a doubted one; another dependency's rows read | 19; 1; 13 |
| M4..M6 | the run-time half dropped; always kept; an unrecorded one unsaid | 1 each |
| M7..M10 | the interface not in the cost; the rate ignored; an unpriced element unsaid; the break-even share | 3; 1; 1; 3 |
| M11..M13 | the interface builds in no time; waits as the element does; its run-time dependencies ignored | 2; 2; 1 |
| M14..M16 | only a direct cycle refused; an element not built priced; a taken name given | 1 each |
| M17..M19 | still re-keyed, defaults, an uncovered consumer unsaid | 1 each |
| M20 | an unused row of another dependency read | 1 |
| M21, M22 | the lost gates kept; the run before taken as recorded | 4; 1 |
| M23..M25 | a share over 1, endless seconds, `--split` beside `--element` accepted | 2; 1; 2 |
| M26, M27 | a consumer whose build failed moves; the failure unsaid | 2; 2 |
| M28..M31 | a stack read as a consumer; one behind it unsaid, or searched one deep; a direct one said to be behind it | 1 each |
| M32..M35 | 0 ms taken for a verdict; no saving unsaid; "at any rate" unsaid; equal costs divided | 1; 2; 1; 1 |
| M36..M39 | the element's own run-time needs unsaid, or said of given ones; Plane 2's refusal dropped; a dependency given twice | 1 each |
| M40..M44 | the list uncut, or cut in silence; a rate rounded to 0%; the empty selection refused; an empty name asked about | 1 each |

### Deviation from the Required Fix

The rate is a share of the element's own changes, not a count per year; `bga churn` has the count.
