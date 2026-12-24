# UX-3043: a small command is recorded at its parent's peak memory

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** `UX-3041`'s breaker (round 273) | **Serves:** R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_small_command_is_recorded_at_its_own_peak.py`, `tests/unit/test_a_comparison_says_peaks_were_recorded_two_ways.py`

## Motivation

The hook reports `ru_maxrss`, which survives exec: a command that a large process started reads at least that process's size at the
fork. `UX-3041` counts each such command as a large job and gives fewer jobs. A small child of a 700 MiB parent (`inh.py`,
`memory-gate-round-273/layer-2/architect/`) and a 10 GiB driver with twelve small children, 118 GiB / 32 (`w.py`):

```text
child of a 700 MiB parent     ru_maxrss 709 to 714 MiB, VmHWM 13 MiB
the driver's build            231 jobs done at the advised flags, 713 at the default, which never had under 95 GiB free
```

## Decision

Route:     where `ru_maxrss` is past 512 MiB, END reports `VmHWM` of `/proc/thread-self/status`, the peak of the memory the program itself has; `ru_maxrss` where that is unread or no less
Rejected:  a baseline read at START, to ask only where the figure never moved: one more call in every process to save one in a large one's
Rejected:  `/proc/self/status`: a leader that left by `pthread_exit` has no memory, and `clang` runs its compile in a thread
Rejected:  no floor: a read at every END for sizes no advice counts
Files:     tools/native_trace/hook.c, tests/unit/test_a_small_command_is_recorded_at_its_own_peak.py
Size:      about 35 lines
Guard:     a small child of a 600 MiB parent, by fork and by posix_spawn, with threads and with a leader gone; a job that held 600 MiB
Mutation:  the floor raised past the parent; `self` for `thread-self`; `VmRSS` for `VmHWM`
Class:     product
Invariant: the hook makes no call the doctor does not name, and records no size below what the process's own memory held
Proof:     "is this peak mine": `VmHWM` belongs to the memory, which an exec replaces; only the program itself can lower it (`clear_refs`)
Residual:  what a process held before its last exec is no longer in its END; `cmaxrss_kb`, and the size `bga-token` gives for a command that wrote no END, are the kernel's and still hold an inherited figure

## Attacks

Breaker design pass (opus, 2026-12-24) on a prototype, with both other rows of the round, **new Highs: 1**. None here; "A:" is the answer.

1. Low · capacity · new · `Groups:` is ahead of `VmHWM:` in the file: past some 800 supplementary groups the 8 KiB do not reach it and the parent's figure stands. A: as main says; accepted.

## Decomposition

surfaces: `tools/native_trace/hook.c` (`format_rusage`)
guards: a small child of a 700 MiB parent reports under 512 MiB
gap: `spine.c` reads `VmHWM`, the hook does not
track: bounded

## Required Fix

Where `ru_maxrss` is past 512 MiB the hook reads `VmHWM` from `/proc/self/status` and reports that, or `ru_maxrss` where it cannot.
Below it nothing is read, so a build of small commands pays nothing.

## Out of Scope

Peaks under 512 MiB; the spine.

## Acceptance Test

A small child of a 700 MiB parent is captured under 512 MiB, and a job that itself holds 700 MiB at that size (container).

## Outcome

**The gap, measured.** Main's hook at `c46febe79` (Ubuntu 24.04, glibc 2.39): a parent that holds 700 MiB starts a small Python by `fork` and by
`posix_spawn`. **The close**, the same two children under this hook; the parent keeps its own:

```text
                 main        this
fork             731040 KiB  13812 KiB
posix_spawn      726252 KiB  13792 KiB
the parent       731404 KiB  731404 KiB
```

A process under 512 MiB makes no new call. Past it, one read of `/proc/thread-self/status` per END.

A capture's stamp says `command_peaks: own`; `bga compare` with one side lacking it says beside its memory figure that part of the difference may be the recording.

### Mutations verified red and reverted (11)

| mutation | failed |
|---|---|
| the floor at 812 MiB; at 300 MiB | 9; 1 |
| `/proc/self/status` for `/proc/thread-self/status` | 2 |
| `VmRSS` for `VmHWM`; `VmPeak` | 1; 2 |
| 0 where the file is unread | 1 |
| the file not asked at all | 8 |
| `peak_note` answers nothing; the stamp omits its word; the text leaves it out | 4; 4; 1 |
| the export policy does not name the stamp's word | 2 |

### Deviation from the Required Fix

`/proc/thread-self/status` for `/proc/self/status`: a leader that has left reads no memory under the second.
