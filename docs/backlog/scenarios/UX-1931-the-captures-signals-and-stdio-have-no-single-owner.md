# UX-1931: the capture's signals and stdio have no single owner, so a hangup or a dead terminal loses the run

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** round 209's two breaker design passes on UX-1825/UX-1826 (`/tmp/brk208-teardown/`, pasted in both task files) | **Serves:** R4, R1 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_one_owner_takes_every_signal_of_a_capture.py`, `tests/unit/test_a_dead_stream_never_changes_an_interrupts_status.py`, `tests/unit/test_the_kill_step_leaves_no_process_of_the_build.py`

## Motivation

The capture's signals belong to run_traced_build's per-call decorator. Its restore, main's except clauses and bga
snapshot's gzip run outside it, and SIGHUP has no handler at all: a closed terminal ends a run with 129 and no status
files (UX-1825). After a hangup stdout and stderr fail with EIO, a dead tee with EPIPE, a full disk with ENOSPC; each
turns the salvage, or the bst shim's own "Stopping" line, into exit 1 or 120 and can leave bst orphaned. Round 209's
two design passes found 27 attacks across owner, sink, re-send order and nesting (UX-1825/1826 pass 2's A1, A2,
A6-A13, and A3's open window before the teardown guard); it needs one design, not a patch.

## Decomposition

surfaces: the capture's and snapshot's entry points, the bst shim, `tools/jobserver/shutdown.py`, `tools/jobserver/_io.py`, stdout/stderr
guards: a pty harness (two SIGHUPs in one millisecond, a hung terminal, a dead tee, /dev/full), the teardown walk widened to main's return
gap: no one place owns a signal or a stream for the life of the process
track: judgement — architect first, the two passes' attacks as its inputs

## Decision

Round 241, the architect's, on a runnable prototype (800 signalled captures on 3.13, 150 each on 3.11 and 3.12, fakes
for bst: no process left, no status file lost). The session's rulings: a refused stdout is named on stderr and turns
only a 0 into 1, an interrupt's or a failed build's status stays; a SIGHUP after the build waits for the gzip and the
report; the final sweep names what it ended.

