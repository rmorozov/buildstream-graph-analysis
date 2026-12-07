# UX-1825: a SIGHUP during the capture's teardown kills the run before its status files

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** UX-1931 | **Found by:** round 202's UX-1590 verifier | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** none — not started; the Acceptance Test names the guard to write

## Motivation

No handler is installed for SIGHUP during a capture, so `_swapped_in` never takes it over: a SIGHUP as the second
signal (a closed terminal) ends the run with exit 129 and the admission status file missing. SIGTERM as the second
signal is deferred and the books land. Same on 973fd4d6.

## Decomposition

surfaces: the tracer's signal setup in `tools/bst_native_build_tracer.py`; `_teardown_signals` in `tools/jobserver/shutdown.py`
guards: SIGHUP as the first and second signal under tracer2.py
gap: a default-action signal is never deferred
track: judgement - treat SIGHUP as SIGTERM for the capture

Deferred past the pilot (2026-12-06): two design passes found 14, then 13 attacks; the route is UX-1931's one design for signal ownership and dead stdio. The pilot runs under tmux or nohup.

## Decision

```text
Route:     SIGHUP joins UX-1826's owner as SIGTERM's twin: the first raises, later ones only recorded, so the two
           SIGHUPs a terminal close sends never cut shutdown_build_group. A SIGHUP ignored at entry (nohup) is left
           alone. Nothing is redirected when the signal lands. Each command-line entry point wraps sys.stdout and
           sys.stderr in a sink: any OSError from a write or flush (EIO from a hung terminal, EPIPE from a dead tee,
           ENOSPC) makes that stream quiet for the rest of the process. So `kill -HUP` on a live terminal still names
           it, a hung terminal costs nothing, and CPython's exit 120 on a failed flush at exit cannot happen. Snapshot's
           owner covers the gzip (a SIGHUP there is SIGTERM). 129 joins INTERRUPT_EXIT_STATUSES.
Rejected:  a SIGHUP handler that redirects by isatty (the terminal is already hung up when it runs; a live one would
           be silenced); /dev/null opened at entry and dup2 under a mask (SIGHUP only, an fd under UX-1464's fitted
           limit, EPIPE/ENOSPC with no SIGHUP still exit 1); `_swapped_in` deferring default-action signals; SIG_IGN
Files:     tools/bst_native_build_tracer.py (the owner's signal set, 363); tools/stdio_sink.py (new);
           tools/bga_snapshot.py (its entry installs the sink); tests/unit/test_a_sighup_stops_the_capture_like_sigterm.py;
           tests/unit/test_a_dead_stdout_or_stderr_never_changes_the_exit_status.py;
           tests/unit/test_a_sigterm_snapshot_reads_as_an_interrupt.py (80, 91); the walk draws SIGHUP
Size:      200
Guard:     subprocess cases on a pty: (i) master closed, two SIGHUPs 0-1 ms apart: exit 129, three status files, bst's
           group gone before pool.stop's first row; (ii) live terminal, one kill -HUP: stderr names SIGHUP; (iii) stdout
           to a reader that exits, then SIGINT: 130; (iv) stderr on /dev/full, then SIGINT: 130; (v) nohup: the build
           completes; (vi) snapshot, SIGHUP in the gzip: 129, the partial file removed; (vii) hung terminal, no SIGHUP:
           the run completes, exit 0.
Mutation:  SIGHUP left out of the owner (i); every SIGHUP raises (i, bst alive); the sink swallows only EIO (iii, iv);
           the sink only in the capture's main (vi); the owner over ignore (v); 129 dropped. Each red.
Class:     product (R4)
Invariant: UX-1826's for SIGINT, SIGTERM and SIGHUP; no write to a dead stdout or stderr raises; after a first SIGTERM
           or SIGHUP the build's process group is stopped before pool.stop
Proof:     "is this stream dead" -> the sink's flag, which only goes live to dead; any writing thread may set it, none
           clears it. "is SIGHUP taken over" -> getsignal(SIGHUP) holds the owner's handler from entry to return; only
           the main thread sets it, and inside only `_swapped_in`, `_given_back`, `_signals_held` save and restore it.
Split:     track 2 of 2, on UX-1826; opus medium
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

A SIGHUP during the capture is handled like SIGTERM: the books land and stderr names it.

## Out of Scope

SIGKILL.

## Acceptance Test

tracer2.py with SIGHUP second, 1000 runs: 0 missing status files. Mutation: no SIGHUP handler (red).
