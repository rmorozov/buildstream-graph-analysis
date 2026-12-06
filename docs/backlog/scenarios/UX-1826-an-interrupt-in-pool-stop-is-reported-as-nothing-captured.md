# UX-1826: an interrupt in pool stop is reported as "Interrupted before the build started ... Nothing was captured"

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** round 202's UX-1590 verifier (tracer2.py, 941 of 1000 runs) | **Serves:** R1 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** `test_an_interrupted_pool_stop_still_copies_the_books_out.py`, `test_the_pool_owns_its_fds_from_open_to_close.py`, `test_an_interrupt_after_the_build_never_says_nothing_was_captured.py`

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
Route:     (narrowed after two design passes; ownership of signals stays as today.) In run_traced_build's teardown
           `torn = True` is the first statement inside `with teardown_signals()`; `interrupted` is also set where
           `halted` catches a KeyboardInterrupt. One `except OSError` around `copy_out` and `_write_pool_status` keeps
           the first as `fault` and re-raises. Each status dump writes `path.<pid>.tmp` (O_EXCL, 0o666 under the umask)
           then os.replace; the temp file is removed on failure. The outer except turns any KeyboardInterrupt into
           CaptureInterrupted(fault=fault) once `torn` is set, and any error once `interrupted` is set. main's
           CaptureInterrupted branches (raw_log_refused included) print where the books are and the fault's filename
           and strerror. Exit status 128 + `_INTERRUPT_SIGNAL`, as today.
Rejected:  `_append_row`'s refusals as the fault (set on pool threads, some after their join; UX-1458 costs only the
           row); the fault searched on the exception chain (the newest is the terminal's EIO) or by its path; a C-level
           mask before the guard (a signal already noted still runs its handler in the finally's head; the except path
           arrives unmasked); the guard opened at the Pool's entry (closes A3, but a second Ctrl-C would wait out
           shutdown_build_group's 300 s grace: a product change, UX-1931); a new path for publish_raw_log's refusal
           (already raw_log_refused once the interrupt is CaptureInterrupted); the signal owner and stdio sink (UX-1931)
Files:     tools/bst_native_build_tracer.py (344-356, 2726-2743, 3263-3306, 11872-11903);
           tests/unit/test_an_interrupted_pool_stop_still_copies_the_books_out.py;
           tests/unit/test_the_pool_owns_its_fds_from_open_to_close.py;
           tests/unit/test_an_interrupt_after_the_build_never_says_nothing_was_captured.py
Size:      110
Guard:     `_twice`'s walk to run_traced_build's return over 30 seeds: a first SIGINT in the broker's stop, a second at
           any line event, ENOSPC at one teardown write (each small copy, each status dump). Lone cases: one SIGINT plus
           ENOSPC on a copy; ENOSPC on a status dump with no signal. The new file drives main as
           test_the_raw_log_is_moved_out_of_the_scratch.py does: stderr never says "Nothing was captured" and names
           the injected file and errno 28.
Mutation:  the outer check back to `if not interrupted` (bare KeyboardInterrupt); `interrupted` not set at `halted`
           (bare OSError); the dump written in place (partial JSON); `fault` never kept; main's old message. Each red.
Class:     product (R1)
Invariant: from the guard's first line to run_traced_build's return, a first SIGINT or SIGTERM in a worker's stop, a
           second at any line event, ENOSPC at any one teardown write: each status file whole JSON or absent; every book
           before the fault whole; the raw log whole or its kept path named; the caller holds CaptureInterrupted whose
           fault is the injected OSError. Residual (A3): a signal before the guard's swap still skips the teardown and
           reads as "Nothing was captured" (UX-1931).
Proof:     "did the books' copy begin" -> `torn`, set inside the guard by run_traced_build on the main thread, read
           only by its outer except; no handler (they only raise), pool thread or process writes it. "which write
           failed" -> `fault`, set only by the teardown's own except on the main thread.
Split:     one track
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

The narrowed Decision answers pass 2's A4 (atomic dump) and A5 in part (the fault is kept where the teardown's own writes fail); A3 is a residual; the rest is UX-1931.

## Required Fix

An interrupt after the build says what was captured and where; an OSError behind it is printed.

## Out of Scope

A third interrupt.

## Acceptance Test

tracer2.py 100 runs: no "Nothing was captured" where an output directory holds books; an injected ENOSPC is named on stderr. Mutation: the old message (red).

## Outcome (round 208, 2026-12-06) — 🟢 Done

**Premise:** held — a SIGINT cut in the broker's stop, after the build, reached main as a bare `KeyboardInterrupt`
("Nothing was captured") and an ENOSPC in a teardown write replaced it as a bare `OSError`; both now arrive as
`CaptureInterrupted` carrying the `fault`.