```text
Route:     One owner per process. A signal is state and raises KeyboardInterrupt only inside `owner.opened(fn)` or
           `owner.cut(fn)`: calls, not `with` blocks. The first signal sets the exit status. The build's stop runs held; a
           later counted Ctrl-C or SIGTERM ends its current wait instead of cutting it. The kill step freezes, then
           SIGKILLs, every descendant, orphans included. stdout and stderr go quiet when they refuse a write.
Rejected:  a `with` span (left the mode open in 492 of 225,150 runs on 3.13); PDEATHSIG on the shim's bst (orphans its
           casd); a session sweep (7 of 10 runs left a setsid chain); adopting orphans from the start (zombies filled
           the process table); every second signal escalates (`timeout` sends two); replacing UX-1535's and UX-1700's
           guards (pool callers without an owner need them)
Files:     tools/capture_owner.py, tools/stdio_sink.py, tools/process_tree.py, tools/bst_native_build_tracer.py,
           tools/bst_run_wrapped.py, tools/bst_show_beside.py, tools/bga_snapshot.py, tools/bga_doctor.py,
           tools/jobserver/_io.py, tools/jobserver/shutdown.py, docs/guides/cli.md, docs/guides/real-project.md,
           tests/quality_reference.json, tests/capture_cells.py,
           tests/unit/test_one_owner_takes_every_signal_of_a_capture.py,
           tests/unit/test_a_dead_stream_never_changes_an_interrupts_status.py,
           tests/unit/test_the_kill_step_leaves_no_process_of_the_build.py,
           tests/unit/test_a_sigterm_snapshot_reads_as_an_interrupt.py, tests/unit/test_interrupt_lifecycle.py,
           tests/unit/test_round16_debts.py, tests/unit/test_interrupted_capture.py,
           tests/unit/test_a_file_the_sandbox_replaced_in_the_bind_freezes_no_reader.py,
           tests/unit/test_an_interrupted_pool_stop_still_copies_the_books_out.py
Size:      560 (the prototype's added lines; about 450 more in tests)
Guard:     Subprocess cells over a fake bst whose casd calls setpgrp and ignores SIGINT, SIGHUP and SIGTERM.
           test_one_owner_takes_every_signal_of_a_capture.py: UX-1825 and UX-2432 (pty master closed, two SIGHUPs 0-1 ms
           apart: 129, status files whole, bst ended before pool.stop, no process or scratch left; a live terminal names
           SIGHUP; nohup completes); two SIGTERMs in 1 ms keep bst's summary; SIGHUP in the gzip leaves a whole .gz; a
           library caller gets its handlers back; the check-point walk over `opened`, `cut`, `held` and `entry`; a seeded
           storm of 1-3 signals over direct, wrapped and snapshot captures, ENOSPC on one status write in odd seeds.
           test_a_dead_stream_never_changes_an_interrupts_status.py: EIO, EPIPE and ENOSPC under a signal, EAGAIN, a
           paused reader, `--json` on /dev/full, with PYTHONUNBUFFERED unset.
           test_the_kill_step_leaves_no_process_of_the_build.py: UX-2431 through `shutdown_build_group` called directly;
           a dash and a `timeout -k 1` wrapper; the serial `bst show`'s casd; a hopping setsid chain; three SIGINTs 1.5 s
           apart end a bst that ignores them; a signal as the keeper starts still ends with a byte on D.
Mutation:  SIGHUP out of SIGNALS; PAIR_S 0; `opened` as a class `with`; the span's mode not restored; the sink takes only
           EIO; `lost()` never read; no adoption at the first signal; SIGKILL with no freeze; the kill step removed (only
           the direct call sees it); the sweep at `leave` sends only SIGTERM; the shim's pids not waited for; `start_build`'s
           mask dropped. Each red.
Class:     product (R4, R1)
Invariant: From `entry` to `leave`, a signal at any check point: (a) the status is 128 + `first`, and `first` never changes;
           (b) no process of the capture runs once it returns; (c) each status file is whole JSON or absent; (d) the build
           has ended, or been killed, before pool.stop; (e) no write to stdout or stderr raises. The storm walks it with
           signals, ENOSPC and a dead terminal; a reused pid in the shim's record has its own cell. Residuals: the design
           file's eight.
Proof:     "what set the status" -> `owner.seen[0]`; only the handler appends, on the main thread.
           "may this raise now" -> `owner.mode`; only the main thread writes it, never the handler.
           "is an owner live" -> `getsignal(sig).__self__`; only `install`, `add`, `drop` and `leave` set it.
           "is this process ours" -> its ppid chain to us, read again until a round finds nothing new while each one found
           is stopped; signalled by pidfd after its start time is read again. Only its parent's death changes a ppid, and
           then the kernel makes us the parent.
           "has the wrapper's build ended" -> `(pid, start)` rows only the shim writes; the kernel owns the start time.
           "has bst exited" -> our own unreaped child; only this thread reaps it.
           "is this stream dead" -> `Quiet.refused`, set once by the write that was refused.
Split:     one track, opus medium; UX-1825, UX-2431 and UX-2432 close on it. Parallel with the keeper track: no shared file
           but tests/quality_reference.json, regenerated at the merge
Question:  none
```

### Rulings on the attacks (session, round 241; they amend the Decision where they differ)

