# Round 223 - the 0.7.2 and 0.8.0 cuts: UX-2194, UX-2196..UX-2198 closed

Run on 2026-12-15 on `claude/project-thread-qm532u`, base main `78f1d598`. Ruslan asked for a 0.7.2 release, and
on 2026-12-16 for 0.8.0 after #423. No closer ran: four rows, moved by the session.

```text
closed        UX-2194 (0.7.2 patch, 1610 → 1615) UX-2196 (superseded by UX-2224) UX-2197 (flags in the state)
              UX-2198 (0.8.0 extending, 1615 → 1622)
filed         UX-2193 (walk seed 10), UX-2195 (a seeded relay fault the re-run hit), UX-2199..UX-2201 (walk seed 11)
index         derived: `dev_close_task.py --counts` (printed, not committed)
```

## The gates

- **Walk**: seed 10 on `78f1d598`, after the candidate `7d7f6b55` (`UX-2187`), in `walk-seed-10.md`. No bst or bwrap
  here, so `same_build_twice_cold` and `nested_junctions` stood in. `UX-2188`'s namesake line held on a hand-made
  top-level namesake; a short name only a junction ships is offered its full name but exits 0, as does a name in no
  project, which the guide calls refused: `UX-2193`.
- **Review**: review 51 at marker 1614, over the 14 rows closed since 1600. `UX-2188` added an optional `namesakes` key
  to `blast/v2` and `whatif/v1`; no id, command or flag moved, so the kind stays `patch` and the head says the key.
  `UX-2054` sits on no round's `closed` line (an instance on `UX-1902`); `round-221.md` said a closer ran (fixed).

## After the tag

The re-run after `v0.7.2` cleared the tag clauses and met two reds the diff does not touch. `test (3.12)` hit a
seeded relay fault naming an occurrence its walk never reached (`UX-2195`, filed). Both `bst-tests` jobs went red on
`test_the_same_report_confirmed_clears_it`: main's adopt had recorded round 221's bst-gated
`test_a_bare_log_keeps_its_junctioned_target.py` as fast where it skips, the picker took it as its small file, and
on a `bst-tests` runner it ran real `bst` for 2.0 s. `UX-2196` skipped bst-gated files in the picker; #423 landed the
same fix first as `UX-2224`, so the catch-up kept main's.

## The catch-up

#423 merged first (`2346e988`) and named its round 222 too, so this round is 223. It also adds `--bst-patch`, a new
flag after 0.7.2's state; 0.7.2 stays the state at its cut commit `b0641c456`, which `v0.7.2` names (Ruslan's call).

## 0.8.0

`derive()` read contracts and commands only, so `--bst-patch` derived `patch`. `UX-2197` records flags (`bga`'s parser
plus `CAPTURE_RUN_BGA_FLAGS`, 144 at `b0641c456`, 145 now) and 0.7.2 carries its own before it froze. Walk seed 11 read
the launcher on pip 2.8.2 and 2.5.0 venvs and filed `UX-2199`..`UX-2201`; review 52 (marker 1620) found round 223's
merge-added document invisible to its dateline guard (waived) and `UX-2224` on no `closed` line (fixed).

## Agents

Each row in `docs/audits/agent-runs.md` (`UX-1908`); the session's own is an estimate.

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| general-purpose | sonnet-5-5 | high | walk seed 10, driving half | report; one new filing | 111k | 32 | 3.8 m | $0.42 |
| researcher | sonnet-5-5 | high | review 51 | one key for the head, two register drifts | 71k | 40 | 5.0 m | $0.27 |
| session | opus-5-5 | unknown | the cut | round closed | 250k | 60 | 35 m | $5.00 |
| general-purpose | sonnet-5-5 | high | walk seed 11, driving half | report; three new filings | 99k | 32 | 4.0 m | $0.37 |
| researcher | sonnet-5-5 | high | review 52 | one red guard, two register drifts | 93k | 32 | 5.2 m | $0.35 |
| session | opus-5-5 | unknown | the catch-up, UX-2197, the 0.8.0 cut | round closed | 300k | 70 | 60 m | $6.00 |

## The tag

`TestEveryVersionedReleaseIsTagged` red until `v0.7.2` named the cut commit, and reds again until `v0.8.0` names
`UX-2198`'s; the push carried
`BGA_SKIP_PUSH_GATE=UX-2194` on Ruslan's word for those three clauses only, and the tag is his.
