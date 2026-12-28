# Round 317 - the report says memory kept the pool narrow

Run on 2026-12-25 on `claude/project-thread-34rr7a`, after round 313. The last row of the job pool from the owner's release list.

```text
closed        UX-3040 (the report says for how long memory kept the pool narrow, how low, and beside which job)
              UX-3669 (a lab run whose meter answers late is refused, not a traceback; red on CI three times in two days)
filed         UX-3669; UX-3670..UX-3679 unused
index         derived: `dev_close_task.py --index` and `--counts` (printed, not committed)
```

## What a capture says now

```text
bga: memory kept the pool narrow for 102 s: 15 tokens wide before the longest stretch, 4 at the lowest in it; the longest beside llvm/giant.bst (102 s), whose largest job held 6.0 GiB
```

On stderr as the capture ends, and in the report as `jobserver_pool.memory.narrowed`. No line where memory took no token, or held none for a second.
No pool move changes: 1,200 random scripts of 60 ticks give the parent's rows, but for the new names.

## Checks

- **Verifier**, two passes: one High (a row a sandbox wrote ended the report) and two Mediums (a wrong element, a wrong width), fixed; the second pass
  found three Lows, fixed.
- **Breaker** on `f7c5968e6`: no pool decision changes in 168,000 ticks. One High (memory pressure on an empty pool went uncounted), one Medium
  (a forged peak ended the tick), fixed; four Lows, three fixed, one said in the guide.
- 40 recorded ledgers of round 249: a figure in the 25 where memory took a token, none in the other 15.
- **Not measured**: a capture on a wide host whose memory runs short; the line there comes from the same rows.

## Breaker Lows

- low · `tools/jobserver/client/token.c` · unrun-mode · lost-data · a farm failure below a pinned make writes no `farm_fault` row · `make -j1 over $(MAKE) -j4, farm refused`
- low · `tools/vcpu/runcg.py` · ordering · ours · `spawn(ack_fd=25)` failed 1 run of 9 with `EBUSY` as another thread of the test's process opened a file; only the test passes `ack_fd` · `pytest -n 4 -k ack_lands`

## Agents

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| verifier | opus-5-6 | unknown | UX-3040, two passes | one High and two Mediums fixed, then three Lows fixed | 198k | 26 | 29.7 m | $1.59 |
| breaker | opus-5-6 | unknown | UX-1849 and the farm, joined | no High; UX-3666, one Low | 145k | 26 | 19.5 m | $1.42 |
| breaker | opus-5-6 | unknown | UX-3040 | one High and one Medium fixed, four Lows | 140k | 25 | 8.3 m | $1.59 |
| session | opus-5-6 | unknown | UX-3040 | designed, built, measured, closed | 308k | 121 | 68.7 m | $7.44 |