| attack | the build does |
|---|---|
| 1 | every OPEN wait is bounded: the read loop selects and `proc.wait` polls at 0.25 s at most, so a signal another thread took is seen then. No thread masks: a `Popen` from a masked thread would hand bst a blocked SIGINT |
| 2 | `_send` falls back to `os.kill` after the start time is read again (AttributeError, ENOSYS, EMFILE); only what is gone is named; nothing raises out of `leave` |
| 3 | the stop path's `emit` keeps its first OSError as the fault and never raises; the sweep runs on any exception, not only a signal |
| 4 | a tty is written through its own reopened `O_NONBLOCK \| O_NOCTTY` description, the old one if the reopen fails |
| 5 | a stream that had no buffer gets none: the text layer sits on `Quiet` |
| 6 | once `proc.returncode` is set its number is not used again; the recorded `(pid, start)` rows are |
| 7 | a wrapper's own service is the user's: under a wrapper the kill and the sweep take the wrapper's session, each recorded build's tree and session, and bga's own helpers; any other adopted process is left and named on stderr. A direct `bst` keeps the whole sweep |
| 8 | every `bst` the shim starts is recorded, the passed-through ones before their `execv` (pid and start survive it) |
| 9 | the shim ends by its first signal's default action, so bash stops there too |
| 10 | once `first` is set, `entry` prints any later error and returns 128 + `first` |
| 11 | the owner's handlers stay installed until the streams are flushed and given back; the handlers go last |
| 12 | `hurried()` is true only while the build is being stopped or swept |
| 13 | `/proc/self` is not our pid: no tree walk, only the process groups, and stderr names nothing it did not reach |
| 14 | the freeze ends after a round that found nothing new and saw every member stopped (or gone) |
| 15 | each wait of the stop reaps the adopted zombies by pid, never a child bga itself started |
| 16 | a `Z` with more than one task is alive |

Of the Lows, built too: a stream is given back after SystemExit; `opened` raises when `first` is set at all, not only when
undelivered; `python3 tools/bga_doctor.py` and `bst_run_wrapped.py` still run as files. `_settled`'s atexit order is a residual.

## Attacks

### Design pass (breaker, opus, 2026-12-22): new Highs: 2

On base 400aa292e with both prototypes applied, 3.13.18, root, fakes for bst. P = prototype, B = base.

