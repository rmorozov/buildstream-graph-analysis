# Round 225 - lane R, "the patched pool is measured": UX-2215, UX-2216, UX-2250 closed

Run on 2026-12-19 on `claude/project-thread-xbxi8f`, caught up onto main `9169d0e06` (round 224). The readings are
CodSpeed x64 runs in `bst-perf-tools/bga-bench`; the close is the session's: derived counts printed, ledger row,
this document.

```text
closed        UX-2215 UX-2216 UX-2250
filed         UX-2251 (the sandbox broker, unbuilt), UX-2252 (the patched ceiling read off os.cpu_count(); closed by round 224)
index         derived: `dev_close_task.py --counts` (printed, not committed): 1834 scenarios, 200 open, 1634 closed
readings      rehearsal run 50274209033 on d73bb0cfc; final run 50434144593 on 9169d0e06 + this round
```

## The readings

| run | head | giant patched peak | mixed patched wall vs off | outside share, patched |
|---|---|---|---|---|
| 50274209033 | `d73bb0cfc` | 16 on 8 CPUs | 49.01 s vs 48.65 s | giant 3.9%, mixed 7.3% |
| 50434144593 | `9169d0e06` + round 225 | 8 on 8 CPUs | 48.88 s vs 48.40 s | giant 4.0%, mixed 6.7% |

The rehearsal's peak 16 is `UX-2252`, carried and closed by round 224; the final run is its after. The tables are in
`UX-2216` and `UX-2215`.

## The gates

- **Reader guard**: `test_the_patched_reading_counts_slot_seconds_outside_the_sandbox.py`, four mutations red.
- **Owner leg**: `test_every_row_has_a_leg_and_every_leg_carries_its_arms`, red with the leg removed.
- **No breaker, no verifier agents**: the round adds a reader and a script mode, no systems code; the readings are
  the check. Not run: a guard-auditor pass.

## Agents

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| session | opus-5-5 | unknown | lane R, round 225 | round 225 closed | 1052k | 168 | 1064.7 m | $16.66 |
