# UX-3330: an interrupt between two polls of a stuck pipe does not name the reader, nor mute the stream

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the steward, main's CI at `b52d00810`, test (3.12), job 159226967826, 2026-12-24 | **Serves:** a session reading a red main | **Topic:** guards | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_dead_stream_never_changes_an_interrupts_status.py`

**Flake:** tests/unit/test_a_dead_stream_never_changes_an_interrupts_status.py

## Motivation

`Quiet._write` looks whether the reader is stuck only when the interrupt raises inside the `try` around its poll and its write.
Every 250 ms the loop leaves that `try`, and a `KeyboardInterrupt` that Python raises there passes `_stalled` by. The loss is
still said (`UX-2751`), but as "an interrupt came in a write", and the stream is not muted, so the next write waits for
the stuck reader again. `test_a_ctrl_c_that_cuts_a_stuck_report_still_says_so` redded on it, 1 failed of 24,840.

[`gap.py`](../../audits/data/round-290-interrupt-gap/gap.py) fills a pipe and interrupts the write in both places, on `3958633f6`:

```text
$ python3 docs/audits/data/round-290-interrupt-gap/gap.py inside
inside cut = True interrupted = True muted = True
$ python3 docs/audits/data/round-290-interrupt-gap/gap.py outside
outside cut = False interrupted = True muted = False
```

## Required Fix

An interrupt anywhere in the loop asks whether the pipe has room, and calls the reader stuck when it has none.

## Out of Scope

An interrupt before `write()`'s own `try` (`UX-2751`, not covered there either).

## Acceptance Test

A cell raises the interrupt between two polls, and reads the reader's name in the line and a muted stream; it reddens with today's
`except` around the poll and the write alone.

## Outcome (round 328, 2026-12-26)

**Premise:** held. One `try` is now around the whole loop, and an interrupt in it asks once whether the pipe has room.

```text
$ python3 docs/audits/data/round-290-interrupt-gap/gap.py outside
outside cut = True interrupted = True muted = True          (before: False, True, False)
```

| # | mutation | reddened |
|---|---|---|
| M1 | main's `except` around the poll and the write alone | `test_an_interrupt_between_two_polls_of_a_stuck_pipe_names_the_reader[stuck]` |
| M2 | the reader called stuck without asking | the same, `[read meanwhile]` |
