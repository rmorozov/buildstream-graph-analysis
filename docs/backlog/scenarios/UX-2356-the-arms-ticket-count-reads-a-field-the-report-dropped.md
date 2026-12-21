# UX-2356: the arms' ticket count reads a field the report dropped

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** lane Q's container reading for `UX-2221` (round 231, 2026-12-19) | **Serves:** R5 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** tests/unit/test_the_arms_ticket_count_reads_the_pool_report.py

## Motivation

`graviton_arms.sh`'s `shares()` prints `tickets %d` as the count of `jobserver_ledger` rows with `"from": "ticket"`.
`plane2/v4` dropped the raw `jobserver_ledger` (`UX-1524`), so the count is 0 whatever the controller booked:

```text
bga capture run --jobserver auto --jobserver-capacity 1 --bst-patch jobserver . cap1.json -- bst --builders 32 build all.bst
python3 -c "json.load(open('cap1.json')).get('jobserver_ledger')"  ->  None
```

The `tickets 0` that run 50519651313 printed for `patched32` is therefore unmeasured, not a zero.

## Decomposition

surfaces: `tools/jobserver/ledger.py`, `tools/bst_native_build_tracer.py`, `examples/11-serial-giant/graviton_arms.sh`
guards: a ledger with one `from: ticket` row reports 1 through the capture's report and the arms line
gap: the arms read a key the report no longer carries
track: bounded: publish `tickets_booked` in `jobserver_pool` beside `leaks`, read it in `shares()`

## Decision

The session's, 2026-12-20, on main 5e09bdf53 (round 235, lane F); v2 after the breaker's design pass 1 (both Mediums).

```text
Route:     the controller writes its in-memory `tickets_booked` on both of its `final` rows (`_write_final`'s
           counted row and its unread one); `summarize_jobserver_books` publishes the last controller-sourced final
           row's value as `jobserver_pool.tickets_booked`, None when there is no such row or it lacks the key (a
           shutdown.py stop row, an older ledger, a refused final write: unmeasured, never 0). `shares()` prints
           `tickets %s` from that key and reads idle and starved from `bga.plane2.jobserver_reductions(r)
           ["jobserver_shares"]` instead of the dropped `jobserver_ledger`; `-` for any value that is absent or None.
           The final row carries None, not 0, when the controller opened no ticket FIFO (`--bst-patch` off).
Rejected:  counting `"from": "ticket"` ledger rows (v1: a ticket row refused on ENOSPC while the final lands
           undercounts, measured by the breaker on a 64 KiB tmpfs; a truncated ledger the same); the status file
           (a second writer of the count).
Invariant: none
Files:     tools/jobserver/controller.py (`_write_final`, the `tickets_booked` field); tools/jobserver/ledger.py
           (`summarize_jobserver_books`, `_jobserver_pool_block`); examples/11-serial-giant/graviton_arms.sh
           (`shares()`); docs/guides/cli.md (the pool keys);
           tests/unit/test_the_arms_ticket_count_reads_the_pool_report.py
Proof:     `self.tickets_booked` is incremented only in `_spent` (controller.py:403), which `stop` calls before
           `_write_final`, so the final row's count includes every ticket booked whether or not its own row landed.
Size:      60
Guard:     a controller that books one ticket and whose ticket row is refused still publishes `tickets_booked` 1;
           `shares()` on a v4-shaped capture with `tickets_booked` 1 and `jobserver_shares` 0.25/0.50 prints
           `idle 0.25 starved 0.50` and `tickets 1`; with no final row it prints `tickets -`.
Mutation:  `shares()` reading `jobserver_ledger` again prints `idle 0.00 starved 0.00 ... tickets 0`; the field
           dropped from `_write_final` publishes None (`tickets -`): both red.
```

## Required Fix

Publish the controller's booked-ticket count in the report and read it there.

## Out of Scope

Whether real bst ever spends a ticket on a CPU cause (under the patch a CPU withdraw needs pool + 1 > capacity).

## Acceptance Test

A capture whose ledger holds one ticket row prints `tickets 1` on the arms line; with the key removed it reds.

## Attacks

Breaker design pass brk235 on the Decision (opus, 2026-12-20), on 5e09bdf53 (worktree `/tmp/claude-0/brk235/tree`).
The Decision's `count_tickets_booked` is prototyped as stated (rows with `"from": "ticket"` via `iter_jsonl_rows`).

### Pass 1 (UX-1904 design pass, 2026-12-20)

**new Highs: 0**

1. **Medium · a failed write · new** - ENOSPC refuses the ticket row, space returns, the final lands · *a count is
   never 0 when unmeasured*. Input: a 64 KiB tmpfs, the ledger padded to 4096 bytes, the tmpfs filled, the real
   `_append_row` for a ticket row, the filler removed, then the final row. Measured: `ticket row False`, `final row
   True`, rows `['hold', 'hold', 'final']`, count 0 with one booked. The Proof's "a ledger that holds the final row
   holds every booked ticket's row" is false: `_append_row` costs a refused row and goes on (UX-1458). A truncated
   ledger (UX-1642) undercounts the same way. Fix: the controller writes its in-memory `tickets_booked` on the
   `final` row; publish that (None with no final row); the per-row count is a cross-check only.
