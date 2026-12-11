# UX-2010: a browser guard reds when a CDP call returns an error and no result

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the backlog overview of 2026-12-08, reading main `79354e74`'s cells | **Serves:** every browser guard | **Topic:** guards | **Area:** unassigned | **Shape:** judgement | **Reading:** runner: test

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

Main `79354e74` test (3.14), job 146910741746 (run 47899395266, 2026-12-07 19:33Z): 1 failed, 18,488 passed.

```text
FAILED tests/unit/test_labels_are_sentence_case.py::TestEveryLabelIsSentenceCase::test_no_parenthesised_plural_reaches_the_page[sql]
E   RuntimeError: .../tests/cdp.mjs:248
E       return got.result?.value ?? { booting: false, n: 0 };
E                  ^
E   TypeError: Cannot read properties of undefined (reading 'result')
E       at state (.../tests/cdp.mjs:248:16)
```

`send()` (`tests/cdp.mjs:70`) resolves with `message.result` (`:88`). A CDP reply that carries `error` instead, such
as an evaluate against a context the navigation just destroyed, resolves `undefined`, and the settle loop's `state()`
reads `.result` off it. The cause is a hypothesis: the error reply is not logged, so it is unread. No other main cell
has shown this since `073e79dd`.

## Decomposition

surfaces: `send` and the settle loop's `state` (`tests/cdp.mjs`)
guards: a fake CDP reply with `error` and no `result`, during the settle loop
gap: an error reply is read as a result
track: judgement — retry the settle read, or fail naming the CDP error

## Required Fix

`send` passes a CDP `error` reply through with its message. The settle loop treats a lost context as not settled yet
and reads again. Any other call fails naming the CDP error, never as a TypeError.

## Out of Scope

Other browser flakes; the 3.14 cell's `Errno 9` finalizer warning on the same job (it did not fail the test).

## Acceptance Test

A unit drive of `cdp.mjs` whose fake target answers one `Runtime.evaluate` with
`{"id": n, "error": {"message": "Cannot find context with specified id"}}` settles and returns the page's value. The
same fake on a non-settle call fails with that message. Mutation: restore `resolve(message.result)`, and the first
case reds with the TypeError.

## Outcome
