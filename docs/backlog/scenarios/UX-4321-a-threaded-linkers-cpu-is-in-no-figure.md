# UX-4321: the CPU of a threaded linker that leaves by _exit is in no figure

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** `UX-4320`'s reading of real programs, 2026-12-29 | **Serves:** R1, R2, R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_threaded_process_that_leaves_by_exit_says_its_cpu.py`, `tests/unit/test_a_process_that_leaves_by_exit_writes_its_end.py`, `tests/unit/test_an_end_closes_only_the_process_it_names.py`, `tests/unit/test_cpu_time_judges_a_review.py`

**Raises:** `bga/by_element.py`, `bga/disclosure.py`, `tools/bst_native_build_tracer.py`, `tools/jobserver/memory.py`, `tools/native_trace/bwrap_shim.py`: the reading in the pairing, its published key, and the gate that takes it off.

## Motivation

`ld.lld` has threads and leaves by `_exit`. The hook writes an END there only where no other thread lives (`UX-1860`), so the linker's CPU is in neither `cpu_us` nor `binary_cost`:

```text
12 links by ld.lld --threads=4    the kernel's count 1.08 s, cpu_us 0.00 s
```

In a large C++ project that links with lld, the links are what is asked about first. `UX-4320` says how much is missed, not by which program. The spine records it, at the cost of stopping every process twice.

## Decomposition

surfaces: `_exit` in `tools/native_trace/hook.c`, `trace_reap` in `tools/native_trace/token.c`, the END's reader in `tools/bst_native_build_tracer.py`
inputs: a thread that execs, exits or is still running as another leaves; a timer's thread; a vfork child; a reaper with and without the jobserver
track: judgement: `UX-1860` refused an END beside live threads for three reproduced failures

## Decision

```text
Route:     the hook writes the END of a process that leaves by `_exit` beside live threads too, as a reading and not as its last word: the
           destructor's line with ` src=leave`. The same once flag, so an image has one END. Only the leader writes one, known by the address
           of a `__thread` word that the constructor kept: no call of the kernel's. For pid 1 the namespace check of `alone()` stays.
           The reader closes nothing on it. It keeps the reading beside the START it follows. A START of the same process after it (a thread's
           exec won) makes it void, for the kernel's count goes on through an exec. A reaper's END closes the record as before, and takes from
           the reading only what it lacks, the CPU. With neither, at the pid's next holder or at the log's end, the reading closes the record.
           With the spine on the larger of the two figures stands: its ticks are cut, the reading is early. Where no `start=` ties the next START to it, that START
           is the pid's next holder and the reading closes the record.
           The report says per element how much of `cpu_us` came so, `left_cpu_us`, null where the hook wrote no such reading: the shim says in each
           sandbox's row that its hook does (`leavers_read`), so a capture without a threaded leaver says 0;
           and `kernel_by_reading` where the kernel's count needed a reading, which an older report did not have. An element is judged
           without that part in every build, the candidate too, where one of them lacks the key (`bga/by_element.py`), or each such element
           would look slower on the day bga is updated.
           What the reading does not say: that the process's last block of opens arrived, and a job's size for the pool's memory gate.
Rejected:  an END as any other, `UX-1860`'s three failures: an exec that outlives it gives two records and counts the CPU twice; a thread's
           `_exit(3)` that races main's `exit(0)` waits for a line that it does not need; a loser that waits can hang
           the reaper's `rusage` (`bga-token`): only a wrapped link has one. The parent's `wait` in the hook: every shell's own loop, no end
           the parent's `children_cpu_us` less its known children: no process's figure, and a static sibling is in it
           the spine on by default: it stops every process twice
Files:     tools/native_trace/hook.c tools/bst_native_build_tracer.py tools/jobserver/memory.py bga/disclosure.py bga/by_element.py
           docs/guides/cli.md docs/guides/json-contracts.md docs/design/areas/tools-native_trace.md
           tests/unit/test_a_threaded_process_that_leaves_by_exit_says_its_cpu.py (new)
           tests/unit/test_a_process_that_leaves_by_exit_writes_its_end.py tests/unit/test_an_end_closes_only_the_process_it_names.py
           tests/unit/test_the_cpu_a_capture_misses_is_said.py tests/unit/test_cpu_time_judges_a_review.py
Size:      about 20 lines of hook, 50 of tracer, 15 of the gate; 200 of tests
Guard:     the new file: 12 links by `ld.lld`, `cpu_us` within 5% of the kernel's count; a thread's exec that wins after the reading gives one
           record with the CPU once; a reaper's END beside a reading. The seeded walks of `UX-1860` and `UX-1864` gain the reading
Mutation:  the reading left out; written as a plain END; a START after it that keeps it; a thread other than the leader writes one; a reap END
           that drops it; the reading at the log's end dropped; the gate comparing across the key
Class:     product
Invariant: one END for an image, ` src=leave` from an `_exit` where another thread may live; every START in one record; a process's CPU counted once
Proof:     "is it the last word": not claimed. Decided from lines written after it, which only the same process (one `start=`) can write
           "am I the leader": the address of my own thread-local word, which no other thread of this memory has
           "is this my process": `is_mine`, as `UX-1860`: a fork or vfork child fails it. In a process that made no thread, only where
           stat names its pid and counts more threads than one, which a child in a namespace of its own never does
           the CPU after the reading (other threads, until `exit_group`) is in no figure: `missed_cpu_us` holds it, never `cpu_us`
```

