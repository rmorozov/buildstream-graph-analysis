# UX-2278: nothing in CI runs a compile on a farm, so a recc, casd or BuildStream bump can stop the lending unseen

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** UX-3182 | **Found by:** Ruslan, 2026-12-18 (the scenario lab, UX-2270's route, deferred) | **Serves:** R4, R5 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_the_new_jobserver_shapes_hold_their_property.py` (to extend)

## Motivation

Deferred from UX-2270's Decision v4.3: recc remote execution on a second virtual pool: a pool the jobserver does not govern is a corner case the lab exists for. Blocked on a local execution service; a researcher reads buildbox-worker and buildbox-run-bubblewrap against casd first.

## Decomposition

surfaces: examples/19-recc-cache-only/farm.py, examples/check_shape_property.py, .github/workflows/ci.yml
guards: tests/unit/test_the_new_jobserver_shapes_hold_their_property.py
gap: the only reading of real recc on a farm is one run by hand
track: one, after UX-3182

## Required Fix

A CI step that runs real recc against a stand-in farm, and a check that reads bga's ledger beside the farm's own record.

## Decision

```text
Route:     a bst-examples step runs farm.py's `stop` arm (real recc lends, then the farm fails from action 60 and
           compiles fall back), and a `farm-loans` check reads bga's ledger against the farm's own action file
Rejected:  a tools/vcpu cell: the farm's compiles run outside the meter, and the payload dies there without its socket
           closing as covered by UX-3182: the only real-recc reading is one hand run
           the `loan` arm: 41.5 s against 29.7 s, and no fallback
Files:     examples/19-recc-cache-only/farm.py (moved from docs/audits/data/round-297-recc/farm/)
           docs/audits/data/round-297-recc/farm/off.py, commands.txt (the path)
           examples/check_shape_property.py (`farm-loans LEDGER ACTIONS N WIDTH`)
           .github/workflows/ci.yml
           tests/unit/test_the_new_jobserver_shapes_hold_their_property.py
Size:      ~120
Guard:     `farm-loans` holds only when `final` is balanced with loans 0 and extra 0; every `lent` has one `returned`
           or `forgiven`; loans in use at once (lent.t to the closing row's t - waited_s) are over WIDTH and at most
           N; lent <= the farm's actions. It also reads that ci.yml runs the step with N 24
Mutation:  each red: drop a `returned` row; balanced false; N+1 loans in use; one action fewer than lent; the step
           removed. End to end: RECC_USE_JOBSERVER renamed in token.c and the unit stand-in alike leaves the unit
           guards green and the step red with 0 lent
Class:     product (R4, R5)
Invariant: none new; it reads UX-3182's
Proof:     is every loan closed: the ledger's rows, written by bga alone
           did the farm run them: farm/actions, appended by the farm's runner alone
           is the pool home: the `final` row, written once by the controller after bst's tree ends
Split:     one track
Question:  none
```

## Out of Scope

Speed claims; a farm on another host, with a real scheduler (UX-3275).

## Acceptance Test

The step is green on the CI runner with its `farm-loans` line in the job's log, and every Mutation above is red.

## Notes

Round 282, 2026-12-23: the local execution service it waited for is a second `buildbox-casd --bind=127.0.0.1:PORT
--buildbox-run=RUNNER --jobs=N`, with BuildStream's `remote-execution` block pointing at it; RUNNER may sleep first, to stand
for the network. Read with it: `UX-3182`. Commands: [3](../../audits/data/round-282-recc/commands.txt).

Round 287, 2026-12-24: the second pool is no longer ungoverned by design: `UX-3182`'s Decision makes it a FIFO of farm tokens that a
compile takes before it lends its own. What is left here is the lab's cell for it, once that is built: a farm as in round 287's
[commands](../../audits/data/round-287-recc/commands.txt) 3, both pools' books read together.
