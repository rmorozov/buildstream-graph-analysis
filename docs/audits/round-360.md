# Round 360 - bga on the whole of freedesktop-sdk

Run on 2026-12-30 on `claude/project-thread-o8xshp`, base main `05d4cb916`. Six builds on GitHub's free runners, 783 elements in all, the largest 389 in one build where it had been 131.

```text
closed        UX-4460, UX-4461 (High), UX-4462 (Medium)
filed, open   UX-4463, UX-4464, UX-4467, UX-4468 (Medium), UX-4465, UX-4466, UX-4469 (Low)
unused        UX-4470 to UX-4479
index         derived: `dev_close_task.py --index` and `--counts` (printed, not committed)
```

## What was found

**It holds at this size.** No element failed because of `bga`, each run left its report, and what `bga` and BuildStream do around the build took 0.4% to 3.7% of the time. The capture misses 0.8% to 5.3% of the CPU that the kernel counted.

**The page was not there at all.** On a project whose elements share one build folder `bga view --export` and `bga timeline` ended with an error. Repaired (`UX-4461`, `UX-4462`).

**Shell scripts hide their own cost** (`UX-4463`). Ten elements of the kind `autotools` lack 20% to 29% of their CPU, and one such is then called "waiting" (`UX-4464`).

**Two reports were wrong.** A build of six elements got a critical path longer than itself (`UX-4468`). A build that was stopped lost the names of its last elements and was told as four failures (`UX-4467`, `UX-4469`).

**What the job pool saves is not known from this.** The pair got different processors, and the same element cost 1.65 times the CPU on one of them, pool and machine together.

The runs, the five sentences written before them and their answers are in [`UX-4460`](../backlog/scenarios/UX-4460-no-build-of-a-whole-project-has-been-read.md).

## Agents

no agents launched
