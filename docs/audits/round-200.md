# Round 200 - the docs lane: nine startable docs rows closed

Run on 2026-12-05 on `claude/project-thread-wdx2d3`, off main `3ca511e71`, beside the guards and the
analysis/capture lanes of the same overview (`backlog-overview-2026-12-05`). The gate (`make push-check`) and the
push are the session's; this document is written before them.

```text
closed        UX-1442 UX-1443 UX-1497 UX-1499 UX-1592 UX-1593 UX-1659 UX-1660 UX-1661 (nine rows), UX-1751, UX-1752
filed         UX-1751 and UX-1752, closed here; UX-1753..UX-1756, architecture review 46 (UX-1750, filed and withdrawn: UX-1613's, closed on #384)
index         derived: `dev_close_task.py --counts` (printed, not committed)
```

## What closed

Each row's sentence now matches the code it describes, and each carries a guard that reads the code's own
words or structure; every guard was reddened by a mutation, listed in its Outcome.

- `UX-1660`: the hook writes opens at exit, on a full window and before six wrapped execs.
- `UX-1661`: a shim-file reader restarts at byte 0 on three conditions; an applied line is not applied again.
- `UX-1659`: `cli.md`'s `pool-escape` row names four kinds and the longest-process bound.
- `UX-1592`: `examples/README.md` states no stale count; the leak example stages `readlink`, `date`, `grep`, `nproc`.
- `UX-1499`: the `--jobserver` width floor and the open-file refusal, in the refusals' words.
- `UX-1593`: `jobserver.md` tabulates the 18 `jobserver*` keys, unit and empty value.
- `UX-1443`: the copy-out interrupt that analyzes nothing, and `bga capture report` on the kept trace.
- `UX-1442`: the tail chapter: copy-out, gzip, sandbox shards, merge and phase names.
- `UX-1497`: three rules-card rows and one fixing-guide paragraph for the breaker, the invariant and the verifier.
- `UX-1751`: at the catch-up onto main `bc0a6583`, the Verification Log's newest entry covers `UX-1573`'s row too;
  the fork-child occasion (`UX-1613`'s `own_window`) joined `UX-1660`'s sentence and guard, and round 192's waiver went.
- `UX-1752`: the small tier passed its 1.5x tripwire (716 files against 473); its CI figures re-read off run
  47488717630 (3.14 at 1036s of a 1200s backstop), and the backstop moved to 3600 in `tiers.py` and `ci.yml`.

## Filed

`UX-1751` and `UX-1752`, closed here: the catch-up's own finds (above). Architecture review 46 ran on this branch at the
steward's word, since the window had reached 27 closes: `UX-1753` (the findings table's guard reads 8 of 43 ids),
`UX-1754` (a cross-host verdict reverses the 1% rule), `UX-1755` (`starved`'s sibling-free reference), `UX-1756` (round
records), all open; its entry is in `architecture-review.md`. The breaker's fork-child find (main records no open a fork child makes before its exec) was filed as
`UX-1750` and withdrawn: it is `UX-1613`'s, closed on #384.

## Lessons

1. A docs guard that compares the doc's words to a code literal passes a behaviour change: the breaker's
   five surviving mutants were all of that shape. Where a value is computable (`ledger_reductions([])`), read it.
2. A closed utility list and a hand-listed shell grammar each missed a case (`uname`, `elif`); both were widened,
   and the list is still a list.
3. Round 200 made round 192, main's undocumented newest round, owe a document: `NO_DOCUMENT_WAIVER` carries it
   until #384's `round-192.md` lands.

## Deviations and holds recorded in the rows

- `UX-1593`: holds and waits stay a file read; a `bga analyze` reader is a product call this lane did not take.
- `UX-1497`: the guard reads brief citations from `UX-1491` on; twelve older cited ids are not on the card.
- `UX-1443`: the next step was checked on a hand-written owner-only trace, not a real interrupted copy-out.

## Breaker

One pass on the lane's diff (`dev_breaker_due.py` said not due; the steward asked for one). Two docs were wrong
(`jobserver_shares`' idle-core reading; the fork child's opens) and four guards weak; each answered in its row
with a mutation that now reddens it.

## CI

Not run at this close. The gate is the session's (fixing guide §7a, step 7).

## Agents

Ledger rows: `docs/audits/agent-runs.md`, 1 row for round 200, derived with `dev_track_cost.py --ledger`.

| role | model | effort | task | outcome | cost |
|---|---|---|---|---|---|
| breaker | opus | high | the nine rows' diff | 2 wrong docs, 4 weak guards | $3.10 |