**Restores:** the Decision's Invariant, "from the guard's first line to run_traced_build's return": the scratch's
removal (`capture_scratch`'s exit) is inside it, and a Ctrl-C there is converted too; and "each status file
whole JSON or absent" with no target the old write could write now failing.

### The gap, measured

`tracer3.py` is `tracer2.py` through `main` (stderr read) with the ENOSPC case: a real SIGINT in the broker's stop,
a second from a timer thread at 0-4 ms (or none), ENOSPC on the ledger copy in the odd runs.

```text
$ python3 -I tracer3.py 100 -1 2        # one SIGINT, base d7282925a
{'main ended with None': 50, 'nothing_was_captured': 50, 'nothing_was_captured_with_books': 50,
 'runs_with_books': 100, 'main ended with OSError': 50, 'enospc_runs': 50, 'enospc_named': 0}
$ python3 -I tracer3.py 100 0.004 2     # a second SIGINT 0-4 ms later, base
{'nothing_was_captured': 70, 'nothing_was_captured_with_books': 70, 'runs_with_books': 100,
 'main ended with OSError': 26, 'enospc_runs': 50, 'enospc_named': 0}
```

### After

```text
$ python3 -I tracer3.py 100 -1 2        # one SIGINT, this branch
{'main ended with Analyzed': 100, 'runs_with_books': 100, 'enospc_runs': 50, 'enospc_named': 50}
$ python3 -I tracer3.py 100 0.004 2     # a second SIGINT 0-4 ms later, this branch
{'main ended with None': 14, 'nothing_was_captured': 3, 'nothing_was_captured_with_books': 3,
 'runs_with_books': 100, 'main ended with KeyboardInterrupt': 9, 'main ended with Analyzed': 77,
 'enospc_runs': 50, 'enospc_named': 49}
```

One SIGINT: 0 of 100 say "Nothing was captured", 50 of 50 injected ENOSPC named (file and errno 28), books in
100 of 100. With a second one: 3 of 100 (was 70), 49 of 50 named (was 0). The remainder is not in the
conversion: 97 of 100 runs saw `CaptureInterrupted` leave `run_traced_build`, the 3 others were cut after it did
(main's handler head, A9); the 9 `main ended with KeyboardInterrupt` are main's salvage (A9); the wrapper's handler
restore is A3. All UX-1931's.

### Mutations verified red and reverted (12)

Guards: the three named files plus `test_a_failing_report_step_still_closes_the_pool_fifos.py`, `-n 2`, 62 tests. The two directory cases run as uid 65534 by `setpriv` and skip without root.

| # | mutation | reddened |
|---|---|---|
| M2 | `interrupted` not set where `halted` catches | main test, walk, lone cases: 7 failed, 55 passed |
| M3 | status dump written in place | refused-dump and walk cases (half JSON): 8 failed, 54 passed |
| M4 | `fault` never kept | main test, walk, lone cases: 9 failed, 53 passed |
| M5 | main's message replaced by the old line | the new file: 3 failed, 59 passed |
| M6 | the scratch-removal wrapper not converting | the two removal cases and the walk: 5 failed, 27 run (a bare interrupt ends an xdist worker) |
| M7 | a non-regular status path replaced | the FIFO case: 1 failed, 61 passed |
| M8 | a symlinked status path replaced | the symlink case: 1 failed, 61 passed |
| N1 | no in-place fallback when the temp cannot be created (0555 directory) | 1 failed, 61 passed |
| N2 | no in-place fallback when `os.replace` is refused (sticky directory) | 1 failed, 61 passed |
| N3 | a fixed `path.<pid>.tmp` with `O_EXCL` (a stale temp) | 1 failed, 61 passed |
| N4 | the existing mode not given to the temp | 0600, 0640, 0444: 3 failed, 59 passed |
| N5 | the fd not closed when `fdopen` is interrupted | 1 failed, 61 passed |

The Decision's "outer check back to `if not interrupted`" is now the code (the wrapper converts), so it is M6. The
walk draws each seed's line from that write's own dry run: a line past a shortened teardown lands in A3's restore.

### Deviation from the Required Fix

Four. (1) The pool-fd walk and `test_a_failing_report_step_still_closes_the_pool_fifos.py` passed `/dev/full` as a
status path; the first `os.replace` dump replaced the device node on this container, so both inject ENOSPC through
`refuse_a_dump`, and no test names a device as a status path now. (2) `_write_pool_status` resolves the path (`realpath`): a symlink is written through and kept; an existing
non-regular target (device, FIFO) or a regular file we may not write (`os.access`) gets the old in-place write, never a
replace, so a refusal is the old one; otherwise a `mkstemp` temp in the same directory (unique, unlinked only by us)
takes the existing mode (`fchmod`; a new file the umask's) and `os.replace`s it, falling back to the in-place write on
EACCES/EPERM from creating the temp or replacing; the fd is closed on every path. The in-place fallback is the old truncating write, so there an ENOSPC can still leave partial JSON (verifier, 0555 directory). (3) The pool-fd walk's interrupt
cases expect `CaptureInterrupted` (all but `start_interrupt`, cut before the guard). (4) The conversion moved to a
context manager around `capture_scratch` (`torn`, `fault` and `refused` hoisted above it). Grown by `dev_sizes.py
--adopt --force`: `tools/bst_native_build_tracer.py` file_lines and longest_function.

`make lint` clean. The 217 touching files plus the 2 new, before the follow-up: 5939 passed, 19 failed: 6 need a
real `/dev/full` (the container's is a regular file), 13 are selector and document checks, 4 read failing on files
this copy lacks (`ci_reference.json`, `touch_map.json`, `mutation.md`), the rest not re-run at the base.
