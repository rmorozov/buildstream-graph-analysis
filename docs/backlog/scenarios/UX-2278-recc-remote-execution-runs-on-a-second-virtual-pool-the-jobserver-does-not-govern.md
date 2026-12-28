# UX-2278: nothing in CI runs a compile on a farm, so a recc, casd or BuildStream bump can stop the lending unseen

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** UX-3182 | **Found by:** Ruslan, 2026-12-18 (the scenario lab, UX-2270's route, deferred) | **Serves:** R4, R5 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_the_new_jobserver_shapes_hold_their_property.py`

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
           compiles fall back), and a `farm-loans` check reads bga's ledger against the farm's own action file.
Rejected:  a tools/vcpu cell: the farm's compiles run outside the meter, and the payload dies there without its socket
           closing as covered by UX-3182: the only real-recc reading is one hand run
           the `loan` arm: 41.5 s against 29.7 s, and no fallback
Files:     examples/19-recc-cache-only/farm.py (moved from docs/audits/data/round-297-recc/farm/)
           docs/audits/data/round-297-recc/farm/off.py, commands.txt (the path)
           examples/check_shape_property.py (`farm-loans LEDGER ACTIONS N WIDTH ARM`)
           .github/workflows/ci.yml
           tests/unit/test_the_new_jobserver_shapes_hold_their_property.py
Size:      ~120
Guard:     `farm-loans` holds only when `final` is balanced with loans 0 and extra 0; every `lent` has one `returned`
           or `forgiven`; loans in use at once (lent.t to the closing row's t - waited_s) are over 2 x WIDTH and at
           most N; lent <= the farm's actions, some of them failed; 1 to 2 x WIDTH compilers here, from farm.py's line. It also reads that ci.yml runs the step with N 24
Mutation:  each red: drop a `returned` row; balanced false; N+1 loans in use; one action fewer than lent; the step
           removed; no bound on the compilers here. End to end: every hand-back let go at once is red; RECC_USE_JOBSERVER renamed in token.c and the unit stand-in alike leaves the unit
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

## Outcome

Round 298, BuildStream 2.8.2 and recc 1.4.7, a container of 4 vCPUs shared with another run.

**The gap.** At `0eada47f8` `ci.yml` has no line naming a farm. With `RECC_USE_JOBSERVER` renamed in `token.c` and in the unit
stand-in alike, four farm and recc guard files stay green (`193 passed`): nothing asked real recc.

**The close.** `examples/19-recc-cache-only/farm.py` (moved), `check_shape_property.py farm-loans`, and a step in `bst-examples`.
On the CI runner (pull request 539, job 159884900601, 51 s for the step) it printed `OK farm-loans: lent=386 closed=386 paired=True
actions=386 failed=326 most_in_use=24 compilers_here=4 width=4 n=24 final: balanced=True loans=0 extra=0`. Five `stop` arms here, all `OK`
([lines](../../audits/data/round-297-recc/farm/loans.txt)):

| run | rc | lent = closed | farm actions | most in use | compilers here | final |
|---|---|---|---|---|---|---|
| 1 | 0 | 383 | 386 | 24 | 4 | balanced, loans 0, extra 0 |
| 2 | 0 | 383 | 386 | 24 | 4 | balanced, loans 0, extra 0 |
| 3 | 0 | 385 | 386 | 24 | 4 | balanced, loans 0, extra 0 |
| 4 | 0 | 381 | 386 | 24 | 4 | balanced, loans 0, extra 0 |
| 5 | 0 | 385 | 386 | 24 | 4 | balanced, loans 0, extra 0 |

With every hand-back let go at once, in a copy of the tree, every loan still closes and the books balance, but 87 compilers ran
here on a pool of 4: `FAIL`, by the bound of 2 x WIDTH on `compilers here` in farm.py's own line (20 samples a second).

With no allowance for the clocks each of five earlier arms read 25 in use, a false red at N 24: the lender stamps a loan's
hand-back on one clock and its row on another, so `t - waited_s` reads up to 1 ms late and the next loan overlaps it. The
check ends a loan 50 ms early.

No wall time is read. What can still move with the machine:

- `most_in_use > 2 x nproc`: loans must pile up inside the farm's 1 s actions. The lowest margin read is 16 (24 over 2 x 4).
- `most_in_use <= 24` reads one over if the lender is held more than 50 ms between its two clock reads.
- `lent <= actions` has a lowest margin of 0 (earlier readings); it holds while every loan's action reaches the farm's runner.

The step's own script, extracted from `ci.yml` and run here (33 s wall with its toolchain build), then in a copy with the rename:

```text
OK farm-loans: lent=380 closed=380 paired=True actions=386 most_in_use=24 width=4 n=24 final: balanced=True loans=0 extra=0
FAIL farm-loans: lent=0 closed=0 paired=True actions=386 most_in_use=0 width=4 n=24 final: balanced=True loans=0 extra=0
```

It also exits 1 with the staged `recc` link removed (no farm action) and with no `buildbox` beside `bst`.

**Mutations.** On run 1's ledger, each exit 1: a `returned` row dropped (`paired=False`), `balanced` false, a 25th loan at the
fullest instant (`most_in_use=25`), 381 actions under 382 lent. On the check and the step, against the guard's 49 tests:

| mutation | red |
|---|---|
| loans not paired; `loans` not read; `extra` not read; no `actions` bound | 1 each |
| `balanced` not read | 2 |
| no N bound | 1 |
| no 2 x WIDTH bound; no failed action asked for | 1 each |
| no 50 ms allowance; a loan in use until the row that paid it; `forgiven` not a close | 1 each |
| the step removed from `ci.yml`; at N 8; its `pipefail`, its `rc` line or its time limit gone; `\|\| true` after the check | 1 each |
| no bound on the compilers here; none seen taken as fine | 2 and 1 |

**The verifier's hold.** The bound was WIDTH alone, which an arm that lends nothing can reach (5 of 4), and a farm that never failed passed. End to
end in copies of the tree: no token ever lent reads `most_in_use=4`, a farm that never fails `failed=0`; both `FAIL`, two right arms after them `OK`.

**Beside the Decision.** The step also requires the arm's `rc` 0, so a fallback that stops building reds it. `farm.py` is excused
in the own-directory guard's `UNRUN`; `faults.py` imports it from its new place; a full stop after the Decision's Route line,
for the guard on pricing the examples job.
