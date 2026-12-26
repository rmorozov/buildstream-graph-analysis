# Round 328 - the tests that turn main red

Run on 2026-12-26 on `claude/project-thread-3lebli`, base main `e9256cf33`. Ruslan asked for the backlog to be cleaned up before the next feedback on the
release; this lane took the tests that turn main red for no change of their own, and the daily timing job.

```text
closed        UX-3667, 3390, 3330   faults in the product, not in their tests
              UX-3708, 3295, 3382, 3749   the tests
              UX-3820, 3821   filed here, why the timing job was red in 3 of its last 5 scheduled runs
              UX-3826   found by main's run on the merge
              UX-3827   found by CI on PR 559
              UX-3828   found by main's run on another merge
filed, open   UX-3822..3825   older faults the breaker found; main has them
```

## What was measured

- `UX-3667`: a capture lost an open when two processes share one storage. With a pause between the hook's two writes, main lost one in 34 of 60 runs; now 0 of 600.
- `UX-3390`: a report's `width_used` read one low for each job quiet for over a second. In 1,500 random trees where every process ENDs, main read too
  wide in 130 and too narrow in 327; now 0 and 163. **A user sees other values of `width_used`, and fewer false "sandbox over the ceiling" rows.**
- `UX-3820`: `test_the_ready_queue_asks_what_it_counts.py` read 65.3 s with a build its neighbours share, 5.6 s without.
- `UX-3821`: the small tier, by CI's record: 1,143 s before, 480 s after, against a line of 1,200 s.
- `UX-3826`, filed and closed after the merge: main's own run on the merge was red on a test that held a wait against the scheduler's share. The test now
  holds that run and wait fill the window, and reddens on two mutations main's form passed.
- `UX-3827`, after the merge: three lab cells read a run its meter never answered; each is red on main's file with one planted silence, and green now.
- `UX-3828`, after the merge: a test hung on main because the suite's own open pipes had used up the runner's quota. Four workers held 10,144 pages of
  pipes that ended tests had left, now 512; the two tests that need a large pipe read its size first.
- Not known: why a stop bound was red twice on CI (`UX-3295`). A red now names the call each relay was in.

## How UX-3390 got its form

Two forms failed the breaker, both on the same assumption: a silent make is dead. A healthy real `make -j4` read 7, then 8. A make always writes its END
unless it is killed, so it is now alive until then, and the code that patched the first form is gone. The guard is a comparison over random trees, which
finds the fault in the first few hundred. The third pass found no High.

## Checks

The 150 test files that name a changed module: 5,596 passed, 3 failed, all three repaired since. The new and changed cells, each mutation in the task files.

## Breaker Lows

- low · `tools/native_trace/pool_escapes.py` · capacity · a quiet job evicted from the 4,096 ghosts reads one too few beside 4,200 short ones · `sh -c cc`
- low · `tools/native_trace/pool_escapes.py` · signal · a killed make stays among a sandbox row's candidates long after it died · `kill -9`
- low · `tools/native_trace/pool_escapes.py` · scale · each new peak reads every held make, 2.0 s against 0.4 s with 4,000 killed ones · `d2.py`
- low · `tools/native_trace/pool_escapes.py` · scale · 2,000 nested live processes raise RecursionError, on main too · `_live`
- low · `tools/stdio_sink.py` · signal · an interrupt during a stop mutes the file for good, not until the stop ends, on main too · `stopping=True`
- low · `tools/stdio_sink.py` · signal · a second interrupt inside the first one's handler leaves the stream unmuted, on main too · `SIGALRM`

## Agents

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| verifier | sonnet-5-6 | high | UX-3390 | six rows pass, three held: a quadratic climb, a Guard line, pages built through a second module name | 627k | 74 | 55.3 m | $2.81 |
| breaker | opus-5-6 | - | UX-3390 | three passes: a High in each of the first two, none in the third; four older faults filed | 678k | 61 | 61.6 m | $6.39 |
| session | opus-5-6 | - | UX-3390 | nine rows closed, four filed | 975k | 223 | 108.3 m | $18.90 |
