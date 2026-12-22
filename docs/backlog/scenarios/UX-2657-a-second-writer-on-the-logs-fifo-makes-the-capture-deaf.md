# UX-2657: a second writer on the wrapped log's FIFO makes the capture deaf to every signal

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** breaker, round 241, on Codex's log fixes, 2026-12-22 | **Serves:** a capture whose log pipe another process writes to as well | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the cells of `test_a_dead_stream_never_changes_an_interrupts_status.py` have one writer per FIFO

## Motivation

`_Log._pay` (`tools/bst_run_wrapped.py`) polls the log's FIFO, then writes to it blocking. A second process on the same
pipe can take the room in between; with a reader that has stalled, the write waits and a signal is only recorded:

```text
--wrapped-log FIFO, bst flooding, a second process writing 50-byte pieces, a reader that drains and then stalls
  b9794d2fe:       stuck in write(2) at stall 1,369; INT, INT, TERM over 4.5 s: no exit, bst not ended, hung at 22 s
  main 6ac0ecaca:  stuck at stall 0, the same end
```

bga alone writes the log and stderr from one thread, so a plain `2>&1 | less` does not reach it.

## Decomposition

surfaces: `tools/bst_run_wrapped.py` (`_Log`), `tools/stdio_sink.py` (`own_description`)
guards: `tests/unit/test_a_dead_stream_never_changes_an_interrupts_status.py`
gap: a poll is a promise only while nobody else writes; the terminal's non-blocking description does not have it
track: judgement

## Required Fix

A FIFO log is written through its own non-blocking description, as a terminal is, so no write outlives its poll. The
original description keeps its flags: the other writer never sees `O_NONBLOCK`.

## Out of Scope

A regular file; the order in which two writers' lines land.

## Acceptance Test

A cell with a second writer and a poll that promises room there is not: one signal ends the build and sets the status,
red on `b9794d2fe`; the second writer's descriptor still reads blocking.

## Breaker Lows

- low · `tools/bst_run_wrapped.py` · scale · `owed` is copied whole per line, so a stop with an unread log is quadratic: 35.6 s for 40,000 lines, 0.9 s to a file; main hangs · `bst` flooding, FIFO never read
- low · `tools/stdio_sink.py` · identity · `own_description` of a pty master opens a new pty and the lines vanish; no CLI path does it · `_Log` over `os.openpty()[0]`
