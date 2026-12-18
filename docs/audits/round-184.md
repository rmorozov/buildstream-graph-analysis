# Round 184 - jobserver third wave: ten rows closed, eight filed, UX-1517 and UX-1519 open

Run on 2026-12-03 on `claude/project-thread-mtpcj7` (PR #365, the jobserver robustness thread), the close of the third
wave. The gate (`make push-check`) and the push are the session's; this document is written before them.

```text
closed        UX-1512 UX-1513 UX-1516 UX-1522 UX-1523 UX-1524 UX-1529 UX-1530 UX-1542 UX-1543 (ten rows)
open          UX-1517 UX-1519 (stay open for the next round)
filed         UX-1544 UX-1545 UX-1546 UX-1547 UX-1548 UX-1549 UX-1550 UX-1551 (eight rows, one commit)
addition      UX-1540 Found by: the round-184 track runs (no new row)
index         derived: `dev_close_task.py --counts` (printed, not committed)
```

## What closed

- `UX-1512`: the wrapper's acquire and release in shell, and a signal, no longer split a token (`UX-1512B`, `a0a4b5759`;
  fixed in `09dc9c5b5`). The verifier held on Outcome figures taken from a tree with the next commit.
- `UX-1513`: the wrapped tool is compared with the bare one. The ninja run found ninja reads its auth after `--` in
  `MAKEFLAGS` (peak 6 against a pool of 4), and the append that fixes it is in `0d1b977f1`. Its verifier passed.
- `UX-1516`: `bga-token` check and `bga jobserver doctor`, with the auth-length parity and exit codes. The verifier
  held on the strict pair and the escaping; the fix pass is in `06c008112`.
- `UX-1522`: four jobserver clients had no guard. The clang 22 driver has no jobserver; samurai has no client (peak 6
  under `make -j2`, filed as `UX-1549`). The hook-based clang canary took `compat_clients` from 89 to 137.
- `UX-1523`: the NSpid-absent fix (`aad4d5f74`); the walk goes from 49 red seeds of 3000 to 0. The pin for a live holder of another euid is named by `UX-1547`.
- `UX-1524`: a test that runs the pool for hours, in two parts: part A (the memory gate) and part B (plane 2 v4, a
  breaking CHANGELOG row). Both verifiers held.
- `UX-1529`: a sandbox that exits inside one poll is not granted after its exit. The verifier held on an absent
  decisions file deferring exits forever, and on the closed note's wording.
- `UX-1530`: an element's second sandbox is drained. The verifier held on a sandbox that dies without its marker, and on
  the legacy marker (`gnu.2` misparses).
- `UX-1542`: a make with its own `-j` leaves the pool, and a report now names it. The verifier held on unlimited `-j`
  and on two runs of one element without an invocation id; the one fix pass covers both.
- `UX-1543`: a make's own `-j` is a ceiling inside the pool, with a relay and a gate file. The three-arm measurement on
  4 cores gave widen and adaptive a peak of 16 at 1262 MiB against 320 MiB for the ceiling arm. The 16-core run is
  `UX-1548`. The `subpool_measure.py` set has 22 mutations.

## What is open

- `UX-1517` (demand and grant latency) and `UX-1519` (the jobserver boundary) are Not Started and stay open.

## Filed

- `UX-1544` (High): a dead host wrapper's `('c', n)` tokens are neither refunded nor named in the final row. The walk was
  red at `72a6d6d18` on seeds 94, 1133, 1717, 2056 (the lane A note also lists 2873). It does not reproduce at head.
- `UX-1545` (Medium): the pool's `_complete_rows` misses a truncated decisions file. At `UX-1524` part A the regrow probe
  had 192 of 400 rows missing; `memory.py`, with its identity re-check, has 0 of 400.
- `UX-1546` (Low): the tracer's plane 2 readers decode with `replace`. Display only; not reproduced at this close.
- `UX-1547` (Medium): a live holder whose euid differs from the pool's is refunded while alive. Its guard,
  `test_1523_a_live_holder_of_another_euid_is_refunded`, passes on that refund.
- `UX-1548` (Medium): the 16-core three-arm measurement is pending.
- `UX-1549` (Medium): samurai 1.3 under meson has no jobserver client; it peaked at 6 under `make -j2`.
- `UX-1550` (Low): the hook writes a process's opens only at exit, so opens before an `exec` are lost.
- `UX-1551` (Low): the ninja auth append pushes `MAKEFLAGS` past the exec limit. `big.py`: 130790 characters, bare 0 and
  wrapped 0; 131001 characters, bare 0 and wrapped 126 (`Argument list too long`).
- `UX-1540` gains the round-184 track runs in its Found by: `test_a_full_fifo_is_waited_on_not_spun` failed under load
  and passed alone.

## Breaker

The breaker attacked `34f08c648` from its invariants: 9 failures and 2 suspects. The fix track landed 17 commits, fast-
forwarded to `7190d9c25`, and fixed 11 findings and 6 merge seams.

