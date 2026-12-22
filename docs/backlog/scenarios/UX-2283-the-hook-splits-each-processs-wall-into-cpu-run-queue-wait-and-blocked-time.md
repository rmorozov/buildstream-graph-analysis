# UX-2283: the hook splits each process's wall into CPU, run-queue wait and blocked time

**Priority:** High | **Status:** 🟢 Done | **Depends on:** — | **Found by:** Ruslan, 2026-12-18 (the scenario lab thread: "can't we derive something from knowing real traced durations and resource consumption profiles made by bga hook", then "yes, let’s file these rows these as well") | **Serves:** R4, R5 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** test_a_process_wall_splits_into_run_queue_and_blocked.py

## Motivation

A real capture says how long each process ran and how much CPU it used (`hook.c:589-631`: utime, stime, nvcsw, nivcsw), but not how long it waited for a CPU. Involuntary switches count preemptions, not their length. `/proc/self/schedstat`'s second field is the exact nanoseconds a task spent waiting on a run queue (on this container a bare `cat /proc/self/schedstat` prints `0 0 1` because the current slice is not yet folded in; a `clock_gettime(CLOCK_THREAD_CPUTIME_ID)` before the read flushes it, and under contention the field read run 694.7 ms, runq 1306.3 ms). With it, wall = CPU + run-queue wait + blocked, per process, so the cost of CPU contention on a real host becomes a measurement on every capture rather than a guess.

## Decomposition

surfaces: tools/native_trace/hook.c (the END line), the Plane 2 reader in bga, docs/design/jobserver-protocol.md or the hook's field table
guards: none yet; the architect names them
gap: contention is not measured on real captures, or not carried into the lab
track: an architect shapes it

## Required Fix

The hook reads `/proc/self/schedstat` at exit through its raw `read_proc` and adds `runq_ns=` and `run_ns=` to END, empty when unread (no CONFIG_SCHED_INFO, a refused read) or when it reads 0 run_ns beside non-zero utime + stime, as this container does. Children's wait is not folded in, for the same reason UX-379 gives for its counts. The reader derives `blocked = wall - cpu - runq` per process and sums it per element, `unmeasured` where the field is absent. A systems row: one Decision with `Proof:`, then the breaker's design pass (UX-1904).

## Decision

Revision 3.2 (2026-12-22, round 243, session-written; v3.1 follows for the record). UX-1860 landed after v3.1 (`400aa292e`): `_exit` writes END too, from a process alone, and its passes set a rule v3.1 breaks - END makes no system call a KILL filter could newly refuse. v3.1's raw `clock_gettime` and `gettid` are both new. Three substitutions close it, prototyped on main's `hook.c` and measured below; two leftovers of P3-2 are removed. Revision 3.3, after design pass 4 (0 Highs), answers its findings:

