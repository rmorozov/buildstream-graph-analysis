# Round 320 - the 0.9.0 cut

Run on 2026-12-25 on `claude/project-thread-7y12fl`, base main `aa8cbf58f`. Ruslan asked for the release list the same day. No closer ran: one row, moved by
the session.

```text
closed        UX-3720 (0.9.0 extending, 1622 → 2017)
filed         UX-3720, UX-3721..UX-3724 (walk seed 12); UX-3725..UX-3729 unused
index         derived: `dev_close_task.py --index` and `--counts` (printed, not committed)
```

## The gates

- **Walk**: seed 12 on `0e8e0747d`, in [`walk-seed-12.md`](walk-seed-12.md), after the candidate `b8e3ed9d3`; round 321, merged later, moved no file the candidate is read from. The first release walk on real builds: BuildStream 2.8.1 under bwrap,
  both planes. No crash and no wrong figure; four Low rows on messages and exit codes.
- **Review**: review 69 at marker 2006 covers it; the release guide asks for one at or after 1622.

## The notes

The Unreleased section had grown to about 290 lines, and its contract delta counted two contracts and three commands where five of each had landed. No guard reads
that sentence: the derivation reads the state block, which was right. The release opens with six points, a delta counted from the two states, and the
upgrade note as a list of what a script or a gate must check. The Unreleased paragraphs follow unchanged under "In detail".

**Codex** on `7b52d852f`: one finding, the guard's output described and not pasted; it is in `UX-3720`'s Outcome now.

## Agents

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| walker | sonnet-5-6 | high | UX-3720 | walk seed 12, driving half: report, four new filings | 111k | 28 | 6.1 m | $0.65 |
| session | opus-5-6 | - | UX-3720 | the cut, made twice: the base moved to take in round 321 | 515k | 68 | 102.3 m | $6.45 |

## The tag

`TestEveryVersionedReleaseIsTagged` is red until `v0.9.0` names the commit of `UX-3720`. The tag is Ruslan's.
