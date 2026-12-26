# UX-3772: a capture or a refusal waits for ever on a file that nobody reads

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 325, joining Lows of one cause by the owner's rule of 2026-12-26 (`UX-3751`) | **Serves:** R1, R4 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Lows:** `tracer` · hangs, `capture` · hangs, `report` · hangs

**Guard:** `tests/unit/test_no_output_nobody_reads_holds_a_capture.py`

## Motivation

`UX-3230` bounded the wait on a full stderr. The same wait is left at the samples file, at a FIFO with no reader, at a wrapper's own stderr and in `bga/refusal.py`. Each needs an output that somebody opened and stopped reading, such as a stopped `less`.

The lines that wait with it: `dev_lows.py --group tracer hangs`, `dev_lows.py --group capture hangs`, `dev_lows.py --group report hangs`.

## Decomposition

surfaces: the samples and report writers in `tools/bst_native_build_tracer.py`, `tools/stdio_sink.py`, `bga/refusal.py`
inputs: each joined row's case and each line of the group
track: judgement: one cause, so one design first; a case that turns out to have another cause leaves the row

## Decision

`Route:` (a) *A samples file* that is no regular file is opened and written without blocking, through a description of its own. Rows go out one `write` each. It waits until 2 s (`STALL_S`) passed in which nobody opened it or took a byte, and a Ctrl-C ends that; then the series is
refused as a full disk refuses it, and the capture names it and goes on.
(b) *A refusal's document* is measured in the bytes its stream will write, not in characters, and written without blocking: a pipe takes 4096 bytes whole or none; a socket is sent to with `MSG_DONTWAIT`. A caller's own stream object is written as it was. What finds
no room is dropped, and the exit code stands.
Not changed: the raw log, the wrapped log and the report wait for the reader of a FIFO as long as it takes, and one Ctrl-C ends each; a wrapper with a stalled stderr ends in 9.4 s, 125.7 s in round 241.
`Files:` `tools/bst_native_build_tracer.py` (`_Samples` and its two writers), `bga/refusal.py`
`Guard:` `tests/unit/test_no_output_nobody_reads_holds_a_capture.py`
`Mutation:` a blocking open; a blocking write; characters for bytes; no bound on the wait; a full pipe refused at once; a write after the file was closed
`Class:` product
`Invariant:` no write to an output that nobody reads holds a capture or a refusal for more than 2 s, and what was cut is named
`Proof:` on `24a3b8fce` `--cpu-samples f` and `--host-samples f` hang after two Ctrl-C, both with no reader and, `--cpu-samples`, with one that stopped; a refusal in UTF-16 waits over 8 s at one free page

## Attacks

The breaker's pass on the design, 2026-12-26, before any of it was built.

- **Medium, measured.** "Waits 2 s once" could be read as one full pipe for each capture: a live `gzip` met 12 in 10 ticks, the longest 4.7 ms. The 2 s are now without progress.
- **Medium.** A thread that `join` gave up on writes into a number that another file has by then. The close takes the writers' lock, and what comes after it writes nothing.
- **Low.** `/dev/stdout` on a socket says ENXIO too. Only a FIFO is waited for; the rest is refused with what the open said.
- **Low, dropped.** A TCP socket as stdout takes a part of a refusal when it has less than 4096 bytes of room: the reader has that much unread already.

On the code, the same day, no High:

- **Low, measured.** Two series that nobody reads waited one after the other, 4.4 s. They wait together now.

The verifier's, the same day:

- **Medium, measured.** A refusal into a connection that its reader had reset ended in a traceback, for the write goes past the stream that kept such an error. It says that standard output refused a write, as on main.

The breaker's on the fixes, the same day, no High:

- **Low, measured.** A second series whose reader came 2 s after the first one's wait began was refused. Once the first has its reader the second has a wait of its own.

## Required Fix

One bounded write for every output that a user may name, and a Ctrl-C ends it.

## Out of Scope

A case that only a contrived program meets: it ends as dropped with that reason (`dev_lows.py --end`).

## Acceptance Test

Each case of the group ends within the stated bound and says which output was cut. Mutation: a blocking open.

## Outcome

Closed in round 332, 2026-12-26. A capture of a 3 s build whose samples file is a FIFO, main `24a3b8fce` then this row:

```text
                                         main                              this row
--cpu-samples, no reader                 hangs, two Ctrl-C do not end it   6.8 s, named, exit 1
--host-samples, no reader                hangs, two Ctrl-C do not end it   6.6 s, named, exit 1
--cpu-samples, a reader that stopped     hangs, two Ctrl-C do not end it   6.6 s, named, exit 1
a reader that lags, 65 kB at 80 kB/s     -                                 every row whole
a refusal in UTF-16, one page free       waits over 8 s                    ends at once, nothing torn
```

13 mutations, each red over a green baseline, three of them by a time limit. The breaker's reader that sleeps 3 s and then takes a line each 0.3 s got every row.

Lows: a wrapper whose stderr stalls ends in 9.4 s, 125.7 s in round 241; the four others end with this row.

Deviation: none. A caller's own stream object as stdout is still written the way it was, so it can wait.
