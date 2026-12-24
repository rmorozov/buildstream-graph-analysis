# Round 287 - a shared compile cache first, then a farm of single compiles

Run on 2026-12-24 on `claude/project-thread-65p2b3`, base main `51c9b43bb`: a design, no code. Ruslan wants a shared recc cache and remote
execution, the cache first, and the farm runs single compiles sent by recc.

```text
closed        none
filed         UX-3270..UX-3275 (Medium, open)
designed      UX-3182 (a Decision, attacked twice); UX-2278 and UX-3180 point at it
index         derived: `dev_close_task.py --index` and `--counts` (printed, not committed)
```

## What it says

The page is [recc-cache-and-farm.md](../design/recc-cache-and-farm.md). A shared cache works today by configuration alone, and what it
lacks is a cheap way to lose the server. The commands, scripts and readings: [`data/round-287-recc/`](data/round-287-recc/commands.txt).

```text
examples/19-recc-cache-only, 257 C units, 4 cores, bazel-remote 2.6.4
no server                              10.5-10.6 s       0 hits
second machine                           5.7-5.8 s     257 hits
second machine, 40 ms round trip       13.7-13.9 s     257 hits
the server down before the build     every element fails after 9 s
```

## Checks

The first design of the farm's slot had a client move the job's token itself. The breaker's design pass found five Highs in it: killed, that
client leaves the pool one token over for good. The loan is now owned by bga, and the client only holds a connection.
The second pass found two more: one killed make then stopped every other element, and the lender's own death minted its loans. Both are answered
in the third design, and a prototype of it ends where the second hung. That third design has not been attacked whole; `UX-3182` says that its
lane starts there.

This document's own commit used `BGA_SKIP_SELECTOR=1`: the dateline guard reads the commit that adds it.

## Agents

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| breaker | opus-5-6 | high | UX-3182 design, two passes | 7 Highs, 13 Mediums, 2 Lows, each answered or accepted | 272k | 53 | 17.2 m | $3.17 |
| session | opus-5-6 | unknown | UX-3182, UX-3270..UX-3275 | designed, 6 rows filed, none closed | 472k | 100 | 51.3 m | $8.48 |
