# UX-3202: an interrupt cell hangs for a minute where dash drops the signal

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** UX-2803 | **Found by:** round 283's catch-up with main, 2026-12-23 | **Serves:** R4 | **Topic:** guards | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_a_capture_reports_its_own_build.py`

## Motivation

`test_an_interrupt_takes_no_log_from_a_build_that_goes_on` timed out after 60 s, on main at `a89c6876b` in 12 of 250 runs, five at a
time on 4 cores. The capture had passed the interrupt on; the cell's `/bin/sh` was alive with a fresh `sleep 60`.

## Decomposition

surfaces: two cells of `tests/unit/test_a_capture_reports_its_own_build.py`
inputs: a SIGINT to the script's group while dash starts a command
journey: read main's CI
gap: the cell's own shell loses the signal
track: mechanical

## Required Fix

The two cells' scripts hold no shell that waits while the interrupt comes.

## Out of Scope

A user's own script under dash: the capture waits for it up to 300 s and says so.

## Acceptance Test

250 rounds of the two cells, five at a time on 4 cores, pass.

## Outcome (session, 2026-12-23)

**Premise:** held. dash drops a signal it takes while it starts a command by `vfork`: with no bga at all, a script that polls and then
sleeps outlived a SIGINT to its group 6 times in 3,000.

### After

The scripts end in `exec sleep 60`, so no shell is there to lose it.

```text
50 rounds, five at a time, 4 cores       main a89c6876b, the first cell   12 failed of 250
                                         here, both cells                  0 failed of 250
```

### Mutations verified red and reverted (1)

| # | mutation | reddened |
|---|---|---|
| M1 | a log counts only where a shim began a build | both cells and 3 more |

### Deviation from the Required Fix

None.
