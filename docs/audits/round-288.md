# Round 288 - a capture says how many of its jobs fit in memory (lane M)

Run on 2026-12-23 and 24 on `claude/project-thread-tv3xdf`, base main `b52d00810`. Ruslan asked for all three layers of the pool's memory limit;
round 273 built the first, a constant for a slot. This is the second: advice from a recorded build.

```text
closed        UX-3041, the advice from a recorded build; UX-3044, an lld link's memory size
filed         UX-3043 (Medium, open: a small command is recorded at its parent's peak), UX-3044 (Medium, closed here)
left          UX-3042, a pool sized from earlier snapshots, is the next round's; UX-3040, the report on a pool memory kept narrow
index         derived: `dev_close_task.py --index` and `--counts` (printed, not committed)
```

## What a reader sees

`bga analyze --plane2` on a full build's capture, where not all of its jobs fit in memory together, has the finding `slot-memory`: how many of
the largest fit, the two flags that hold the patched pool to that, and what they cost. Nothing changes in a build until someone passes them.

```text
197 random modelled builds with a job past its share: killed 49 at the default, 0 with the flags
the 148 the default finishes, time with the flags to the default's: median 1.40, mean 1.68
```

These are figures of the real `PoolController` on a scripted host. No wide real host has run it.

## Checks

It began as "how many large jobs ran at once". Six breaker passes and the architect refuted every form of that: the recording's own
width sets the count. It now reads job sizes alone, and that found that a threaded lld link has none (`UX-3044`). `UX-3041`'s `## Decision` has the
seven Highs, all fixed. 88 mutations, all red: 84 for `UX-3041`, 4 for `UX-3044`. Codex held
two P2, both fixed: a pid used twice, and a claim about every job while one had no size. Two more passes read that
answer: no High; three Mediums and a Low, fixed (`UX-3041`'s Outcome); a Low, below.

A push check hung once in `test_an_interrupted_capture_leaves_no_fifo.py`. Its fake `bst` marked itself before it started its `sleep`, and dash
drops a SIGINT that comes as it starts a command (`UX-2804`): 85 of 457 lost, 0 of 443 since the step makes the mark itself.

## Breaker Lows

- low · `tools/native_trace/slot_memory.py` · identity · wrong-figure · an unsized process's pid, used again, leaves the next holder's unsized children unknown, and no flags are named · `i.py, third case: 1 link of 2 bounded`

## Agents

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| advisor | fable-5-2 | unknown | UX-2667 | ship 4 GiB by default; spare slots change no outcome | 95k | 10 | 7.2 m | $1.81 |
| architect | opus-5-6 | high | UX-3041 | flags for the patched pool only, a stated cost, one more High; UX-3042 redirected | 290k | 34 | 36.5 m | $2.42 |
| breaker | opus-5-6 | high | UX-3041 | six passes, seven new Highs: the count of jobs at once, then the missing sizes of lld links | 1397k | 77 | 125.4 m | $10.95 |
| breaker | opus-5-6 | high | UX-3041 | two passes on the answer to Codex: no High; three Mediums and a Low fixed, a Low left | 238k | 28 | 9.9 m | $2.23 |
| session | opus-5-6 | unknown | UX-3041, UX-3044 | both built, falsified and closed; UX-3042's build is in the figure | 1336k | 404 | 628.5 m | $29.76 |
