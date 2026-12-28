# Round 270 - a waiting build gets the relays' tokens (lane F)

Run on 2026-12-23 on `claude/project-thread-69fc90`, base main `cdebc236c`, main `2d31df434` merged in. Ruslan picked lane F from
the fourth robustness batch. It follows round 258 (`UX-2672`).

```text
closed        UX-2760 (several relays offered their tokens to one another before a ready build got one),
              UX-2612 (a second scheduler run in one bst process never started a build)
filed         UX-2980, UX-2981, UX-2982 (a breaker Low each, at its second sighting)
index         derived: `dev_close_task.py --index` and `--counts` (printed, not committed)
```

## The reading

16 slots, four `make -j16`, then 16 ready builds with a floor of 4: all four start in 10 of 10 runs, the last after 0.30 to 3.57 s. On
main 2 of 6 runs got there in 12 s. All readings are this container's, with the real scheduler patch over a stand-in for bst
and real makes over sleeps: no BuildStream ran.

## The gates

- **Breaker**: one design pass (no High, 3 Mediums), two on the code (1 High and 1 Medium, then 1 Medium). The High: a relay under a CPU quota
  never got past a byte left behind by a dead bst. All five answered.
- **Verifiers**: the opus one held on the same High, the blind one on the launcher's wiring, which had no guard. Both answered.
- **Guard auditor**: 1 of 18 guards a proxy, the case with four real relays; `UX-2760`'s Deviation says what it shows.
- **Mutations**: 30, each red.
- **CI's first run**: one case red twice, the borrower's ten seconds: its stand-in make read the pool every 40 ms, and the relay takes an unread copy
  back after one tick (33 takes for one kept). It waits on the pool now, as a make does: 4 takes in each of 36 cells under load.
- **CI's second run**: one case red, a relay with no token: starting a second make rewrote the makefile the first was reading, and 14 of 2,108
  loaded pairs lost a make to it. Written once, before the first: 0 of 2,027. No relay starved in either count.
- **Not run**: a real bst; a 16-core host; a make 4.2 under the gate.

## Agents

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| breaker | opus-5-6 | high | UX-2760, UX-2612 | design pass: no High, 3 Mediums, 4 Lows, 6 answered | 126k | 34 | 41.6 m | $1.76 |
| breaker | opus-5-6 | high | UX-2760, UX-2612 | code pass 1: 1 High, 1 Medium, 1 Low | 143k | 36 | 77.1 m | $1.77 |
| verifier | opus-5-6 | high | UX-2760, UX-2612 | HOLD: a throttled relay starved behind a stale byte | 96k | 34 | 69.7 m | $1.01 |
| verifier | haiku-5-5 | high | UX-2760, UX-2612 | HOLD: the launcher's wiring had no guard; a leaked fd | 118k | 54 | 60.6 m | $0.18 |
| guard-auditor | haiku-5-5 | high | UX-2760, UX-2612 | 1 of 18 guards a proxy | 96k | 14 | 55 m | $0.05 |
| breaker | opus-5-6 | high | UX-2760 | code pass 2: no High, 1 Medium, 2 Lows | 58k | 14 | 91 m | $0.64 |
| session | opus-5-6 | unknown | UX-2760, UX-2612 | both rows designed, built, falsified and closed | 337k | 99 | 81.7 m | $7.52 |

## Breaker Lows

- low · `tools/jobserver/controller.py` · ordering · slow · with memory binding and bst's loop busy 100 ms at a time a token left for a build is withdrawn, 0 to 2 in 45 s · `CTRL=bind LAG=100 live_mix.py`
- low · `tools/jobserver/bst_scheduler.py` · ordering · slow · after `terminate` with a build still running the byte stays up until a token rests or that build ends · `byte_walk.py`
- low · `tools/jobserver/client/token.c` · scale · slow · a relay that waits spends 60 ms of CPU in 8 s, not 30 · `idle_cost.py`
- low · `tools/jobserver/client/token.c` · ordering · slow · beside a byte left up and tokens that never rest, a relay competes every 12 to 14 s, not 11, when its make returns a copy in between · `realshort.py`
