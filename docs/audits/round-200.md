# Round 200 - the docs lane: nine startable docs rows closed; UX-1750 filed

Run on 2026-12-05 on `claude/project-thread-wdx2d3`, off main `3ca511e71`, beside the guards and the
analysis/capture lanes of the same overview (`backlog-overview-2026-12-05`). The gate (`make push-check`) and the
push are the session's; this document is written before them.

```text
closed        UX-1442 UX-1443 UX-1497 UX-1499 UX-1592 UX-1593 UX-1659 UX-1660 UX-1661 (nine rows)
filed         UX-1750 (the breaker's fork-child find on UX-1660)
index         derived: `dev_close_task.py --counts` (printed, not committed)
```

## What closed

Each row's sentence now matches the code it describes, and each carries a guard that reads the code's own
words or structure; every guard was reddened by a mutation, listed in its Outcome.

- `UX-1660`: the hook writes opens at exit, on a full window and before six wrapped execs; a fork child's are lost.
- `UX-1661`: a shim-file reader restarts at byte 0 on three conditions; an applied line is not applied again.
- `UX-1659`: `cli.md`'s `pool-escape` row names four kinds and the longest-process bound.
- `UX-1592`: `examples/README.md` states no stale count; the leak example stages `readlink`, `date`, `grep`, `nproc`.
- `UX-1499`: the `--jobserver` width floor and the open-file refusal, in the refusals' words.
- `UX-1593`: `jobserver.md` tabulates the 18 `jobserver*` keys, unit and empty value.
- `UX-1443`: the copy-out interrupt that analyzes nothing, and `bga capture report` on the kept trace.
- `UX-1442`: the tail chapter: copy-out, gzip, sandbox shards, merge and phase names.
- `UX-1497`: three rules-card rows and one fixing-guide paragraph for the breaker, the invariant and the verifier.

## Filed

- `UX-1750` (Medium, capture): a fork child's opens before its exec are not recorded, so a shell redirect's file
  is lost.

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
with a mutation that now reddens it, and `UX-1750` filed.

## CI

Not run at this close. The gate is the session's (fixing guide §7a, step 7).

## Agents

Ledger rows: `docs/audits/agent-runs.md`, 1 row for round 200, derived with `dev_track_cost.py --ledger`.

| role | model | effort | task | outcome | cost |
|---|---|---|---|---|---|
| breaker | opus | high | the nine rows' diff; `UX-1750` filed | 2 wrong docs, 4 weak guards | $3.10 |