1. High · ordering · new · A signal sent while bga is stopped can go to another thread. The main thread then stays blocked in `readline` or `proc.wait`, and the handler runs only at bst's next output line, or at the build's end for a wrapper. Input: Ctrl-Z, then the terminal closes (SIGHUP, SIGCONT); bst silent for 12 s. P: 13 of 16 runs let the whole build finish, then 129. B: -1 at once. SIGINT and SIGTERM: P 7 of 12, B 6 of 12. With the owned signals blocked in every other thread, 0 of 16. Invariant (a) holds, but nothing is stopped. Answer: every thread but the main one starts with SIGNALS blocked. (`c26b_wrapper_tstp`, `c26_stopped_hup`, `c26c_cause`)
2. High · failed-write · new · `process_tree._send` needs a pidfd and has no fallback. Input: SIGINT in the serial `bst show`, or three to a bst that ignores them. `os.pidfd_open` absent (a Python built on old headers): AttributeError out of `leave`, exit 1, casd left (bst too after the three). ENOSYS (any OSError takes that branch): exit 130, casd left, and stderr says "ended what the capture had left running: buildbox-casd". No free descriptor: exit 1, casd left. Answer: fall back to `os.kill` after the start time is read again, name only what is gone, and let nothing raise out of `leave`. (`c5_pidfd`, `c5b_stage4`)
3. High · failed-write · pre-existing · A full disk under build.log cancels the stop: `emit` raises in `_run_wrapped`'s `except` before `shutdown_build_group`, or in the drain's `say`. Input: build.log on a 16 KiB tmpfs that bst's own output fills. With SIGINT, P: bst is still running at `pool.stop` (breaks (d)), and the sweep ends it after 2 s, its stop cut. With no signal, P and B: exit 1, casd left, because the sweep needs `first`. A library `run_wrapped`: casd left either way. Answer: the log write in the stop path records its fault and never raises; the sweep also runs on an exception. (`c4_full_log`)
4. High · capacity · pre-existing · `Quiet` hangs on a terminal: poll says writable with any room, and a blocking `os.write` of up to 4096 bytes then waits for all of it. `STALL_S` never applies. Input: stderr a pty nobody reads, bst writes 200 lines while it stops, one SIGTERM. P and B: still hung at 30 s, no status file. A pipe: 143 at 4.6 s. All six line sizes from 80 to 20,000 bytes hang on a pty, none on a pipe or a socket. A second signal frees it. Answer: write through a reopened O_NONBLOCK description, or from a helper thread with a deadline. (`c3c_pty_stop_output`, `c3b_pty_unit`)
5. Medium · unrun-mode · new · Under PYTHONUNBUFFERED=1 or `python -u`, stdout and stderr become block-buffered: `write_through` now ends in a `BufferedWriter`. Input: a clean capture whose hook takes 3 s to compile. "Compiling the trace hook..." shows at 3.28 s, B 0.19 s. Every cell unset the variable, and many container images set it. Answer: flush after each write when the replaced stream had no buffer. (`c1c_prebuild`, `c1_unbuffered`)
6. Medium · identity · new · `_stop_build` keeps using `proc.pid` after `poll` reaped the wrapper's shell, while `rest()` still names a live bst. Input: that number reused by a stranger (`ns_last_pid`), the shim dead, bst ignoring INT and TERM. The stranger's group got SIGTERM; by reading, stage 4 also takes its session. This breaks the Proof line "our own unreaped child". Answer: `waitid(WNOWAIT)` until the stop ends, or no use of the number once `returncode` is set. (`c6_reaped_leader`)
7. Medium · unrun-mode · new · The sweep kills what the user's wrapper started to outlive the build. Input: `nohup setsid service &` before `bst build`, one SIGINT. P: killed. B: alive. A service already orphaned before the signal survives, so the result depends on timing. Answer: a ruling; either only the recorded builds' trees are swept, or cli.md says so. (`c10_daemon`)
8. Medium · ordering · new · A second `bst build` that the wrapper runs beside the first is not in `rest()`, so once the first ends the sweep gives it 2 s. Input: two builds, the second needs 5 s to stop. P: SIGKILLed at 3.0 s. B: it finished its stop. Answer: every shim build records its pid, not only the first. (`c25_parallel_builds`)
9. Medium · ordering · pre-existing · A bash wrapper goes on to its next command after the Ctrl-C; by reading, because the shim exits 130 instead of dying of the signal. Input: `bst build core.bst; bst build second.bst`, one SIGINT. P and B: the second build starts after the Ctrl-C and runs all of its 12 s. Dash stops. Answer: the shim ends by re-raising `first` with its default action. (`c2_wrapper_next_build`)
10. Medium · failed-write · pre-existing · (a) fails when the body ends in an exception: `entry` calls `status` only after a return or a KeyboardInterrupt. Input: SIGTERM in the build, then the report's directory is gone: exit 1, not 143. At `entry` level, SIGHUP recorded, then `sys.exit(2)`: 2; then OSError 28: 1. A strict ASCII stdout after SIGINT: exit 1. Answer: once `first` is set, `entry` prints the error and returns 128 + `first`. (`c27_report_fails`, `c8_raise_after_signal`, `c22_closed_fds`)
11. Medium · ordering · new · `leave` gives the handlers back before `status` and `restore`, which each may wait `STALL_S` on a reader. Residual 1 calls this window a few bytecodes. Input: stdout a full pipe, SIGTERM, a second signal 0.5 s after `leave`. SIGINT: -2 and a traceback; SIGHUP: -1; want 143. Answer: a process entry goes straight from its handlers to SIG_IGN, after the last flush. (`c9_after_leave`)
12. Medium · capacity · new · After a signal, a live reader that pauses for 2 s loses the rest for good. Input: SIGINT, a 300,000-byte report, a reader that starts 4 s later. P: 45,095 bytes arrive, "Connection timed out". B: all of it. Answer: the 2 s limit applies only while the build is being stopped. (`c36_live_slow_reader`)
13. Medium · identity · new · bga in a pid namespace with the outer `/proc` (`unshare -pf`): `os.getpid()` is 1, so `descendants` returns the outer pid 1's tree, casd is left, and stderr says it ended ten outer processes, none of which it reached. Only a number that exists in both keeps a stranger from being signalled. Answer: refuse when `/proc/self` is not our pid, as the keeper does. (`c15_pidns`)
14. Medium · ordering · new · The freeze stops one round early: a hopping chain can fork behind the scan while its parent dies ahead of it, so a round finds nothing new. Input: the 5 ms setsid chain. 4 of 155 runs kept a survivor (3 of 60, 0 of 60, 0 of 30, 1 of 5). This breaks the Proof line "until a round finds nothing new"; the guard would be flaky. Answer: stop only after a round in which every member found was seen stopped, plus one more empty round. (`c14_hop_busy`)
15. Medium · scale · new · bga adopts from the first signal and reaps nobody for up to 300 s. Input: bst's jobs double-fork 1,500 times in the grace. P: 1,501 zombies under bga. B: 1. `pid_max` here is 32,768. Answer: each wait of the stop reaps adopted zombies by pid, never the build's own. (`c11_zombies`)
16. Medium · identity · new · A process whose main thread called `pthread_exit` reads as state Z, so `identity` and `descendants` drop it. Input: such a process, ignoring TERM, in its own session. It ran on after the kill step and the sweep. The keeper's `_threads_left` already handles this. Answer: a Z with more than one task is alive. (`c7_zombie_leader`, `zl.c`)

