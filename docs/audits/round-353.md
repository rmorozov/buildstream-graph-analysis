# Round 353 - can an element's CPU time be believed?

Run on 2026-12-29 on `claude/project-thread-v2rjdu`, base main `79eccb311`. The third lane of that evening's batch: a review gate is to judge by CPU time (`UX-4221`), and it must not fail a job on a wrong measurement.

```text
closed        UX-3770, UX-4320 (Medium); nine Low lines ended
filed, open   UX-4321 (Medium)
unused        UX-4322 to UX-4339
index         derived: `dev_close_task.py --index` and `--counts` (printed, not committed)
```

## What was found

**One wrong join changed a CPU figure**, and only with the spine: a process whose first image is static counted twice (`UX-3770`). It occurs in none of the 127,632 processes of the one published capture with the spine.
Three others changed a count of compiles, a link's memory bound and the timeline's start.

**On real builds the capture misses about 2% of the CPU**, in four captures of August and in one with this tree's hook, and nearly the same share of each element from build to build. So for C and C++ with GNU ld, two builds can be compared by `cpu_us`.

**A Go build and a threaded `ld.lld` are nearly invisible to it**: 96% or more of their CPU is in no record. The report now says for each element how much is missed (`UX-4320`), and `UX-4321` is to record the linker's.

## Checks

- **21 mutations red.** One survived after a rewrite of the code it breaks: no cell had two sandboxes with different outside parents. It has one now.
- The reports of two real logs, before and after: the same but for the two new keys.
- **A breaker's two passes**: no High. Seven smaller ones are fixed, among them a static first process read as nothing missed, a nested pid namespace counted twice, a pid used again at once, a suspend, a log without sandbox names. What is kept is rare and said in both tasks.

## Agents

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| session | opus-5-6 | - | UX-3770, UX-4320 | two rows closed, UX-4321 filed | 543k | 105 | 32 m | $8.67 |
| breaker | opus-5-6 | - | UX-3770, UX-4320 | two passes: 0 High, 11 smaller, 7 fixed | 147k | 31 | 15 m | $1.88 |
