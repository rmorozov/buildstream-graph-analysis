# Round 345 - the 0.10.0 release: the walk, and the gate it found open

Run on 2026-12-28 on `claude/project-thread-fdl2z6`, base main `acd1462e9`. Ruslan asked for the batch that ends the wait for the pilot; this lane is its release.

```text
closed        UX-4160 (filed here, High), UX-4163 (0.10.0 extending, 2017 → 2251)
filed, open   UX-4161 (Medium), UX-4162 (Low); UX-4164 to UX-4179 unused
index         derived: `dev_close_task.py --index` and `--counts` (printed, not committed)
```

## The walk

Seed 13 on `acd1462e9`, in [`walk-seed-13.md`](walk-seed-13.md): eleven real builds in one store, which is what showed the gate's fault. The walks before it held two or three.

## The gate

A class's band took the words of `UX-170`, whose runs are all of one commit: a time that the baselines reached is noise. A class's runs are of many commits, so one slow change excused the next one, and as
`@class` it was the next one's baseline ([`UX-4160`](../backlog/scenarios/UX-4160-a-slow-change-built-twice-passes-the-class-gate.md)). The rule was judged on simulated builds and on published freedesktop-sdk captures.

The first version failed every such build. Round 344's rehearsal ran it on 16 reviews that nobody had slowed: 12 red, where main had 8, for a review that builds more takes longer.
So an earlier slow build excuses the next one still, unless a build inside the band built all the same elements.

## The release

The Unreleased section stands under "In detail"; the head is new. The part of the walk that rounds 343 and 345 moved was repeated on real builds before the cut.
`TestEveryVersionedReleaseIsTagged` is red until the tag `v0.10.0`, which is Ruslan's. It goes on the branch's last commit, behind the cut of `UX-4163`, with what Codex found in it.

## Agents

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| walker | sonnet-5-6 | high | UX-4160 | walk seed 13, driving half: report, three new filings | 197k | 65 | 15.6 m | $1.68 |
| researcher | sonnet-5-6 | low | UX-4163 | architecture review 74, reading half: four findings and two minor ones, all fixed | 131k | 18 | 1.5 m | $0.52 |
| session | opus-5-6 | - | UX-4160, UX-4163 | the class gate repaired; the walk judged; the 0.10.0 cut | 1257k | 254 | 1116.8 m | $20.95 |

No verifier ran: Codex read PR 588 and found four faults, each fixed and held by a test: a damaged old capture ended the comparison, a slow history had its traces decoded again and again, and the reader written against that believed a cut trace and saw no build in a Chrome trace. The analysis's own reader replaced it.
