# Round 191 - jobserver lane 6: UX-1510 and UX-1640 closed; UX-1641..UX-1647 filed

Run on 2026-12-04 on `claude/project-thread-e3ruj1` (head `9abc8e44b`, off main `096c0fd03`), lane 6 of the parallel
jobserver robustness round after PR #365. Lanes 1-5b are rounds 185-190. The gate (`make push-check`) and the push are
the session's; this document is written before them.

```text
closed        UX-1510 UX-1640 (two rows)
filed         UX-1640 (the gap, closed here) UX-1641 UX-1642 (the implementer's harness)
              UX-1643 UX-1644 UX-1645 UX-1646 (breaker pass 1) UX-1647 (breaker pass 2)
index         derived: `dev_close_task.py --counts` (printed, not committed)
```

## What closed

- `UX-1510`: the seeded scheduler plus fault harness. It landed in round 182 (`f0d93f84e`, `0bfbf835f`); only the row was
  left open. Re-measured on `096c0fd03`: mutation M1 (`broker.py:423`, `grant_n = _put_tokens(...)` in place of
  `_put_tokens(...).landed`) gives `2 failed, 19 passed` on
  `python3 -m pytest -q -p no:randomly tests/unit/test_each_review_reproduction_replays_under_the_harness.py tests/unit/test_the_pool_never_holds_more_than_its_ceiling.py -k "1267 or seeded_walk"`
  (`362_1267` and walk seed 7). Reverted. `UX-1640` carries the faults it lacked.
- `UX-1640`: the harness injects an interrupt at teardown, truncates, regrows and rotates the ledger and decisions files,
  and checks the holds report. Five breaker finds are pinned. Two later commits: `112f6d72d` (the report oracle hooks
  `ledger.regular_file`, a no-op on main) and `b67f76aeb` (breaker pass 2: `unreadable` excuses a dropped group only after
  a failed pass). Walk seeds 0-999: 0 red (`python3 -m tests.jobserver_harness 0 1000`).

## What is open

- Nothing from this lane. Rounds 185-190 have no document in `docs/audits/` yet.

## Filed

- `UX-1641`: a report pass that cannot open the ledger reads every completed hold's peak as 0.
- `UX-1642`: a ledger truncated or rotated under the audit drops a dead holder from the final row.
- `UX-1643`: a holder whose acquire row is erased before any tail reads it leaves a balanced-false final row with no reason.
- `UX-1644`: the harness interrupts only before a syscall, and faults no requests file.
- `UX-1645`: the admission broker's `requests.jsonl` reader does not notice a truncate.
- `UX-1646`: `_HolderTail` checks identity, then reads; a truncate and regrow between the two loses an acquire.
- `UX-1647`: the harness attributes an erased acquire by holder key, so a reused host pid signs a `UX-1643` case as `UX-1642`.

## Lessons

1. The verifiers found the fakes kinder than the kernel: truncate only at the reader's own open, and rotate with no
   missing-file moment.
2. Keep-outs must match a defect's signature, not an id, or they hide other rows.
3. A pin must be judged against a fix-shaped mutation as well as a no-op one.

## Deviations and holds recorded in the rows

- `UX-1640`: Required Fix named six schedules. `UX-1544` is `UX-1534`'s window, so it was not pinned twice.
  `tests/tiers.py` is unchanged.
- `UX-1640`: the Outcome was at the 80-line cap before the two later commits. Its prose was trimmed to fit; every
  measured figure was kept, the review-fix narrative in `UX-1510` was cut to its measured form.
- `UX-1510`: the Outcome was also at 80 lines; the round-191 paragraph was added by trimming the review-fix prose.

## Breaker

Breaker pass 1 filed `UX-1643`..`UX-1646`. Breaker pass 2 (`b67f76aeb`) filed `UX-1647`; dropping `failed and` from its
fix reddens `test_an_unreadable_reason_excuses_a_dropped_group_only_when_a_pass_failed[dropped, unreadable]`.

## CI

Not run at this close. The gate is the session's (fixing guide §7a, step 7).

## Agents

Ledger rows: `docs/audits/agent-runs.md`, 6 rows for round 191, written by hand: `dev_track_cost.py --list` printed no
transcripts, as in round 184, so tool calls and cost are `unknown` and the closer's own figures are estimates. The
implementer's three sittings are summed into one row. The architect's model was not given.

| role | model | effort | task | outcome | cost |
|---|---|---|---|---|---|
| implementer | opus | high | `UX-1640`, with `UX-1641`, `UX-1642` (three sittings) | complete; 486,821 tokens, 5,129 s | unknown |
| verifier | opus | high | `UX-1640`, `UX-1641`, `UX-1642` | HOLD | unknown |
| verifier | haiku | high | `UX-1640` | HOLD | unknown |
| breaker | opus | high | `UX-1640`; `UX-1643`..`UX-1646` filed | pass 1: four filed | unknown |
| breaker | opus | high | `UX-1640`; `UX-1647` filed | pass 2: one filed | unknown |
| closer | haiku | medium | round 191 close | estimated: about 60,000 tokens | unknown |
