# UX-3580: a sandbox with its row or its trace missing leaves a dependency "never read"

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** `UX-3430`'s breaker, round 310, 2026-12-25, pre-existing | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_sandbox_with_a_record_missing_is_doubted.py`

## Motivation

`UX-3430` withholds what an element that may own a nameless sandbox never read. It asks the invocation rows of sandboxes that nothing names, so two others
pass. One is named, and left no START, END or opened path, as a sandbox of static tools does with the spine off. The other left records and no row: its row
was lost to a full disk. a.bst ran two sandboxes and the second alone read dep.bst; in either case dep.bst is offered as never read. Read from the code.

## Decomposition

surfaces: `_nameless_sandboxes` and its caller in `tools/bst_native_build_tracer.py`; what `_credit_held` counts in `tools/jobserver/ledger.py`
inputs: a row with no record, named and nameless; records with no row; both present; an element whose one sandbox left no record
journey: read "never read" for an element that ran twice, and drop the edge
gap: a sandbox's row and its trace are not matched to each other
track: judgement

## Decision

`Route:` match the two by sandbox id. The opens pass sees every START, END and OPENS line, so it lists each sandbox that left one, with the tag and its first
instant. A row whose sandbox is not in that list withholds its element: the named one, else each `_owners_of` says. A sandbox in that list with no row gets one,
made of its tag and its first instant on the rows' clock, with no commands; then `_nameless_sandboxes` judges it as any other.
`Files:` `tools/bst_native_build_tracer.py`
`Guard:` `tests/unit/test_a_sandbox_with_a_record_missing_is_doubted.py`
`Mutation:` drop either half; doubt a sandbox whose both halves are there; let what an untagged silent sandbox opened stand for whole
`Class:` product
`Invariant:` no dependency is offered as never read for an element that may own a sandbox whose row or whose trace is missing
`Proof:` a capture of three sandboxes with each row and each trace removed in turn

## Attacks

Breaker, on the design (opus, 2026-12-26; 22 findings over the round's five rows), **new Highs: 0**. The design answers them.

1. **Medium · proxy** - a record tagged `unknown` was taken for an element of that name. A: it is no tag; and with no invocation log at all no row is made up.
2. **Medium · identity** - one pid has two sandboxes, and only one of them left a row. A: a record of another tag, or older than the pid's row, is another sandbox's.
3. **Low · ordering** - a made row could name processes. A: it only doubts, and relabels none.
4. **Low** - an element whose one sandbox was silent is absent from the report, not said. Not taken: it is a Low of the round document.
5. **Medium · failed-write**, on the code - an invocation log that lost every row is an empty file, and was read as no log. A: read as one whose rows are all missing.

## Required Fix

A sandbox whose row or whose trace is missing raises the doubt a nameless one does: for its own element when it is named, else for each that may own it.
Measure first how many elements that withholds on a real capture.

## Out of Scope

Finding the lost record.

## Acceptance Test

Both captures above propose no dependency for a.bst, and with every record present a.bst is judged. Dropping either half reddens it.

## Outcome

Closed in round 327, 2026-12-26. Three sandboxes, two of a.bst and one of c.bst, each with its row or its records removed in turn; a.bst's dependency, main then this row:

```text
every record there       judged                       -> judged
a row of its gone        offered as never read        -> uncovered
records of its gone      offered as never read        -> uncovered
```

A real build of `examples/06` under `bst` 2.8.1 with `--trace-opens`, 9 sandboxes: `uncovered_elements []`, `skipped []`, so a build that lost nothing withholds nothing. c.bst, whose one sandbox is the one with a record gone, is absent from both reports.

5 mutations, each red over a green baseline: an empty log is no log; `unknown` is a tag; a row whose sandbox left nothing is passed over; records with no row are passed over; the pid's row stands for both sandboxes.

Deviation: none.
