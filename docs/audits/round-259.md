# Round 259 - the gates that misled

Run on 2026-12-23 on `claude/project-thread-62zmjj`, base main `443a2e8d1`, joined with `c8243efc6`. Ruslan asked for the next
batch of robustness fixes (05:54Z) and picked lanes W and G; this is lane G: tests and checks that red on nothing, or stay
green on a loss.

```text
closed        UX-2750 (the confirmed clause re-runs CI's cheapest file; sent first, PR 467), UX-2697 (timing cells beside a
              slow disk), UX-2731 (the walk asks whether a dead holder's token came home), UX-2289 (lab runs refused on a
              busy host), UX-2287 (a raise as handlers are swapped), UX-2751 (a report an interrupt cut), UX-2471 (each closed
              row a file of its own)
filed         UX-2751 and UX-2752 (the steward's two sightings on main)
review        57, two statements completed
index         derived: `dev_close_task.py --index` and `--counts` (printed, not committed)
```

## The reading

| | main | here |
|---|---|---|
| dead holders' tokens the seeded walk asks after, 2,001 seeds | none | 4,530 of 7,705, all home |
| timing cells beside a disk frozen 60 ms in 90 | 3 of 6 red, CI's own figures | 6 of 6 green |
| C5a real-run cells beside the whole suite, 4 cores | an empty table | 33 of 33 green |
| two signals another thread took at `_teardown_signals`' entry, 40,000 blocks | 120 end with a handler that swallows | 0 |
| an interrupt at each check point of a print, unsaid loss or repeat | 47 of 65 | 2 of 65 |
| GitHub's `mergeable` for two lanes that each closed a row | `false`, `dirty` | no file in common |

Three of the seven were not what their rows said: the slow cells were the disk and not the CPU, the empty C5a table was the
sampler and not the load, and `merge=union` works in git and not on GitHub.

## The gates

- **Breaker**: four on the built code, Highs 0, 0, 0, 0. Pass 1's six Mediums, two of them new here, are fixed; pass 2 found one in the
  fixes (a write another thread was in read as cut, exit 0 became 1), fixed; pass 3 one Low; pass 4 one Low.
- **CI and Codex on the pull request**: `UX-2287`'s entry no longer ran the block when an interrupt came as the guard was built, which
  `UX-1655`'s test caught in CI and the push selector had left to it; `UX-2471`'s release markers moved when a lower id closed after a
  cut. Both fixed.
- **Verifier**: two holds. A re-run faked as 0.0 s kept `UX-2750`'s clause green; one excused token could let its unit off
  whole in `UX-2731`. Both have a mutation that reds now.
- **Guard-auditor**: 17 of 22 guards can fail. Proxies kept: the two-lane walk is a local merge without the union driver, GitHub's
  own answer being pasted in `UX-2471`; the minted cells moved off the disk that made them red, so none reds if they move back.
- **Mutations**: 22 over seven rows, each red.
- **Sizes**: `stdio_sink.py`, `_io.py` and `lab.py` grew past their cells, adopted with `--force`.

## Breaker Lows

- low · `tools/jobserver/_io.py` · ordering · interrupt · a handler that changes its own disposition as the swap runs is put back stale · `once2.py held 20000 once`
- low · `tools/vcpu/lab.py` · ordering · wrong-element · an exec to the same image that brings another element is missed; main saw it for `sh` on dash · `breaker259c/sh.py`
- low · `tools/vcpu/lab.py` · identity · wrong-element · a pid's start time is never compared, so a reused pid keeps its row · `samp.py`
- low · `tools/jobserver/_io.py` · signal · interrupt · of two signals held at once one is replayed, a TERM first · `sig2.py held record 20000 2`
- low · `tools/jobserver/shutdown.py` · ordering · interrupt · INT inside the entry loop, then TERM at its back edge: the caller gets INT, main TERM; the block runs on neither · `real2.py`

## Agents

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| breaker | opus-5-6 | high | UX-2287 | pass 1, six rows: 0 High, 6 Medium (2 new), 4 Low; all six fixed | 125k | 27 | 11.1 m | $1.67 |
| breaker | opus-5-6 | high | UX-2751 | pass 2, the fixes: 0 High, 1 Medium (a write under way read as cut), 4 Low; fixed | 79k | 17 | 4.3 m | $0.95 |
| verifier | sonnet-5-6 | high | UX-2731 | 2 holds: a skipped re-run stayed green (UX-2750), a unit let off whole (UX-2731); both answered | 146k | 31 | 26.6 m | $0.77 |
| breaker | opus-5-6 | high | UX-2289 | pass 3, the answer to pass 2: 0 High, 0 Medium, 1 Low, recorded | 59k | 10 | 2.8 m | $0.61 |
| guard-auditor | haiku-5-5 | high | UX-2471 | 22 guards: 17 can fail, 4 proxies kept, 1 unread | 75k | 19 | 6.1 m | $0.03 |
| breaker | opus-5-6 | high | UX-2287 | pass 4, the entry fix: 0 High, 0 Medium, 1 new Low, recorded | 72k | 13 | 10.8 m | $0.81 |
| session | opus-5-6 | unknown | UX-2471 | seven rows built and closed, three breaker passes answered, review 57 | 976k | 246 | 95.8 m | $19.34 |
