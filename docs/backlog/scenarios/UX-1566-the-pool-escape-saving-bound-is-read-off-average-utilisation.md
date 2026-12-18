# UX-1566: the pool-escape saving bound is read off average utilisation

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** `UX-1542` | **Found by:** Codex on #365 at `6e801915f`, 2026-12-04 ([thread](https://github.com/rmorozov/buildstream-graph-analysis/pull/365#discussion_r4793468557)) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_make_with_its_own_width_is_named_a_pool_escape.py`

## Motivation

`gain_bound` (`tools/native_trace/pool_escapes.py:170-179`) takes useful width as subtree CPU over wall, which is
average utilisation, a lower bound on usable concurrency, and then calls the result an upper bound on the saving.
Codex's case: three independent 1 s jobs under `make -j2` give 3 s CPU over 2 s wall, `(1.5, 0)`, while width 3 saves
1 s. `_escape_line` (`bga/findings.py`) prints that as "more pool tokens save at most 0.00 s", advice the data cannot
support. Fixing guide §5: an instrument that reads a proxy for the thing it names.

## Decomposition

surfaces: `pool_escapes.gain_bound`, `bga/findings.py` `_escape_line`
guards: `test_the_gain_bound_is_work_over_wall_against_the_width_used` asserts the current formula
gap: no case where jobs are independent and the width used is below their count
track: judgement (a bound from the observed peak and the jobs' own spans, or none)

## Required Fix

The saving is stated as an upper bound only when the scheduling data supports one (for example the most jobs ready
at once from their own START/END spans); otherwise it reads unknown, or is labelled a projection with its assumption.

## Out of Scope

The reader's memory (`UX-1565`).

## Acceptance Test

Three independent 1 s jobs under `-j2`: the finding does not say "at most 0.00 s". Mutation: the CPU-over-wall bound
restored (red).

## Outcome (round 189, 2026-12-04) — 🟢 Done

**Premise:** held — three independent 1 s jobs under `make -j2` (3 s CPU, 2 s wall) read "save at most 0.00 s".

### The gap, measured

The cases are `SAVES_A_SECOND` in `tests/unit/test_a_make_with_its_own_width_is_named_a_pool_escape.py`, each a
`make -j2` living 2 s whose longest single process is 1 s; the `== <rev>` runs check out that revision's
`bga/findings.py` and `tools/native_trace/pool_escapes.py` first.

```text
$ python3 -c "from tests.unit.test_a_make_with_its_own_width_is_named_a_pool_escape import SAVES_A_SECOND as C, _said
for k in C: r, line = _said(C[k]); print(k.ljust(16), r['saving_bound_us'], line.split('; ')[-1])"
== 096c0fd03
three jobs       0 useful width at least 1.50 (CPU over wall) against 2 (argv), more pool tokens save at most 0.00 s (...)
cargo            0 useful width at least 2.00 (CPU over wall) against 2 (argv), more pool tokens save at most 0.00 s (...)
sub-make         0 useful width at least 2.00 (CPU over wall) against 2 (argv), more pool tokens save at most 0.00 s (...)
unread sub-make  0 useful width at least 2.00 (CPU over wall) against 2 (argv), more pool tokens save at most 0.00 s (...)
orphan outlives the make 0 useful width at least 2.00 (CPU over wall) against 2 (argv), ... at most 0.00 s (...)
== 026593d7b  (the first cut: the longest job span, a driver's descendants subtracted)
three jobs       1000000 no schedule beats its longest job, 1.00 s, so more pool tokens save at most 1.00 s (...)
cargo            0 no schedule beats its longest job, 2.00 s, so more pool tokens save at most 0.00 s (...)
sub-make         1000000 no schedule beats its longest job, 1.00 s, so more pool tokens save at most 1.00 s (...)
unread sub-make  0 no schedule beats its longest job, 2.00 s, so more pool tokens save at most 0.00 s (...)
orphan outlives the make 0 no schedule beats its longest job, 4.00 s, so more pool tokens save at most 0.00 s (...)
```

CPU over wall is average utilisation, under the width used whenever the jobs did not fill it, so every case read
0 s. The first cut's job span still read 0 s for a job that is a pool client the classifier names no driver
(cargo's rustc children, a sub-make whose argv went unread): the whole job counted as one process; a child
that outlived the make (1-5 s under a 0-2 s make) put the floor past the wall.

### After

```text
$ (the same command, at this commit)
three jobs       1000000 no schedule beats its longest single process, 1.00 s (a multi-threaded jobserver client
                 excepted), so more pool tokens save at most 1.00 s (idle tokens unknown)
cargo            1000000 (the same text)
sub-make         1000000 (the same text)
unread sub-make  1000000 (the same text)
orphan outlives the make 1000000 (the same text)
```

`gain_bound(work, wall, used, longest_us=None, idle=None)`: saving = wall - max(the longest process with no
children, its span clipped to the minter's own life (a leaf wholly outside counts 0), work / (used + idle) with idle known), floored at 0; None with no such process ("saving bound unknown").
A childless process cannot spread over more tokens, a multi-threaded jobserver client excepted. The row carries
`longest_job_us`; `test_the_saving_bound_is_the_wall_less_the_longest_process` (four 2 s processes in a 2 s `-j2`
make: 0 s, was 1 s) and `test_more_tokens_may_save_a_second_where_no_process_ran_longer` (the five cases).

### Mutations verified red and reverted (6)

| # | mutation | reddened |
|---|---|---|
| A1 | `gain_bound`'s CPU-over-wall saving restored | 5 of 17: all four cases then held and the 2 s case |
| A2 | the floor is the whole job span (`_last_end - start` of `_jobs_peak`'s jobs) | 3 of 17: cargo, sub-make, unread sub-make |
| A3 | the floor is 026593d7b's job spans, a driver's descendants subtracted | 2 of 17: cargo, unread sub-make |
| A4 | the childless filter dropped (any ended process) | 3 of 17: cargo, sub-make, unread sub-make |
| A5 | the clip to the minter's life dropped | 2 of 18: the orphan case, the 2 s test's wholly-outside leaf |
| A6 | a wholly-outside leaf's negative span kept (`max(spans)`) | 1 of 18: the 2 s test's wholly-outside leaf |

### Deviation from the Required Fix

The bound rests on the longest childless process (the session's call), not the most jobs ready at once: the log has
no ready times. A serial chain in one job (`cc a; cc b; cc c`) bounds loosely, never under. `idle` stays None.
