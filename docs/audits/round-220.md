# Round 220 - main green on the 3.11 floor, and the 0.7.1 cut: UX-2181..UX-2185 closed

Run on 2026-12-14 on `claude/project-thread-0l7sup`, base main `17ddc049`. Ruslan asked for main's fixes and then a
0.7.1 release. No closer ran: five rows, moved by the session.

```text
closed        UX-2181 UX-2182 UX-2183 UX-2184 (main's cells) UX-2185 (the cut, 0.7.1 patch, 1567 → 1610)
filed         none open (walk seed 9 filed nothing)
index         derived: `dev_close_task.py --counts` (printed, not committed)
```

## Main's cells

main's last three push runs (`59e80833`, `b3e95b03`, `17ddc049`) and two scheduled Timing runs were red in four classes:

- `test (3.11)`: five no-/proc and noexec cells of the minted-pool walk, `os.unshare` being 3.12+; reproduced in a local
  3.11 venv (5 failed, then 5 passed), `UX-2181`.
- Timing on 3.12: four of those cells, but for a missing AppArmor sysctl step, not 3.11; `UX-2182` adds the step and a
  guard over every job that runs `make test`.
- One TLS EOF from cache.nixos.org each on `17ddc049` 3.12 and `b3e95b03` 3.11; `_read` retries now, `UX-2183`.
- One J4 spawn overshoot on `17ddc049` 3.14 (0.63 s against 0.5 s, with a literal 0.0 run queue); the spawn window
  subtracts the run queue as `UX-2002`'s stop window does, `UX-2184`.

Pull requests still run the primary Python alone (Ruslan's 0.6.2 choice), so a 3.11-only red reaches main unseen.
That is reported, not changed.

## The walk

Seed 9 on `17ddc049`, after the candidate `fde8c8c2` (`walk-seed-9.md`): no new filing; seed 8's `UX-1998`..`UX-2001`
still open and named in 0.7.1's head. Review 50 (marker 1600) was already past 0.7.0's marker 1567.

## Agents

Each row in `docs/audits/agent-runs.md` (`UX-1908`); the session's own is an estimate.

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| general-purpose | sonnet-5-5 | medium | walk seed 9, driving half | report; no new filing | 77k | 13 | 1.6 m | $0.29 |
| session | opus-5-5 | unknown | main's four cells, the cut | round closed | 400k | 110 | 80 m | $8.00 |

## The tag

`TestEveryVersionedReleaseIsTagged` reds until `v0.7.1` names the cut commit; the tag waits for main's push run to be
green on all four Pythons, and is Ruslan's.