Lows:

- low · `tools/capture_owner.py` · unrun-mode · after SystemExit the caller's stdout is not given back, and `--help > /dev/full` exits 0 with nothing said, base 120 · `c8_raise_after_signal`
- low · `tools/capture_owner.py` · ordering · `_settled` runs before an embedding program's older atexit hooks, so they and their children ignore TERM · `c19_embed`
- low · `tools/capture_owner.py` · signal · a Ctrl-C swallowed by a finalizer before the build counts as delivered, so `opened` starts the build wait; residual 4 names only the wait itself · `c18_swallowed`
- low · `tools/bst_run_wrapped.py` · unrun-mode · `python3 tools/bst_run_wrapped.py` and `tools/bga_doctor.py`, run as files, now fail with ImportError · `PYTHONPATH=. python3 tools/bga_doctor.py --help`

Suspects, not reproduced: SIGKILL'd `bst show` on a timeout leaves a casd that residual 6 then exempts; `start_build`'s mask, used by a library caller with no owner, raises a waiting signal just after Popen, before any `try`.

## Required Fix

One owner per process for SIGINT, SIGTERM and SIGHUP from entry to exit, and a stdout/stderr that cannot change the
exit status; the first signal sets the exit; the build group is stopped before the pool.

## Out of Scope

SIGKILL; a disowned job's hung terminal past what the sink covers.

## Acceptance Test

The pty cases of UX-1825's pass-1/pass-2 attacks: exit 128+first signal, status files whole, bst's group gone before
pool.stop. Mutation: SIGHUP out of the owner (red).

## Outcome (round 241, 2026-12-22)

