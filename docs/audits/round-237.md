# Round 237 - lane C, "cheaper rounds": UX-2410, UX-2413, UX-2414 closed, UX-2412 open, UX-2470 and UX-2471 filed

Run on 2026-12-20 on `claude/project-thread-cw6lll`, base main `5e09bdf53`. Lane C of the 2026-12-20 backlog overview;
it merges after lanes F and T. Each row was shaped by an architect, built in a worktree track, read by a sonnet
verifier and a blind Haiku one; the close is the session's.

```text
closed        UX-2410 (a PR's new tests meet the floor Python and load), UX-2413 (registers derived or frozen),
              UX-2414 (breaker Lows one line; Highs before Lows)
open          UX-2412 (bst-tests on a PR runs only what skips without bst) - its runner reading is owed
filed         UX-2470 (the size ledger is a seventh shared register), UX-2471 (a closed chunk merges only under union)
index         derived: `dev_close_task.py --index` and `--counts` (printed, not committed)
```

## What a lane writes now (UX-2413)

Its task files, `docs/audits/round-N.md`, `docs/audits/runs/round-N.md`, and an appended row in the last closed chunk.
The open index, the round register and the area pages are derived and published to records by `area-pages-publish`;
`agent-runs.md`, `directions-history.md` and the audits README's round list froze at 236.

## The CI rows (UX-2410, UX-2412)

The `new-tests` job reddened both replayed pre-fix commits (UX-2181 on 3.11, 5 failures; UX-2002 under six burners,
1 run in 8) and passed both fixes (30 of 30 runs on UX-2002's). `bst-tests` on a pull request runs 59 bst-gated ids
beside the pinned 56 instead of the whole suite a second time per image.

## The gates

- **Verifiers**: sonnet held UX-2410 (the file list leaked through `PYTEST_ADDOPTS` into nested pytest) and UX-2414
  (an unnormalised key, a guard red under the closed-reader rule); the blind Haiku pass held the burner spawn window
  and an arealess Low. Each is fixed with a mutation that reddens.
- **No breaker**: no systems code. **push-check**: 3 failed of 20,935 on the first run; this document clears one,
  and the two others passed on re-run (102 passed).

## Agents

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| architect | opus-5-5 | high | UX-2410, UX-2412 Decision | shaped both; replay commits named | 101k | 42 | 26.3 m | $1.86 |
| architect | opus-5-5 | high | UX-2413 Decision | shaped; quality_reference deferred (UX-2470) | 72k | 27 | 17.1 m | $1.13 |
| architect | opus-5-5 | high | UX-2414 Decision | shaped; Area granularity question, kept Area | 62k | 27 | 15.5 m | $0.87 |
| implementer | sonnet-5-5 | high | UX-2413 track 1 | 64d18a7b2: runs fragments, register derived, three frozen; 11 mutations red | 182k | 78 | 44.7 m | $1.89 |
| implementer | sonnet-5-5 | high | UX-2414 part 1 | 4e662ecf9: Lows one line until seen twice; 4 mutations red | 160k | 57 | 58.6 m | $1.07 |
| implementer | sonnet-5-5 | high | UX-2412 | 6097c074e: bst_job lane, 58 ids; 5 mutations red | 704k | 61 | 95.4 m | $2.59 |
| implementer | sonnet-5-5 | high | UX-2410 | 334e0f65b: new-tests job; UX-2181 replay red then green; 5 mutations red | 358k | 65 | 84.6 m | $1.75 |
| implementer | sonnet-5-5 | high | UX-2413 track 2 | 7fedd382c: open index derived, README table out; 5 mutations red | 365k | 91 | 84.9 m | $2.76 |
| implementer | sonnet-5-5 | high | UX-2414 parts 2-3 | 7e85ab31d: --open parks 117 Lows, outranked(), --over-high; 6 mutations red | 66k | 37 | 111.7 m | $0.58 |
| verifier | sonnet-5-5 | high | UX-2410, UX-2412 verify | hold 2410: PYTEST_ADDOPTS leaked into nested pytest (fixed 4bc8e4f52); pass 2412, busybox case (fixed 00fbc6ecb) | 94k | 45 | 114.3 m | $0.82 |
| verifier | sonnet-5-5 | high | UX-2413, UX-2414 verify | pass 2413 with merge=union finding (UX-2471); hold 2414: key not normalised, guard red (fixed ccd4161a1) | 117k | 62 | 135.3 m | $1.09 |
| verifier | haiku-5-5 | high | UX-2410..2414 blind verify | holds: burner spawn window (fixed c2659aad6), arealess Low (fixed ccd4161a1), Outcomes and replays owed | 165k | 56 | 135.1 m | $0.36 |
| session | opus-5-5 | unknown | lane C: UX-2410, 2412, 2413, 2414; filed UX-2470, 2471 | round 237 closed at the first push; 2412 waits on its runner reading | 287k | 161 | 177.6 m | $10.84 |
