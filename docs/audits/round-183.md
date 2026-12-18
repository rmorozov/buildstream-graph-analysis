# Round 183 - jobserver second wave: seven rows closed, UX-1512 and UX-1523 in progress, four filed

Run on 2026-12-02 on `claude/project-thread-mtpcj7` (PR #365, the jobserver robustness thread), the close of the
second wave of round 182's batches. The gate (`make push-check`) and the push are the session's; this document is
written before them.

```text
closed        UX-1514 UX-1515 UX-1526 UX-1527 UX-1528 UX-1531 UX-1532 (seven rows, one commit)
in progress   UX-1512 (part A landed; part B, the wheel and doctor, remains) UX-1523 (part A; part B remains)
filed         UX-1533 UX-1534 UX-1535 UX-1536 (wave rows, filed earlier) UX-1537 (Medium) UX-1538 (Low)
              UX-1539 (Low) UX-1540 (Medium)
index         derived: `dev_close_task.py --counts` (printed, not committed)
```

## What closed

- `UX-1514`: `jobserver_holds` per tool and per element (holds, p50, p95, max, peak holders, untimed, audited); acquire
  pairs with release FIFO on (pid, inv, pidns); a zero-token acquire is no hold.
- `UX-1515`: `jobserver_pool.decisions` summarizes the controller's 14 causes and counts reversals within 4 control
  rows; the protocol page gains the `cause` field.
- `UX-1526`: an interrupt during pool teardown stops every started worker once and closes every pool fd once; the
  UX-1511 walk grows from 14 to 19 cases.
- `UX-1527`: a timed-out admission shim no longer strands a token in its unread proxy; three timeouts that reproduced
  vault 0 with proxies [1, 1, 1] now give vault 3 with proxies [0, 0, 0].
- `UX-1528`: a failed ledger read is no longer taken as current; 5 of 300 walk seeds with EIO at refresh's open were red
  at base and 0 after.
- `UX-1531`: a half-written last decision row is not read until whole; the element runs (granted 3 where base granted 0).
- `UX-1532`: a reused host pid's `acquire` no longer erases a dead holder's tokens; `_HolderTail._prior` keeps what
  earlier unclosed holders owe; seed 2264, red at `35f326dc8`, is ok.

## What is open

- `UX-1512`: part A landed (static C helper, framing, signals). Part B, the wheel and the doctor, remains. The prebuilt
  wheel already ships `bga-token` (`8b6722227`). Status `In Progress`.
- `UX-1523`: part A landed, and the CI leak example passes: `leaked [(32, 1)] final balanced=True` on `b0c61fb67`. Part B
  remains. Status `In Progress`.

## Filed

- `UX-1533` (Medium), `UX-1534` (Medium), `UX-1535` (Low), `UX-1536` (Low): filed earlier in this wave; index and task
  files confirmed consistent.
- `UX-1537` (Medium): an interrupt escaping the tracer's `pool.stop()` skips `copy_out` and `_write_pool_status`, so the
  books close only in a file that is then deleted. F2 and F4 depend on it. Found by the `UX-1526` verifier.
- `UX-1538` (Low): the capture's no-plane-2 diagnosis says the shim was never reached when a static sysroot ran it. The
  18-jobserver-leak capture attributed the shim and joined the invocation. Found by the `UX-1523` CI investigation.
- `UX-1539` (Low, process): the seed-walk figures (`walkrange.py`, seeds 0-2999) live only in session scratchpads, so the
  round's "0 of 3000 seeds" cannot be reproduced from the tree. Proposed `tools/dev_seed_walk.py`.
- `UX-1540` (Medium, process): five jobserver tests failed once at load 7-9 on a 4-core host and passed alone. Filed as a
  row, not a ledger entry: `tests/flake_ledger.json` is appended by CI from `dev_tier_drift.py --adopt-flake`, with a
  `run_id` and a measured shift, and these failures have neither.

## Breaker spiral

The breaker attacked the framing from its invariants, four passes:

| pass | found | fixed by |
|---|---|---|
| 1 | 4 | breaker fixes, pass 1 |
| 2 | 6 | breaker fixes, pass 2 |
| 3 | 5 | breaker fixes, pass 3 |
| 4 | 2 | breaker fixes, pass 4 |

Pass 4: a side-by-side reader forged 0 rows in 48,132 fuzzed lines.

## CI

All 17 checks green on `03b44c1b3`.

## Lessons

1. A fix that heals torn rows can resurrect them. The framing rule "written iff w >= n-1, no prior read" removed the
   class.
2. bash 5.2 line-buffers `printf`, so the leading newline is its own write. Readers parse side by side instead.
3. glibc >= 2.41 `fork` adds `rt_sigprocmask` after `clone`. Ptrace sites are selected by meaning, not by position.
4. A no-broker capture had no auditor since September; UX-1523's find.

## Deviations and holds recorded in the rows

- `UX-1514`: a zero-token acquire is no hold; `peak_holders` counts release-closed holds only.
- `UX-1515`: `MemoryGate.withhold` returns `(cause, reason)` instead of `str`; the test that unpacks it is strengthened to
  cause `rss_over`.
- `UX-1528`: `_UNTAILED` is a new `unknown` reason, a deviation from the Decision's "no protocol change".

## Agents

Ledger rows: `docs/audits/agent-runs.md`. Wave runs are round 182 (batches 182b-182d and the breaker and triager
passes); the close is round 183. Tokens, tool calls, wall and cost are `unknown`: the brief carried no figures and
`dev_track_cost.py --list` printed no transcripts. Effort is `unknown` for the same reason.

| role | model | effort | task | outcome | cost |
|---|---|---|---|---|---|
| implementer | opus | unknown | `UX-1528` fix track | complete; moved | unknown |
| implementer | opus | unknown | `UX-1527/1531` fix track, resumptions 1-3 | both rows complete | unknown |
| implementer | opus | unknown | `UX-1512A` fix track (part A) | part A landed | unknown |
| implementer | opus | unknown | `UX-1512A` CI fix | unknown | unknown |
| implementer | opus | unknown | `UX-1523-ci`, track 1 of 2 | CI track 1 of 2 | unknown |
| implementer | opus | unknown | `UX-1523-ci2`, track 2 of 2 | example passes on `b0c61fb67` | unknown |
| implementer | sonnet | unknown | `UX-1523` guard gap | unknown | unknown |
| implementer | opus | unknown | `UX-1526` | complete; moved | unknown |
| implementer | opus | unknown | breaker fixes, passes 1-4 | fix passes 1-4 | unknown |
| verifier | opus | unknown | `UX-1512A` | unknown | unknown |
| verifier | opus | unknown | `UX-1523` | unknown | unknown |
| verifier | opus | unknown | `UX-1532` | unknown | unknown |
| verifier | opus | unknown | `UX-1526` | filed `UX-1537` | unknown |
| integrator | opus | unknown | merge batch 182b | unknown | unknown |
| integrator | opus | unknown | merge batch 182c | unknown | unknown |
| integrator | opus | unknown | merge batch 182d | unknown | unknown |
| breaker | opus | unknown | passes 1-4 | 4, 6, 5, 2 found | unknown |
| triager | sonnet | unknown | red-log triage, 4 runs | unknown | unknown |
| closer | haiku | medium | round 183 close | complete; rows hand-written to the ledger | unknown |
