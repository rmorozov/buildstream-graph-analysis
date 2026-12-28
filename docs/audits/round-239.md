# Round 239 - UX-1800, UX-1801: blast radius priced by how often a key changes; UX-2510 filed

Run on 2026-12-22 on `claude/project-thread-eoorw6`, base main `400aa292e`. Lane B of the 2026-12-22 overview, Ruslan's
"B only". One architect for both rows, one sonnet track, two serial rows on the same files.

```text
closed        UX-1800 (`bga churn`, `churn/v1`), UX-1801 (`bga churn --run`)
filed         UX-2510 (the shared `element_path` default is not BuildStream's)
index         derived: `dev_close_task.py --index` and `--counts` (printed, not committed)
```

## The reading

freedesktop-sdk at cc867253, a year: 443,985 re-keyed builds over 2,574 replayed commits, 226 of them re-keying at
least half of 1,094 elements. With the cold capture's 126 durations 2.3% of those builds are priced; within it
`bootstrap/build/python3.bst` costs the most (66.5 h) and build tools carry 60.0% of the time, 39.2% of the builds.

## The oracle changed the acceptance

The filed figures were the prototype's. `bst show` of BuildStream 2.8.2 at sampled commits and their parents gives the
elements whose full key moved, so the reader is held to the keys and not to the prototype: 454,547 became 443,985
(junctions, `sources: {(>)}`, project includes, self-junction edges), and 21 pairs miss 0.

## The gates

- **Verifiers**: sonnet held twice, on small projects BuildStream loads. First pass, four Highs where `--diff` printed
  an empty list while keys moved (merges, plugins, no `element-path`) or raised; second pass, one (a plugin junction
  behind a `link`). Haiku, blind, added the root commit, git-root stdin paths and the unguarded 400-file bound.
- **Deviation**: no `guard-auditor`: the sonnet verifier's own eight mutations did that reading, all eight survived the
  first pass and all are red now. No breaker: no systems code.
- `dev_track_cost.py`'s two 5.6 price rows are UX-2500's, taken byte-identical.

## Codex, third reading (r5018495505, r5018495514)

Both real, and both silent: a junction staging this project under other `config: options:`, and one behind two links.
Twenty shapes went through `bst show` keys before and after an edit; the consumer was missed in both and in nine
more: options through links, the junction through itself, options that change again inside, a `patch` source, a
remapped source, `config: path:`, another `project.conf`, options in an include, an override by such a junction. None
is missed now. The rule: every source `local` and staged at its own place, else the junction owns its sources;
other options are composed as their own graph, and other options again inside that fall back to the sources.

| mutation | red | mutation | red |
|---|---|---|---|
| options ignored | 6 | one link followed | 4 |
| no length cap on links | 1 | loop edge kept | 1 |
| options again not owned | 1 | staged place unread | 1 |
| non-local source unread | 1 | `config: path:` unread | 2 |
| its include at root | 1 | no override source | 1 |
| no plugin source | 1 | no paths of its own | 6 |
| no followed edge | 1 | every inner path owned | 2 |

freedesktop-sdk's figures do not move (443,985; its four cross junctions set other options).

## Agents

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| architect | opus-5-6 | high | UX-1800, UX-1801 | two Decisions; the filed fdsdk figures corrected 454,547 -> 443,985 | 192k | 37 | 136.1 m | $2.45 |
| implementer | sonnet-5-6 | high | UX-1800, UX-1801 | ae0701f22, ebe346d0d, 64e22a54e, 854f6ed5b; 100+ mutations red, 9,307 touching tests pass | 3462k | 240 | 324.4 m | $16.21 |
| verifier | sonnet-5-6 | high | UX-1800, UX-1801 | HOLD twice: 4 Highs, then 1, each reproduced against bst 2.8.2 keys (all fixed) | 297k | 47 | 300.4 m | $1.78 |
| verifier | haiku-5-5 | high | UX-1800 | blind HOLD: ROOT^!, git-root stdin paths, unguarded 400-file bound (fixed) | 126k | 78 | 237.7 m | $0.30 |
| verifier | haiku-5-5 | high | UX-1800 | void: launched in the fdsdk checkout, nothing read | 26k | 9 | 224.6 m | $0.01 |
| verifier | sonnet-5-6 | high | UX-1800 | void: same launch, stopped and relaunched | 43k | 8 | 224.6 m | $0.14 |
| session | opus-5-6 | unknown | UX-1800, UX-1801 | built the bst key oracle, judged, briefed, merged, closed | 252k | 83 | 200.5 m | $4.93 |
