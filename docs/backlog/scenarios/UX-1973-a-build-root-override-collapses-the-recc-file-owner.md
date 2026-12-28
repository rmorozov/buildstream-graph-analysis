# UX-1973: a `build-root` override collapses every recc file onto one phantom element

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the breaker's code pass 2 on round 208 (recc lane), 2026-12-06; scratch b2* under the lane session's scratchpad; Codex on #400 (comment 4821880604, with UX-1971), 2026-12-07 | **Serves:** R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_recc_counter_lands_on_its_own_sandbox.py`

**Invariant:** a recc file's counters and the processes of its sandbox land on one element, or the counters on none.

## Motivation

`_row_owner` prefers `dir_tag` over `resolved`. Under a project-wide `build-root: /buildstream-build`, `element_from_build_root` gives `buildstream-build` for every sandbox, so two elements sharing a shim pid publish a phantom block `buildstream-build` (hits 6, "tree and metrics disagree") while `e1.bst` and `e2.bst` read metrics null, `not-collected`.

## Decision

```text
Route:     Rows with one shim pid are several sandboxes. The shim writes `started_monotonic` on its row, the hook's own
           clock read before it execs, so the pid's records at or after row k's and before row k+1's are row k's.
           `ReccCost` splits the pid there, for the tree and the metrics alike. A row's element is the one its own command
           digest or project names (never its timing), else its `dir_tag` when that is an element of the run, else none:
           its file is then unattributed. The run's own answer for such a pid is dropped before the fold, for it is the
           last row's alone. A pid whose rows lack the field has no windows; a row whose pid is its own is unchanged.
Rejected:  An offset between the wall clock and the hook's, taken from the smallest first-record delay: a suspended host, a
           clock step or one odd row moves it. A unique `inv=` at the source: `ElementCpuSampler` reads it as a host pid.
           Splitting only the metrics: one element's tree then holds both sandboxes.
Proof:     Both clocks are CLOCK_MONOTONIC of one host, and a pid is free only after its sandbox ended, so no record of row
           k is under its start and none of row k-1's is over it.
```

## Decomposition

Surfaces: `tools/native_trace/recc_cost.py` (and its tracer glue). Input classes: the reproduction above; the
UX-1808 fixtures, which must not move.

## Attacks

- High: with the clock set between the two sandboxes the offset gave one's processes to the other. Fixed: `started_monotonic`.
- High: a row a sandbox wrote with an early `started_at` moved the offset for all. Fixed: there is no offset.
- High: the last row's element named every process of the shared pid before the fold saw them. Fixed: dropped before it.
- Residual, filed as `UX-3200`: the rest of the Plane 2 report still reads a shared pid as one sandbox, now under its own tag
  and not under the other element's name.
- Low (code): two rows that name one element lost its name in a capture older than `started_monotonic`. Fixed: a pid whose rows
  all name one element keeps it.
- Low (code): 8,000 rows of one pid took 5.4 s. Fixed: 10,000 take 0.6 s.
- Low (code): two reused sandboxes that send metrics by UDP read `not-collected`. Fixed: a row is found by itself, not its nonce.
- Low (code): a sandbox that writes a row with another's pid makes that one's name the build root's. Accepted: it could always
  write another name there.

## Required Fix

Own a file by the row's nonce and its element as resolved by the run; `dir_tag` only when nothing else names the element, and never when it does not name an element of the run.

## Out of Scope

Anything outside the recc fold and its sidecar.

## Acceptance Test

The collide fixture under a `build-root` override reads e1 and e2 with their own counters and no phantom block; a mutation preferring `dir_tag` reddens it.

## Outcome (session, 2026-12-23)

**Premise:** held: two sandboxes of shim pid 7 under one `build-root` published a phantom `buildstream-build` block.

### After

The collision reads a.bst 3 reccs and 3 hits, b.bst 6 and 6, no unattributed file, with the wall clock moved 1.5 s back and 30 s
forward between them. A row nothing names leaves its file unattributed.

Report time where many rows share one pid, which a sandbox can write. `d635e50bf` is this branch before the verifier's finding:

```text
$ PYTHONPATH=. python3 - <<'PY'
import json, pathlib, tempfile, time
from tools import bst_native_build_tracer as tracer
for rows in (1000, 5000, 20000):
    made = pathlib.Path(tempfile.mkdtemp())
    with open(made / "trace.log", "w") as log:
        for n in range(300):
            at = f"pid={100 + n} ppid=2 ts=%.1f element=e.bst inv=7 argv=whole"
            log.write(f"START {at % (1 + n)} cmd=gcc -c a.c\nEND {at % (1.5 + n)} utime=0.01 stime=0.0 cmd=gcc -c a.c\n")
    row = {"invocation_id": 7, "dir_tag": "e.bst"}
    lines = [json.dumps({**row, "started_at": 1.0 + n, "started_monotonic": 0.5 + n}) for n in range(rows)]
    (made / "rows.jsonl").write_text("\n".join(lines) + "\n")
    start = time.process_time()
    tracer.load_and_summarize(str(made / "trace.log"), invocation_log_path=str(made / "rows.jsonl"))
    print(f"{rows:6} rows  {time.process_time() - start:6.2f} s")
PY
              here    d635e50bf   main 9e0bfe06b
  1000 rows   0.03 s     0.05 s     0.02 s
  5000 rows   0.06 s     0.90 s     0.02 s
 20000 rows   0.16 s    14.61 s     0.05 s
```

### Mutations verified red and reverted (8)

| # | mutation | reddened |
|---|---|---|
| M1 | dir_tag of no element | `test_a_reused_pid_its_commands_do_not_name_is_unattributed_never_the_build_root` and 1 more |
| M2 | tree not split | `test_a_reused_pid_with_no_file_says_what_its_own_sandbox_sent_the_metrics_to` and 2 more |
| M3 | the last row names the pid | `test_a_reused_pid_with_no_file_says_what_its_own_sandbox_sent_the_metrics_to` and 2 more |
| M4 | windows on the wall clock | `test_a_reused_pid_with_no_file_says_what_its_own_sandbox_sent_the_metrics_to` and 4 more |
| M5 | one element's rows dropped too | `test_an_old_captures_shared_pid_of_one_element_keeps_its_name_and_its_sum` |
| M6 | owner by nonce no window | `test_a_reused_pid_with_no_file_says_what_its_own_sandbox_sent_the_metrics_to` and 2 more |
| M7 | rows named by timing | `test_a_reused_pid_is_never_named_by_its_timing` |
| M8 | project not read | `test_a_reused_pid_is_named_by_its_rows_project_where_its_commands_are_not_known` |

### Deviation from the Required Fix

The shim's row carries a new field, `started_monotonic`; the row asked for the nonce alone, which names the file and not the
processes. `UX-3200` holds the rest of the report.
