# UX-3041: no advice says what memory a slot needs, or how many links fit at once

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** UX-2667 | **Found by:** the owner (round 273) | **Serves:** R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_capture_says_what_memory_a_slot_needs.py`

## Motivation

`UX-2667` takes a slot at 4 GiB at most, for every project. The user can move that with `--jobserver-slot-memory`, and nothing
says to what. The owner asked for the second layer on 2026-12-23: tuned on historical data. A capture holds it already, each
command with its peak, and only a script outside the tree reads them (`memory-gate-round-273/observe/`):

```text
$ python3 observe.py --trace graph300-b2-partial.trace.log.gz      (project drive, memory-limit-round-249/)
tools: 3916 jobs of listed tools; 0 above 512 MiB
  cc1plus              134 jobs, median   0.25, 99%   0.25, largest   0.25 GiB
  ld                   454 jobs, median   0.01, 99%   0.02, largest   0.03 GiB
```

## Decomposition

surfaces: `tools/bst_native_build_tracer.py` (the capture's report), `bga/findings.py` (the advice line)
guards: a trace of small compiles and a few large links gives a size that holds the compiles and a link limit that holds the links
gap: the peaks are in the trace, and the only reader of them is a script outside the tree
track: judgement

## Decision

```text
Route:     Plane 2's fold counts the jobs past 512 MiB by size and binary. The reading is the largest J for which the J largest jobs
           fit together in M bytes, so any J of that build's jobs do. It is the pool's ceiling, `--jobserver J`: the memory gate cannot
           hold a pool to it before the largest job L was seen. Beside it `--jobserver-slot-memory (M - L) / J`, at which the gate, once it saw
           L, keeps the pool at J (`UX-2667`'s sum). Both are named for the patched pool only.
           M is what the pool found free as the build began, under its cgroup, or the declared budget where that is less; a 32nd of it
           is left to BuildStream's own processes, an assumed figure: no host here runs a wide patched build.
           No flags from an incremental or unfinished build, nor where the size of some process is unknown.
           A process that left no size (killed, or a threaded `_exit`: lld) is taken at the most that any child its nearest sized ancestor
           waited for held: `ru_maxrss` of RUSAGE_CHILDREN, which the hook's END has. Unknown is one with no such ancestor.
           The finding says that the ceiling holds in every phase, and J if the project ran its largest binary's jobs one at a time.
Proof:     J reads the jobs' sizes alone. A job's size is its own, whatever the pool, the builders or `make -j` were; a project change alters it.
           The bound is the kernel's own maximum over the children waited for, so it is never under an unsized child's peak.
Rejected:  How many larger jobs ran at once (this row's first three forms, ## Attacks

Six breaker passes and one of the architect's, each with a new High, the first four on three forms that counted how many larger jobs the recording
ran at once: k by the clock (`6d85ab96f`), k while it was a quarter of the slots (`823ad024c`), k past a quarter as all of them (`64a153acd`). The last three were on the sizes alone (`d46076377`, `2c1fe8125`, `b0bdca563`).
The real `PoolController` on a scripted host; "default" is no flag. The drivers are in `memory-gate-round-273/layer-2/` on the project drive.

| # | input | that form | now |
|---|---|---|---|
| 1.1 High | two 25 GiB links that never met in the recording, then meet beside 3 GiB compiles, 118 / 32 | OOM; the default lives | lives |
| 1.2 High | 3.5 GiB compiles first, then one 30 GiB link, 118 / 32 | OOM, like the default | lives |
| 1.3 High | the largest link was killed or the build stopped, so its size is missing | a size below the default | no flags |
| 2.1 High | the ceiling without `--bst-patch`: 3.5 GiB compiles, 16 builders, 118 / 32 | 41 jobs at `--jobserver 26`, OOM | for the patched pool only |
| A High | recorded at 4 or 8 of 16 slots | OOM in 3 of 165 builds | not read |
| 3.1 High | a giant job ends in a live element, the gate narrows the recording, then 16 links (`sw.py`, 40 builds) | 16 killed, the default 0 | 0 |
| 3.2 High | recorded with no pool, `make -j8` on 32 cores (`sws.py`, 40 builds) | 8 killed, the default 0 | 0 |
| 3.3 Medium | recorded with 2 builders, then 16 (`lo2.py b`) | OOM, 3 of 3 | lives |
| 2.3 Medium | nine 6 GiB links once, then small jobs, 118 / 32 | 422 jobs done, the default 714 | every slot |
| 3.4 Medium | a CPU quota: the advice was the host's cores | 32 of a pool of 4 | the CPUs the build may use |
| Low | the cgroup and what it holds, a budget, a first sample with no reading; a job past the memory; a ceiling that is no number | wrong or a traceback | read; none |

| 4.1 High | 20 `ld.lld` links of 5 GiB with no size beside one sized 16 GiB link, a quiet spell, 118 / 32 (`c4.py lld`) | OOM; the default lives | counted, each at the largest child its parent waited for |
| 5.1 High | the same with one `ld.lld --version`, which has a size; clang starting lld beside the wrapper (`un.py`, `wr.py`) | sizes missing, flags named | three links at 1.56 GiB |
| 5.2 Medium | `yes \| head -1`, a killed `sleep`, a cgo program | no flags | counted under their parent's bound: not a job |
| 6.1 High | a wrapped link's shell, which became `bga-token`, counted at the link's size (`s7.py wr`, `s8.py`) | J halved: 32 to 17 | no job |
| 4.3 Medium | 1 GiB taken by the build's own processes after the reading, 58 / 32 (`c4.py fixed`) | OOM, 2 of 3 | lives, 2.7 GiB free |
| 4.4 Low | the compiler offered one at a time | 501 jobs | said only of a binary with no more jobs than slots |

4.2 (Medium) stays: J counts processes, so a slot whose command holds 2.1 GiB beside its own child of 2.1 GiB counts once if both
do not fall among the largest. No real tool was found that does it: a rustc that peaked at 2.80 GiB held 0.41 as its linker started.
A static binary without the spine leaves no record; the finding says "the jobs the capture saw".
Also missed: a large child forked without an exec (a python `multiprocessing` pool, by its documents mold), and a child that its parent
never waited for (a gradle daemon at the sandbox's end). Counted too high: each unsized tool that a make with a large job starts directly.
1.5 (Medium, older) is `UX-3043`: a small child of a large parent reads the parent's peak. It gives fewer jobs, never more.

## Out of Scope

Applying it (`UX-3042`). A list of the next build's jobs: it is right only for a cold rebuild of the same commit (`UX-2667`).

## Outcome (round 288, 2026-12-24) — 🟢 Done

**Premise:** held. The finding is `slot-memory`. No committed capture reaches it: their largest jobs fit in every slot.

### The gap and the close, measured

```text
$ bash recs.sh                         (rec.py, 3 seeds; small jobs done in the window)
recorded sizes, host                                 flags          default, seed 0         with the flags, seed 0; 24 of 24 live
5 GiB, 30 beside 3.5, 118 / 32                       24, 3.5        OOM, 3 of 3             lives, 259, 7.9 GiB free at least
three of 20 GiB beside 3.9, 118 / 32                 16, 5.8        OOM, 3 of 3             lives, 112
three of 25 GiB beside 3, 118 / 32                   16, 5.5        lives, 234              lives, 156
compiles of 3.5, then a 30 GiB link, 118 / 32        25, 3.3        OOM, 3 of 3             lives, 291, 5.3 GiB free at least
a 30 GiB link's element ended, then another          17, 4.9        OOM, 3 of 3             lives, 209
5 GiB, 30 beside 3.5, 64 / 32                        9, 3.5         OOM, 3 of 3             lives, 89
one 16 GiB link, compiles of 0.8, 118 / 32           32, 3.0        lives, 277              lives, 357
compiles of 2.8, 28 / 16                             9, 2.6         lives, 89               lives, 100
$ python3 sim2.py 1000 1200 480; python3 sum.py      (random whole builds, recorded, then run in another order; time is to the default's)
197 builds with a job past M / slots: killed 49 at the default, 0 with the flags. Of the 148 the default finishes: time median 1.40, mean 1.68
```

The width it costs is the third row's, and the median above; counting the jobs that met cost 1.27 there, and the reserve 0.07. It is for a build that memory
kills at the default, or that must not be killed; one that finishes needs no flag, and the finding says what it costs.

### Mutations verified red and reverted (84)

| mutation | reddened |
|---|---|
| more jobs of a size than there are, or than fit; what they hold not taken off; a smaller job after one that did not fit | `test_any_of_the_jobs_fit_and_one_more_may_not` and 2 more |
| no unlisted jobs; a job of all the memory; advice where the default leaves every slot, or none at every slot; a ceiling that is no number | `test_how_many_jobs_fit` |
| the slot size M / J; no reserve | `test_the_advised_flags_leave_a_pool_the_recorded_jobs_fit` |
| a size rounded down; no floor; smallest first; one job a row; shards not joined, in the fold or in the report; the record not read | `test_shards_give_the_rows_of_one_fold`, `test_the_report_carries_the_sizes_from_every_shard` and 2 more |
| the headroom, the memory in use, a later sample, the cgroup limit or the budget unread | `test_the_memory_is_what_the_build_had` |
| a free memory of 0 read as missing, at each of the four steps that pick the memory | `test_no_free_memory_is_a_reading_and_gives_no_advice` |
| the pool or the usable CPUs unread; the header without them | `test_the_slots_are_the_pool_or_the_cpus_the_build_may_use`; `test_the_header_says_what_the_pool_gets` |
| the slot size rounded up; no `--bst-patch`; no word on the cost; one at a time always or never; its jobs or L counted twice | `test_the_finding_names_the_flags_and_what_they_cost` |
| an unsized process passed over, in a shard or the report; the wrapper's helper counted, or not climbed past; its ancestor's figure unread, not climbed to, of another sandbox, or a reaper's; one with no ancestor taken as small, or all as unknown; a bound shown as a size | `test_a_process_without_a_size_is_taken_at_what_its_ancestor_saw` |
| a used pid read without its end, its start, the order of its lives or a second one alive; a killed exec chain read as two, or an ended use as one of it; the ancestor's end or an unread figure passed over; the climb at the child's start; its memory; a place not shifted in a merge; an open end closed; a cycle followed | `test_a_process_without_a_size_is_taken_at_what_its_ancestor_saw` |
| "known" left out of the title or the detail, or always in it | `test_a_process_of_unknown_size_gives_no_flags`, `test_the_finding_names_the_flags_and_what_they_cost` |
| the unknown ones not passed on, or not said; a bound not said to be one | `test_a_process_of_unknown_size_gives_no_flags`; `test_a_bound_is_said_to_be_one` |
| one at a time offered for a common binary | `test_a_common_binary_is_not_offered_one_at_a_time` |
| an incremental, unknown or unfinished build names flags | `test_a_build_that_ran_only_some_jobs_gives_no_flags` |

**Deviation:** one build, not several, and a ceiling beside the size: the size alone does nothing before the largest job. Overlaps are not
read, against the Required Fix: they are the recording's own. How many larger jobs to keep to is said for one at a time, which is the
project's to do, since the pool cannot tell a link from a compile.

**Codex on PR 507 (`a4fca084e`), two P2, both held:** a pid used again in one sandbox lent an unsized link the children of a process that had
ended, so flags were named. With a size unknown, title and detail spoke for every job; they now say "known". Two more breaker passes read
the answer: no High, three Mediums and a Low, fixed, and a Low left. A job is now sized only by the one process of its parent's pid alive as it began, itself
or through unsized ones, and only by one that had not ended by then; two alive at once are of two pid namespaces, and the size is unknown.
**Limit:** a process that left no END is alive for ever, so once its pid is used again the next holder's unsized children are unknown and no
flags are named; a sandbox has to use up its pids for that (32,768; the largest of graph300 has 203 records).

**Codex on `fc7a748f2`, one P2, held:** a cgroup with no memory left reads 0, which was taken as missing, so the host's free memory gave flags.
A 0 is now a reading, and gives no advice.

```text
$ python3 b.py; a.py; g.py n reuse 20000          (memory-gate-round-273/layer-2/breaker-7/; real hook, real ld.lld 18)
                                                  a4fca084e        first fix        now
a stranger of the parent's pid, three links       flags, sized     flags, lost      no flags, ld.lld named
a link whose starter had ended                    flags, lost      flags, lost      no flags, ld.lld named
20,000 lives of three pids                        0.01 s           42.43 s          0.04 s
$ python3 d.py; e.py graph300-b2-partial.trace.log.gz    (`make -j4`, cmake with ninja, 11,574 records; none, 1 in 10 and half the sizes out)
the same jobs, bounds and unknown names as a4fca084e in every run; 1,000,000 records fold in 1.52 s for 1.16, 24 bytes a process for 8
```
