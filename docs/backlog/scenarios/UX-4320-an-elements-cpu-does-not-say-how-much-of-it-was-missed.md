# UX-4320: an element's CPU does not say how much of it was missed

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the batch of 2026-12-29, for the review gate that is to judge by CPU time (`UX-4221`) | **Serves:** R2, R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_the_cpu_a_capture_misses_is_said.py`

**Raises:** `bga/disclosure.py`, `tools/bst_native_build_tracer.py`: two published keys, their sum in the CPU fold and their line in the text.

## Motivation

`cpu_time.per_element` adds up the CPU of the processes that said theirs. A static program loads no hook, a threaded one that leaves by `_exit` says nothing, and neither does a shell's own fork. The report counts processes without a figure, but not their CPU, and
a static program is not even counted. `UX-4221` is to fail a review's job by `cpu_us`, so what that figure lacks has to be known.

## Decomposition

surfaces: `_CpuTime`, `_format_cpu_time`, `load_records` in `tools/bst_native_build_tracer.py`; `bga/disclosure.py`
inputs: a static child; a first process that was killed; several sandboxes of one element; the spine's records; a daemon that nobody waits for; a log read in shards; an older hook's log
track: judgement: which figure is the whole

## Decision

```text
Route:     the kernel adds the CPU of a process that was waited for to its parent's children, so a sandbox's first process holds, in its
           own and its children's rusage, all of it, recorded or not. The hook writes both already. Published for each element:
           `kernel_cpu_us`, that sum over its sandboxes, and `missed_cpu_us`, what `cpu_us` lacks of it. The text says it from 10%
Rejected:  `cpu_us` corrected by it: the missed part has no process, and older builds would no longer compare
           an estimate from the count of unmeasured processes: a static program is not among them
           the cgroup's `cpu.stat`: a sandbox has no cgroup of its own
Files:     tools/bst_native_build_tracer.py
           bga/disclosure.py
           tests/unit/test_the_cpu_a_capture_misses_is_said.py (new)
Size:      about 50 lines, 130 of tests
Guard:     the new file: written records for each input, and four real programs whose CPU the test reads from the kernel itself
Mutation:  every process counted as first; only pid 1's; its own CPU left out; a killed one read as zero; a shard's sum lost; an unseen first one known; a namespace inside counted
Class:     product
Invariant: `kernel_cpu_us` is never above what the kernel charged the element, and is null where that is not known
Proof:     which process is first: a sandbox's records are in one shard, by start. The first has pid 1 or none for a parent, and pid 1 takes
           orphans, so each child of pid 1 counts. Any other parent, without the spine, says that the first was not seen: null
           a pid namespace inside the sandbox has its own pid 1, already in the first one's children: null
           a process nobody waited for is in `cpu_us` alone, so the missed part is a lower bound and never under 0
```

## Attacks

A breaker's two passes over the code, 2026-12-30, with the real hook and spine: no High.

- a static first process, spine off: the figure covered its hooked children only and said 0 missed, with 45% missing - failed, changed: null
- `unshare -p -f ./burn` in an element: its CPU counted twice, 0.61 s for 0.31 s - failed, changed: null
- a nested `bwrap`, whose own pid 1 has no hook: counted twice with the spine - failed, changed: null; without the spine and with a static command there - failed, kept: rare
- a static first process that leaves a hooked one behind before it runs any other: half missing, 0 said - failed, kept: rarer still
- a log without `inv=` and a static first process: a second sandbox's children counted twice - failed, changed by the first
- 1,485 random trees with orphans, double forks, subreapers, threaded `_exit`, SIGKILL, static and dynamic exec chains: never above the kernel's own count - held
- a background process still alive at the end: null, for the first one leaves no figure - held

## Required Fix

Each element says how much CPU its capture missed, or that this is not known, and the share is read on real builds and on the programs that the hook cannot see.

## Out of Scope

Recording that CPU by process: with `--trace-spine=on` a static program is recorded, and a threaded one that leaves by `_exit` is `UX-4321`. What the gate does with the figure (`UX-4221`).

## Acceptance Test

Four real programs, one of them static and one with threads that leaves by `_exit`: the published whole beside the kernel's own count of the same run. Mutations: the ones named above.

## Outcome (round 353, 2026-12-29)

The gap: no figure. The close, on real programs with this tree's hook, beside `getrusage` read from outside:

| | the kernel's count | `kernel_cpu_us` | `cpu_us` | missed |
|---|---|---|---|---|
| `gcc -O2 -c`, three times | 31.98 s | 31.98 s | 31.97 s | 0% |
| Python, 4 threads | 0.82 s | 0.82 s | 0.82 s | 0% |
| dash, 3,000 subshells | 0.90 s | 0.90 s | 0.26 s | 71% |
| `go build` | 27.34 s | 27.34 s | 1.00 s | 96% |
| `ld.lld`, 4 threads | 0.80 s | 0.80 s | 0.03 s | 96% |

**On real builds it is about 2%.** From the published freedesktop-sdk captures of one commit, by the same sum over their reports:

| run | spine | all elements | bison | openssl | cmake-stage1 |
|---|---|---|---|---|---|
| 32064333551, 32177690506, 32615919649 | off | 1.9%, 2.1%, 1.9% | 30.7 to 32.1% | 5.6 to 6.0% | 0.3 to 0.6% |
| 32223468993 | on | 1.5% | 30.7 to 32.1% | 2.2% | 0.3 to 0.6% |

One element's share moves by about a point or less between builds, so it barely moves a ratio of two builds. These hooks are older than `UX-1860`, which records a dash that leaves, so the share should be lower today.

**What it means for `UX-4221`.** In C and C++ builds with GNU ld, `cpu_us` holds. An element that builds Go or links with threaded lld can slow down and `cpu_us` will not show it. `missed_cpu_us` beside `kernel_cpu_us` tells those elements.

**Mutations**, 12, each red: a process that the spine knows by another pid counted; an unseen first process known; a namespace inside counted; pid 1's own children counted beside it; only pid 1's children are first; one first ppid for all sandboxes of an element; every process counted; its own CPU left out; a killed first process read as zero; a negative difference said; a shard's sum lost; the text's bound at a fifth.

**Deviation:** none.
