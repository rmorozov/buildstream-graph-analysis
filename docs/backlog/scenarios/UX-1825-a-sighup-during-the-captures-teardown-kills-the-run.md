# UX-1825: a SIGHUP during the capture's teardown kills the run before its status files

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** UX-1931 | **Found by:** round 202's UX-1590 verifier | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_one_owner_takes_every_signal_of_a_capture.py`

## Motivation

No handler is installed for SIGHUP during a capture, so `_swapped_in` never takes it over: a SIGHUP as the second
signal (a closed terminal) ends the run with exit 129 and the admission status file missing. SIGTERM as the second
signal is deferred and the books land. Same on 973fd4d6.

## Decomposition

surfaces: the tracer's signal setup in `tools/bst_native_build_tracer.py`; `_teardown_signals` in `tools/jobserver/shutdown.py`
guards: SIGHUP as the first and second signal under tracer2.py
gap: a default-action signal is never deferred
track: judgement - treat SIGHUP as SIGTERM for the capture

## Decision

UX-1931's Decision (round 241) carries this row; its Guard names this row's cells. The two attack passes below were
made on this row's superseded December Decision (`git log` has it); UX-1931's design answers each.

## Attacks

### Pass 1, on the first Decision (both rows)

Breaker design pass brk208-teardown (opus, on the Decisions of UX-1826 and UX-1825; repros in /tmp/brk208-teardown).
Each line is transition · fault · what must hold, and an input the first guard runs.

