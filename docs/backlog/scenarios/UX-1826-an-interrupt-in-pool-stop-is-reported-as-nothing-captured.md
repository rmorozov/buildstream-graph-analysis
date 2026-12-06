# UX-1826: an interrupt in pool stop is reported as "Interrupted before the build started ... Nothing was captured"

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 202's UX-1590 verifier (tracer2.py, 941 of 1000 runs) | **Serves:** R1 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — not started; the Acceptance Test names the guard to write

## Motivation

The CLI catches a bare KeyboardInterrupt (tools/bst_native_build_tracer.py, the capture command's handler) and
prints "Interrupted before the build started ... Nothing was captured" even when the interrupt was cut in `pool.stop`
after the build and the books were copied out: 941 of 1000 tracer2.py runs at round 202's head, the same on
973fd4d6. A disk-full error during the small copies becomes the interrupt's `__context__` and never reaches stderr.

## Decomposition

surfaces: the capture command's KeyboardInterrupt handler in `tools/bst_native_build_tracer.py`
guards: tracer2.py's stderr after a stop interrupt, and after ENOSPC in a small copy
gap: the handler does not know how far the run got
track: bounded

## Decision

```text
Route:     Signals move from run_traced_build's per-call decorator to each command-line entry point: the capture's
           `main` and `bga snapshot`'s `main` own SIGINT and SIGTERM until they return the exit status. The decorator
           does nothing when an owner is installed and still covers its direct callers (bga_doctor.py:956, tests), so
           no restore runs inside the run's error path. The owner records only the first signal: SIGINT is recorded
           then passed to the handler it replaced; SIGTERM raises once and later ones are only recorded.
           `_signals_held` and `_given_back` re-send through one helper: the earliest SIGTERM or SIGHUP, else the
           earliest signal. In the teardown `finally` the first line is `with teardown_signals()`; `torn` and `halted`
           are set inside it, `interrupted` where `halted` catches a KeyboardInterrupt. The teardown keeps `fault`, the
           first OSError from its own writes. Once `torn` is set any KeyboardInterrupt leaving the run becomes
           CaptureInterrupted(fault=...), and main prints the fault and the output directory.
Rejected:  mask the signals at the decorator's restore (a signal already arrived still reaches the default SIGINT
           handler, read from CPython's signalmodule.c); `torn` set when the build returns (set inside the guard it
           means the copy was attempted); fault = newest OSError on the chain (the terminal's EIO); fault by its path
Files:     tools/bst_native_build_tracer.py (344-397, 3263-3306, main's entry 11515, handlers 11872-11903);
           tools/bga_snapshot.py (main's entry); tools/jobserver/_io.py (291, the re-send helper);
           tools/jobserver/shutdown.py (122-123); tests/unit/test_an_interrupted_pool_stop_still_copies_the_books_out.py;
           tests/unit/test_the_pool_owns_its_fds_from_open_to_close.py (254);
           tests/unit/test_an_interrupt_after_the_build_never_says_nothing_was_captured.py
Size:      190
Guard:     the walk widened from the inner try's last line to main's except clauses (main driven with `_capture`'s
           stubs): 30 seeds, a first and second signal from SIGINT/SIGTERM at any line event and an ENOSPC at one
           teardown write; holds the Invariant; stderr never says "Nothing was captured". Two re-send cases: SIGTERM
           and SIGHUP both held in `_signals_held` and in `_given_back`; the earliest is re-sent.
Mutation:  the outer check back to `if not interrupted`; torn/halted set before the guard; the decorator restores
           inside the run; fault = newest OSError (tty EIO plus copy ENOSPC); the last signal wins (INT then TERM
           exits 143); SIGTERM outranks in the re-send (HUP then TERM held). Each red.
Class:     product (R1)
Invariant: from the guard's first line to main's return, any first and second signal at any line event and an ENOSPC
           at any one teardown write: status files and every book before the fault whole; the raw log whole or its kept
           path named; nothing half-written; the caller holds CaptureInterrupted; stderr names the first signal and the
           fault where it can be written; exit 128+first signal whatever printing does. Open: the bytecodes between
           `finally:` and the guard's swap, finer than a line.
Proof:     "did the run reach its teardown" -> `torn`, set inside the guard by run_traced_build on the main thread,
           read only by its outer except. "which signal ended it" -> the owner's first recorded signal, written once by
           handlers that run only on the main thread. "which write failed" -> `fault`, set by the teardown's own except.
Split:     track 1 of 2, in series; UX-1825 on top (opus medium each, each with its own breaker pass)
Question:  none
```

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

An interrupt after the build says what was captured and where; an OSError behind it is printed.

## Out of Scope

A third interrupt.

## Acceptance Test

tracer2.py 100 runs: no "Nothing was captured" where an output directory holds books; an injected ENOSPC is named on stderr. Mutation: the old message (red).
