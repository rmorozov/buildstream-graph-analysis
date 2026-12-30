# UX-4463: a quarter of a configure-heavy element's CPU is in no program's row

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** `UX-4460`'s build of 389 freedesktop-sdk elements, 2026-12-30 | **Serves:** R1, R2, R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_shells_own_forks_say_their_cpu.py`, `tests/unit/test_cpu_time_judges_a_review.py`

**Raises:** `bga/by_element.py`, `bga/disclosure.py`, `bga/replay/core_wait.py`, `tools/bst_native_build_tracer.py`, `tools/bga_timeline.py`, `tools/native_trace/bwrap_shim.py`: the new line has a reader in each

## Motivation

A shell forks for each `$( )` and each side of a pipe that is its own builtin. Such a child runs no program, so it writes no record, and its CPU is only in `missed_cpu_us` (`UX-4320`). A `configure` script is full of them:

```text
the-rest of docs/audits/data/round-360, per_element of plane2.json    kernel_cpu_us   missed_cpu_us
components/bison.bst                                                  263 s           75 s   28%
components/strace.bst                                                 317 s           86 s   27%
components/cpio.bst                                                   149 s           40 s   26%
components/patch.bst                                                  139 s           36 s   26%
all 331 traced elements                                               27069 s         1422 s   5%

2,000 rounds in bash 5, hook only                                     kernel_cpu_us   missed_cpu_us
x=$(expr 1 + 1)                                                       3.69 s          0.17 s   5%
x=$(echo a | sed s/a/b/)                                              5.77 s          2.27 s   39%
```

The report says so of each element, but `configure_phase` calls 6.2% of that build configuring, and `cores_busy`, `binary_cost` and `UX-4161`'s rule leave the same CPU out.

## Decomposition

surfaces: the END line's `children_cpu_us` and the per-element sums in `tools/bst_native_build_tracer.py`
inputs: a fork that its shell waits for; one that nobody waits for (`UX-4400`); a child whose own record was lost; an exec chain
track: judgement: whether what a parent's `children_cpu_us` holds beyond its recorded children is that parent's program's CPU

## Decision

```text
Route:     measured where it happens, not inferred from the parent, and in shells alone: `sh`, `bash`, `dash`, `ash`, `ksh`, `mksh`, `zsh`,
           `busybox`, by the first word it was started with. A child of the hook's `fork` wrapper that leaves without exec, by `_exit` or by
           its destructor, writes one line: `END ... utime= stime= of=<pid of the process whose program it ran> start=<that one's start>
           src=fork`. A line refused is said by no file: the CPU stays in `missed_cpu_us`. The reader adds it to that process while it is open, as `forks_cpu_us` on its record; the record's own `cpu_us` stays.
           `cpu_us` of an element, of a program's row and of a phase holds both, and `forks_cpu_us` beside it says the part, as `left_cpu_us`
           does. `missed_cpu_us` stays the kernel's count less `cpu_us`. 0 where none forked so, null in a capture of an older hook: the shim's
           row says `forks_read`.
           The review gate takes the part off again, off the element and off its programs, and reads what is missed anew, from the kernel's
           count: it judges by the same figures as before, whichever hook took each build.
           A fork's CPU is in the row that holds its process's own: the last image's, so `x=$(...); exec sed` puts it on `sed`
Rejected:  what a parent's `children_cpu_us` holds beyond its recorded children: a static program, a killed child and a lost record are in it
           too, so a shell that ran `go build` would be charged 36 s of Go
           the spine's fork-only exits: 10 ms ticks, and most forks take under one; only with the spine on
           `wait4` in the parent: its rusage is a whole tree's, and every shell's own loop pays
           a line for every program's forks: one that shuts itself in a seccomp filter (an openssh child) dies of the hook's calls
           a START for each fork: two lines a fork, and each would be a process in every count
Files:     tools/native_trace/hook.c tools/native_trace/bwrap_shim.py tools/bst_native_build_tracer.py bga/by_element.py bga/disclosure.py
           docs/guides/cli.md docs/guides/json-contracts.md docs/design/areas/tools-native_trace.md
           tests/unit/test_a_shells_own_forks_say_their_cpu.py (new) tests/unit/test_cpu_time_judges_a_review.py
Size:      about 50 lines of hook, 60 of tracer, 5 of the gate; 200 of tests
Guard:     the new file: the loops in bash and dash by the kernel's count from outside; written logs for each input; a gate over every mix
Mutation:  a recorded child counted a second time; the line of a vfork child kept; the part left in the gate; the owner found by pid alone
Class:     product
Invariant: a process's CPU is in one line and counted once; `cpu_us` is never above the kernel's count but by a process nobody waited for; no
           verdict of the review gate moves; the hook changes no program's exit
Proof:     "am I a fork child": my own pid, kept by the wrapper in the child's memory after `fork` returned. A vfork child and a raw clone
           share or inherit that word and have another pid, so they write nothing
           "may I ask the kernel": a shell's fork makes the calls that its shell's own END makes, and no builtin sets a filter, an alternate
           stack or a thread between the two
           "is it my last word": it has no thread of its own (`pthread_create`'s flag, which a fork copies), so nothing can exec after it. With
           threads it writes nothing and stays in `missed_cpu_us` (`UX-4400`)
           "whose": the constructor's pid and start, which a fork copies. A fork of a fork names the same one
           "once": the END's own flag, taken in the child's copy; an exec leaves no line, and that program's END says all since the fork
```

