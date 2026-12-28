# UX-3942: an old capture's rows under one build root are never named

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the breaker of round 336's lane, over PR 573 | **Serves:** R4, R5 | **Topic:** analysis | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_pool_verdict_is_named_by_its_sandbox.py`

## Motivation

A capture from before `UX-2187` says `element: "buildstream-build"` of every sandbox under one build root, with no `candidates` and no `qualified`. `UX-3940` names a row only where it says that it
has no name, so in these the joined elements still read "outside the pool", though the report's own correlation knows each sandbox.

## Decomposition

surfaces: `bga/plane2.py` (`jobserver_decisions`)
inputs: a row with no `qualified` whose element ran; one whose element did not

## Required Fix

A row with no `qualified` whose name is no element that ran is named by its sandbox.

## Out of Scope

Captures whose report has no correlation.

## Acceptance Test

Two such rows read `yes` for their two elements; a row whose element ran keeps its name. Mutation: the rows left as they are (red).

## Outcome (round 334, 2026-12-27)

`jobserver_decisions` reads such a row as `qualified: false`, where the report's correlation names its sandbox and its own name ran nowhere. Two elements of the old shape: `unknown_kind` before, `yes` now.
Mutations: the rows left as they are (1 red); a name that ran overruled (3 red).

**The acceptance run**, then with the mutation: `jobserver_decisions` names the rows as they were written.

```text
$ python -m pytest -q -n0 tests/unit/test_a_pool_verdict_is_named_by_its_sandbox.py
20 passed in 0.54s
E   AssertionError: assert {'a.bst': 'un...unknown_kind'} == {'a.bst': 'ye...unknown_kind'}
FAILED ...::test_a_row_from_before_the_tag_was_told_from_a_name_is_named_by_its_sandbox
1 failed, 19 passed in 0.57s
```

**Deviation:** none.
