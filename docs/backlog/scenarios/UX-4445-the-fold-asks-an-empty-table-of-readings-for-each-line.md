# UX-4445: the fold asks an empty table of readings for each process, and is over its budget on Python 3.11

**Priority:** High | **Status:** 🟢 Done | **Depends on:** — | **Found by:** main's run on `f5dd8ecc4`, job 163288795222 (Python 3.11), and PR 610's new-tests job, 2026-12-30 | **Serves:** a session reading a red main | **Topic:** capture | **Area:** tools | **Shape:** bounded | **Reading:** container

**Guard:** `tests/unit/test_the_report_fits_a_budget_per_process.py`

**Raises:** `tools/bst_native_build_tracer.py`

## Motivation

`UX-4321` gave the pairing a table of readings, and a process asks it four times: at its START, at its END, at the log's end, and for the END's `src`. In nearly every log it is empty. `test_a_process_costs_no_more_than_its_budget[fold calls-745]` counts 745.94 calls a process on 3.11, and 742.93 on 3.13. The pull request ran the suite on 3.12 alone, where it passes.

## Decomposition

surfaces: `stream_records`, `_at_the_logs_end` in `tools/bst_native_build_tracer.py`
inputs: a log with a reading and one without; one stream and two
track: bounded

## Required Fix

A log without a reading makes no call for one, and an END's `src` is read once.

## Out of Scope

A higher budget.

## Acceptance Test

The test on Python 3.11 with the budget as it is. Mutation: the four calls back.

## Outcome (round 359, 2026-12-30) — 🟢 Done

Calls a process, by the test's own `slopes`:

```text
             3.11     3.13
0.11.0     735.91   732.90
main       745.94   742.93
this row   738.92   735.91
```

The three left are the call that joins two figures, and the pairing's two that tell a reading from an END. The reader of opens keeps its one more, 126.75 of 128.

```text
$ PYTHONPATH=. python3.11 - <<'PY'   # and python3 for 3.13
import pathlib, tempfile
from tests.unit import test_the_report_fits_a_budget_per_process as t
print({k: round(v, 2) for k, v in t.slopes(pathlib.Path(tempfile.mkdtemp()))[0].items() if "calls" in k})
PY
{'fold calls': 738.92, 'opens calls': 126.75}
```

| mutation | reddened |
|---|---|
| main's code, the four calls back | the budget on 3.11, 745.94 of 745 |

**Deviation from the Required Fix:** none.
