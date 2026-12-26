# Round 297 - what a shared recc cache is worth, and one that hangs

Run on 2026-12-24 on `claude/project-thread-65p2b3`, base main `f0105b946`. Stage two of round 287's design. Ruslan's condition stands: a build on
one large machine, with no server and no farm, stays as it is.

```text
closed        UX-3272, UX-3273, UX-3274
filed         none (UX-3390..UX-3409 unused)
index         derived: `dev_close_task.py --index` and `--counts` (printed, not committed)
```

## What it says

A Plane 2 report now carries what recc's cache cost and saved, and a finding, `recc-cache-worth`, says it. With a cache server in
`buildstream.conf` it also counts the hits that server sent, and a capture warns when a build only waits for it.
[shared-recc-cache.md](../guides/shared-recc-cache.md) has a health-checked proxy that bounds a hang. `giant.bst`, 257 units, whole
captures, one run each ([commands](data/round-297-recc/commands.txt)):

```text
arm                                                capture s
no server                                               52.1
shared server hangs mid-build, the guide's proxy        55.1
the same with no proxy, let go after 25 s               81.7    warned at 5 s, with the address
second machine, warm server                              9.8    257 hits this machine did not hold
```

The third design of a compile farm (`UX-3182`) was attacked before it is built: 13 findings, six High. Its `## Attacks` holds the answers and two
rules that replace the count of the living; the lane that builds it rewrites the Decision from them.

## Checks

One machine with no server: `bga capture run` of `giant.bst` against main prints the same text and leaves the same files
(`data/round-297-recc/same.py`); the watch starts no thread and opens nothing but the configuration.
The verifier held none of the three on the first head: six guards elsewhere were red, one figure was a silent 0, and the wiring had no test. The
breaker found seven Mediums, and six more in the answers. All are answered: one in words, since a client of casd that is not recc cannot be told apart.

## Breaker Lows

- low · `tools/cache_watch.py` · identity · wrong-element · bga as pid 1 of a PID namespace takes another build's orphaned casd for its own, and does not count it · `unshare -pf --mount-proc`
- low · `tools/cache_watch.py` · identity · wrong-figure · a recc started through `ld.so`, or behind a script named `recc`, waits unseen and the stall reads 0 · `ld.so recc cc -c a.c`

## Agents

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| breaker | opus-5-6 | unknown | UX-3182 design | six Highs in the third design, two rules that answer them | 256k | 61 | 33.3 m | $3.82 |
| breaker | opus-5-6 | unknown | UX-3272, UX-3273, UX-3274 code | no High, 7 Mediums fixed, 3 Lows: 2 fixed | 148k | 37 | 14.3 m | $2.10 |
| breaker | opus-5-6 | unknown | UX-3272, UX-3273, UX-3274 second pass | no High, 6 Mediums answered, 3 Lows: 2 fixed | 243k | 28 | 71.6 m | $2.19 |
| verifier | sonnet-5-6 | unknown | UX-3272, UX-3273, UX-3274 | none held on the first head; all ten findings answered | 554k | 37 | 37.9 m | $2.00 |
| session | opus-5-6 | unknown | UX-3272, UX-3273, UX-3274 | three closed | 444k | 137 | 75.2 m | $11.38 |
