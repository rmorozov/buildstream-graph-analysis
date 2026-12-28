# UX-3941: a pin under the shim's tag refuses the advice to nobody

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the breaker of round 336's lane, over PR 573 | **Serves:** R4, R5 | **Topic:** analysis | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_pool_verdict_is_named_by_its_sandbox.py`

## Motivation

With no `bst show` behind it a decision row carries the shim's tag, a directory's name, and `qualified: false`. `jobserver_pinned` took the tag for an element. Where nothing names the sandbox, the
element's own row reads `joined: null` while the `max-jobs` advice tells it to go from 4 to 1, a width its recipe pins. The same row with `element: null` refuses each element it may be. The code
before `UX-3940` did the same.

## Decomposition

surfaces: `bga/correlate.py` (`jobserver_pinned`)
inputs: a tag that is no element; a tag that is one; a name

## Required Fix

A row with `qualified: false` whose name is no element that ran is read as one with no name.

## Out of Scope

Naming the sandbox.

## Acceptance Test

A pinned row under the tag refuses the advice to each element that ran and has no row of its own. Mutation: the tag read as a name (red).

## Outcome (round 334, 2026-12-27)

A row under the tag `buildstream-build` with `qualified: false`, pinned: refused before, `{"buildstream-build"}`; now each element that ran and has no row of its own.
Mutations: the tag read as a name (1 red); refused itself (1 red).

**The acceptance run**, then with the mutation: in `jobserver_pinned`, `or (ran and name not in ran)` taken out.

```text
$ python -m pytest -q -n0 tests/unit/test_a_pool_verdict_is_named_by_its_sandbox.py
20 passed in 0.54s
E   AssertionError: the shim's tag holds nobody
FAILED ...::test_only_the_element_that_is_pinned_is_refused_advice
1 failed, 19 passed in 0.60s
```

**Deviation:** none.
