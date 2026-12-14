# Round 210 - the DTLTO lane, round two: UX-1814, UX-1861, UX-1864, UX-1865 closed; UX-1860 reopened

Run on 2026-12-07 on `claude/project-thread-jut92e`, base #399's head `570c5aedf` (round 207), then main `c2dfb202`
merged in (`8ad801dce`). Round 208 went to the recc lane, so this lane's round number is 210 (`7fd851140`). The
closer (`UX-1039`) moved no rows: the four closes and the reopen were moved by the session before this step.
The gate (`make push-check`) and the push are the session's; this document is written before them.

```text
closed        UX-1814 UX-1864 UX-1865 UX-1861 (four rows; moved in closed/0013.md)
reopened      UX-1860 (taken out after breaker pass 2, back to the architect; Not Started)
filed         UX-1950 UX-1951 UX-1952 UX-1953 (round-210 residuals); UX-1955 UX-1956 (brk401)
breaker fix   UX-1954 (brk401, closed)
index         derived: `dev_close_task.py --counts` (printed, not committed)
```

## What closed

- `UX-1814`: the persisted ThinLTO cache reruns 2 of 13 backends on a one-module relink, 3.56 s against 12.66 s
  for the base; with no change it reruns 0 backends in 0.05 s.
- `UX-1864`: a reused reaper pid gave two records where base gave one 1.125 s record spanning two processes; the
  missing-start guard is the verifier's hold, answered before the close.
- `UX-1865`: an 8150/9000-byte element closes by its reap END, where base dropped the END past `ROW_MAX`.
- `UX-1861`: a wrapper that execs the static `bga-token` closes by its own `src=self` END.

## The design gate

The architect wrote one Decision per row for `UX-1860`, `UX-1861`, `UX-1864` and `UX-1865`, each with `Proof:`
(`UX-1904`). The breaker's design pass attacked them as `## Attacks`: 1 High (an `_exit` END's status read as
the spine's, reproduced) and 9 Medium, and the Decisions were amended before any track was built
(`dev_breaker_due.py --design`).

## The passes

- Pass 1 (`UX-1860`): 1 new High. The `_exit` END turned a seccomp program's exit into SIGSYS; the mechanism was
  re-decided by the architect and rebuilt, not patched.
- Pass 2 (`UX-1860`): 4 new Highs, all hangs at exit in the lane's own code. Under `UX-1905` the pass budget is
  spent: `UX-1860` is taken out (`ec7fd04c8`), its hook.c equals `92dbc0790`'s, and its third Decision block
  awaits Ruslan's call on unwrapped links. It is reopened (`e4ff4a62f`).

## Verifier holds

- `UX-1864`: the missing-start guard (answered; closed).
- `UX-1860`: the CI skip and the two-thread race (answered in the track; the row then went to pass 2).
- `UX-1861`: a hold on the size ledger; the grown files were adopted (`aa79e9026`) and the row closed.
- `UX-1865`: verifier passed.

## Residual rows

`UX-1950` (a signal after `bga-token`'s own END on a failed exec writes exit 127 where the kernel says signal),
`UX-1951` (a wrapper's zero-second `--help` probe counts as a work process), `UX-1952` (a wrapped lld that leaves
by `_exit` keeps no exit status), `UX-1953` (the namespace guards skip on a runner that refuses `unshare`, with
nothing said). `UX-1860` remains open for Ruslan's decision on unwrapped links.

## After the steward's breaker on #401

`brk401` on `89c1c55a`: `UX-1954` (Medium, a waitid-refusing filter hung `reap()`) fixed by a `waitpid` fallback,
guard `test_a_refused_waitid_reaps_by_wait4.py`, 8 red under the fallback removed; `UX-1955` and `UX-1956` (Lows,
getppid and close under KILL filters) filed. The finding on the hook's destructor under a self-installed filter is
`UX-1860`'s, won't-fix. The session made the fix without a track; its time is in the session row.

## Deviations

- `UX-1860` did not close this round. Two passes with a new High in its code sent it back to the architect under
  `UX-1905`, as the gate requires; it is not a failure of the close.
- The fixture re-record (`d523f2e75`) was one shared step for `UX-1860`, `1861`, `1864` and `1865`; its ledger row
  has no single task id, so `test_a_merged_track_names_its_verifier.py` reds on it until the session names one.
- The session's row is priced at this close, before the gate and the push, so it reads low; the same caveat as
  round 207.

## Agents

Costs from `dev_track_cost.py --ledger`, each row in `docs/audits/agent-runs.md` (`UX-1908`). Effort was not
recorded in the transcripts and is `unknown`, as in round 207.

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| architect | opus-5-5 | unknown | `UX-1860`/`1861`/`1864`/`1865`, 4 invocations | Decisions with `Proof:`; `UX-1860` reopened | 595k | 52 | 185.4 m | $5.74 |
| breaker | opus-5-5 | unknown | design pass, four rows | 1 High, 9 Medium; Decisions amended | 130k | 36 | 14 m | $2.84 |
| implementer | opus-5-5 | unknown | `UX-1864` (+ review fix) | closed | 610k | 145 | 62.6 m | $8.90 |
| verifier | opus-5-5 | unknown | `UX-1864` | hold: missing-start guard, answered | 98k | 71 | 12.9 m | $2.05 |
| implementer | opus-5-5 | unknown | `UX-1860` (+ review fix) | built; taken out after pass 2 | 330k | 81 | 41.3 m | $4.00 |
| implementer | opus-5-5 | unknown | `UX-1865` | closed | 94k | 34 | 15.1 m | $1.03 |
| verifier | opus-5-5 | unknown | `UX-1865` | pass | 39k | 27 | 3.1 m | $0.65 |
| verifier | opus-5-5 | unknown | `UX-1860` | hold: CI skip and two-thread race | 78k | 55 | 9 m | $1.61 |
| implementer | opus-5-5 | unknown | `UX-1861` | closed | 161k | 54 | 18.2 m | $2.03 |
| verifier | opus-5-5 | unknown | `UX-1861` | hold on sizes, adopted | 149k | 44 | 15.4 m | $1.63 |
| implementer | sonnet-5-5 | unknown | fixture re-record | dtlto_link fixtures re-recorded | 67k | 43 | 5.4 m | $0.52 |
| breaker | opus-5-5 | unknown | `UX-1860` pass 1 | 1 new High (`_exit` END, SIGSYS) | 127k | 86 | 14.7 m | $3.42 |
| implementer | opus-5-5 | unknown | `UX-1860` review fix 2 | review fix 2 | 125k | 65 | 23.1 m | $2.67 |
| breaker | opus-5-5 | unknown | `UX-1860` pass 2 | 4 new Highs, all hangs at exit | 75k | 36 | 7.7 m | $1.41 |
| implementer | sonnet-5-5 | unknown | `UX-1860` take-out | taken out, `ec7fd04c8` | 211k | 42 | 37.5 m | $0.91 |
| session | opus-5-5 | unknown | `UX-1814`, `1864`, `1865`, `1861` closed; `UX-1860` reopened; `UX-1950`..`1953` filed | rows moved; this document | 262k | 131 | 224.3 m | $7.90 |

Subagent runs total $39.41; with the session's $7.90, the round's priced runs total $47.31.