1. HUP handler's tty test · a real close hangs the tty up before the handler runs: isatty(1/2) is False (TCGETS EIO), no redirect, run_wrapped's emit hits EIO before shutdown_build_group · bst stopped before the teardown, the caller holds CaptureInterrupted (measured: bst alive, caller held OSError(EIO); ttys recorded at entry fixed it).
2. One terminal close sends two HUPs in the same millisecond (kernel to the foreground group, bash's forward) · the second raises inside shutdown_build_group's wait · the build group stops before pool.stop (measured 3/3 bst alive).
3. The wrapper's handler restore (`_sigterm_is_an_interrupt` finally) · a signal at the restore line · a bare KeyboardInterrupt with CaptureInterrupted as __context__, "Nothing was captured" (pre-existing, 3.11-3.13; HUP widens it).
4. `torn = True` and `halted = None` before `with teardown_signals()` · a signal at those line events · books and status land, CaptureInterrupted held; the walk today never reaches this window, item 3, the outer except or the raise.
5. The HUP redirect · TERM or INT between the open and the second dup2 · fd 2 left on the dead tty, one fd leaked.
6. The HUP redirect · EMFILE on os.open(devnull) (proxies fitted to the fd limit, UX-1464) · OSError replaces the interrupt.
7. Re-sending held signals · HUP and TERM both held in `_io._signals_held` · only TERM delivered, HUP dropped (`_io.py:291` and `_given_back`).
8. Salvage prints to `tee` that dies with the terminal · EPIPE on a non-tty fd · exit 1, must be 128+signal.
9. Printing the fault with stderr full (ENOSPC) · exit 1, must be 128+signal.
10. Several OSErrors on the chain (tty EIO/EPIPE, Popen ENOENT, the copy's ENOSPC) · "first on the chain" is the newest, the tty's · the fault named is the teardown write's, by its path.
11. INT first, HUP second · `_INTERRUPT_SIGNAL` overwritten, exit 129 · the Invariant must say first or last.
12. Live tty with `kill -HUP` or `timeout -s HUP` · the redirect discards stderr on a working terminal · stderr names it whenever it can be written.
13. HUP during the raw-log gzip after capture_main returns · SIG_DFL again, dies mid-gzip (pre-existing; TERM the same).
14. Disowned or background job: tty hung up, no HUP · emit's EIO is no interrupt, bst orphaned (pre-existing; a scope line).
Tried, no break: nohup; a tty on stdin only; pool, sampler and compressor threads; exception chain cycles (a visited set).

The architect's revision answers them by mechanism: signals owned by the entry points (3, 4, 11, 13), a stdio sink (1, 5, 6, 8, 9, 12, 14), the first signal recorded and later HUPs only recorded (2, 11), one re-send helper (7), the fault kept where the teardown's write fails (10).

### Pass 2, on the revised Decisions (owner, sink, re-send helper, torn in the guard, kept fault)

Repros in /tmp/brk208-teardown/p2/. 4 block code (1, 2 new mechanisms; 3, 4 old defects the new Invariant claims).

1. Re-send through `_on` · INT then TERM held in a teardown guard: `_on` keeps its own pending list, the owner never sees the INT, the helper picks TERM, exit 143 · first signal sets the exit, 130 (new).
2. The `bst` shim (bst_run_wrapped.py, own process, no owner, no sink) · after a terminal close its "Stopping" line gets EIO and it dies before its own shutdown_build_group; bst ends by SIGPIPE, Plane 1 has no summary · the build group stopped in order (new).
3. Entering the guard · a signal at `_teardown_signals`' first line (shutdown.py:83), before its try: no torn, no pool.stop, no copy-out, no status files, bare KeyboardInterrupt (3.11-3.13) · "finer than a line" is wrong (pre-existing).
4. Status dump (tracer.py:2731) truncates then writes: a refused write leaves `'{"pool_size"'` · nothing half-written; temp + os.replace (pre-existing).
5. `_append_row` (`_io.py:350`) swallows ENOSPC and returns False; publish_raw_log's refusal is a string · fault stays None, stderr names nothing (new).
6. The sink · transient EAGAIN on an O_NONBLOCK terminal description: quiet after 1039 lines on a live pty · EAGAIN/EINTR are transient (new).
7. The sink's lifetime · restored sys.stdout/stderr make the exit flush fail: 120 after sys.exit(129) (buffered; this environment's PYTHONUNBUFFERED=1 hid it in pass 1) · never restored, idempotent when nested (new).
8. SIGINT at SIG_IGN at entry (`cmd &` from sh) · "passed to the handler it replaced" calls a Handlers enum: TypeError · an ignored signal stays ignored (new).
9. A second SIGINT after a first TERM/HUP during main's salvage · KeyboardInterrupt escapes main's excepts: 130 or "Nothing was captured" · 128+first (new; design only).
10. Nested owners (snapshot calls capture in-process) · the second HUP of a pair raises in the gzip · one owner, one first signal (new; design only).
11. An owner flag that outlives a cut restore makes the decorator a no-op for later in-process callers · detect the owner by the handler's identity (new; design only).
12. Streams captured before the sink (logging_config.py:44, cli.py:4097 fileno, progress.py:76 isatty, faulthandler) · the sink delegates and is installed before configure_logging (new).
13. bga_doctor calls the run with no owner or sink; CaptureInterrupted reads "the probe capture could not start" (pre-existing; a scope line).

## Required Fix

A SIGHUP during the capture is handled like SIGTERM: the books land and stderr names it.

## Out of Scope

SIGKILL.

## Acceptance Test

A capture under a SIGHUP, alone, doubled or second, at any moment: 0 missing status files in 500 seeded runs of
`python3 -m tests.capture_cells`. Mutation: no SIGHUP handler (red). (Round 241: this named 1000 runs of `tracer2.py`, a
round-202 scratch script that is not in the tree.)

## Outcome (round 241, 2026-12-22)

**Premise:** held; UX-1931 carries the change and its readings.

### The gap, measured

```text
base, a terminal closed (two SIGHUPs 0, 0.5 or 1 ms apart): exit -1, bst and casd left, no status file
```

### After

```text
the same three: exit 129, both status files whole, bst ended before pool.stop, no process or scratch left
SIGHUP on a live terminal: 129, stderr names SIGHUP; SIGHUP in the gzip: 129, plane2.log.gz whole
storm, 300 seeded captures on 3.13.18 and 200 on 3.11.18: no status file missing or torn
```

The storm sends HUP, INT and TERM one to three times at any moment of a whole capture. Cells: `test_a_closed_terminal_ends_the_capture_with_its_books` (three gaps),
`test_a_sighup_on_a_live_terminal_is_named`, `test_a_sighup_in_the_gzip_leaves_a_whole_archive`.

### Mutations verified red and reverted (1)

SIGHUP out of `SIGNALS`: 5 of 5 (the cells above).
