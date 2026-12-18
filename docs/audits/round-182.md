# Round 182 - jobserver extraction: three rows closed, UX-1523 part A, seven filed

Run on 2026-12-02 on `claude/project-thread-mtpcj7` (PR #365, the jobserver robustness thread), batch 1 of round 182.
The gate (`make push-check`) and the push are the session's; this document is written before them.

```text
closed        UX-1511 UX-1518 UX-1521 (three of the round's rows, batch 1)
in progress   UX-1523 (part A done, part B not started)
filed         UX-1525 (Medium) UX-1526 (Medium) UX-1527 (High) UX-1528 (High) UX-1529 (High) UX-1530 (Low) UX-1531 (Medium)
index         dev_close_task.py --counts: 1423 scenarios, 39 open, 1384 closed
```

## What closed

- `UX-1518`: `docs/design/jobserver-protocol.md` v1 (actors, 16 row kinds, 4 controller actions, auth styles,
  the invariant, the `unknown` texts); the guard checks row kinds and controller actions, not fields.
- `UX-1511`: the pool's start, stop and fd teardown move to `tools/jobserver/lifecycle.py` (`Pool`, `PoolShutdown`);
  the tracer reaches the pool only through it; 8 names joined jobserver `__all__`.
- `UX-1521`: the prebuilt hook's glibc 2.34 label, track A (`manylinux2014`); track B, the musl build, is `UX-1525`.

## What is open

- `UX-1523`: part A (`examples/18-jobserver-leak/`, the `unshare` run and the CI step) is done; part B (partial `/proc`
  faults, after `UX-1510`) is not started. Status `In Progress`. The `UX-1523` Outcome holds the part-A deviation.
- `UX-1510`: still in review fixes; not closed in this batch.

## Deviations and holds recorded in the rows

- `UX-1518`: the guard checks kinds, not fields (the Decision narrowed it); the review made it fail loudly on writer
  forms it cannot read.
- `UX-1511`: the Files list missed three pins and the quality_reference cells; the controller starts after
  `rank_admission`, so the ledger has 9 rows where breaker r182 measured 20 before (kept as the better reading);
  `add_note` stays behind `getattr` because pyright reads 3.9.
- `UX-1521`: six files beyond the Decision's list; `prebuilt.py` 192 -> 205 lines for the breaker's DT_RELR label fix
  (owner approved 2026-12-02).
- `UX-1523`: `examples/18-jobserver-leak/`, not `12-` (`12-junctioned` exists); `stage_applets.sh` added because the
  sysroot lacks `dd`, `readlink`, `timeout` and `date`; the capture pinned at `--jobserver 4` and `run.sh` pins the
  wrapper cap, both after review.

## Verifier and breaker findings

- `UX-1511` opus verifier: the Files list missed three pins and the quality_reference cells; closed in the row.
- `UX-1511` breaker r182: 20 -> 9 ledger rows after the controller moved; kept, recorded in the row.
- `UX-1511` opus verifier and breaker r182: interrupt during pool teardown leaves workers running, a SIGTERM window
  and a failed unlink losing CaptureInterrupted; filed as `UX-1526`.
- `UX-1521` breaker r182: a DT_RELR hook (glibc 2.36) was tagged `manylinux_2_34`; fixed in the `UX-1521-relr` track.
- `UX-1510` implementer and its opus verifier: a timed-out admission shim strands a token in an unread proxy; filed as
  `UX-1527` (High).

## What only CI can confirm

- `UX-1521`: the `manylinux2014` build and the loads on glibc 2.28 and 2.31; no local host has those libc versions.
- `UX-1523`: the real bwrap run behaves as the `unshare` one: the staged GNU applets run under busybox `sh`, and the
  audit's `/proc` scan sees the sandbox's pid namespace (the bwrap leak example).

## Filed

- `UX-1525` (Medium): the prebuilt hook has no musl build; an Alpine or musl host cannot load the glibc hook. Found by:
  UX-1521's track B, deferred in this round (the brief names no verifier or breaker for it).
- `UX-1526` (Medium): an interrupt during pool teardown leaves workers running (5 fds for the process's life, base and
  head alike); found by the `UX-1511` opus verifier and breaker r182.
- `UX-1527` (High): a timed-out admission shim strands a token in an unread admission proxy; three timeouts reproduced
  vault 0 with proxies [1,1,1]; found by the `UX-1510` implementer and its opus verifier.
- `UX-1528` (High): a failed ledger read is treated as current; 3 holders refunded twice, 4 refunded with 2 lost in the
  exit path. Found by the UX-1510 review-fix harness.
- `UX-1529` (High): a sandbox that starts and exits inside one broker poll is granted the vault after its exit; 3 tokens
  stranded, then booked as surplus at stop. Found by the UX-1510 review-fix harness.
- `UX-1530` (Low): an element's second sandbox is never drained; `_exit_once` accepts one `.done` per element. A defect
  only if BuildStream runs two sandboxes for one element, which is unestablished; the row's first step measures it.
  Found by the UX-1510 review-fix harness.
- `UX-1531` (Medium): a half-written last decision row is counted as read, so that element never runs; `_scan_requests`
  has the same shape. Found by the UX-1510 review-fix harness.

No open PR or `origin/main` uses `UX-1525`..`UX-1531` (`git grep -l` after a fetch; `gh api repos/:owner/:repo/pulls`).

## Agents

Ledger rows: `docs/audits/agent-runs.md`, round 182. Tokens, tool calls, wall and cost are `unknown`: the batch brief
carried no figures for them, and `dev_track_cost.py --list` printed no transcripts.

| role | model | effort | task | outcome | cost |
|---|---|---|---|---|---|
| implementer | sonnet | unknown | UX-1518 | complete; closed | unknown |
| implementer | opus | unknown | UX-1511 | complete; closed with a Deviation | unknown |
| implementer | sonnet | unknown | UX-1521 track A | complete; track B split to UX-1525 | unknown |
| implementer | opus | unknown | UX-1510 | in review fixes; not closed | unknown |
| implementer | sonnet | unknown | UX-1523 part A | part A complete; part B open | unknown |
| implementer | sonnet | unknown | UX-1518 fix track | complete | unknown |
| implementer | sonnet | unknown | UX-1511 fix track | complete | unknown |
| implementer | sonnet | unknown | UX-1521 fix track | complete | unknown |
| implementer | sonnet | unknown | UX-1521-relr fix track | complete; merged 927690957 | unknown |
| implementer | sonnet | unknown | UX-1523A fix track | complete; merged 50d639c39 | unknown |
| verifier | sonnet | unknown | UX-1518 | unknown | unknown |
| verifier | haiku | unknown | UX-1518, blind | unknown | unknown |
| verifier | opus | unknown | UX-1511 | Files list missed three pins | unknown |
| verifier | haiku | unknown | UX-1511, blind | unknown | unknown |
| verifier | sonnet | unknown | UX-1521 | unknown; track B deferred | unknown |
| verifier | haiku | unknown | UX-1521, blind | unknown | unknown |
| verifier | opus | unknown | UX-1510 | unknown | unknown |
| verifier | haiku | unknown | UX-1510, blind | unknown | unknown |
| verifier | sonnet | unknown | UX-1523A | unknown | unknown |
| verifier | haiku | unknown | UX-1523A, blind | unknown | unknown |
| integrator | sonnet | unknown | merge `track/ux-1521-relr` | merged 927690957 | unknown |
| integrator | sonnet | unknown | merge `track/ux-1523a-fix` | merged 50d639c39 | unknown |
| breaker | opus | unknown | round 182 | DT_RELR label; UX-1526 found | unknown |
| closer | haiku | unknown | round 182 close, batch 1 | complete; rows hand-written to the ledger | unknown |
