# Round 321 - a ThinLTO link's backends run on the build farm

Run on 2026-12-25 on `claude/project-thread-65p2b3`, base main `0e8e0747d`. Stage five, the last, of the recc design (rounds 287, 293, 297, 308, 316).
Off by default: it takes `--jobserver-farm N` and `--jobserver-lto dtlto` together, and with one of them alone nothing changes.

```text
closed        UX-3180 (a ThinLTO link's backends cannot run on a farm), UX-3392 (the recc finding told a farm's user to turn it off),
              UX-3393 (the lending client read the wrong recc.conf)
open          UX-3275's two-host half and UX-3391, both from round 316; UX-3394..UX-3409 unused
index         derived: `dev_close_task.py --index` and `--counts` (printed, not committed)
```

## What it says

The backends pay on a small host. LLVM 22's 326 bitcode files, one link, the farm a stand-in on cores of its own, no network
([lines](data/round-321-links/arms.txt), [how](data/round-321-links/commands.txt)):

```text
the build has       alone       with a farm        the same cores all here
2 cores             44 s        2 more: 31-33 s    22 s
2 cores, -g         65 s        2 more: 44-46 s    32 s
1 core              93 s        3 more: 40-44 s    22 s
```

Every output was plain lld's, byte for byte. The first two designs were dropped by the attack before any of bga changed: a loan of a token
is the wrong shape for a farm's step, and recc sends too little of the environment. The third sends the whole environment, secrets included, and the guide says so.
An outside opinion between the second and the third asked for the reading above first.

## Checks

- **Not measured**: a real scheduler under a link, a network, two hosts.
- Built code attacked five times: one High (a copy's compiler outlived its link) and eleven Mediums, closed but for one: two links under one tight `pids.max`,
  where a link cannot see the other's clients. It and the Lows left are in UX-3180's file.
- The commit that adds this document set `BGA_SKIP_SELECTOR=1`: its dateline's test reads the date of that same commit. Nothing else was red before it.

## Agents

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| architect | opus-5-6 | high | UX-3180 | first design: backends as recc loans | 259k | 55 | 23.8 m | $3.74 |
| architect | opus-5-6 | high | UX-3180 | second design: recc with a seat | 295k | 68 | 40 m | $5.02 |
| breaker | opus-5-6 | high | UX-3180 | two passes on the designs, each sent the design back | 535k | 87 | 85.8 m | $6.54 |
| advisor | fable-5-2 | unknown | UX-3180 | one read-only opinion: measure the saving before a third design | 103k | 13 | 2.7 m | $1.62 |
| architect | opus-5-6 | high | UX-3180 | third design: trexe on a seat, with a prototype | 203k | 56 | 71.3 m | $3.35 |
| implementer | opus-5-6 | high | UX-3180, UX-3392, UX-3393 | three rows built, 47 mutations red | 946k | 119 | 188.5 m | $10.30 |
| breaker | opus-5-6 | high | UX-3180 | built code: 1 High, 1 Medium, 6 Lows | 217k | 45 | 212 m | $3.21 |
| verifier | opus-5-6 | high | UX-3180, UX-3392, UX-3393 | UX-3393 verified; two rows held | 398k | 66 | 227 m | $3.84 |
| implementer | opus-5-6 | high | UX-3180, UX-3392 | both holds and the attack's findings closed | 722k | 60 | 296.6 m | $6.09 |
| verifier | sonnet-5-6 | high | UX-3180, UX-3392 | behaviour verified; two guards and some text missing, added by the session | 242k | 26 | 22.4 m | $0.99 |
| breaker | opus-5-6 | high | UX-3180 | the fixes: no High, 2 Mediums, 3 Lows | 169k | 42 | 25.4 m | $2.60 |
| implementer | opus-5-6 | high | UX-3180 | the second attack's five findings and the janitor's window closed | 921k | 67 | 73.2 m | $7.40 |
| breaker | opus-5-6 | high | UX-3180 | the fixes of the fixes: no High, 5 Mediums, 3 Lows | 138k | 20 | 10.9 m | $1.77 |
| breaker | opus-5-6 | high | UX-3180 | the session's fixes: no High, 1 Medium, 1 Low | 126k | 24 | 38.2 m | $1.55 |
| breaker | opus-5-6 | high | UX-3180 | the joined head: no High, 2 Mediums, 1 Low | 111k | 24 | 91.4 m | $1.38 |
| session | opus-5-6 | unknown | UX-3180, UX-3392, UX-3393 | a link's backends run on the farm, off by default; four Mediums of the last attack closed here | 750k | 159 | 521.8 m | $11.45 |
