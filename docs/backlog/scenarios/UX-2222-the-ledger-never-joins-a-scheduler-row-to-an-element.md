# UX-2222: the ledger never joins a bst-scheduler row to an element by pid

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** UX-2213 | **Found by:** breaker on the MVP merged head a75507c63, 2026-12-15 | **Serves:** R5 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

`tools/jobserver/ledger.py` joins rows with `inv ""` through `pid_to_element`, built from in-namespace pids, so bst's
host pid colliding with a sandbox pid credits bst's holds to that element: `by_element {"e3.bst": holds 3}` for an
element that held none (`FAKEBST_COLLIDE=3 run.sh`), copied into `plane2.json`.

## Decomposition

surfaces: `tools/jobserver/ledger.py` `_token_rows` and the hold pairing
guards: a bst-scheduler row whose pid equals a sandbox pid stays unmapped
gap: tool `bst-scheduler` is joined like a client
track: bounded: skip the pid join for tool `bst-scheduler`

## Required Fix

Rows of tool `bst-scheduler` never join `pid_to_element`.

## Out of Scope

By-element attribution of scheduler holds (deferred by `UX-2210`).

## Acceptance Test

A ledger with a bst-scheduler row whose pid equals a sandbox START pid reads no `by_element` entry for it
(container).

## Decision

```text
Route:     one join, `_row_element(row, pid_to_element)`, replaces the three copies (`_token_rows`, `_holder_names`,
           `summarize_jobserver_waits`) and returns None for a row of tool `bst_scheduler.TOOL` with no element
Rejected:  a tool test at each of three sites - a fourth copy drifts; bst's pidns on its rows - still no element's
Files:     tools/jobserver/ledger.py, tests/jobserver_harness.py, tests/unit/test_a_scheduler_row_joins_no_element.py
Size:      ~70 (12 code, 15 harness, 40 test)
Guard:     test_a_scheduler_row_joins_no_element.py - a bst-scheduler acquire/release whose pid is a sandbox START pid
           reads no by_element entry in tokens_by_element, summarize_jobserver_holds or _waits (by_tool keeps it);
           the walk's readers_check, given the harness pid_map, finds no bst-scheduler token under any element
Mutation:  `_row_element` drops its tool test -> each reader credits the colliding element; the walk reds
Class:     product
Invariant: a hold is an element's only by its own `element` or an in-namespace pid; bst-scheduler holds sum to 0
           under every element (test_the_pool_never_holds_more_than_its_ceiling.py's walk, colliding pid injected)
Proof:     "is this hold this element's" - the row's `tool`, written once in its writer's append; no process rewrites
           a landed row; a host pid is no identity
Split:     one track, parallel with the code rows here; tests/jobserver_harness.py is likely UX-2220's too: sequence
```

## Attacks

### Pass 1, on the Decision (breaker design pass, `e10c650d5`)

Probes in `/tmp/claude-0/r224-brk-design/` (`ledger_probe.py`, `walk_collide.py`); none in the repo.

1. guard · the walk arm cannot redden: `walk(..., scheduler=True)` seeds 0-11 put bst at host pids 3001-3020 and
   sandbox pids at 5-13, so 0 of 12 seeds has a bst pid in `pid_map`; `readers_check` also calls
   `_paired_holds(..., None)` (harness:1497). With `_row_element`'s tool test dropped the walk stays green.
   **Medium.** Inject the collision (`pid_map[bst pid] = element`) and pass the harness `pid_map` to the reader.
2. route · the writer's row carries `element=""`, `inv=""`, `pidns=""` (bst_scheduler.py:145), never an absent
   key. A `_row_element` reading "with no element" as `is None` still credits it: real-writer row -> `e3.bst`, a
   hand-built fixture without the key -> None (`ledger_probe.py`). And the Route keeps a bst-scheduler row that
   names an element while the Invariant says such holds sum to 0 under every element. **Medium.** Return None for
   the tool whatever `element` holds, and build the guard's rows with `TokenResources._row`, not a dict.
3. guard · the `summarize_jobserver_waits` arm is vacuous: the writer's acquire has no `want`/`got`/`wait_s`, so
   `_wait_row` sends it to `unmeasured` before the join (probe: `by_element {}`, `unmeasured 1`, colliding pid
   mapped). The mutation leaves it green. **Low.** Drop that arm or say it guards nothing the writer writes.
4. pre-existing · a bst-scheduler acquire counts into `jobserver_tokens_unmapped` (UX-847's "wrapper rows no
   element owns"): no collision, `unmapped 1`; after the fix the colliding one adds there too. **Low.** Say
   whether scheduler rows are unmapped or excluded.

Tried with no break: reproduced the Motivation on the base (`tokens_by_element` `e3.bst` 4 rows, holds
`by_element e3.bst 2` for 1 client hold); a fourth join, `Broker._holder_element` (broker.py:379), is not
reached for the writer's rows, whose `fifo` makes `_source` answer `vault` first (broker.py:396); no client
wrapper writes tool `bst-scheduler` (`bga_tool=${0##*/}`, token.c `--tool`).