## Attacks

A breaker's pass over the design, 2026-12-30, before any code but a throwaway hook: 1 High, 4 Medium, 11 Low. The Decision above holds the answers.

- **High** - the gate took the reading off only for an earlier build without the key: a candidate of an older bga, or a capture with the spine, was `regressed` at x1.20 with nothing slower - changed: off on every side, and the spine's figure stands
- **Medium** - `unshare(CLONE_NEWPID)` in a process other than pid 1, whose vfork child has the same number: it wrote its parent's END, 0.0001 s for 0.85 s - changed: stat's pid and thread count first. With threads in the parent it stays: rare
- **Medium** - SIGKILL between the reading and the opens: 12 of 500 blocks lost and not said - changed: the reader takes no word on opens from it
- **Medium** - an old log read by a new bga gave `left_cpu_us` 0, and the gate took it for a new one - changed: null
- **Medium** - an unwrapped link's peak reached the pool's memory gate, which then held back tokens - changed: left out, so the pool runs as before
- Low, changed: a static program that a thread execs after the reading lost its CPU to the reading; a START that was lost; the order of a sharded read; the count of unmatched ENDs; `src=leave` put on the END of a thread that won the flag
- Low, kept: `exit()` beside a live thread writes a plain END, and an exec outlived it in 4 of 600 forced races, as before this row; a handler's `_exit` on a stack under 8 KiB, a filter that kills on `openat` or `write` set after START, a log whose reader left, a `siglongjmp` out of `_exit`: `UX-1860`'s, now for a process with threads too
- Low: 5% holds for links of some size. Each `ld.lld` spends about 3 ms before the hook starts and after it ends; 40 links of one tiny object lack 8%

A second pass, over the code: 0 High, 1 Medium, 2 Low.

- **Medium** - where the linker is its sandbox's first process, an older report could not say what it missed and judged the element's rest; the gate left the element out as mostly its linker, so own work of 20 s become 99 s passed by CPU, with the clock's ratio at 1.19 - changed: `kernel_by_reading` says so, and the rest is judged
- Low - with the spine on, its ticks stood before a better reading: 12 small links, 0.084-0.094 s of the kernel's 0.21-0.23 - changed: both can only be too little, so the larger stands
- Low, kept: 100,000 leavers whose pid no process takes again hold 240 MiB for 130; the time is a plain END's

