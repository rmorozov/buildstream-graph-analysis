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
- the outside review of `85d69247f`: in a log without `inv=`, a later sandbox with a static first process was skipped and the whole read as known - failed, changed: null for every such log
- 1,485 random trees with orphans, double forks, subreapers, threaded `_exit`, SIGKILL, static and dynamic exec chains: never above the kernel's own count - held
- a background process still alive at the end: null, for the first one leaves no figure - held

## Required Fix

Each element says how much CPU its capture missed, or that this is not known, and the share is read on real builds and on the programs that the hook cannot see.

## Out of Scope

Recording that CPU by process: with `--trace-spine=on` a static program is recorded, and a threaded one that leaves by `_exit` is `UX-4321`. What the gate does with the figure (`UX-4221`).

## Acceptance Test

Four real programs, one of them static and one with threads that leaves by `_exit`: the published whole beside the kernel's own count of the same run. Mutations: the ones named above.

## Outcome (round 353, 2026-12-29)

The gap: no figure. The close, on real programs with this tree's hook, beside `getrusage` read from outside. The script makes its own inputs (gcc 13.3.0, Go 1.27.5, LLD 18.1.3, 4 cores):

```text
$ cd "$(mktemp -d)" && PYTHONPATH=$TREE python3 $TREE/docs/audits/data/round-353/missed_by_program.py
gcc -O2 -c big.c -o a.  getrusage  15.47  kernel  15.47  cpu  15.45  missed   0%
python3 -c "import thr  getrusage   0.91  kernel   0.91  cpu   0.91  missed   0%
i=0; while [ $i -lt 30  getrusage   1.24  kernel   1.24  cpu   0.37  missed  70%
cd go; GOCACHE=$PWD/ca  getrusage  36.46  kernel  36.46  cpu   1.38  missed  96%
for i in 1 2 3 4 5 6 7  getrusage   1.08  kernel   1.08  cpu   0.00  missed 100%
```

The third is 3,000 subshells of dash, the last 12 links by `ld.lld --threads=4`.

**On real builds it is about 2%.** The `native-report.json` of four published freedesktop-sdk captures of one commit, on the branches `captures/fdsdk/953683fb-incremental-b4j4-<run>`; the last has the spine:

```text
$ PYTHONPATH=. python3 docs/audits/data/round-353/missed_on_captures.py <run>/native-report.json ...
32064333551 11 of 11 known: all known 1.9%, cmake-stage1.bst 0.5%, openssl.bst 5.6%, bison.bst 30.7%
32177690506 11 of 11 known: all known 2.1%, cmake-stage1.bst 0.6%, openssl.bst 6.0%, bison.bst 32.1%
32615919649 11 of 11 known: all known 1.9%, cmake-stage1.bst 0.5%, openssl.bst 5.7%, bison.bst 31.1%
32223468993 11 of 11 known: all known 1.5%, cmake-stage1.bst 0.3%, openssl.bst 2.2%, bison.bst 31.9%
```

One element's share moves by about a point or less between builds, so it barely moves a ratio of two builds.

**With this tree's hook it is the same**: run 52645535559 of `real-project-capture.yml` on this branch, a newer freedesktop-sdk, 23 elements and 120,254 processes, each element known:

```text
$ PYTHONPATH=. python3 docs/audits/data/round-353/missed_on_captures.py 52645535559/native-report.json
52645535559 23 of 23 known: all known 2.0%, cmake-stage1.bst 0.9%, openssl.bst 6.8%, bison.bst 25.7%
```

These are the report's own keys. bison misses less than in August, for `UX-1860` now records a dash that leaves.

**What it means for `UX-4221`.** In C and C++ builds with GNU ld, `cpu_us` holds. An element that builds Go or links with threaded lld can slow down and `cpu_us` will not show it. `missed_cpu_us` beside `kernel_cpu_us` tells those elements.

**Mutations**, 13, each red: a log that names no sandbox known; a process that the spine knows by another pid counted; an unseen first process known; a namespace inside counted; pid 1's own children counted beside it; only pid 1's children are first; one first ppid for all sandboxes of an element; every process counted; its own CPU left out; a killed first process read as zero; a negative difference said; a shard's sum lost; the text's bound at a fifth.

**Deviation:** none.
