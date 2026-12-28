# UX-3434: one Ctrl-C kills a build that is ending, when the terminal stops taking output during the grace

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** `UX-3433`'s breaker, round 299, 2026-12-24, pre-existing | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_stalled_reader_costs_a_stop_a_bound.py`

## Motivation

`by_itself` notes `lapsed_at`, then writes its line, then `escalate` sends SIGTERM. With a stalled reader the write waits `STALL_S` = 2 s, longer than the
`PAIR_S` = 1 s in which an outer SIGTERM is the lapse's. `docs/audits/data/round-299-stalled-reader/stall.py`: Ctrl-C once, Ctrl-S 1.5 s later, grace 3 s, a `bst`
that needs 4 s after SIGTERM, on `e42c425a9` and on main `984364401`:

```text
ctrl-s two    3.01 inner wait over; 5.33 outer SIGTERM, 2.32 s since the lapse, counted; bst killed
ctrl-s one    killed (a script's capture, whose shim is the inner one)
none          stopped
ctrl-s        stopped, with STALL_S at 0.4
```

## Decomposition

surfaces: `_Stop.by_itself` and `escalate` in `tools/bst_run_wrapped.py`; `Owner._on` in `tools/capture_owner.py`; `STALL_S` in `tools/stdio_sink.py`
inputs: Ctrl-S on a terminal, a full pipe; one capture of a script and two; a real second Ctrl-C while the line waits
journey: press Ctrl-C once with the terminal stopped, and keep `bst`'s summary
gap: two clocks, and the shorter one starts before a wait the longer one allows
track: judgement

## Decision

```text
Route:     the SIGTERM goes first, and the line that says why after it. The gap between two captures' clocks no longer holds a write.
Files:     tools/bst_run_wrapped.py, tests/unit/test_a_stalled_reader_costs_a_stop_a_bound.py
Mutation:  the line before the signal, with the lapse noted before it
Class:     product
Invariant: one Ctrl-C is one SIGTERM step in each capture around a build
Proof:     the lapse and the signal have no wait between them
```

## Attacks

First pass, on `e72b7c8b2`: no failure. A stopped terminal with two captures ended cleanly after one SIGTERM.

Second pass, on `95293eb00`: no failure.

## Required Fix

An outer capture's SIGTERM is the lapse's however long our own line waited for a reader. A real second Ctrl-C still ends the SIGTERM step.

## Out of Scope

A capture the host kept off the CPU for a second.

## Acceptance Test

`stall.py ctrl-s one`, `ctrl-s two` and `pipe two` end with `stopped`; a second Ctrl-C ends the step. Noting the lapse before the write alone reddens it.

## Outcome (round 304, 2026-12-24) — 🟢 Done

**Premise:** held.

### The gap and the close, measured

`docs/audits/data/round-299-stalled-reader/stall.py`, each cell on main `dd13dd959` and here:

```text
ctrl-s one, ctrl-s two, pipe one, pipe two    main: `bst` killed    here: stopped
a second Ctrl-C in the SIGTERM step           ends it on both
```

### Mutations verified red and reverted

| mutation | reddened |
|---|---|
| the line before the signal | `test_a_line_that_waits_is_no_second_ctrl_c` |

### Deviation from the Required Fix

None. The SIGTERM goes first and its line after it, so no wait for a reader comes between the lapse and the signal.
