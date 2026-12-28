# Round 256 - the byte that says memory binds falls again (UX-2658)

Run on 2026-12-23, started on 2026-12-22, on `claude/project-thread-4agggf`, base main `8d9647085`. The merge steward's pass over rounds 249
and 250 together filed the row; it is what is left of the memory pair before Ruslan's full-project build.

```text
closed        UX-2658 (wide elements get their width back after a short memory pressure)
filed         none; what the second pass found is named in UX-2658's Residual
index         derived: `dev_close_task.py --index` and `--counts` (printed, not committed)
```

## The reading

The real controller, gate and scheduler on scripted memory, 32 slots, 118 GiB, three seconds of pressure: the byte was on for
4781 of 4800 ticks and is on for 732 to 879, and the wide element runs 22 to 23 jobs for 1. With 16 slots and 12 builders it
runs 10 for 2. No real build was run in this round.

## The gates

- **Design and code**: breaker pass 1 on a plain two-minute limit found that it can keep the pool narrow for good, so v2
  counts only the time in which builds alone were wanting; pass 2 on v2 found no High and the three Residuals. Pass 3,
  the merge steward's on the head joined with rounds 253 and 254, found 1 High: a long pressure counted towards the two
  minutes, and 16 slots ended at a pool of 5 of 15 and 1479 builds; 15 and 2746 with the fix.
- **Mutations**: 14 of 14 red.
- **Tests**: every file that names the controller or the gate, 1,721 passed and 4 skipped; one timed cell failed at load and
  passed alone, 254 of 254 in its file.

## Agents

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| breaker | opus-5-6 | high | UX-2658 | v1: 0 new Highs, 1 Medium, 1 Low; v1 dropped | 123k | 24 | 57.7 m | $1.42 |
| breaker | opus-5-6 | high | UX-2658 | v2: 0 new Highs, 2 Mediums and 1 Low, all named as Residuals | 132k | 30 | 27.6 m | $1.51 |
| breaker | opus-5-6 | high | UX-2658 | pass 3, on the joined head: 1 High (pressure counted as waiting, fixed) | 208k | 42 | 13.9 m | $2.42 |
| session | opus-5-6 | unknown | UX-2658 | designed v1 and v2, built, 13 mutations | 166k | 42 | 75.8 m | $3.21 |

## Breaker Lows

- low · `tools/jobserver/memory.py` · unrun-mode · slow · one job past 512 MiB that outlives the build, a compile server, holds the byte at `1` to its end, as before · `UGROW=10 UNS=.6 h.py 16 16 5 15 61 1500`