- **1 (inherited getrusage filter)**: accepted, named. Such a filter already kills every ordinary exit under main's END; the stat-read flush would bring P2-8's false refusals back.
- **2 (short images)**: a fourth word, `life_runq_ns=`, is the leader's wait since its fork, which the kernel zeroes. The element's wait sums that; the window words stay for the per-process split. 300 short records beside 4 spinners: 1841.7 ms against the windows' 582.2.
- **3, 4**: `strncmp`, already imported; `format_sched` saves errno. **5**: no words from pid 1's destructor. **7**: none once `g_threaded` is set.
- **6 (a handler's `_exit` inside END loses it more often)** and **8 (libfaketime at 2x)**: residuals, named; the reader refuses run + runq > span.

Revision 3.4, after the code pass (0 Highs, 2 Mediums), moves two lines of the Route below: the 10 us test compares the group's CPU and the leader's run since the fork, not in this image, so threads in an earlier image refuse too (life_runq is one task's); START flushes by a raw read of /proc/self/stat, not getrusage, whose symbol a program may own. That retires 1 above, and P2-8's thread-exec image reads no words again.

```text
Route:     END gains ` run_ns=N runq_ns=N span_ns=N life_runq_ns=N`: the last is the leader's wait since its fork; the others are the image's leader on-CPU time, run-queue wait and CLOCK_MONOTONIC_RAW span between two pcount-checked snapshots: the constructor's, after START, and write_end's winner's, by `_exit` or by the destructor. No new syscall number and no new libc name:
           (a) the slice is flushed by getrusage(RUSAGE_SELF), which END already calls, not by a raw thread-clock read; (b) "the caller is the leader and no thread lives" is UX-1860's own stat read (pid == g_pid, num_threads == 1; a dead leader still counts), so gettid goes, and P3-3 is the same test; (c) the span clock is libc's clock_gettime, vDSO, as `ts=` is.
           Snapshot: getrusage, schedstat A, clock, getrusage, schedstat B; accepted when waits and arrivals are equal in A and B, at most 3 tries. START takes B's run and the second rusage, END takes A's and the first.
           Refused (no words): not alone; a pthread_create seen; pid 1 in its destructor; either snapshot failed; a counter went backwards; the timens_offsets bytes moved (RAW carries that offset too); group CPU over run by more than 10 us in this image.
           The reader derives off_cpu = span - run - runq per process record, never summed (P3-2), and sums life_runq per element and per run beside the CPU of the same records and measured and unmeasured counts.
Rejected:  v3.1's raw syscalls (UX-1860's KILL rule); words from the destructor only (dash, every `sh -c` level, would stay unmeasured for no gain: _exit's caller is already proven alone);
           reaped_us, the waiter mark and the ppid join: P3-2 left them no consumer in this row, and `cutime=` is on the line already; the row that puts off_cpu on a page brings its own;
           every v1, v2 and v3 rejection still stands.
Files:     tools/native_trace/hook.c
           tools/bst_native_build_tracer.py
           bga/schemas.py
           bga/disclosure.py
           bga/anonymize.py
           docs/guides/real-project.md
           tests/unit/test_a_process_wall_splits_into_run_queue_and_blocked.py
Size:      ~160 product lines (hook ~100, reader ~45, schemas ~15) and ~260 test lines
Guard:     tests/unit/test_a_process_wall_splits_into_run_queue_and_blocked.py - on 2 CPUs beside 4 spinners, 100 short spinners, half leaving by `_exit`, all carry words with run+runq <= span and sum(runq) > sum(run); a 2 s spinner reads runq >= 0.45 span, off_cpu <= 0.1 span; a sleeper off_cpu >= 0.9 span; join (1 s, 20 us), texit, pexit and a live thread carry none; a thread-exec image and both dash levels of `dash -c 'dash -c "spin; true"; true'` carry them; a KILL filter on clock_gettime or gettid leaves both exits' status alone; SCHEDSTAT_PATH missing, `0 0 0`, `12a 3 4`, and a TIMENS_PATH rewritten mid-image carry none; a parent whose fork child spun beside the spinners before its exec reads life_runq > runq; reader fixtures: pairing, `_join_entry` with a spine partner, two absorbed `_CpuTime`s, run+runq > span counted unmeasured, an old capture printing unmeasured, `tokenize_line` keeping the words
Mutation:  one schedstat read before the clock at START and after it at END, no comparison (clause 1: over span); drop the num_threads test (texit, live); drop the 10 us test (a joined thread made past the PLT); drop the g_threaded test (a PLT thread that returns at once, 400 runs, or its test-build equivalent); print runq for life_runq; a raw clock_gettime (the KILL probe); drop the timens compare; swap fields 1 and 2; drop the words from `_join_entry`, from `absorb`, from `_LOG_KEYS`
Class:     product
Invariant: none across processes; the words ride inside END's single write(). Per record run + runq <= span
Proof:     whose counters - /proc/self/stat names g_pid with num_threads 1, and only the caller could change that; is the slice flushed - getrusage(SELF) runs task_sched_runtime(current) (kernel/sched/cputime.c, thread_group_cputime), and at END an unflushed read fails the 10 us test; is the window tight - waits and arrivals equal across the clock read, so the caller never left the CPU
Split:     one track, opus medium per dev_track_model.py
Question:  none
```

Reader names: a record carries `run_ns`, `runq_ns`, `span_ns`, `life_runq_ns`, `off_cpu_ns`, all or none, only when run + runq <= span. `cpu_time.per_element` gains `runq_us` (sum of life_runq), `runq_cpu_us` (cpu_us of those same records), `runq_measured`, `runq_unmeasured`; the run level `total_runq_us`, `total_runq_cpu_us` (None at 0 measured, as the element's), `runq_measured_processes`, `runq_unmeasured_processes`, `runq_note`. The text report prints the run's and each element's wait for a CPU, `unmeasured` at 0 measured. The note says: processes whose last image ran one thread only, each since its fork; runq includes cgroup CPU throttling (v1 measured, v2 not); off_cpu is blocked, stopped or stolen. The page, Perfetto and correlate stay untouched.

Prototype on main's `hook.c` (`/mnt/project-files/ux2283-round-243/hook-v33.patch`), this container (6.18.44, 4 vCPU):

```text
undefined dynamic symbols: unchanged against main's hook (nm -D diff empty, v3.3)
4 spinners on CPUs 0,1; 200 x spin 0.006, exit():   words 200, run 740 runq 1621 span 2365 ms, off min +1549 ns, over 0
4 spinners on CPUs 0,1; 200 x spin 0.006, _exit():  words 200, run 780 runq 1639 span 2422 ms, off min +1558 ns, over 0
spin 2, same load: run 663.9 runq 1333.1 span 2000.1 ms, off 3.0 ms
sleep 1 x5: off 1000.07..1000.22 ms | ste x5: words 5, off max 1.5 ms
join 1, join 0.0005, join 0.00002, texit, pexit x5 each: words 0 | live 0.02 0.001 x40: words 0 (P3-3: 31 of 40)
dash -c 'dash -c "spin 0.3; true"; true': words on all three, dash off ~ its child's span
cost: 1000 hooked processes, 1.63 and 1.65 ms each on main's hook, 1.67 and 1.64 with this one
```

Amended:   (v3.1, session-written after breaker pass 3, 0 new Highs; no new route.)
           P3-1 Med, clock rate: span is read from CLOCK_MONOTONIC_RAW, which NTP cannot slew. Pass 3 measured 0 of
             103 over span at ADJ_TICK -8% and +8% with RAW, against 51 of 53 over with CLOCK_MONOTONIC.
           P3-2 Med, sibling waits: off_cpu is per process and is never summed into an element figure. The element
             gets sums of run and runq only. Pass 3's `head | gzip -1 | wc` read an element off_cpu of 2081 ms, 1.9x
             its wall, which is the double count summing would publish. The waiter rule (reaped_us, ppid) now only
             marks a record `waiter` for the page; it filters nothing.
           P3-3 Low, live thread at END: END also requires num_threads == 1, read from the same /proc/self/stat
             parse that hook.c already does for the start time. Pass 3: a thread live for 1 ms got words in 31 of
             40 runs.
           P3-4 Low, pid reuse: the ppid join keys on (pid, start time from START), not pid alone.
           P3-5 Low, refusals: only a 5 µs SCHED_FIFO waker refuses (7 of 16); CFS at 8-32 spinners/CPU 0 of 600.
             The report counts refused records beside measured ones.
           P3-6 Low, vfork child exit(): pre-existing, unpaired record, no wrong words. Out of scope.
           Throttling: cgroup v1 cfs_quota lands in runq (run 210 ms, runq 784-861 ms, off 3-6 ms per 1 s); the
             note says so. cgroup v2 cpu.max is unmeasured.
Amended:   (v3 re-shapes after breaker pass 2, UX-1905. New mechanism: each window end is a snapshot checked against
           schedstat's own pcount, like a seqlock. All three cumulative tests become deltas within one image. The
           claim narrows from "blocked" to "off CPU". Every bound in Proof is measured under load here, M1-M9.)
           P2-1 High, window: the clock read sits between two schedstat reads, and the hook retries (3 times, then
             refuses) unless field 2 and field 3 (pcount) are equal on both sides. The task therefore never left the
             CPU around t0 or t1. Measured: 400 of 400 records under contention have run+runq <= span, min +1.8 µs (M1).
           P2-2 Med, the leader's slice: END writes the words only when syscall(SYS_gettid) == getpid. texit: 40 of 40
             refused (M2). I tried checking that field 1 equals the caller's thread clock instead: under load it
             missed by ~125 ns and refused 5 and 21 of 200 leaders, so I rejected it.
           P2-3 Med, steal: stolen time cannot be told apart per task, so the residual is published as off_cpu_ns,
             "blocked, stopped or stolen", never "blocked". 4 one-per-CPU spinners: off 64/77/79 ms against
             /proc/stat steal of 70/80/90 ms (M4). The short-spinner bound is gone; the guard asserts the identity.
           P2-4 Med, dash `_exit`: the clause uses bash in bash. Both write END, and both read reaped_us > 0 (M7).
             An `sh -c` level stays unmeasured, as it is today.
           P2-5 Low, cutime carried across exec: reaped_us is the image's own RUSAGE_CHILDREN delta. The progs after
             `bash -c "uname; exec progs"` reads reaped_us=0 (M7).
           P2-6 Low, SIGCHLD SIG_IGN: the reader also counts a record as a waiter when a record of its invocation
             names it as ppid. The residue is an untraced (static) child under SIG_IGN.
           P2-7 Low, a thread under 1 ms: the threads test is an in-image delta at 10 µs. The smallest thread
             measured, a 20 µs worker, adds 122992 ns of group CPU, and 7 of 7 were refused (M3).
           P2-8 Low, threads in an earlier image: the delta covers this image only. spin_thread_exec's exec'd image
             gets words, 3 of 3 (M8).
           Suspects: the window's three clock reads use raw syscall(SYS_clock_gettime), so a libfaketime preload
             cannot shift t1 alone. Throttled time under cgroup cpu.max is untested: the note says it lands in runq or
             off_cpu, unmeasured which.
Route:     END gains ` run_ns=N runq_ns=N span_ns=N reaped_us=N`: the image's leader on-CPU and run-queue time, the
           CLOCK_MONOTONIC span between two pcount-checked snapshots (constructor and destructor), and the children's
           CPU reaped in the image. The words are written only by the leader thread, and only when the image's group
           CPU delta is within 10 µs of its run delta and the time namespace file is unchanged. The reader derives
           off_cpu = span - run - runq, a residual it can prove non-negative, and sums run and runq per element over
           measured processes and off_cpu over those that waited on no child.
Rejected:  v2's order (one read, then the clock): a wait at the syscall return lands in runq outside span, 17-24 of
             200 records over 1 ms (pass 2);
           leader identity by field 1 == the thread clock: misses by ~125 ns under load (M1 diagnosis);
           calling the residual "blocked": steal is in it (M4), and so are SIGSTOP and ptrace stops;
           reading /proc/stat steal in the hook: it is host-wide, so it is no per-process figure. Host steal over
             an element's span belongs to the host sampler, which already reads the field (tracer :1064): a
             follow-up row;
           run and runq only, with no span: narrower than needed, since the identity holds (M1). It is the fallback
             if a breaker breaks the snapshot;
           cumulative threads and children tests: they refuse exec chains and wrappers that exec (P2-5, P2-8);
           every v1 and v2 rejection still stands (task/* sums, a window from START, empty words, an END on _exit).
Files:     tools/native_trace/hook.c
           tools/bst_native_build_tracer.py
           bga/schemas.py
           bga/anonymize.py
           tests/unit/test_a_process_wall_splits_into_run_queue_and_blocked.py
Size:      ~150 product lines (hook ~75, reader ~60, schemas ~15) and ~260 test lines
Guard:     tests/unit/test_a_process_wall_splits_into_run_queue_and_blocked.py - under 4 spinners on 2 CPUs, 100
           hooked short spinners all carry words with run+runq <= span, and sum(runq) > sum(run); a 2 s spinner reads
           runq > run and runq >= 0.45 span; a sleeper reads off_cpu >= 0.9 span; join, a 20 µs thread and texit read
           no words; the thread-exec image reads words; a bash-in-bash tree reads 2 waiters; a rewritten timens file
           reads no words; reader fixtures cover pairing, `_join_entry`, absorb, run+runq > span as unmeasured, and
           tokenize_line
Mutation:  drop the pcount/runq comparison and take one read before t0 and after t1 (v2's order): clause 1 reds,
           17-24 of 200 over span in pass 2. Also each reddens its clause: drop the gettid check (texit), the
           threads delta (join), the reaped baseline (uname-exec leaf), the timens compare, `_SCHED_FIELDS` in
           `_join_entry`, the `_LOG_KEYS` entries; swap fields 1 and 2 (contention)
Class:     product
Invariant: none across processes; the words ride inside END's single write(). Per record: run + runq <= span, by
           construction (Proof Q2), measured at 0 violations in 600+ records (M1, M4, M9)
Proof:     below: each bound is pasted from probe v3.c, the hook's END logic as a standalone preload
Split:     one track, opus medium per dev_track_model.py (writes hook.c)
Question:  none. The claim narrows to off_cpu (blocked, stopped or stolen). The Acceptance's "blocked near its wall"
           holds as off_cpu (M5), and the Outcome names the deviation

### Hook (tools/native_trace/hook.c)

- `#ifndef` defines `SCHEDSTAT_PATH` and `TIMENS_PATH` (SEEN_SLOTS precedent) for the fixture clauses.
- `sched_line(v[3])`: `read_proc`, then a hand-rolled parse of three digit fields (fd_number pattern; overflow
  refused).
- `snap(run, runq, t, late)`, at most 3 tries: tA = raw thread clock, read A, then t = raw CLOCK_MONOTONIC, then
  tB = raw thread clock, read B. It accepts when A.run >= tA, B.run >= tB (the slice is flushed), A.runq == B.runq
  and A.pcount == B.pcount. On accept, runq = A.runq and run = late ? B.run : A.run. With late at START and early at
  END, run is never over-counted.
- Constructor, inside `read_start` (it already saves errno and runs only with a log): `g_ok = snap(..., late=1)`,
  then getrusage SELF and CHILDREN into g_cpu0 and g_ch0. The timens_offsets bytes it already reads go to g_tns0.
- `format_sched`, END only, appended to `rusage[448]`, errno saved: return "" unless g_ok and gettid == g_pid. Then
  getrusage SELF and CHILDREN, a re-read of TIMENS_PATH, and `snap(..., late=0)`. It writes the words only when the
  snapshot is ok, the counters and clock did not go backwards, the timens bytes and read state equal g_tns0's, and
  (cpu1 - g_cpu0) µs * 1000 <= (run1 - g_run0) + 10000. reaped_us = ch1 - g_ch0.
- New: only the gettid syscall number. No new libc name; the glibc floor stays put (P3: `nm -D` diff empty in pass 1).
- Cost, measured: the END work has a median of 23.5 µs under contention and 24.8 µs unloaded (M1, M9).

Exits: unchanged. Only the destructor writes END, and is_mine plus gettid name the process and the thread. `_exit`,
a signal and a vfork child carry no words. The window is the last image's.

### Reader (tools/bst_native_build_tracer.py)

- `_SCHED_FIELDS = ("run_ns", "runq_ns", "span_ns", "reaped_us")` joins `_RUSAGE_INT_KEYS`. An event carries them
  only when all four are present. One tuple is read by `_end_fields`, `_join_entry` (:5496, copied from the hook
  partner) and `_CpuTime.absorb`.
- `_CpuTime.add`: no words, or run+runq > span, means `sched_unmeasured`. Otherwise run and runq are summed and the
  record counts `sched_measured`. A record that is not a waiter (reaped_us == 0 and no record of its invocation
  names it as ppid) also adds off_cpu; a waiter counts `sched_waiters`. Sums are None at 0 measured. Run level:
  totals plus the three counts, and one note: run and runq are each process's main thread over its last image;
  off_cpu is blocked, stopped (SIGSTOP, ptrace) or stolen by the hypervisor, summed over processes that waited on
  no child; multithreaded images are unmeasured.
- bga/schemas.py `cpu_time.properties`: the new keys. bga/anonymize.py `_LOG_KEYS`: the four words.
- Report text, Perfetto, correlate and the page are untouched; follow-up rows carry the page and host steal.

### Proof (this container: 6.18.44, 4 vCPU, PARAVIRT_TIME_ACCOUNTING per the breaker)

Probe: /tmp/claude-0/-home-user/8a98816c-73e8-54c2-a730-bb1dd5d49ab8/scratchpad/v3/{v3.c,progs.c,summ.py}.

```text
M1 4 unhooked spin 40 + 200 hooked spin 0.006, taskset -c 0,1, two runs
records 200 words 200 refused 0 | off_ns min 1986 max 1520356 off<0: 0 | span 2020.0 ms run 659.2 runq 1353.9
records 200 words 200 refused 0 | off_ns min 1976 max 1020859 off<0: 0 | span 2212.7 ms run 702.9 runq 1506.6
  tries max 1; dthr_ns (group-run delta, single thread) min -45156 max -5949; endcost_ns median 23522/23768
  (field1 == thread-clock variant: refused 5 and 21 of 200, a[0]-ta = 124..138 ns)
M2 texit x40 (leader spins, a thread calls exit): records 40 words 0 refused 40 ['notleader']
M3 join 1: threads dthr 987430780 | join 0.0005: 533180 666730 569097 | join 0.00002: 124291 205876 122992
M4 4 hooked spin 3, one per CPU: steal 7/8/9 ticks; off 64.4/76.7/79.3 ms; off/span max 0.007/0.010/0.019
M5 sleep 1: run_ns=145456 runq_ns=0 span_ns=1000378764 off_ns=1000233308
M6 4 spin 4 + hooked spin 2 on 0,1: run_ns=781373968 runq_ns=1215848934 span_ns=2000099410 off_ns=2876508
M7 bash -c "uname; exec progs spin 1": progs reaped_us=0 off 5.9 ms
   bash -c 'bash -c "progs spin 1; true"; true': bash reaped_us=966980, bash reaped_us=969557, progs reaped_us=0
M8 spin_thread_exec x3 (pass 1's progs): words 3/3, dthr_ns -16099 -17266 -28864
M9 unloaded 200 x spin 0.006: off<0: 0; off/span max 0.311 (runq/span max 0.044): steal, not contention
```

Questions:

1. Whose counters are these? `/proc/self` resolves to the caller's tgid or fails, and gettid == getpid makes the
   reader the leader itself (M2). The refresh before each read flushes the leader's own slice, so field 1 is
   current (pass 1 P1).
2. Is run + runq <= span? Between reads A and B pcount and runq did not move, so the task never left the CPU across
   the clock read. Every wait counted in Δrunq therefore lies inside [t0, t1], and Δrun takes the later START and the
   earlier END figure, so it never over-counts. M1: 0 of 400 violations under contention, min +1.8 µs.
3. Is a reading real? A lagging field 1, `0 0 0` and `0 0 1` fail A.run >= tA. A group CPU delta beyond run by
   10 µs means another thread worked in this image (M3, smallest 122992 ns). A changed timens file refuses the
   window (pass 2: false refusals only).
4. What is off_cpu? span less two exact in-window counters: blocked, stopped, or stolen (M4: off follows steal).
   No component is claimed alone.
Residue named for the breaker: a thread whose in-image CPU is under 10 µs (none seen); an untraced child under
SIG_IGN; throttled time under cpu.max.

### Guard clauses (one file; the only skip is fewer than 2 CPUs in the affinity set)

1. Under 4 unhooked spinners on 2 CPUs: 100 hooked `spin 0.006` each carry words with run+runq <= span, and
   sum(runq) > sum(run).
2. A hooked `spin 2` under the same load: runq > run, runq >= 0.45 span, off_cpu <= 0.1 span (M6 0.0014; M4 max 0.019).
3. A hooked `sleep 1`: off_cpu >= 0.9 span.
4. `join 1`, `join 0.00002` and `texit` carry no words. `spin_thread_exec` carries words.
5. `bash -c 'bash -c "spin 1; true"; true'` through the reader: sched_waiters 2, and off_cpu is the leaf's.
   `bash -c "uname; exec spin 1"`: the leaf is measured.
6. Fixtures: SCHEDSTAT_PATH missing, `0 0 0`, `0 0 1` or `12a 3 4`: no words. TIMENS_PATH rewritten during
   `sleep 0.5`: no words.
7. Reader fixtures: pairing, `_join_entry` with a spine partner, two absorbed `_CpuTime`s, run+runq > span counted as
   unmeasured, a SIG_IGN parent made a waiter by its child's ppid, and `tokenize_line` keeping the words.
Clauses 1-6 run here and in ci.yml's `test` job on ubuntu-latest; the Outcome pastes both junits. Steal on that
runner is unknown, and only clause 2's 0.1 bound depends on it.

## Attacks

### Pass 1, on Decision v1

Kernel 6.18.44 (CONFIG_SCHED_INFO=y, SCHEDSTATS off, HZ=250, 4 CPUs). Scratch `/tmp/breaker-ux2283`: `hook_sched.c`
(hook.c plus the Decision's `format_sched`, built as `hook.so`), `progs.c`, `rd.c`, `fse.c`, `run.sh`, `many.py`.
No lane code exists; "reproduced" means through the scratch hook and, where named, the tree's own reader.

1. **High** · identity · reproduced - a multi-threaded process whose main thread waits reads blocked ~= wall while
   its other threads run. `progs join` (worker spins 1 s, main joins): wall 1000.5 ms, run 1.5, runq 0, blocked 999.0,
   utime+stime 981.6. Same class, both cases the Decision names and leaves unhandled: `pexit` (leader pthread_exits,
   worker spins 1 s then exit()): blocked 1001.5 of 1003.0; `spin_thread_exec` (leader spins 0.5 s, a thread execs a
   hooked image): the tree's `stream_records` pairs one record, exec_chain 2, duration 0.503 s, cpu_us 497398, run
   2.8 ms, so blocked 0.50 s. lld/mold, rustc codegen, JVM tools, `xz -T`, `zstd -T` all wait on the main thread.
   Proof 4 calls this out; the Invariant (run + runq + blocked = wall) holds while the claim is false. Input for the
   guard: the `join` program; blocked must not be emitted. A check from the same line: in every single-threaded
   run here utime+stime equalled run_ns to the microsecond (spin 1 s: 989.8/989.8; contention: 694.7/694.7; sleep:
   1.2/1.2); it differed by >= 480 ms in all three cases above. Refusing (`sched_unmeasured`) when
   cpu_us - run_ns > a tick closes all three.
2. **Medium** · capacity (zero) · reproduced - Proof 3 is false: `0 0 1` is not "the kernel does not account".
   proc_pid_schedstat prints se.sum_exec_runtime without update_curr, so a running task's field 1 lags its current
   slice. `rd` (no hook): first read `0 0 1`, then clock_gettime(CLOCK_THREAD_CPUTIME_ID)=1046650, the next read
   `1046650 0 1`; first read 0 in 3/5 cold runs, 3/200 in a loop. This kernel accounts: a python spinner read
   `316391446 81995 2`, the contention shape run 694.7/runq 1306.3 ms. So the clause 4-5 skip ("field 1 reads 0 for
   this process") and "unmeasured here" are wrong (both clauses run and pass here: runq 0.65 wall, blocked 0.001;
   sleeper blocked 0.999), and the lag reads as blocked: a 1 s spinner blocked 10.2 ms; 300 x `spin 0.006` max
   blocked 3.61 ms = 0.40 of wall. Input: refresh before the read - a raw `syscall(SYS_clock_gettime,
   CLOCK_THREAD_CPUTIME_ID)` when gettid == getpid (no new libc name) - then assert field 1 >= that value.
3. **Medium** · mode never run (spine on) · reasoned - `_join_entry` (bst_native_build_tracer.py:5495-5537) keeps
   the spine record and copies a whitelist from the hook partner (children_cpu_us, children_max_rss_kb,
   max_rss_kb, cpu_us); run_ns/runq_ns are not in it and `_join_entry` is not in Files. Every COVERAGE_BOTH process
   then counts `sched_unmeasured`: UX-379's trap at the merge, not at pairing. Input: a capture with the spine on.
4. **Medium** · identity (time namespace) · reproduced - an exec chain that crosses `unshare -T` shifts end_ts by
   the monotonic offset. `LD_PRELOAD=hook unshare -T --monotonic 100 ./progs spin 0.1`: the tree's reader pairs one
   record, exec_chain 2, duration_s 100.101, run 100.1 ms, so blocked 100.0 s. Wall is wrong before this lane; this
   lane turns it into a contention claim. Input: that command; blocked must be refused when START and END ran in
   different time namespaces (read_start already reads timens_offsets).
5. **Medium** · scale (fold) · reproduced - summing blocked per element counts a wrapper's wait on its child.
   `bash -c 'dash -c "./progs spin 1; true"; true'`: progs run 987 ms of 1000 wall; bash run 3, blocked 1001;
   element sum wall 2004, run 990, blocked 1014, so a CPU-bound element reads half blocked. One level of nesting
   adds one wall. cutime+cstime > 0 on the same line marks a waiter. Input: that tree; the element's blocked must
   not count reaped-child waits as blocked.
6. **Low** · two orders (fork, then exec) · reproduced - Proof 4's "bounded" has no bound. A fork child spins 0.5 s,
   then execs a hooked `sleep 0.2` (`fse 0.5`): wall 200 ms, run 486.5 ms, runq 6.1, blocked clamped to 0, so a real
   200 ms block disappears. The rejection of a START baseline is unsound: the reader pairs from the chain's first
   START (:5293), so the first image's baseline loses no image's wall.
7. **Low** · mode (SIGSTOP / ptrace-stop) · reproduced - `progs stop` held 1 s, then CONT: wall 1.001 s, run 1.8 ms,
   blocked 0.999 s. Stopped time, including the spine's fork and exec stops, reads as blocked. State it in the note.
8. **Low** · mode (version skew) · reproduced - today's reader on a new END: the fast parser returns None, the
   general one stops at `run_ns=`, so `cmd=''` and `start=None` (start is UX-1864's pairing identity). With the keys
   added to `_RUSAGE_INT_KEYS` both parsers return cmd, start and both values. This bites only if a hook outruns its reader.
9. **Low** · pre-existing · reproduced - `anonymize.tokenize_line` with bundle's `_public_words()` pseudonymizes
   every END key outside `_LOG_KEYS` (cutime, nivcsw, and now run_ns/runq_ns: `m-0p5xy8tu=5000000`), so a
   tokenized raw log's END does not re-parse past `stime`.

Clean (tried, nothing broke): `/proc/self/schedstat` from a non-leader thread calling exit() is the leader's
(`thrd_exit_leader_spins`: run 998.0 = leader, utime+stime 1981.5 group). Counters carry across exec
(`spin_exec`: run 501.3, wall from first START 502.2). Undefined dynamic symbols are identical to today's hook
(`nm -D --undefined-only` diff empty), so the glibc floor does not move. errno: atexit handlers run before the
destructor (a program's errno 1234 still 1234), and END already calls open/write/close. Line size: ENDs are 269-305
bytes; `line[8192]` caps every line and cmd= is cut to fit, so the maximum length does not grow. The log is a
regular O_APPEND file and no FIFO path reaches it, so PIPE_BUF does not apply. rusage[448] holds the 12 fields plus
57 bytes. Not tried: ENOSPC and short writes (no new write), seccomp-filtered openat (same syscall as today), and a
kernel printing `0 0 0`.

### Pass 2, on Decision v2

new Highs: 1

Kernel 6.18.44 (CONFIG_SCHED_INFO=y, SCHEDSTATS off, PARAVIRT_TIME_ACCOUNTING=y, IRQ_TIME_ACCOUNTING off, HZ=250,
NO_HZ_IDLE, TIME_NS=y, 4 vCPUs, /proc/stat steal moving). Scratch
`/tmp/claude-0/-home-user/8a98816c-73e8-54c2-a730-bb1dd5d49ab8/scratchpad/breaker-ux2283-p2`: `sh2.c` (v2's hook
text as a standalone preload: refresh then schedstat read then t0 at the constructor; t1, refresh, read, getrusage
and timens re-read at the destructor; the threads, order, refresh and timens refusals), `sh3.c` (sh2 with each clock
read bracketed by two schedstat reads), `progs.c` (pass 1's), `p2.c`, `tn.c`, `cost.c`, `fse2.c`. No lane code
exists, so "reproduced" means through sh2.so; the dash END row used the repo's own hook.c built unchanged.

#### Pass 1, answered?

| # | answered | measured through sh2.so |
|---|---|---|
| 1 threads | yes, for the three named | `join` refused=threads, `pexit` refused=end, `spin_thread_exec` refused=threads. Residue: findings 2 and 7 |
| 2 lag | yes | `spin 1` blocked 0.30 ms (pass 1: 10.2 ms). Short spinners still miss the guard bound (finding 3), but the cause is not lag |
| 3 spine join | in text only | `_join_entry` is at :5496 and today copies only children_cpu_us and children_max_rss_kb. There is no code to run yet |
| 4 time namespace | yes | `unshare -T --monotonic 100 progs spin 0.1`: span 100.09 ms, blocked 1.40 ms. A setns mid-image is refused (Tried and held) |
| 5 wrappers | yes, for bash, make and timeout | bash cu=995405, make cu=980376, timeout cu=497920: all waiters. Gaps: findings 5 and 6 |
| 6 fork, then exec | yes | `fse2` (the child spins 0.5 s, then execs `progs sleep 0.2`): span 200.28 ms, blocked 200.08 ms |
| 7, 8, 9 | in text | nothing to run until the reader exists |

#### Findings

1. **High** · two orders (preemption at the gap syscall) · reproduced - the error bound in "the order bounds the
   error" is false, and the Invariant fails under contention. In v2's order the refresh/read syscalls sit outside the
   span at both ends: START is read, then t0; END is t1, then read. A syscall return is a preemption point. A wait that
   starts there lands in runq_ns (run_delay is added at arrive, before the read) but falls outside span_ns. Input: 4
   unhooked `progs spin 60` plus 200 hooked `progs spin 0.006`, all `taskset -c 0,1`. Two runs gave 17/200 and
   24/200 records with run+runq-span > 1 ms. The worst was run 6.05, runq 9.11, span 6.05 ms (runq/span 1.50). Summed
   over 200 records: span 1855 ms, run 682, runq 1376, so the element's runq is 14.8% outside any window (204 ms). The
   reader's clamp hides this: blocked is 0 while run+runq > span. The Invariant says run+runq+blocked = span, and the
   Decision allows a few µs. Same load with `sh3` (schedstat, clock, schedstat at each end): 0/200 below -1 ms
   (min -0.001 ms), runq/span at most 0.76. No guard clause can see this. Clause 2 runs one 2 s spinner and clause
   5 runs unloaded. Input for the guard: the short spinners under clause 2's load, with run+runq <= span + 0.1 ms
   on every record. A cheap close: bracket each clock read and refuse or retry when field 2 or field 3 (pcount)
   moves.
2. **Medium** · identity (the leader's slice, caller not the leader) · reproduced - the named residue is not bounded
   by 1 ms. getrusage's thread_group_cputime refreshes only the caller. It reads the other threads'
   sum_exec_runtime as stale as schedstat does. So when a non-leader calls exit() while the leader runs, the threads
   test does not see the leader's unflushed slice. Input: `p2 texit` (the leader spins; a thread sleeps 50 ms, then
   calls exit()), 40 runs. 39 runs wrote words and 1 was refused. Blocked: median 1.88 ms, max 6.99 ms (14% of a
   50 ms span) for a leader that never left the CPU. The Proof's Q1 ("passes only when the leader holds all but
   1 ms") and the 1 ms residue are both false here. The bound is a tick or more. Input: refuse at END unless
   gettid() == getpid(). That also closes `thrd_exit_leader_*` without relying on the refresh check.
3. **Medium** · capacity (steal) and guard bound · reproduced - with PARAVIRT_TIME_ACCOUNTING the rq clock leaves out
   steal, so stolen time reads as blocked. The note's "blocked is off CPU and not runnable" is false for it. Input:
   4 hooked `progs spin 3`, one per CPU (no runq contention), 3 rounds. Summed blocked was 51.9 / 55.1 / 76.9 ms
   against /proc/stat steal deltas of 60 / 80 / 90 ms (USER_HZ x 10). Clause 5's bound does not hold on this
   container. Hooked `progs spin 0.006` alone: 14/200 records, and 18/300 pinned to CPU 2, had blocked > 0.1 span
   (up to 1.36 ms, refusals 0). As clause 5 is written (50 per trial, all must pass): red 4/8 trials unloaded,
   1/8 with one sibling spinner on CPUs 0,1, 3/8 with five. The Decision says clauses 2-7 run here and pass. The
   note must name steal (and IRQ time where IRQ_TIME_ACCOUNTING=y), and clause 5 needs a bound that holds.
   Whether ubuntu-latest's Hyper-V guests report steal is a suspect (not run).
4. **Medium** · mode never run (`_exit`) · reproduced, guard spec - dash leaves by `_exit`, so it writes no END at
   all. Repo hook.c built unchanged, `bash -c "dash -c 'progs spin 0.2; true'; true"`: START for bash, dash and
   progs, END for progs and bash only. Clause 7's "sched_waiters 2" therefore cannot hold. dash counts as
   unmeasured (or unpaired) and only bash is a waiter. The clause never tests a middle waiter that writes END.
   Since /bin/sh is dash on Debian/Ubuntu, every `sh -c` level is unmeasured, never a waiter. Input:
   `bash -c 'bash -c "spin 1; true"; true'` and a two-recipe `make`, for sched_waiters 2.
5. **Low** · identity (a waiter that execs) · reproduced - RUSAGE_CHILDREN survives exec, so a wrapper that reaps a
   child and then execs the real work makes its leaf a waiter. `bash -c "uname >/dev/null; exec progs spin 1"`:
   progs run 997 ms, span 1000, cu=1296, so excluded. The same with `dash -c 'x=$(uname); exec progs spin 1'`
   (cu=1317). The split loses the CPU-bound leaf. It is unmeasured, not wrong, but the counts call it a waiter.
   Input: that command; the leaf is measured. One close: compare children_cpu_us against a constructor baseline.
6. **Low** · identity (a waiter with zero cutime) · reproduced - with SIGCHLD set to SIG_IGN, children are auto-reaped
   and never added to cutime. `p2 sigign 1 progs` (the parent ignores SIGCHLD, forks progs spin 1, wait()s): parent
   cu=0, blocked 1001 ms, counted as a non-waiter. The child's own record has run 991 ms, so the element's blocked
   counts the wait once more. That is attack 5's double count, through a rarer door.
7. **Low** · identity (live threads under 1 ms) · reproduced - the named residue, measured. `p2 tjoin 0.0005` (a
   worker spins 0.5 ms while main joins): words written, run 0.28, span 0.86, blocked 0.58 ms (68% of span).
   0.9 ms and 1.2 ms are refused. The note's "multithreaded processes are unmeasured" is false below 1 ms. "The
   guard's 0.1 bound is wider than that" compares against no clause: none runs a threaded process with words, and
   on clause 5's 6 ms processes 1 ms is 0.17 of span.
8. **Low** · mode (threads in an earlier image) · reproduced - both counters accumulate across exec, so an image
   whose chain once had threads is refused for good. In `spin_thread_exec` the exec'd image is single-threaded and
   still refused=threads (cpu 499064 us against leader run 2806 us). Go and other threaded launchers that exec make
   their whole chain unmeasured. This is a false refusal, not a wrong number.

#### Suspects (reasoned, not reproduced)

- The hook takes t0, t1 and the refresh through libc `clock_gettime` (PLT). A second preload that interposes it
  (libfaketime, including its speed mode) and whose constructor runs after the hook's could fake t1 but not t0. The
  START/END ts are already exposed today. Pass 1 proposed a raw syscall for the refresh.
- CFS bandwidth throttling (cpu.max in a CI container) could count throttled time as runq or as blocked, depending
  on whether 6.18's task-based throttle dequeues. There was no cgroup v2 cpu controller here to try it.
- Steal on ubuntu-latest (Hyper-V): unknown. It decides whether finding 3 flakes CI as it does here.

#### Tried and held

- **timens_offsets**: correct, and cheap at 1.44 µs per read (`cost`, 20k reads; refresh plus schedstat 1.56 µs,
  getrusage 0.25 µs). The file shows the time namespace *for children*, not the clock's own. `tn` unshares and
  writes `monotonic 100`: own clock delta 0.000 s, the file reads 100, refused=timens. That is a false refusal, and
  harmless. `tn setns` (own clock +100.000 s mid-image): refused=timens. At exec the two namespaces coincide and setns
  sets both, so no realistic path changes the clock with the file unchanged. Proof Q2's wording ("the offsets the
  clock was read under") should say for_children.
- **Destructor-only END**: `_exit`, signal death and an exec write no END at all (pre-existing), so no wrong words
  can come from them. A fork child and a vfork child exiting through exit() fail is_mine. The window is the last image's (fse2).
- **Guard clause 2 on two CPUs** (4 spinners for 3 s, hooked `spin 2`, `taskset -c 0,1`, 3 runs): runq/span 0.64,
  0.63, 0.58; blocked/span 0.004, 0.003, 0.001. Clause 3 sleeper: blocked 1000.19 of 1000.41 ms. Clause 4: refused.
- **Waiter rule on trees**: bash, make, timeout all have cu > 0 and are excluded. `env A=1 nice progs spin 0.5`
  (exec wrappers): one record, cu=0, blocked 5 ms.
- **Signal/failed write/fd/scale**: no new write, fd or shared state. A signal or SIGSTOP in a gap is finding 1's
  class. The hook adds about 5 µs per process (cost above), so 1000x the processes adds 5 ms per 1000 of hook CPU.
- **Not tried**: ENOSPC and short writes (no new write), seccomp-refused openat (words absent, as today), a kernel
  printing `0 0 0`, the reader's `_join_entry`, `_LOG_KEYS` and parser changes (no code yet).

### Pass 3, on Decision v3

new Highs: 0

Kernel 6.18.44 (PREEMPT_DYNAMIC, HZ=250, PARAVIRT_TIME_ACCOUNTING, 4 vCPUs, pid_max 32768, cgroup v1 `cpu` with
cfs_quota, no NTP daemon, adjtimex freq 0). Scratch
`/tmp/claude-0/-home-user/8a98816c-73e8-54c2-a730-bb1dd5d49ab8/scratchpad/breaker-ux2283-p3`: `b3.c` (the breaker's own
build of v3's END logic as a preload: raw `syscall(SYS_clock_gettime)` for all three clocks, tA/A/t/tB/B snaps with 3
tries, late at START, gettid gate, in-image group-CPU delta at 10 us, timens compare, reaped baseline), `b3raw.c`
(b3 with span on CLOCK_MONOTONIC_RAW), `pr.c` (spin, sleep, join, texit, ste, live, sig, vfork*, sigign), `wk.c`
(nanosleep waker, optional SCHED_FIFO), `sx.c`, `clk.c`/`tick.c` (adjtimex freq and tick), `storm.sh`, `par.sh`,
`clauses.sh`, `reuse.sh`, `sm.py`. The architect's summ.py was not used. No lane code exists, so "reproduced" means
through b3.so; the vfork row used the repo's hook.c built unchanged.

#### Pass 2, answered?

| # | answered | measured through b3.so |
|---|---|---|
| 1 window | yes | 0 of 1912 records with run+runq > span under contention: 200 each at 8/16/32 spinners per CPU on 0,1 (min off +2.3/+3.4/+3.6 us), 400 parallel at 8/CPU, 512 parallel on one CPU, 600 under wakers incl. SCHED_FIFO |
| 2 leader | yes | `texit` 10/10 refused=notleader |
| 3 steal | yes | 4 hooked `spin 3`, one per CPU: off 60.7 / 81.2 ms against /proc/stat steal 60 / 80 ms |
| 4 dash `_exit` | yes, bash in bash | `bash -c 'bash -c "pr spin 0.3; true"; true'`: both bash reaped_us 298333 / 302587, leaf 0 |
| 5 cutime across exec | yes | `bash -c "uname; exec pr spin 0.3"`: pr reaped_us=0 |
| 6 SIG_IGN | yes, absent pid reuse | `pr sigign`: parent reaped_us=0, child names it as ppid. Residue: finding 4 |
| 7 thread under 1 ms, joined | yes | `join 0.00002` 3/3 refused=threads. Residue: finding 3 (a live one) |
| 8 earlier-image threads | yes | `ste` (thread execs `pr spin 0.2`): 3/3 words, run 199-200 ms |

#### Findings

1. **Medium** · capacity (clock rate) · new · reproduced - "run + runq <= span, by construction" assumes the scheduler
   clock and CLOCK_MONOTONIC tick at one rate. NTP slews only the second. Input: `adjtimex` ADJ_FREQUENCY -500 ppm
   (the kernel's steady-state range), 200 hooked `spin 0.006` on idle CPU 2: 77/200 records with run+runq > span
   (min off -879 ns). ADJ_TICK 9200 (-8%, within chrony's default maxslewrate of 83333 ppm): 51/53 over, a 2 s
   spinner by -167 ms. The other direction passes every check: tick 10800 (+8%) gives a CPU-bound 2 s spinner
   off_cpu 153-172 ms (7.7-8.6% of span), published as words. The reader counts the negative side as unmeasured;
   the positive side is wrong by the slew rate. Close, measured: span on raw CLOCK_MONOTONIC_RAW (b3raw.so, no new
   libc name, and the timens test becomes moot): 0/103 over at both ticks; off back to 1-30 ms (steal). Input for
   the guard: clause 1 under ADJ_TICK 9200 in a fixture, or span from a clock adjtimex cannot move. Medium, not
   High: steady-state CI offsets are tens of ppm, and only a slew in progress moves a record by more than steal.
2. **Medium** · scale (fold, sibling waits) · new · reproduced - the waiter rule only drops waits on children. A
   pipeline's reader waits on a sibling and counts as a non-waiter, so pass 1's double count comes back through
   pipes. `bash -c "head -c 300000000 /dev/zero | gzip -1 | wc -c"`: gzip run 1085 of 1104 ms span, yet head off
   959 ms and wc 1103 ms both add off_cpu. The element reads off_cpu 2081 ms, 1.9x its wall, for a CPU-bound
   pipeline. `pr spin 1 | cat`: cat adds 1000 ms. The note's wording ("summed over processes that waited on no
   child") is literally true. The figure still does not say "the element waited". Input: that pipeline; the
   element's off_cpu must not exceed its wall.
3. **Low** · identity (a live thread at END) · new · reproduced - "an in-image threads delta of at most 10 us" is a
   bound on flushed time only. getrusage refreshes only the caller, so a thread still running on another CPU at
   END is up to a tick stale (4 ms at HZ=250). `pr live 0.02 L` (a thread starts L before main returns and spins
   through exit), 40 runs each on CPUs 0,1: L=1 ms gives 31/40 with words (dthr max -22.7 us), L=3 ms 11/40,
   L=8 ms 0/40. The leader's run/runq/off stay correct, but "multithreaded images are unmeasured" is false for
   them, and up to a tick of worker CPU per process leaves run's sum. Input: `live 0.02 0.001`, no words. One
   close: num_threads == 1 at END (/proc/self/stat field 20) next to the delta, which still covers dead threads.
4. **Low** · identity (pid reuse) · new · reproduced (records), rule applied by sm-style script - "a record of its
   invocation names it as ppid" has no instance key. Input: `unshare -pf`, pid_max 400, a hooked `pr sleep 0.3`
   (pid 321), churn until 321 recurs, then a hooked SIG_IGN parent takes 321 and forks a child (322, ppid=321). The
   rule as written makes both 321 records waiters: the sleeper's 300.1 ms off_cpu is dropped. The invocation is one
   sandbox (bwrap_shim.py:919), whose pid namespace inherits pid_max 32768, so this needs an element with >32k
   processes. `_parent_rows` (:6416, the instance alive at the child's start) is the precedent. Input: that log.
5. **Low** · capacity (refusals under an RT waker) · new · reproduced - no retry storm under CFS load: 8/16/32
   spinners per CPU, 0 refused of 600, every END on try 1; 16 CFS nanosleep(1 us) wakers on one CPU: 0 of 200
   refused, 19 ENDs and 23 STARTs on try 2. A SCHED_FIFO waker every 20 us: 0/200 refused, 1 END on try 3. Every
   5 us: 7 of 16 refused (6 at START, 1 at END). Builds do not run RT wakers, so this is a refusal rate, never a
   wrong word.
6. **Low** · mode (vfork child calls exit()) · pre-existing · reproduced on base hook.c - the child consumes the
   shared fini list. The child's destructor returns on is_mine, and the parent then writes no END at all. Base
   hook, `pr vforkexit 0.1`: START with no END, 2/2. No words, so nothing wrong, but the parent is unpaired.

#### Suspects (reasoned, not reproduced)

- Throttling, answered: cgroup v1 cfs_quota 20 ms/100 ms here lands throttled time in **runq**, not off_cpu. Alone:
  run 210-220 ms, runq 784-861, off 3-6 ms of 1.0-1.08 s. With an unhooked sibling in the group: run 99-101, runq
  897-903 ms. The note should say runq includes cpu.max throttling. Whether cgroup v2 cpu.max on the CI runner does
  the same is not run.
- The invocation id is the shim's host pid (bwrap_shim.py:1999). Under pid_max 32768 a long `bst build` can reuse
  it, so two sandboxes would share `inv`, and finding 4's rule would then collide on every pid. Not run.
- chrony's slew rate on ubuntu-latest at job start: unknown. It decides how far finding 1 moves CI records.

#### Tried and held

- **Snapshot vs preemption**: pcount is a 64-bit count incremented on every arrival, so two switches cannot cancel,
  and equality needs no arrival between A and B. Forced with a SCHED_FIFO waker at 20 us: 49 ENDs and 71 STARTs
  retried, 0/200 over span. A mid-read preemption gives A.runq != B.runq. Steal inside a snap moves no pcount and
  lands in off (row 3).
- **Signals between reads**: a 2 kHz SIGALRM handler spinning 200 us, 20 runs unloaded and 20 under 4 spinners on
  0,1: 80 records, 0 over, 2 STARTs retried. A handler calling exit() during exit hangs 2/100 unhooked: UB, not the
  hook.
- **vfork**: `pr vforkexec 0.2`: child image words (run 196-198 ms), parent a waiter (reaped_us ~199000).
- **Guard clauses 1-3 on 2 CPUs**, 8 trials (`clauses.sh 8`): clause 1 8/8 pass (runq/run 1.74-2.18), clause 2 8/8
  (runq/span 0.590-0.667, off/span 0.0002-0.0040), clause 3 8/8.
- **cgroup cpu.max**: run+runq <= span held in all 5 throttled records.
- **Not tried**: cgroup v2 cpu.max, ENOSPC and short writes (no new write), seccomp-refused openat, the reader's
  `_join_entry` and parser (no code), 1000x scale of END cost (pass 2: ~25 us per process).

### Design pass 4, on Decision v3.2 (delta only)

new Highs: 0
Kernel 6.18.44 (4 vCPU, clocksource tsc, steal moving, AVX-512/AMX). Scratch
`/tmp/claude-0/-home-user/a2d363c7-48b5-5df7-b276-11d4dd3e23a1/scratchpad/breaker-v32`: `main/hook.so`, `v32/hook.so` (the
patch), `q.c`, `sg.c`/`pi.c` + `storm*.py`, `lb.c`/`er.c`, `sc*.c`, `fk.c`, `hook_cum.c`, `tree-v32`. No lane code; "reproduced" = through these.

#### Findings

1. **Medium** · unrun-mode (inherited filter) · new · reproduced - "no new syscall" is true of the set, false of START: main's
   constructor never calls getrusage, v3.2's does. Input: a seccomp filter on getrusage (98) inherited across exec, then a program
   that never reaches END. KILL: thread made and joined, `_exit(3)`: main rc 3 "ran", v3.2 rc 159, no output; `dash -c 'echo hi;
   kill -TERM $$'`: 143 "hi" against 159, nothing; `dash -c 'echo hi; exit 3'`: 159 both, but "hi" lost. TRAP with a SIGSYS
   handler set in main(): rc 3 "ran" against 159. Status and output invariant broken; Medium by UX-1860's newfstatat precedent.
   Close: flush START with a read of /proc/self/stat, which START already makes (`fl.c`, 2000 reads, worst schedstat lag: none
   187 us, getrusage 27, stat 35). The 10 us test then lacks a us baseline, so it turns cumulative (P2-8's false refusals
   return); or name the residual. Gating on `Seccomp: 0` would drop every word under a container's default filter.
2. **Medium** · scale (short images; the snapshot after START's line) · new · reproduced - the words miss most of a configure-shaped
   element's wait: exec, ld.so and the fork child before exec are outside the window. `conf.sh` (60 x echo|sed, expr, uname, grep)
   on CPUs 0,1 beside 4 spinners, 241 records: since fork run 260.4 runq 652.0 ms, words run 33.6 runq 212.3 (13% and 33%). `cc -c
   hook.c`: 99% and 97%. Summed runq then reads 3x low exactly where processes are short, and nothing says so. Close: the reader
   prints sum(run) over the same records' utime+stime (already on END) as coverage; the note says so (taking it before START's line would not help).
3. **Low** · identity (symbol) · new · reproduced - strcmp binds to the program's own when it exports one. A program whose strcmp
   prints: output "mine" added; whose strcmp traps: rc 132, main 3. Main has this exposure for the names it already imports.
   Close, built: `strncmp(now.tns, g_began.tns, sizeof(now.tns))`; import set equals main's, rc 3. "One new libc name" goes.
4. **Low** · unrun-mode (errno) · new · reproduced - format_sched does not save errno (v3's text did). With timens_offsets absent
   (`-DTIMENS_PATH` at a missing file; a kernel before 5.6 or without TIME_NS), a dependency's destructor after the hook's reads
   errno 2, main 0, on every measured exit(). Close: save and restore in format_sched; guard: that build beside `er`.
5. **Low** · identity (pid 1) · pre-existing END, new words - a CLONE_VM|CLONE_NEWPID child of a hooked pid 1, own /proc, leaving
   by exit(): the destructor's one_thread() has no pid-namespace test, so the child takes the parent's END (main too) and v3.2
   adds the child's counters: run 299.1 of span 350.3 ms, for a parent that ran 50. Close: words need the stat line's start time
   (field 22, same read) to equal START's; a child born in the same tick remains.
6. **Low** · signal (lost END) · pre-existing, wider - a handler that `_exit(4)`s inside END loses it. One SIGALRM at 0-120 us,
   1500 trials: exit() 133 lost on main, 246 on v3.2; `_exit` 200 and 312. No image had two ENDs, no torn line, statuses 3 or 4.
   No close short of writing END before the snapshot; name it.
7. **Low** · capacity (thread under 10 us) · new · reproduced - the residue "none seen" is seen: one pthread that returns at once,
   1 of 400 with words; a raw clone thread that exits at once, 1 of 400 by exit(), 3 of 400 by `_exit`. Two or more: 0 of 800.
   PLT threads leaving by `_exit` write no END. Close: also refuse when g_threaded is set; past-PLT ones stay a named residue.
8. **Low** · ordering (interposed clock) · new against v3, which was raw - a preload that scales clock_gettime (libfaketime's rate
   or frozen mode, simulated by `fk.c`): x0 span 0 with run 247 ms; x0.5 over by 130 ms; x2 off_cpu 251 ms for a CPU-bound dash.
   `ts=` is faked the same way today. Close: format_sched itself refuses run + runq > span; x2 stays, name it.

#### Suspects (reasoned, not reproduced)

- x86 vDSO serves CLOCK_MONOTONIC_RAW only from about Linux 5.3 (from memory). Before that it is a syscall and `ts=`'s
  MONOTONIC is not, so a post-START KILL on clock_gettime would kill both exits there. Held here (tsc, both vDSO).
- sched_clock against RAW on bare metal: a 40 s pinned FIFO spinner read off +195 ms with 230 ms of steal, too coarse to bound it.

#### Tried and held

- **Window**: 800 records, 8 lanes on 2 CPUs beside 4 spinners, exit and `_exit` mixed: words 800, over 0, off min +1558 ns
  (run 2320 runq 12009 span 14344 ms). 241 conf.sh and 200 `/bin/true` records: over 0.
- **Filters set after START**: KILL and TRAP on 18 numbers (0 1 3 9 11 13 14 20 35 39 72 98 110 186 201 228 257 262), exit and
  `_exit`: status and END count equal main's in all 72 cells. END adds no number.
- **Alternate stacks**: smallest that keeps rc 5, `_exit` 7680 to 7808 bytes, exit() 8000 to 8064 (gcc -O2). 8192 holds, by 128.
- **Handler inside the constructor** (preinit_array SIGALRM at 1-300 us, `_exit(4)`), 1500 trials: no torn line or second END.
- **UX-1860's file and the 30 others naming hook.c**, in a scratch tree: 1076 passed, 3 failed (a_cut_head_keeps_its_start,
  a_head_past_the_line, a_head_that_leaves_no_room). Main passes them; they pass with `run_ns runq_ns span_ns` added to the
  reader's `_RUSAGE_INT_KEYS`: land hook and reader together. Cost: 600 `_exit`s twice, main 1328/1171 us, v3.2 1347/1195.
- **Not tried**: real libfaketime, musl, aarch64, a kernel before 5.6, cgroup v2 cpu.max, the reader (no code). The spine was
  read, not run: PTRACE_CONT, no syscall stops. The one image checked under strace had no words (a false refusal).

friction: the hook's 31 test files took 260 s at -n 4 and hit two of my shorter timeouts first; a list of the files that build hook.c would save that.

### Code pass, on 4a854d50d

new Highs: 0
Code pass on 4a854d50d against 400aa292e. Kernel 6.18.44, 4 vCPU, glibc 2.39. Hooks built from both trees; "reproduced" = through these.
Scratch: /tmp/claude-0/-home-user/a2d363c7-48b5-5df7-b276-11d4dd3e23a1/scratchpad/breaker-code (`new/`, `main/`, `fix/hook.so`; `wit.c`, a ptrace witness
that reads /proc/<tid>/schedstat of every task at its exit stop; `cmp.py` joins it to END by pid).

#### Findings

1. Medium · identity (threads before the last exec) · new · reproduced - life_runq_ns is the calling task's wait, and it passes for the process's when an
   earlier image had threads. The 10 us test and g_threaded cover the last image only. The record counts as measured, "1 of 1 processes", beside CPU that does
   include the dead threads. All on CPUs 0,1 beside 4 spinners:
   | input | witness, all tasks | published |
   |---|---|---|
   | `jx`: 3 threads spin 0.5 s, joined, then execl | 1130.2 ms | 29.3 ms ("0.03s beside 0.43s CPU"); with the spine, 0.02s beside 0.42s |
   | `pyx.py`: 3 Python threads, then os.execv | 924.5 ms | 208.3 ms |
   | `ch ste 0.3`: a thread execs and takes the leader's pid | 324.6 ms | 113.6 ms, the thread's; the old leader's is gone |
   Breaks "this process's own wait since its fork", runq_note's "each since its fork", and real-project.md's "a process that ran a second thread is unmeasured".
   Close, built in `fix/hook.c`: at START accept the snapshot only if g_began.cpu_us * 1000 <= g_began.run + SCHED_SLACK_NS. jx and ste then read unmeasured;
   0 false refusals in 3 x 34 make -j4 records and 602 sh/exec records. It also drops those images' (correct) window words, so the guard's thread-exec clause must
   flip. To keep them, drop only the life word, and let the reader take three words without it.
2. Medium · identity (symbol) · new · reproduced - START now calls getrusage by name, before the program's own initialisation. A program that defines getrusage
   (plain link, no -rdynamic: ld exports it because libc has it) and uses state set in main dies: `grp`, rc 3 on main, rc 139 on this hook. With `_Exit` (`gr`):
   main rc 3 and "ran", here 139 and no output. Main reaches that symbol only at END. Same class as design finding 3 (strcmp), but it kills at START.
   Close, built in `fix/`: syscall(SYS_getrusage, RUSAGE_SELF, &r) in cpu_us. Same syscall number, so no filter sees a new one; rc 3 for all three again.
3. Low · ordering (END, then exec) · pre-existing shape, new sum · reproduced - a DSO destructor finalised after the hook's execs a hooked image: one process, two
   ENDs, both life words summed. `LATE=1 latem`: witness 79.1 ms, published 134.3 ms, "2 of 2 processes". Main doubles the CPU the same way (0.13 s against
   78.8 ms). Close: in the reader, a later END with the same invocation, pid and `start=` replaces the earlier one's cumulative words; or name it.

#### Suspects

- A hook START more than 1 s after the spine's exec stop (MERGE_START_TOLERANCE_S) would split one process into two records. It is
  pre-existing, and starvation makes it likelier. Not forced.

#### Independent witness

| run, CPUs 0,1 | witness | element sum | not in the sum |
|---|---|---|---|
| make -j4, 8 cc, no spinners | 275.2 ms, 37 tasks | 271.0, 34 of 34 ENDs | 3.9 ms, 3 `sh` forks that never exec |
| the same beside 4 spinners | 885.0 ms | 876.3 | 8.7 ms, the same forks |
| real capture in bwrap, examples/05 core.bst, 2 spinners | 2580.3 ms, /proc sampled every 2 ms from outside, 117 tasks | 2627.7, 119 of 119 | the sampler loses each task's tail |
Per process, witness less life_runq_ns was 0 to 0.25 ms over the 68 make records and never negative. Both make runs ended in a link error of my own Makefile.
cpu.pressure was not used: it is stall time, not a sum over tasks.

#### Tried and held

- Life word, equal to the witness to the ns: 4-image exec chain, fork then exec, double fork, daemon() then exec, `_exit`. A fork child that never execs, and
  daemon()'s parent, carry no words and no wrong ones (98.1 and 11.4 ms absent, as their CPU is).
- Real `bst build` in bwrap (BuildStream 2.8.2, bwrap 0.9): examples/08 cut to 300 cats, spine on 303 of 303 joined and measured, spine off 303 of 303; 05: 119.
- Spine: make -j4 twice beside 4 spinners, 34 of 34, over 0. exit 3, TERM and SEGV under it: 3, 143, 139 on both hooks.
- Longest line: every new word 2^64-1 and nvcsw/nivcsw at LONG_MIN, 412 element/invocation/argv sizes across the cut: longest 8190 bytes, 380 cut, 0 bad.
- Static rusage and re-entry: SIGALRM repeating from preinit through exit, handler spinning, fork+exec, fork+exit() or vfork+_exit, exit and `_exit`, 300 runs per
  hook: rc 6 on all, one END each, 0 torn, 0 over, 0 with life < runq.
- errno at main 0 and first fd 3 on both; RLIMIT_NOFILE 3, 4, 5; /proc over-mounted; /proc of another pid namespace: status and END counts equal main's.
- pid 1: `exit` no words, `_exit` words. CLONE_VM and CLONE_VM|CLONE_NEWPID children, by `_exit` and exit(): END counts equal main's, no child's counters.
  thrd_create, past the wrapper: no words. gcc's static ASan and TSan programs: rc equal.
- Imports equal main's; the libc-neutral build by gcc and clang stays inside MUSL_SYMBOLS and measures 5 of 5; HOOK_PID_ONLY 5 of 5.
- Reader at 400x (99,600 lines, 47,600 ENDs): 1051.07 s, equal to the direct sum; 3.1 s against main's 3.5 s. Main's reader on that log prints the same outside the wait lines.
- Cost, 500 x /bin/true, 3 pairs: main 1.13 0.99 1.33 ms, new 1.18 1.08 1.35.
- Not tried: musl at run time, aarch64, cgroup quota (pass 3 has v1; my cell was refused by the permission check over its cleanup and I dropped it), clang's
  sanitizers (no runtime here), the inherited getrusage filter (accepted residual 1).
friction: neither bwrap nor bst is on this container's PATH; a .deb unpacked into scratch and a venv gave a real capture in 8 s, so a documented one-liner would let every hook lane run one.

### Fix pass, on 66b89508a (diff from 4a854d50d only)

new Highs: 0
Findings 1 and 2 are closed; one Low remains from 2, and `make lint` is red.

1. Gate, not a product defect · new · reproduced - `python3 -m ruff check` (0.17.6, the pin): 1 error, SIM905 at bga/anonymize.py:748, `"...".split()` for a
   literal. 4a854d50d's anonymize.py passes. `make push-check` will stop on it. Close: a set or list literal. Format check clean.
2. Low · identity (symbol) · new · reproduced - END still calls getrusage by name once more than main, in cpu_us. A program whose own getrusage prints: gr2 and grp write
   "mine" 3 times, main's hook 2; rc 3 on both. Close: syscall(SYS_getrusage, ...) in cpu_us, same number; or name it, as main already calls it twice there.

#### Held (v2/hook.so, CPUs 0,1 beside 4 spinners unless named)

- Threads before an exec: jx (witness 1154.0 ms), pyx (552.1), ch ste (288.8) and a thread's exec under a spinning leader (173.2) all read unmeasured.
- Life word still equal to the witness to the ns: chain of 4, fork then exec, double fork, `_exit`.
- gr, gr2, grp: rc 3, as main's; gr prints "ran". START calls no getrusage. Imports equal main's.
- Window: 400 spinners of 6 ms, half by `_exit`: 401 of 401 words, over 0, off min +2515 ns.
- Tiny images, 400 /bin/true and 200 sh-exec-sh: 603 of 603 words, over 0. The truncated stat read (63 bytes) still flushes: the kernel builds the line first.
- False refusals 0: make -j4 34 of 34, three times; 200k pipe switches in one process, 1 of 1; 30 of 30 children spawned from a threaded Python.
- Real bwrap captures beside 2 spinners: examples/08 spine on 303 of 303; 05 core.bst spine off 119 of 119 and spine on 119 of 119; over 0, rc 0.
- SIGALRM from preinit through exit (170 us spin; fork+exec; fork+exit(); vfork+_exit), 60 runs each: rc 6, one END per image, 0 torn, 0 over, status as main's.
  At a 97 us period with an 80 us handler 1 of 60 hit my 5 s limit. That is starvation main has too: at a 1 s limit main 1 and 5 of 25, this hook 7, 4a854d50d 12.
- The guard file: 52 passed in 6.3 s. Not re-run: the other hook tests, seccomp filters, the mutation table.
friction: the lint error would have shown in one `python3 -m ruff check` before the commit; the ruff on PATH here is 0.16.9, not the pin.

Both answered at the next commit: a set literal, and `syscall(SYS_getrusage)` in `cpu_us`.

## Out of Scope

Extrapolating a curve past the loads or host class it was measured on; speed claims at scales never run.

## Acceptance Test

A process spinning on 2 CPUs beside 4 spinners reads runq near half its wall; one sleeping reads blocked near its wall; with the read refused, END carries no field and the reader prints unmeasured; the guard goes red under the Decision's mutation.

## Outcome

**Gap measured** - the same trace without the words, as main's hook writes it, `bga capture report old.log`:
`spin.bst 0.66s CPU over 2.00s wall = 0.33 cores busy`, and nothing says whether it was blocked or starved.

**Close measured** - this container (6.18.44, 4 vCPU). The probe pinned to CPUs 0 and 1 beside 4 spinners, 2 s each;
END's words, then the reader's (`refused` is the test build with `/proc/self/schedstat` at a missing path):

```text
element=spin.bst utime=0.664028 nivcsw=168 run_ns=660816636 runq_ns=1331530608 span_ns=2000146354 life_runq_ns=1343117203
element=sleep.bst utime=0.003720 nivcsw=2 run_ns=116222 runq_ns=0 span_ns=2000181182 life_runq_ns=10126632
element=refused.bst utime=0.670371 nivcsw=168
off_cpu_ns: spin 7799110, sleep 2000064960, refused none
  spin.bst      0.66s CPU over   2.00s wall =  0.33 cores busy
                1.34s waiting for a CPU beside 0.66s CPU, 1 of 1 processes
  refused.bst   0.67s CPU over   2.01s wall =  0.33 cores busy
                wait for a CPU unmeasured
Wait for a CPU: 1.35s beside 0.67s CPU of the same 2 of 3 processes
old.log: Wait for a CPU: unmeasured - the capture's hook predates the measurement, ...
```

runq is 0.67 of the spinner's span, off_cpu 1.00 of the sleeper's. `nm -D --undefined-only` of the hook equals main's.
The guard: 45 passed in 5.6 s at `-n 4`; 8 of 8 runs green beside 8 CPU hogs on the 4 cores (8.5 to 9.6 s).

**Mutation table** (the guard file at `-n 4`, 45 tests, each source restored from its copy):

| mutation | reddened | failed |
|---|---|---|
| schedstat before the clock at START, after it at END, uncompared | the 100 short spinners | 1 |
| num_threads test dropped | texit and live, past the PLT | 3 |
| 10 us test dropped | joined past the PLT, 1 s and 0.5 ms | 2 |
| `g_threaded` dropped at the destructor | joined through the PLT, test build | 2 |
| runq printed for life_runq | the fork child | 1 |
| raw `clock_gettime`; raw `gettid` | the KILL filter, both exits | 2; 2 |
| timens compare dropped | the rewritten TIMENS_PATH | 1 |
| schedstat fields 1 and 2 swapped | spinners, sleeper, fork child | 13 |
| END reads schedstat before getrusage | the four timing clauses | 4 |
| `0 0 0` accepted; separator unchecked | the malformed schedstats | 1; 1 |
| END's errno unsaved | the destructor after the hook's | 1 |
| pid 1 test dropped | pid 1's `exit` | 1 |
| `strcmp` for `strncmp` | every measured run beside a trapping `strcmp` | 16 |
| words dropped from `_join_entry`; `_end_fields` | the joined record; every reader record | 1; 7 |
| dropped from `absorb`; `_LOG_KEYS` | two partial folds; the anonymized log | 1; 1 |
| over-span record kept; 0 for None; runq summed for life | the reader's counts | 1; 1; 4 |

Review fixes (66b89508a, 52 tests), each reddened once:

| mutation | reddened | failed |
|---|---|---|
| the 10 us test over this image only | a thread that execs; a thread joined before an exec | 2 |
| START flushes by getrusage | the program with its own getrusage | 1 |
| START's stat read dropped | the 100 short spinners | 1 |
| the wait and arrival compare dropped | a wait, and an arrival, across the clock | 2 |
| the overflow check dropped | a 24-digit field | 1 |
| `nivcsw` pseudonymized | the anonymized log read back | 1 |

**Independent witness** (the breaker's ptrace reader of every task's schedstat at its exit, CPUs 0,1): `make -j4`
275.2 ms against the element's 271.0; beside 4 spinners 885.0 against 876.3; the rest is `sh` forks that never exec.
A real bwrap capture of `examples/05` measured 119 of 119 processes: 2627.7 ms, 2580.3 by a 2 ms outside sampler.

**Deviations**: `bga/schemas.py` is untouched: it describes `analyze`, which does not carry the wait (UX-2570 does).
The shard fixture and two fold pins were regenerated: only the new keys differ. A 20 us thread made past the PLT is
under the 10 us residue's reach and is asserted at 0.5 ms. Residuals: a handler's `_exit` inside END, libfaketime at 2x,
and a destructor that execs after END, whose two ENDs are both summed, as main's CPU is.

"Separator unchecked" survived the first draft (`12a 3 4` falls to the empty second field); `12:3 4` was added for it.

**Codex, PR 451 (P2)**: the 0.5 ms joined thread gave words in 72 of 100 of its runs (Linux 6.18.64), 0 of 700 here,
idle, loaded or at nice 19. A hook copy whose CPU readings step by 2 ms gave 171 of 300; the threads now spin on their own
RUSAGE_THREAD, and that copy gives 0 of 300. The 10 us gate dropped reddens 4. So where the scheduler clock is coarse
(inferred, that host was not read), the residue is a thread under one tick made past the PLT or before the last exec.
