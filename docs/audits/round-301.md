# Round 301 - which graph change to make first, and whether a header holds still

Run on 2026-12-24 on `claude/project-thread-ekjt3t`, base main `1f34b7ef1`. Ruslan queued this lane, early cutoff, from the backlog overview.

```text
closed        UX-1804, how often an upstream's interface files change, and which are version stamps
              UX-1815, graph changes ranked, each priced after the ones above it
filed, open   UX-3470, the ranking leaves out weak edges, detached tests and the cost of an added element; UX-3471..UX-3489 unused
index         derived: `dev_close_task.py --index` and `--counts` (printed, not committed)
```

## What a reader sees

`bga moves` ranks the changes to a project's graph by the rebuilds they would have spared over its git log. On freedesktop-sdk five ties clear 1% and take a
year's 443,985 builds to 414,217 (-6.7%). It also says where an early cutoff could pay at the very most: 61.3% everywhere, 4.3% at the best single element,
20.5% at the best ten.

The overview asked for the build tools' ceiling per element. It is spread thin: stopping at the 18 tools spares 2.4%, at the 438 elements that build-depend
on one 33.6%. So it is one mechanism for all of them, not a list of snapshots.

`bga interface-churn` reads an upstream's history. In `v6.18..v6.18.41` the kernel's exported headers changed in 15 of 41 stable releases, the `Makefile` in
all 41: a version stamp.

## Checks

- **Verifier**: `UX-1804` passes. `UX-1815` was held on three Highs, all of them sentences or figures about a real capture: consumers said to have read more
  that nobody had read, a tie named by one of the files it cuts, recc never on the critical path. Its own replay model found no price wrong. All fixed.
- **Mutations**: 39 of 40 red; the one left asks git for more and changes no answer.
- **Codex**, one Medium: with `--full-builds`, a move that only shortens the critical path was ranked and called unmeasured at once. Fixed.
- **Not measured**: whether any output does come out unchanged. That needs a pair of captures.

## Agents

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| verifier | sonnet-5-6 | high | UX-1804, UX-1815 | PASS on one, HOLD on one: 3 High, 5 Mediums, 5 Lows; all fixed | 150k | 42 | 9.1 m | $1.15 |
| session | opus-5-6 | unknown | UX-1804, UX-1815 | designed, built, read on fdsdk and on Linux | 641k | 128 | 43.5 m | $11.54 |
