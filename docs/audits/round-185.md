# Round 185 - jobserver lane 1: five rows closed, six filed, UX-1544 closed by UX-1534's key

Run on 2026-12-04 on `claude/project-thread-w9dobj` (lane 1 of the jobserver robustness lanes): 18 commits over base
`096c0fd03`, head `ec25489ff`. The gate (`make push-check`) and the push are the session's; this document is written
before them.

```text
closed        UX-1533 UX-1534 UX-1544 UX-1547 UX-1552 (five rows; UX-1544 is fixed by UX-1534's key)
filed         UX-1581 UX-1582 UX-1583 UX-1584 UX-1585 UX-1586 (six rows)
index         derived: `dev_close_task.py --counts` (printed, not committed)
```

## What closed

The five rows moved to Done in their own commits; this close verified them and did not re-run `--move`.

- `UX-1533`: a leaked row closes only the acquires through its seq (`f1796f88f`).
- `UX-1534`: a holder is keyed by its process start time too (`f7d9be537`). Review: the helper writes only its own
  pid's start (`6c3ee07a4`). Breaker: a start read on another clock proves no death (`d792eb0a4`, pass 1); every start
  on the initial time namespace's clock (`552f10ffd`, pass 2).
- `UX-1544`: class H is `UX-1534`'s reused sandbox key, replayed and pinned (`5884e6eb3`); the two class-H replays
  balance (`45f540ab4`); its closed row, the first of chunk 0012 (`51e568607`).
- `UX-1547`: a `/proc` entry is read whatever its euid; only the dead are refunded (`845046e2e`). Verifier hold: a
  refused ns link is unknown for its pairs alone (`27c62ea2c`). Re-verify hold: a parent places a blind process only
  if provably its (`2bc371cf6`).
- `UX-1552`: a closed row's token count closes the same holds in both readers (`1da84abd3`). Review: closing rows and
  refunds stay within one element (`2ce2501ae`). Breaker: an audit settles every element's holds on a dead key
  (`cb4710abb`, pass 1).

## What is open

Nothing from this lane stays open. The six filed rows are Not Started.

## Filed

- `UX-1581` (Medium): under `hidepid=2` a live holder of another euid is refunded (`27c62ea2c`).
- `UX-1582` (Low): a scan reads every other-euid `/proc` entry twice (`27c62ea2c`).
- `UX-1583` (Low): a `release` on a reused key closes the newest hold in the tail and the oldest in the summary
  (`99a3ac233`).
- `UX-1584` (Low): a relay row costs every hold open on its key, in both readers (`0104cb4e3`).
- `UX-1585` (Medium): the harness never compares its ledger readers (`0104cb4e3`).
- `UX-1586` (Low): a reused key's final row books an exit-paid hold as outstanding (`ec25489ff`).

## Pipeline

- Two `opus` implementer tracks in worktrees. Track A: `UX-1533`, `UX-1534`, `UX-1544`, `UX-1552`. Track B: `UX-1547`,
  `UX-1544`. Merged as `599318655` (`claude/lane1-b` into `claude/lane1-a`).
- Verifiers per track: `opus` and blind `haiku`. `UX-1547` was read by `opus` twice (holds `27c62ea2c`, `2bc371cf6`)
  and by `haiku` once. Track A's two verifiers both held on `UX-1534` and `UX-1552`; the holds are fixed in the commits
  above.
- Breaker: pass 1 and pass 2 on the lane head, against `UX-1534`, `UX-1547`, `UX-1552`. Each finding was answered with
  a fix and a pin. No pass 3, per the steward's one-pass rule.

## Walk

The figures below are the session's; the walk command and fixture are not in the close brief, so they are cited as
reported.

```text
base 096c0fd03                              0 red of 3000 seeds
lane head, before breaker fixes             0 red over seeds 0..9000
breaker passes                              seeds 9000..21000 clean
after the last fix                          0 red over seeds 0..3000
```

## CI

Not run at this close. The gate is the session's (fixing guide §7a, step 7).

## Open at the close

- `UX-1544` is named by both implementer tracks, and no verifier row of this round names it. The ledger pairing guard
  (`test_a_merged_track_names_its_verifier.py`) reds on it until a verifier row, or a recorded decline in the task file,
  says why.
- The `haiku` verifier row for `UX-1547` has no recorded outcome in the close brief.

## Agents

Ledger rows: `docs/audits/agent-runs.md`, 9 rows for round 185. Tokens, tool calls, wall and cost are `n/a`: the close
brief carried no figures, and `dev_track_cost.py --list` found no transcripts. Effort is `unknown` for the same reason.

| role | model | effort | task | outcome | cost |
|---|---|---|---|---|---|
| implementer | opus | unknown | track A: `UX-1533`, `UX-1534`, `UX-1544`, `UX-1552` | merged | n/a |
| implementer | opus | unknown | track B: `UX-1547`, `UX-1544` | merged | n/a |
| verifier | opus | unknown | `UX-1547`, first read | HOLD, fixed in `27c62ea2c` | n/a |
| verifier | opus | unknown | `UX-1547`, re-verify | HOLD, fixed in `2bc371cf6` | n/a |
| verifier | haiku | unknown | `UX-1547` (blind) | outcome not recorded | n/a |
| verifier | opus | unknown | track A: `UX-1533`, `UX-1534`, `UX-1552` | HOLD on `UX-1534`, `UX-1552`; fixed | n/a |
| verifier | haiku | unknown | track A (blind): `UX-1533`, `UX-1534`, `UX-1552` | HOLD on `UX-1534`, `UX-1552`; fixed | n/a |
| breaker | opus | unknown | pass 1 of 2: `UX-1534`, `UX-1547`, `UX-1552` | findings fixed in `d792eb0a4`, `cb4710abb` | n/a |
| breaker | opus | unknown | pass 2 of 2: `UX-1534`, `UX-1547`, `UX-1552` | finding fixed in `552f10ffd`; no pass 3 | n/a |
