# Round 231 - lane Q: the pool's withdraw, and grant order

Run on 2026-12-19 on `claude/project-thread-y82ctc`, base main `b1386cade`, design commit `4e4e15004`, head `8278d16c2`
before the close. Lane Q of the 2026-12-19 backlog overview. The closer followed the notes and changed no code; the
verifier and breaker passes are in the Agents table.

```text
closed        UX-2221 (a pending withdraw takes the patched scheduler's next release; guard red on M18, M19),
              UX-2141 (grant-order reading: auto costs the giant width 7.2 -> 5.8, wall unmoved; patched none; no guard)
open          UX-2140 (Acceptance's noharm leg not run; card to Ruslan), UX-2009 (Depends on UX-2354; the head is the remaining gap)
filed         UX-2350, UX-2351 (design-pass Lows, pre-existing), UX-2352, UX-2353 (merged-head Lows),
              UX-2354 (head cost on auto, the remaining gap of UX-2009), UX-2355 (auto-adm repeat 3 hung),
              UX-2356 (the arms' ticket count reads a key plane2/v4 dropped; Codex pass 1's container reading)
index         derived: `dev_close_task.py --counts` (printed, not committed)
```

## The withdraw (UX-2140, UX-2221)

A PoolController withdraw was not reaching the patched scheduler: a release handed its token to the same iteration's
harvest, so the pool stayed at 2 through 40 consecutive `withdraw_held busy_over` ticks (`run.sh w0 --jobserver-capacity
1`, main `b1386cade`). One Decision covers both rows: both own forms, `outside_load`, `own_demand` with its count and
quiet window, and a ticket FIFO outside the bind for a pending withdraw. The Decision's `Amended:` lines carry the
design passes' folded findings and the merged-head fixes.

Design gate: architect (opus, high) Decision; breaker pass 1 found one High (patched target over live sandboxes
drains on staging) and two Med and two Low; revised to patched own = pool + 1 against capacity; pass 2 found 0 Highs.
Implementer (opus, medium) built `4195aa3e8`, `bfdda6809`, `cc0e8297c`; fixture sonnet (high) built `76c81432e`.
Verifiers opus high and blind haiku high read the commits against the task files. Merged-head breaker: 0 Highs.
Review fix `49a8c66d2`; post-fix breaker: 0 Highs, 2 Low residuals. `23339da63` is the push-check fix for a declared
skip reason.

Acceptance read for UX-2221 (the closer's run on `8278d16c2`): `102 passed in 33.24s` for the two withdraw guard files.

## The reading (UX-2141, UX-2009)

bga-bench run 50519651313, CodSpeed x64 Ryzen 9950X, 8 of 16 vCPUs, head `3faba4d4f`, examples/13 (`mixed`, 3
repeats) and examples/21 (`grant`, `--builders 32`, 3 repeats):

| arm | wall, s | giant span/peak/width (repeat 1) |
|---|---|---|
| mixed off32 | 45.00 45.33 45.85 | 10.7/8/7.2 |
| mixed auto32 | 48.31 47.44 47.37 | 11.3/8/6.6 |
| mixed patched32 | 49.58 49.59 49.36 | 10.7/8/7.2 |
| grant off | 39.23 37.13 37.43 | 10.7/8/7.2 |
| grant auto | 36.96 36.84 36.64 | 12.8/8/5.8 |
| grant auto-adm | 49.94 49.63 (2 repeats) | 21.5/6/3.2 |
| grant patched | 39.03 39.12 (2 repeats) | 10.7/8/7.2 |

UX-2009: mixed auto32 against off32 went from +10.7 % (run 47990286182, giant eff 5.1) to +4.7 % (median 47.44 s
against 45.33 s), with the giant's effective width at 6.6. The remaining gap is the head UX-2354 names.

UX-2141: under auto the giant's width falls to 5.8 from off's 7.2 (span +20 %), the wall does not move (-1.6 %); patched keeps 7.2 (+4.4 %, ~1.6 s of it head).
Ranked admission (`BGA_ADMISSION=1`) loses 33 %. `UX-2142` (ranked grants) now has a giant-width reading under auto, not yet a wall one.

## Agents

Each row in `docs/audits/agent-runs.md` (`UX-1908`); priced by `dev_track_cost.py --ledger`. The session's row prices
the whole main transcript the closer was given.

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| architect | opus-5-5 | high | UX-2140, UX-2221 Decision | Decision with Proof; revised after breaker pass 1 | 341k | 55 | 42.8 m | $4.59 |
| breaker | opus-5-5 | high | UX-2140, UX-2221 design passes 1-2 | pass 1: 1 High; pass 2: 0 Highs | 288k | 53 | 50 m | $4.04 |
| implementer | opus-5-5 | medium | UX-2140, UX-2221, review fix | 4195aa3e8, bfdda6809; mutation tables red; 49a8c66d2 | 704k | 181 | 163.3 m | $14.76 |
| implementer | sonnet-5-5 | high | UX-2141 fixture | 76c81432e: examples/21-grant-order and the grant leg | 69k | 22 | 137.7 m | $0.41 |
| verifier | opus-5-5 | high | UX-2140, UX-2221 verify | F1 (a6, a8 in the second file); hold on 3 Lows | 111k | 41 | 154 m | $1.85 |
| verifier | haiku-5-5 | high | UX-2140, UX-2221 blind verify | blind pass; findings not recorded in the close notes | 81k | 26 | 139.8 m | $0.04 |
| breaker | opus-5-5 | high | UX-2140, UX-2221 merged head | 0 Highs; 2 Med, 2 Low (UX-2352 filed) | 145k | 55 | 142.9 m | $2.90 |
| breaker | opus-5-5 | high | UX-2140 post-fix | 0 Highs; 2 Low residuals | 94k | 41 | 171.9 m | $1.73 |
| session | opus-5-5 | unknown | lane Q close | UX-2221, UX-2141 closed; UX-2140, UX-2009 open | 320k | 138 | 273.9 m | $10.03 |
