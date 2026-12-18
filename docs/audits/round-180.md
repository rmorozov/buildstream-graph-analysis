# Round 180 - the jobserver's second round of corner cases: ten rows in four tracks

Run on 2026-12-01 (the jobserver scenario doc, round two). Stacked on round 179 (PR #359); #359's review
fixes are merged in at #362's 9894b8fa, squashed into `2a97919a`. The rows are the shaped list's round two (rows 9, 8, 13, 6, 5, 15, 16,
12, 10, 20). The gap and close numbers are in each row's Outcome.

```text
closed        UX-1457 UX-1458 UX-1459 UX-1460 UX-1461 UX-1462 UX-1463 UX-1464 UX-1465 UX-1466
index         dev_close_task.py --counts: 1382 scenarios, 13 open, 1369 closed
```

## What closed

- `UX-1457`: every token write goes through `_put_tokens`, which resumes short writes and records any shortfall.
- `UX-1458`: one exception boundary per `_run` loop writes an `error` row and keeps the thread alive through a full disk.
- `UX-1459`: the leak audit tails the ledger from a file offset, restarts on a new inode or truncation, and walks `/proc` only for a namespaced holder whose sandbox lives.
- `UX-1460`: the traps are armed before the read, which runs with INT, TERM and HUP ignored; release counts what was read.
- `UX-1461`: a wrapper writes back the bytes it read, keeps a newline token, and reads make 4.1's `--jobserver-fds` style.
- `UX-1462`: the controller and the broker each write a `final` row; `jobserver_pool.conservation` says whether vault plus outstanding equals the pool, with refills by cause.
- `UX-1463`: `idle_token_s` and `vault_empty_s` are endpoint estimates from the vault's readable count at each tick; the time between samples is unobserved (review).
- `UX-1464`: the soft `RLIMIT_NOFILE` is raised to what the proxy sets need before any FIFO exists, or the capture refuses naming both numbers.
- `UX-1465`: `--jobserver 0`, `-1` and `abc` exit 2; a bad or overlong `BST_TRACE_WRAPPER_CAP` takes the default cap.
- `UX-1466`: `tools/jobserver` imports only the stdlib and itself; `JOBSERVER_PINNED` moved to `decisions.py`, and the shim keeps a held-equal copy.

## Tracks

| track | rows | implementer | verifiers (sonnet, then blind haiku) |
|---|---|---|---|
| A, pool write safety | UX-1457..UX-1459 | opus, high | pass with notes; hold |
| B, wrapper acquire | UX-1460, UX-1461 | sonnet, high | pass with notes; hold |
| C, stats | UX-1462, UX-1463 | opus, high | hold; hold |
| D, boundaries | UX-1464..UX-1466 | sonnet, high | hold; hold |

Resumes: A once, for nine verifier findings; C twice (a wording and stop audit, then the seam guard);
D twice; B's commit hook refused `UX-1461` while its README rows were absent, and the session committed it
with the closed rows (#362's a960be41, squashed into `2a97919a`).

## Verifier holds

Every hold below was fixed before merge.

- Track A, blind haiku: holds `UX-1457` and `UX-1459`. Sonnet passed with a note on a silent partial-refill loss.
- Track B, blind haiku: holds `UX-1460` (two unguarded clauses). Sonnet passed with notes.
- Track C, sonnet: holds `UX-1463` (starved is a proxy for demand).
- Track C, blind haiku: holds `UX-1462` and `UX-1463` (three unguarded clauses).
- Track D, sonnet: holds `UX-1464` and `UX-1465`.
- Track D, blind haiku: holds `UX-1464` and `UX-1465` (the blind pass overflowed its cap).

## Integration seams

- Track A's tail against track C's final rows: both write holder state. Guard: `tests/unit/test_the_report_says_whether_the_pool_balanced_its_books.py`, added in #362's f4a89b99, squashed into `2a97919a` (`UX-1462`).
- `#359`'s send-home of a full proxy's rest is replaced by owed-rest, agreed on `#359`'s thread.
- A `closed` row rule: the tail closes a holder on a `closed` row. Guard: `tests/unit/test_the_leak_audit_reads_each_row_once.py`, in #362's 359e221d, squashed into `2a97919a` (`UX-1459`).

## Selector ceiling

The integrator stopped on track D's selector ceiling. `UX-1465`'s `bga.cli` guard raised
`tests/unit/test_the_loop_stays_fast.py` `CEILING["max"]` from 227 to 228 over 924 (#362's a960be41, squashed into `2a97919a`).

## Sizes

#362's 6b7e5c90, squashed into `2a97919a` adopts the growth in `tests/quality_reference.json`: `bga/cli.py` 4091 to 4088, `tools/bga_snapshot.py`
2128 to 2130, `tools/bst_native_build_tracer.py` 11569 to 11590 (longest function 620 to 621). Its message
records `pool.py` at 1393 lines after `#359`'s merge, and two new `tools/jobserver` modules.

## Guard audit

10 of 10 guards can fail on their defect. Two clauses are partial:

- `UX-1460`: the guard cannot see the `trap bga_release EXIT` line.
- `UX-1464`: the call-site clause (mutation A7) reads source text; the capture run is not driven.

## Behaviour changes for the owner

- `--jobserver 0` now exits 2. It used to mean off, since UX-851's merge fix. `off` is the only spelling for no pool.
- `starved` is published as `vault_empty_s`, never a measure of starvation. Demand is not observed.

## Out of round

- `UX-1487`, filed by round 181: `make -j1` leaves lld unpinned.

## Deviations

- `UX-1461` was committed by the session, not the track, after the commit hook refused it without its README rows (#362's a960be41, squashed into `2a97919a`).

## Agents

Ledger rows: `docs/audits/agent-runs.md`, round 180. Costs are `unknown`: the runs record tokens and wall
time, and the four resumed tracks' wall time has two legs with no single total.

| role | model | effort | task | outcome | cost |
|---|---|---|---|---|---|
| implementer | opus | high | track A, UX-1457..UX-1459 | complete; resumed once for 9 verifier findings | unknown |
| implementer | sonnet | high | track B, UX-1460, UX-1461 | complete; hook refused UX-1461, committed with closed rows | unknown |
| implementer | opus | high | track C, UX-1462, UX-1463 | complete; resumed twice | unknown |
| implementer | sonnet | high | track D, UX-1464..UX-1466 | complete; resumed twice | unknown |
| verifier | sonnet | high | track D, UX-1464..UX-1466 | holds UX-1464, UX-1465 | unknown |
| verifier | haiku | high | track D blind, UX-1464..UX-1466 | holds UX-1464, UX-1465 | unknown |
| verifier | sonnet | high | track C, UX-1462, UX-1463 | holds UX-1463 | unknown |
| verifier | haiku | high | track C blind, UX-1462, UX-1463 | holds UX-1462, UX-1463 | unknown |
| verifier | sonnet | high | track A, UX-1457..UX-1459 | pass with notes | unknown |
| verifier | haiku | high | track A blind, UX-1457..UX-1459 | holds UX-1457, UX-1459 | unknown |
| verifier | sonnet | high | track B, UX-1460, UX-1461 | pass with notes | unknown |
| verifier | haiku | high | track B blind, UX-1460, UX-1461 | holds UX-1460 | unknown |
| integrator | opus | high | merge tracks A, C, D | stopped on the selector ceiling (227 to 228) | unknown |
| guard-auditor | sonnet | medium | all ten rows | 10 of 10 can fail; 2 partial clauses | unknown |
| integrator | opus | high | merge #359's review fixes | 8 pool.py hunks; added the closed-row tail guard | unknown |
