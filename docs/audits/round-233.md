# Round 233 - lane S: the pool off a closed stdio: UX-2063 and UX-2290..UX-2296 closed, UX-2392 filed

Run on 2026-12-19 on `claude/project-thread-bxsyvq`, base main `b1386cade`, head `c63b5f50d`. Lane S of the
2026-12-19 backlog overview. The eight rows were moved by the session with `dev_close_task.py --move --note-file`
before this closer ran; this closer wrote the round document and the ledger rows, and no row was moved again.

```text
closed        UX-2063 (a gated make's pool on a closed stdio: lifted at make's own open, pipe and dup in jsgate,
              and held by `stdio_hold` for an ungated make in token.c and `as --hold`),
              UX-2290..UX-2296 (filed in round 228, closed here by the same lift)
filed         UX-2390 (Low, a relayed 4.4.1 with fds 1+2 closed under -O lets a recipe write stderr),
              UX-2391 (Med, pre-existing: a dead pair as the last auth word lets a gated make run past its pool),
              UX-2392 (Low, pre-existing: __openat_2 and __openat64_2 are not wrapped, so a fortified openat lands on fd 0)
index         derived: `dev_close_task.py --counts` (printed, not committed)
```

## The fix

The pool is decided at make's own `open()`, `pipe()` and `dup()` of its auth path, where jsgate already runs, not
before `main`. A make that is gated and holds a closed stdio is lifted there. An ungated make, which cannot be
lifted, is held by `stdio_hold` (`tools/jobserver/client/token.c`); `as --hold` runs through the same hold.

Commits on the branch (`git log --oneline b1386cade..HEAD`): `7ea70d018`, `644bc9485` (the Decision and its revision),
`1c2358371`, `5cd49ba60`, `223b18d9e`, `e994dd00c`, `1a544f2ad`, `f3991ea4b`, `0ef09568b`, `35cbdfd93`, `572278657`,
`316ca0b99`, `b9c799cbc`, `c63b5f50d`, `3910d5dfa` (UX-2392).

## Reviews

- Breaker design pass on the Decision: 0 new High.
- Architect review of the Decision.
- Breaker build pass on the lane's code: 0 High. One Med, folded into UX-2390; two Lows, fixed in `35cbdfd93`.
- Breaker pass on the fix `35cbdfd93`: 0 new; UX-2392 filed.
- Opus verifier: 7 of 8 PASS. The UX-2063 record HOLD was answered in `c63b5f50d`.
- Blind Haiku verifier: UX-2292 HOLD, answered in `572278657`. The filed cell did not reproduce; the guard is a pin
  of the behaviour, not a reproduction of the filed defect, and the Outcome now says so.

## Known cost

- `tests/unit/test_a_make_with_stdio_closed_keeps_its_pool_off_stdio.py` went from 26 tests, 29.2 s in the CI
  reference, to 386 tests, 433.6 s summed (147 s wall at `-n 3`).
- `dev_tier_drift` reports x15.6 for it.
- On main's push the drift gate will warn, then go red on a second run, until the records are republished.

## Agents

Each row in `docs/audits/agent-runs.md` (`UX-1908`). Figures the brief gave; the cost is unknown to this closer, since
no transcript is in the container, and is `—` (the ledger's unknown) rather than a guess.

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| architect | opus-5-5 | high | lane S review | review of the Decision | 78k | 15 | 3.3 m | — |
| breaker | opus-5-5 | unknown | design pass on the Decision | 0 new High | 145k | 51 | 15.5 m | — |
| implementer | opus-5-5 | medium | lane S build: jsgate lift, `stdio_hold` | the fix commits | 340k | 191 | 153.8 m | — |
| verifier | opus-5-5 | unknown | opus verifier, lane S rows | 7 of 8 PASS; UX-2063 HOLD answered | 145k | 69 | 30.4 m | — |
| verifier | haiku-5-5 | high | blind Haiku verifier | UX-2292 HOLD answered; the filed cell did not reproduce | 131k | 34 | 11.5 m | — |
| breaker | opus-5-5 | medium | build pass on `35cbdfd93` | 0 High; Med folded into UX-2390, two Lows fixed | 144k | 63 | 21.5 m | — |
| breaker | opus-5-5 | medium | fix pass on `35cbdfd93` | 0 new; UX-2392 filed | 45k | 21 | 3.1 m | — |
| closer | haiku-5-5 | medium | round 233 close | this document, ledger rows | — | — | — | — |
| session | opus-5-5 | unknown | lane S: eight rows closed, three filed | round closed | — | — | — | — |