## Attacks

The `breaker` on the hook's first draft, which wrote for every program (`dev_breaker_due.py --design`), and what each changed:

| Input | Measured | Answer |
|---|---|---|
| a fork child behind a seccomp filter that kills | exit 0 with the hook of today, SIGSYS with the draft: 12 calls where it made none | shells alone |
| two `( burn & )` beside a `$(burn)`, read by the gate | element dropped: `missed_cpu_us` is cut at 0, so it and the part are too much | read anew from `kernel_cpu_us` |
| 65,536 fork lines beside a `make -j8` that escaped the pool | the escape's CPU and wall `None`: the lines age the sandboxes of `pool_escapes.Fold` | not counted there, as the spine's |
| a fork child leaving on an alternate stack of 3,344 bytes | SIGSEGV; 3,792 needed | shells alone |
| `(ulimit -f 0; ...)` | the sandbox marked as having lost opens | the fork's line marks nothing |
| `x=$(burn; burn); exec sed s/a/b/` | 462 of the 470 ms of `sed` are the shell's fork | stays: a process's own CPU goes so too; said in the guide |
| a late destructor's exec; a `CLONE_NEWPID` child; a `chroot` | a double count, a lost line, a stray log | shells alone |
| `UX-4540`: `( sed & )`; a killed fork's pid used again | `ppid=1`, so no link; a link to another's fork | both stay, a floor |
| cost, 2,000 `x=$(echo a)`, 25 pairs on one core | bash +21 us each (8%), dash +15 us (13%); with a pipe to `sed`, in the noise | stays: a line of 125 bytes a fork |

Held: a fork of a fork, 150 forks under random TERM (150 lines, 5,668 of 5,725 ms), closed descriptors, setuid, `daemon`, a threaded parent.

A second pass, over the code: 0 High, 1 Medium of this row, 4 Low (round 365's document).

- **Medium** - `blocked_us` of a shell lost a fork's CPU beside a recorded child, as in `fn | cat`: 2.04 s for 4 - changed: the forks stay out of it, so it is an upper bound as before
- Low, changed: `bga/replay/core_wait.py` read a shell whose forks used most of the CPU as one whose wait went unread

50 real shell cases gave the same output and exit with no hook, the old one and this; 1,600 random old and new mixes moved no reading of the gate.

## Required Fix

The CPU of a shell's own forks is in its element's figures and its phase, under a name that says what it is.

## Out of Scope

A child that nobody waits for: Declined: `UX-4400` holds it, because no parent's count has it.

## Acceptance Test

The second loop above: under 10% missed, and the total never above the kernel's count. Mutation: a recorded child counted a second time.

## Outcome

`docs/audits/data/round-365/missed_by_forks.py`, 4 cores, the hook of main `f3c564b37` against this one; the kernel's count is from outside:

```text
                                      missed before   missed now   forks
bash, x=$(echo a | sed s/a/b/) x2,000           39%          14%   1.71 of 6.46 s
dash, the same                                  35%          13%   1.23 of 5.23 s
bash, x=$(echo a) x5,000                        65%          21%   1.31 of 2.81 s
dash, the same                                  63%          23%   0.66 of 1.55 s
patch 2.7.6, ./configure, then make             13%           5%   2.57 of 34.94 s
```

**The gate**: the 110 judged builds of rounds 344, 348 and 352 read the same on main and here, and again with half of the 151 bundles rewritten as this
hook would have written them (`forked_bundles.py`: 60% of what was missed, and at least a fifth of an element's own CPU, in forks).

**Cost**: a line of 125 bytes a fork, and 15 to 21 us; the log of the loop with `sed` goes from 0.8 to 1.4 MB. Nothing changes in a program that is no shell.

**The page's queries** (`bga timeline`) sum a slice's CPU: it holds the forks too, so they agree with the report.

**Codex** found one division by 0: an element whose CPU is all forks, beside a process that read none, ended the builders sweep. It takes the run's ratio now.

**Mutations**, 24, each red: that ratio of its own again; the shell's name read from the constructor's `argv`; a recorded child counted a second time; a slice without its forks; any program's fork writes it; `g_fork` not compared with the pid; a fork with threads too; a refused line marks the opens;
the lines age a pool escape; the owner by pid alone; the part left out of the element, the phase, a shard's sum or the spine's join; put twice on the
program; taken off its blocked time; left in what the replay calls unread; counted as an END without a START; the shim silent, or not read; the gate with the part in the element or the program,
with what is missed not raised, or raised from the figure cut at 0.

**Not reached**: forks of a program that is no shell (perl, python), of `mold` (`UX-4400`), and one that a signal ends. They stay in `missed_cpu_us`.

**Deviation:** the Acceptance Test asks under 10% of the loop, and it is 13% to 14%. What is left is spent after a process's last line, as the kernel
takes its memory down: `x=$(expr 1 + 1)`, which has no fork of its own, missed 5% to 9% before this row too. The guard asks 10% of forks that run some
20 ms each, and a real `configure` is under it. The Decision's first route wrote for every program; its attack changed that. An existing guard caught a `strcmp` in the hook's constructor, which a program's own could end.
CI's musl 1.1 leg on arm64 caught the other half: musl hands a constructor no `argv`, so `sh` died there (exit 139, repeated on x86_64). The name now comes
from the words that START writes; Alpine 3.12 and 3.20 run, and their `sh` says its forks.