**Premise:** held. Of the 16 attacks on the design, 14 is stronger here than its ruling: the freeze also needs a scan that
read every listed pid and met no newly dead member (3 to 4 of 60 hopping chains escaped the ruling's rule, 0 of 400 this).
Ruling 12 is wider: a stop's 2 s mute a stalled reader until the stop is over, the report then waits 60 s for it, and one
more signal ends that wait. Two verifiers and a breaker on BuildStream 2.8.2 then found the "first build" rows' gaps, the
breaker's second pass the next four rows', and its third the last row's (`gc.py`, `rn.py`).

### The gap, measured

A fake `bst` whose casd calls setpgrp and ignores SIGINT, SIGHUP and SIGTERM; `probes/e2e.py` in `laneT-round-241`.

| cell | base | now |
|---|---|---|
| terminal closed, second SIGHUP at 0, 0.5, 1 ms | -1, bst and casd left, no status file | 129, none left, bst before the pool, files whole |
| terminal hung up, no signal | 120 | 0 |
| dead tee, SIGINT | 120, bst and casd left | 130, none left |
| `--json > /dev/full`, clean; SIGINT | 0; 130, nothing said | 1; 130, stderr says it |
| two SIGTERMs in 1 ms | 143, bst and casd left | 143, bst's summary kept, none left |
| bst ignores all, SIGINT at 0, 1.5, 3 s | 130 at 3.0 s, bst and casd left | 130 at 3.1 s, none left |
| SIGINT in a serial `bst show` | -2, casd left | 130 at 0.3 s, none left |
| two SIGHUPs in snapshot's gzip | -1, the plain log only | 129, `.gz` whole |
| `bst build & wait` in bash, SIGINT (bst 2.8.2) | first build of this row: 18.4 s, all 3 elements built | 1.1 s, 0 more started |
| bst on the terminal, closed; `timeout -k`; Ctrl-C, closed (2.8.2) | over 45 s, 15 sandboxes stopped | 0.1; 2.3; 0.2 s, none left |
| flood on one pipe, SIGINT, reader back after the stop | first build: the report lost | whole |
| `--wrapped-log` on a full FIFO; on a terminal nobody reads, or stopped by Ctrl-S (Codex on 458), SIGINT | first build; 2b34213: deaf, bst alive | bst stops at once; the next signal ends the wait |
| no descriptor free at the kill step | first build: casd left | none left |
| 1: `bst build & wait`, SIGINT as the shim starts (`det.py`) | 47e2f21: bst and casd left, named the wrapper's own | no bst started, none left |
| 2: SIGINT as the backgrounded bst 2.8.2 loads; a trapping script, two builds | 11.8 s, 3 built; 22.1 s of a 20 s grace, second started | 2.4 s, 0 built; 1.8 s, not started |
| 3: build over, SIGINT or SIGHUP, reader back after 1 s; 4 s | report lost, nothing said | whole; "refused a write" |
| 4: `bst --no-interactive` 2.8.2 on a terminal, SIGTERM or SIGHUP | SIGTERM first, no summary | SIGINT first, summary, 0.3 s |
| a `gpg-agent` that a wrapped bst started, SIGINT; build over, a reader that never comes back, SIGINT | 393c85c: killed; 62.5 s | left; 4.4 s, 2.4-7.2 s as the report is computed (56eb6e6: 60-124 s) |

### After

```text
$ python3 -m tests.capture_cells 150 3 21000      (3.13.18; 80 on 3.11.18): 0 wrong of 230; before pass 2, 0 of 500
  direct, status write refused, on a terminal that closes, dash-wrapped, `bst build & wait` signalled 0-0.3 s in with a
  shim 0-0.4 s late (alone: 0 wrong of 100, 47e2f21 59), snapshot; 1-3 of HUP, INT, TERM in 0-3.8 s
  accepted: 128 + the first signal (or of those 0.5 ms apart); the plain exit or a default action only for a build that had
  completed and a signal sent as `main` returned; a default action before `entry`. Checked on all: no process left, bst
  gone at pool.stop, every .json whole; both status files on direct, terminal and snapshot (a wrapper has none)
attack 1, stopped then hung up: 16 of 16 end 129 in 1.6-1.7 s (prototype: 13 of 16 ran the build out)
attack 14, 5 ms setsid chain, 5 at a time: 0 of 400 survive, slowest freeze 0.06 s
attack 15, 1,500 double forks in the grace: at most 385 zombies (prototype 1,501)
attacks 4, 12: a pty nobody reads: bst ended 0.3 s after the SIGTERM, 143 at 62.8 s (hung before); a reader back after 4 s
  gets all 300,000 bytes
uninterrupted, 300,000 lines (23 MB): base 1.45-1.68 s, now 1.54-1.81 s, same bytes; a whole capture 0.90-1.20, 0.91-1.17 s
the three files: 129 tests, 55 s at -n 4
```

bst 2.8.2 alone hangs on a SIGINT within about 0.1 s of setting its handler (4 of 4 at 0 s, 0 of 4 at 0.2 s), so a build
seen to ignore SIGINT is told `HEARD_S`, 1 s, after it stops ignoring it.

No deterministic cell: an escape from the live hopping chain (14; the two freeze units fake the scan instead) and the
thread a stopped process's signal lands on (1; the cell directs the signal at another thread).

### Mutations verified red and reverted (117)

| mutation (attack) | reddened |
|---|---|
| SIGHUP out of `SIGNALS`; `PAIR_S` 0; the sink takes only EIO; `lost()` never read | 5; 1; 5; 3 |
| the span's mode not restored; `opened` as a class `with` (the check-point walk) | 2; 2 |
| no adoption at the first signal; no freeze; no kill step; no session end after SIGTERM | 3; 1; 2; 1 |
| the sweep sends only SIGTERM; shims' pids not waited for; `start_build`'s mask dropped, not stopping what it holds | 3; 3; 3; 1 |
| either poll unbounded (1); no number fallback, a missing `pidfd_open` raises, all found named gone (2) | 1, 1; 1, 2, 1 |
| a refused log line raises, its fault dropped, no sweep without a signal (3); own description unused, the stop unmarked (4) | 3, 1, 1; 1, 1 |
| always a buffer (5); a reaped leader's group, its session, a reused number (6); swept whole, unnamed (7) | 2; 1, 1, 1; 2, 2 |
| passed-through `bst` unrecorded (8); exit by status (9); a later error wins (10); handlers back early (11); 2 s from `first` (12) | 1; 1; 4; 1; 1 |
| foreign `/proc` (13); no halt, a dead newcomer, an unread pid (14); reaps none, reaps ours (15); `Z`, main thread, vfork (16) | 1; 1 each |
| Lows: streams kept; an undelivered one; no import as a file; `_settled` late; a library's late signal; a line held, cut | 1 each |
| review 1: a deaf shim trusted; `skip_kept` dropped; 2: the prompt waited for; a later hangup ignored; a Ctrl-C skips it | 2; 1; 2; 1; 1 |
| review 3: a stall for good; no press ends it; no 60 s; 4: FIFO holds the loop, the stop; the rest dropped; no press; opened held; read back | 2; 4; 1; 2, 3; 2; 1; 1; 2 |
| review 5: the fallback held, its part left; 6: not named; 7: no spares; 8: hung-up is a file; 10: the run's own exit (storm) | 1 each |
| review 11: `known`, `reap`, the capture's HELD, `signalled`, the report OPEN, snapshot's HELD, its CUTTABLE OPEN, a later SIGHUP a press, the subreaper flag, our helpers, a wrapper's service, `delivered`, `TERM_S` 0, start time unread, builds not kept | 1 each |
| pass 2, 1: no stop mark; a gone scratch no stop; mark read before the record; a starting shim, a late build a service; sought only below us | 2; 1 each |
| pass 2, 2: a late build not told; told while it ignores it; as its handler goes up; the group's signal missed | 1 each |
| pass 2, 3: the first signal ends the wait; mutes both; the second ends nothing; 2 s in a build's echo; `building` kept; a raise mutes both | 4; 2; 1; 1; 4; 1 |
| pass 2, 4: `--no-interactive` not read; not under the keeper; pass 3: any marked process; `late` forgotten; `hurried` unread | 4; 2; 1; 1; 2 |
| pass 4: a signal between writes hurries none; one in a build does; a wrapper's build is none; the mark without its pid; one with no log is none; Codex: the log's terminal written blocking; a stop's line retried; a stuck log deaf; a FIFO's open blocking, not tried again, a socket's waited for | 6; 2; 1; 2; 1; 1; 1; 1; 1; 3; 1 |