```text
pass  head         failures  fixed  filed
2     7190d9c25    4         4      UX-1552 UX-1553 (suspects)
3     0783a3280    5         2      UX-1554 UX-1555 (older than the round)
4     3e14ba880    2         0      UX-1556 (older than the round); the hold key held 300 fuzz seeds
```

Each pass attacked only the previous pass's fixes; the regressions fell 4, 2, 0.

## Codex

| Head | Finding | Answer |
|---|---|---|
| `012d45b36` | P1/P2: `-j0N` spellings escape; argv split on spaces | fixed in `UX-1554`; edges filed `UX-1559`..`UX-1564` |
| `cdf782406` | P2: one unmeasured escape sums to a smaller CPU total | fixed: the total is unknown, `descendant_cpu_unmeasured` counts them (no-`sum` mutation: 1 failed) |
| `6e801915f` | P2: the escape reader keeps every finished process; P2: the saving bound reads average utilisation | filed `UX-1565`, `UX-1566` (older code from `UX-1542`, not this answer's) |

## CI

Not run at this close. The gate is the session's (fixing guide §7a, step 7).

## Lessons

1. A walk red at one set of park points can be green at head once the points move. The walk's runner is not in the tree
   (`UX-1539`), so the round cannot re-run it.
2. A fix that is right at 130,790 characters can fail at 131,001. The exec limit is a bound the ninja append did not
   measure.
3. An Outcome figure taken from a tree with the next commit is held by the verifier, whatever the code does.

## Deviations and holds recorded in the rows

- `UX-1530`: the legacy marker `gnu.2` is dropped rather than parsed (the verifier's F3/F4).
- `UX-1543`: "no core gain" was held as an overreach on the 4-core run.
- `UX-1513`: the tiers row was retimed at integration (68.2 to about 99 s).

## Agents

Ledger rows: `docs/audits/agent-runs.md`, 28 rows for round 184. Tokens, tool calls, wall and cost are `unknown`: the
brief carried no figures, and `dev_track_cost.py --list` printed no transcripts. Effort is `unknown` for the same reason.
The architect's model was not given.

| role | model | effort | task | outcome | cost |
|---|---|---|---|---|---|
| architect | unknown | unknown | round 184 shaping | shaped 12 rows | unknown |
| implementer | opus | unknown | `UX-1529`, `UX-1530` | merged, 3 fix passes | unknown |
| implementer | opus | unknown | `UX-1542` | merged, 1 fix | unknown |
| implementer | opus | unknown | `UX-1512B`, `UX-1524A` | merged, 1 fix | unknown |
| implementer | opus | unknown | `UX-1524B` | merged, 2 fixes | unknown |
| implementer | opus | unknown | `UX-1543` | merged, 1 fix | unknown |
| implementer | opus | unknown | `UX-1523B` | merged, 1 fix | unknown |
| implementer | opus | unknown | `UX-1522` | merged, 1 fix | unknown |
| implementer | opus | unknown | `UX-1516` | merged, 1 fix | unknown |
| implementer | opus | unknown | `UX-1513` | merged, 1 fix | unknown |
| implementer | opus | unknown | breaker fixes on `34f08c648` | merged; 11 findings, 6 merge seams | unknown |
| verifier | sonnet | unknown | `UX-1512`, `UX-1524` (part A) | HOLD, fixed | unknown |
| verifier | haiku | unknown | `UX-1512`, `UX-1524` (part A) | HOLD, fixed | unknown |
| verifier | opus | unknown | `UX-1529`, `UX-1530` | HOLD, fixed | unknown |
| verifier | haiku | unknown | `UX-1529`, `UX-1530` | HOLD, fixed | unknown |
| verifier | opus | unknown | `UX-1542` | HOLD, fixed | unknown |
| verifier | haiku | unknown | `UX-1542` | HOLD, fixed | unknown |
| verifier | sonnet | unknown | `UX-1524` (part B) | HOLD, fixed | unknown |
| verifier | haiku | unknown | `UX-1524` (part B) | HOLD, fixed | unknown |
| verifier | opus | unknown | `UX-1543` | HOLD, fixed | unknown |
| verifier | haiku | unknown | `UX-1543` | HOLD, fixed | unknown |
| verifier | opus | unknown | `UX-1523` | HOLD, fixed | unknown |
| verifier | sonnet | unknown | `UX-1522` | HOLD, fixed | unknown |
| verifier | opus | unknown | `UX-1516` | HOLD, fixed | unknown |
| verifier | sonnet | unknown | `UX-1513` | PASS | unknown |
| integrator | opus | unknown | merge of three tracks | cut off by a container restart | unknown |
| breaker | opus | unknown | `34f08c648` | 9 failures, 2 suspects | unknown |
| closer | haiku | unknown | round 184 close | complete; rows hand-written to the ledger | unknown |
