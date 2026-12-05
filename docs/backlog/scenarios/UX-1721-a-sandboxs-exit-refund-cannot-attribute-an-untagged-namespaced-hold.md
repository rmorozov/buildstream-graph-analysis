# UX-1721: a sandbox's exit refund cannot attribute an untagged namespaced hold

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** `UX-1586` | **Found by:** the round-195 UX-1586 track, 2026-12-04 (seeds 390, 2540, 3443, 1312 and the `UX-1552` F1 schedule) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — not started; the Acceptance Test names the guard to write

## Motivation

A proxied sandbox's exit refund pays its untagged holders (`element` ""), but on a namespaced key no exit closes
them: `Broker._holder_element` cannot place an untagged hold in another pid namespace, so the hold stays
outstanding forever. `UX-1586` keeps such a final row from reading balanced; the books still name a paid hold.

```text
# f1final.py (F1 schedule, ceiling 4): the broker's final row, at the UX-1586 commit
{'event': 'final', 'source': 'broker', 'pool': 3, 'vault': 3, 'outstanding': 3, 'debt': 0, 'balanced': False, 'ceiling': 4}
$ python3 -m tests.jobserver_harness 0 6000 --release UX-1586    # at 3e82d87d: no final row past the ceiling
33 of 6000 red on it; seed 390 with no reused key: one sandbox's two untagged holders, vault 7 + outstanding 4 > 10
```

The round-195 draft closed, at an element's exit, the untagged holds on namespaced keys whose `inv` was one of its
sandboxes' (a decision row's shim pid; the harness's decision row needed `inv`, its shim pid being apart), bounded
by the next decision row taking that `inv`: round-195 scratchpad
`agent-a39bbd77ca645893d/broker.py.1586b`. It turned 25 of the 33 green and broke two, because `inv` is reused
across sandboxes:

```text
2540 Violation: a broker final row names 0 of a 5 shortfall   # b.bst's exit closed fallback h.bst's unpaid 5:
                                                                # h.bst reused inv 3007 and wrote no decision row
3443 Violation: books {...} sum to 7, pool 9                   # a.bst's exit closed it while its refund was
                                                                # deferred as `unclaimed`, not paid
1312 (still red under it): the same hold, behind a tail restart that voided the draft's bound
```

## Decomposition

surfaces: `BST_TRACE_INVOCATION` in `tools/native_trace/bwrap_shim.py`; `Broker._closed_tail` and the exit refund
in `tools/jobserver/broker.py`; the harness's sandbox model (`inv` apart from the decision row's pid)
guards: a sandbox's exit closes exactly the untagged holds its refund paid, never another sandbox's on a reused `inv`
gap: the invocation id is the shim's pid, reused across sandboxes, so no reader can tell whose untagged hold it is
track: judgement (a unique invocation per sandbox, or another way to own the hold)

## Required Fix

A proxied sandbox's untagged holds close when its exit refund lands as `sandbox_exit`, and no other's. Route one:
an invocation id unique per sandbox (shim pid + start, or the decision row's nonce), carried on the acquire rows and
the decision row, the close only once the refund lands (not while `unclaimed`). Route two: anything better.

## Out of Scope

`balanced`, which `UX-1586` already keeps False past the ceiling; a tagged hold (`UX-1552`).

## Acceptance Test

`test_1721_an_exit_paid_untagged_hold_stays_outstanding` flips to assert the F1 schedule's and seed 390's final row
reads outstanding 0; `UX-1721` leaves `kept_out` and `python3 -m tests.jobserver_harness 0 6000` reds only at rows
still open. Mutation: the close keyed by the shim pid alone again (seed 2540 red).

## Outcome