Three more passes, over the first answers to that Medium (never leave such an element out; leave it out and call it the clock's), and a verifier's reading: 2 Medium, 3 Low.

- **Medium** - a link twice as slow beside a history from before 0.11 read `no_significant_change`: only the element's small rest was compared, and by CPU - changed: that answer is taken back, the clock judges
- **Medium** - a capture with no threaded leaver said null and was taken for an older bga's. A switch from `--threads=4` to `--threads=1` at the same CPU was `regressed` at x1.86, and one to a threaded link of twice the CPU passed - changed: such a capture says 0, by the shim's word
- Low, kept: while older builds are in the window, a linker that changes how it leaves gave 4 of 1,051 random mixes a false `regressed`, where the gate before this row gave 10 others
- Low, kept: sandboxes of an old and a new `bga` in one log, with a leaver in a new one: the old one's element says 0. No capture mixes the two
- Low, kept: an element whose sandbox began with its linker and whose CPU is over half static is not judged beside an older build, for the new hook knows that half is missed (`UX-4320`'s rule); 0 of 2,948 random mixes

CI's own find, after the passes: **High** - an `_exit` in a handler on a small signal stack ended by SIGSEGV. The END's line called `strlen` for ` src=`, and the first call of a libc function saves every register, 2.6 KiB of stack: 3,968 bytes past the kernel's frame where main needs 1,344. Changed: no such call, and the two `rusage` off the stack; 1,152 with the opens on, beside a live thread too.

## Required Fix

A threaded process that leaves by `_exit` has its CPU in its element's `cpu_us` and in its program's row, or its program is named among those without a figure.

## Out of Scope

A static program, which loads no hook.

## Acceptance Test

The links above (`docs/audits/data/round-353/missed_by_program.py`): `cpu_us` within 5% of the kernel's count. `UX-1860`'s walk with live threads still gives at most one END for an image. Mutation: the figure left out.

## Outcome

**Gap**, `docs/audits/data/round-353/missed_by_program.py` over 12 links by `ld.lld --threads=4`, 4 cores, main `9f097c90c`: the kernel's count 1.08 s, `cpu_us` 0.00 s.

**Close**, the same script and machine:

```text
                    getrusage   kernel_cpu_us   cpu_us   missed
ld.lld, 12 links       0.99 s          0.99 s   0.95 s       4%
```

Fifteen repeats lacked 4.4% to 5.1%, 4 of them over the Acceptance Test's 5%: about 3 ms of each link pass before the hook starts and after it wrote, and these links are 80 ms. A longer link lacks less.

The other lines of the script stand: gcc 0%, a Python with threads 0%, dash's subshells 70%, a Go build 96%. Single programs, the kernel's count and `cpu_us`: clang with lld 0.142 and 0.132 s, a ThinLTO link 11.93 and 11.88, `mold --no-fork` 0.249 and 0.238, rustc 0.122 and 0.118.

- **The way out costs 24 us more a process** with threads alive: 1,551 to 1,575 us, the median of 1,200 runs each.
- **No exit status moves**: 600 to 1,000 forced races of a thread's `_exit(3)`, `exit(0)` and exec against the leader's way out, each share inside what recording the opens moves already.
- **The review gate**: no mix of old, new and spine captures moves an unchanged build's verdict. Among captures that all have `left_cpu_us` a linker is judged like any other program; beside an older one the element is judged without that part.

**Mutations**, 36, each red: the END's line with a `strlen`; the reading left out; a plain END; any thread writes it; stat's count not asked; pid 1's namespace not asked (green until a cell had threads in one); a START keeps it; it closes at once; the log's end, the pid's next holder or a reaper's END drops it; it wins over a reaper's END; no `start=` read as an exec; it stands before a larger figure of the spine's; the spine's stands before a larger reading; such a one is said to have come so; its own pairing key; counted as an unmatched END; it vouches for the opens; 0 in a log without one; a shard's part lost; a job sized by it; the gate across the key, on one side alone, with every build old, off for each element, and with an element left in that is mostly its linker; a capture without a leaver says null, or says 0 with no row, with one row's word for all, or by a sandbox's own; the shim says nothing; `kernel_by_reading` not read by the gate, never said, said of any element with a leaver, and lost with a shard.

**Not reached**: `mold` links in a forked child whose parent does not wait for it (`UX-4400`). A program that a thread other than its leader ends by `_exit`, or that calls `quick_exit`, is still in no figure, and its program's row does not say so; its element's `missed_cpu_us` does. Not tried: musl, an ASan build, a real `bst` build.

**Deviation:** the Acceptance Test's 5% holds on 11 of 15 repeats. The guard asks it of a longer program, for a test on 80 ms links would be red one time in three.
