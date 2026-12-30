# UX-4463: a quarter of a configure-heavy element's CPU is in no program's row

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** `UX-4460`'s build of 389 freedesktop-sdk elements, 2026-12-30 | **Serves:** R1, R2, R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open, no guard named yet

## Motivation

A shell forks for each `$( )` and each side of a pipe that is its own builtin. Such a child runs no program, so it writes no record, and its CPU is only in `missed_cpu_us` (`UX-4320`). A `configure` script does little else:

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

## Required Fix

The CPU of a shell's own forks is in its element's figures and its phase, under a name that says what it is.

## Out of Scope

A child that nobody waits for: Declined: `UX-4400` holds it, because no parent's count has it.

## Acceptance Test

The second loop above: under 10% missed, and the total never above the kernel's count. Mutation: a recorded child counted a second time.
