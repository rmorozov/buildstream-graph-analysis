# UX-3044: a threaded lld link leaves no memory size

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** `UX-3041`'s breaker (round 273) | **Serves:** R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_an_end_closes_only_the_process_it_names.py`, `tests/unit/test_a_refused_waitid_reaps_by_wait4.py`

## Motivation

lld leaves by `_exit` after it made threads. The hook leaves that END to the reaper (`UX-1860`), and `bga-token`'s `src=reap` END has no
rusage. So the largest jobs of a project that links with lld have no peak: `UX-3041` can name no flags for it, and
`peak_memory` counts them as unmeasured. Real `ld.lld` 18 with the real hook (`real.py`, `memory-gate-round-273/layer-2/breaker/`):

```text
ld.lld, threads as it likes     peak 1,616,820 KiB, no row, one open record
ld.lld --threads=1              a row
GNU ld                          a row
```

## Decomposition

surfaces: `tools/jobserver/client/token.c` (`reap`, `trace_end`), the tracer's join of a reaper's END
guards: a threaded child that leaves by `_exit` under `bga-token` has its peak in the report
gap: the reaper reads the exit status and not the rusage beside it
track: judgement

## Decision

```text
Route:     `reap()` makes the `waitid` system call itself: the kernel fills a `struct rusage` there, which glibc's wrapper leaves out. The
           END it writes gains `maxrss_kb=`, the word the hook's own END uses, so the tracer needs no change.
Proof:     the kernel's count, read of a zombie that only this process can reap (`UX-1864`), after its last instruction. The tracer
           takes a reaper's END only for a record still open, so a child's own END wins.
Rejected:  the hook writing the END of a threaded `_exit`: `UX-1860` holds why it cannot say that it is the last thread.
           /proc/<pid>/status of the zombie: its memory is gone, and VmHWM with it.
Files:     tools/jobserver/client/token.c
Class:     product
```

## Required Fix

The reaper's END carries the child's peak: the raw `waitid` system call fills a `struct rusage` with `WNOWAIT`, and `wait4` does where a
filter refuses it. That peak covers the child's own waited children; the row's `end_source` is `reap`. A link outside `bga-token`, in a capture with no
jobserver, is out of its reach: say what covers that, or that nothing does.

## Out of Scope

The hook's own END (`UX-1860` holds why a threaded `_exit` writes none); a job killed by a signal outside `bga-token`.

## Acceptance Test

A threaded child of 700 MiB that leaves by `_exit` under `bga-token` is in the report at that size; one that wrote its own END keeps it (container).

## Outcome (round 288, 2026-12-24) — 🟢 Done

**Premise:** held, for every child of `bga-token` that ends by `_exit` with threads or by a signal.

### The gap and the close, measured

```text
$ python3 run.py                       (memory-gate-round-273/lld/; ld.lld 18 on three 240 MB objects under `bga-token run`)
before   ld.lld -shared -o out b1.o b2.o b3.o   reap   no size                {}
after    ld.lld -shared -o out b1.o b2.o b3.o   reap   1,460,480 KiB          job_sizes: ld.lld, 1 job
GNU time of the same link                              1,460,432 KiB
```

### Mutations verified red and reverted (4)

| mutation | reddened |
|---|---|
| the END without the peak; the call without its rusage | `test_a_threaded_child_that_leaves_by_exit_has_its_peak_from_the_reaper` |
| the same two where a filter refuses `waitid` | `test_a_refused_waitid_returns_the_childs_status` |

**Limits:** the figure is the larger of the child's own peak and that of the children it reaped, so a killed driver reads as its largest child.
A link that no `bga-token` runs still leaves no size: a capture with no jobserver, or lld under clang, which starts the one
beside itself. `UX-3041` takes it at the largest child its parent waited for.
