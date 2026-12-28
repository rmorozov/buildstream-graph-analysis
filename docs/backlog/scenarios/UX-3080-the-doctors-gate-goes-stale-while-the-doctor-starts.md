# UX-3080: the doctor's gate cell goes stale while the doctor starts

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** UX-1516 | **Found by:** CI's loaded repeats on PR 485, 2026-12-23 | **Serves:** R4 | **Topic:** guards | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_the_doctor_names_each_refusal.py`

## Motivation

`new-tests (2)` on cd0873284 (job 158848108245), one of 2,691: `test_inside_a_capture_the_doctor_names_the_policy_and_the_gate`
wanted `green` and read `gate     stale, 874 ms old (fresh is 750 ms): reads red`. a54aff128 touches the gate just before each doctor
starts, so the cell still reds when Python alone takes 750 ms to start. A real gate is written every 0.25 s by its controller.

## Required Fix

The cell's gate is written while the doctor runs, as a controller writes it.

## Out of Scope

The 750 ms itself (`GATE_FRESH_MS`).

## Acceptance Test

With `sleep 1` before each doctor, the cell passes; without the writer it reds with `stale`. The stale case still reads stale.

## Outcome (session, 2026-12-23)

**Premise:** held. The same error, made certain by a doctor that starts 1 s late:

```text
$ pytest tests/unit/test_the_doctor_names_each_refusal.py -k policy_and_the_gate   (sh -c 'sleep 1; exec "$@"' before each doctor)
main 18af04dee    1 failed    assert (True and 'green' in 'gate     stale, ...
with the writer   1 passed
```

### After

`_ticked` writes the gate's time every 0.25 s while a doctor runs. The last case sets the time to 1970 with no writer, and still reads
`stale`.

### Mutations verified red and reverted (1)

| # | mutation | reddened |
|---|---|---|
| M1 | the writer removed, the doctor slow | the cell, with `stale` |

### Deviation from the Required Fix

None.