2. **Medium · a mode the guards never run (the same dropped field, same line) · pre-existing** - `shares()` still
   computes `idle` and `starved` from `r.get("jobserver_ledger")`. Input: a v4-shaped capture
   (`/tmp/claude-0/brk235/rep/cap_v4.json`) through the real `shares()`
   (`bash -c 'eval "$(sed -n "/^shares() {/,/^}/p" examples/11-serial-giant/graviton_arms.sh)"; shares cap_v4.json'`).
   Measured: `pool dynamic idle 0.00 starved 0.00 ... tickets 0`; `compute_jobserver_shares([], 4)` -> `(0.0, 0.0)`.
   v4 publishes `jobserver_shares` (`bga/plane2.py:277`). Fix: in Files, read idle/starved through
   `bga.plane2.jobserver_reductions(r)["jobserver_shares"]`, `-` when absent; the guard asserts no `0.00` on a v4
   capture with no shares.

Tried, no failure: another writer of `"from": "ticket"` (grep: `_spent` alone, `controller.py:401-408`, called from
`tick` and `stop`); the broker path (`--bst-patch` refuses `--plan`, and tickets exist only patched); a torn last line
(`iter_jsonl_rows` drops it; the final's `_log_malformed` names it - covered by fix 1). Note, not a finding:
`--bst-patch` off opens no ticket FIFO (`lifecycle.py:122`), so the rule prints `tickets 0`, a structural zero beside
a patched arm's measured one - `-` would say "not applicable".

v2 (2026-12-20) answers both: the count rides the controller's final row, and `shares()` reads the v4 reductions.

## Outcome (round 235, 2026-12-20) — 🟢 Done

**Premise:** held, and wider: `shares()` read idle and starved from the dropped ledger too, so a v4 capture printed
`idle 0.00 starved 0.00` beside `tickets 0`.

### The gap, measured

```text
$ shares cap_v4.json   (5e09bdf53's graviton_arms.sh; a v4 capture: jobserver_shares 0.25/0.50, jobserver_pool.tickets_booked 1)
pool dynamic idle 0.00 starved 0.00 admit None wait 0.0s rank None psiw None rssw None cpu_psi 0 ... tickets 0
```

### After

```text
$ shares cap_v4.json   (this branch)
pool dynamic idle 0.25 starved 0.50 admit None wait 0.0s rank None psiw None rssw None cpu_psi 0 ... tickets 1
$ python3 -m pytest -n 2 -q tests/unit/test_the_arms_ticket_count_reads_the_pool_report.py
8 passed
$ python3 -m pytest -n 2 -q $(python3 tools/dev_touching.py --base 5e09bdf53 --list)    (151 files)
13 failed, 5686 passed, 6 skipped: 12 need tests/ci_reference.json, flake_ledger.json, touch_map.json
(`tools/dev_records.py fetch`, not fetched in a worktree); the 13th, UX-2356's header Shape judgement -> mechanical, rewritten
```

The controller's two `final` rows (counted, unread) carry `tickets_booked` (None with no ticket FIFO);
`summarize_jobserver_books` publishes the last controller-sourced one as `jobserver_pool.tickets_booked`, None with no
such row or no key; `shares()` prints `tickets -` and `idle -`/`starved -` for an absent or None value.
`docs/guides/cli.md` names the key; no schema lists `jobserver_pool`'s inner keys (`tokens_refilled` is named in no
schema or golden).

### Mutations

| mutation | red |
|---|---|
| `shares()` reads `jobserver_ledger` again (shares and ticket rows) | 2 failed: the published-count line, the dash line |
| `tickets_booked` dropped from `_write_final`'s counted row | 1 failed: the refused-ticket-row test |
| `tickets_booked` published with no FIFO opened (`if self._ticketed` dropped) | 1 failed: no FIFO publishes None |
| `summarize_jobserver_books` `or 0` over an absent key | 2 failed: no-key row, no-FIFO |
| `summarize_jobserver_books` takes any final row, not the controller's | 1 failed: a later broker row (first run: 0 failed, test added) |
| `tickets_booked` deleted from the early-return unread final row | 1 failed: the unread-row test |
| `shares()` zero-fills an absent share | 1 failed: the dash line |

Deviation: header Shape judgement -> mechanical (`--shape --write`: the v2 Decision names files and guard); `tests/quality_reference.json`
controller.py file_lines 778 -> 780, ledger.py 1244 -> 1246, adopted by hand (`--adopt --force` zeroes `duplicate_blocks` on a path subset).
