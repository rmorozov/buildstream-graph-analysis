# Round 248 - the sandbox admission mode is removed (UX-2611)

Run on 2026-12-22 and 23 on `claude/project-thread-uan5xj`, main `25f6d2875` and then `443a2e8d1` merged in. Ruslan chose
on `UX-2211`'s question to retire `BGA_ADMISSION=1` and keep `--bst-patch jobserver` as the one pool.

```text
closed        UX-2611 (the mode is refused and its code is gone), UX-2211 (its unpatched half), UX-2355 (the hang),
              UX-1880, UX-1884 (both named code that is deleted)
filed         UX-2612 (a second scheduler run in one bst process starts nothing), UX-2613 (a cut ledger pays a living
              holder's tokens twice); both reproduce on main
index         derived: `dev_close_task.py --index` and `--counts` (printed, not committed)
```

## The reading

`tools/` and `bga/` lose 796 lines and gain 126. A capture asked for a pool with the variable set exits 2 before it starts bst
or writes a file, and so do the snapshot and the doctor's check. The other four ways to capture `examples/21` still end with
status 0, and `analyze`, `correlate` and the report say the same of old admission captures as main does.

## The gates

- **Breaker**: a design pass (0 High, 6 Medium, 6 Low, all in the Decision) and one on the merged code, which found nothing new.
- **Verifiers**: the opus one held on a hollow export fixture, since fixed; both held on red walk seeds, triaged in `UX-2611`'s
  Outcome. None is from this change.
- **Guard-auditor**: one live behaviour had lost its guard with a deleted file, `--plan`'s slack reaching the Broker; it has one.
- **The seeded walk** lost eight seed tests to the new schedule; each has a scripted cell instead.

## Breaker Lows

None from the merged code.

## Agents

| role | model | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|
| breaker | opus-5-6 | UX-2611 | design pass: 0 High, 6 Medium, 6 Low, all taken in | 203k | 30 | 3.3 m | $1.73 |
| implementer | opus-5-6 | UX-2611 | the mode, code and harness removed; seeds searched twice; the catch-up with main | 4107k | 238 | 206.6 m | $31.76 |
| implementer | sonnet-5-6 | UX-2611 | advice, guides, examples and CI | 523k | 41 | 37.7 m | $2.08 |
| breaker | opus-5-6 | UX-2611 | merged code: 0 new finds | 218k | 53 | 22.6 m | $2.69 |
| verifier | opus-5-6 | UX-2611 | 1 hollow guard, 1 stale comment, 4 red seeds triaged | 1011k | 42 | 51.6 m | $5.79 |
| verifier | haiku-5-5 | UX-2611 | blind: the same red seeds, 3 stale mentions | 148k | 61 | 18.5 m | $0.32 |
| guard-auditor | haiku-5-5 | UX-2611 | about 141 guards: 1 gap closed, 3 spelling pins, 1 widened | 244k | 49 | 8.4 m | $0.62 |
| session | opus-5-6 | UX-2611 | designed the removal, merged two tracks, filed two rows, closed five | 1869k | 236 | 1228.7 m | $23.20 |

This document's commit ran with `BGA_SKIP_SELECTOR=1`: its dateline guard reads the first commit, which an uncommitted
document cannot have.
