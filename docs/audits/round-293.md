# Round 293 - a shared recc cache that is safe to lose

Run on 2026-12-24 on `claude/project-thread-65p2b3`, base main `3958633f6`. Stage one of round 287's design, as Ruslan chose it: bazel-remote
once shared and once on each agent, written by CI alone. Ruslan's condition: a build on one large machine stays as it is.

```text
closed        UX-3270, UX-3271
filed         none (UX-3276..UX-3289 unused)
index         derived: `dev_close_task.py --index` and `--counts` (printed, not committed)
```

## What it says

[shared-recc-cache.md](../guides/shared-recc-cache.md) sets up both cases, and `shared_cache.py` in example 19 runs them. `bga doctor` and a
capture name a configured server that does not answer; bga changes no default and no configuration.

```text
examples/19-recc-cache-only: python3 shared_cache.py OUT, 4 cores, one run
ok   alone        hits=0 misses=257 units=257 rc=0 seconds=16.7
ok   alone again  hits=257 misses=0 units=257 rc=0 seconds=7.5
ok   ci           hits=0 misses=257 units=257 rc=0 seconds=17.8
ok   reader       hits=257 misses=0 units=257 rc=0 seconds=8.0
ok   refused      put=200 reader=200 shared=404
ok   lost         hits=1 misses=50 units=257 rc=0 seconds=49.6 killed=True
```

## Checks

One machine with no server: `bga capture run` and `bga doctor` against main give the same exit status and, once times and random names are masked,
the same output, for a plain build and for nine odd configurations; `strace` shows no `socket()` call. The first version failed this twice, which the
verifier found: it read a `-c` pipe before BuildStream could, and it stopped on a configuration BuildStream accepts. The breaker found a third: a
Python built without `ssl` could not start a capture. All three are fixed and tested.

## Breaker Lows

- low · `tools/cache_servers.py` · capacity · message · a healthy server behind two unreachable addresses of the same name reads as down · `two black-holed addresses, then the live one`
- low · `tools/cache_servers.py` · identity · message · a wrapper that gives bst its own `-c` is warned of the default configuration's dead server; the build runs · `-- env bst -c o.conf build a.bst`
- low · `examples/19-recc-cache-only/shared_cache.py` · signal · slow · ended in a build, one idle `buildbox-casd` of BuildStream's stays · `kill -TERM`

## Agents

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| verifier | sonnet-5-6 | unknown | UX-3270, UX-3271 | both held: 12 findings, fixed or accepted | 144k | 46 | 97.1 m | $1.34 |
| breaker | opus-5-6 | unknown | UX-3271, UX-3270 code | no High, 4 Mediums fixed, 7 Lows: 4 fixed, 3 accepted | 92k | 26 | 6.7 m | $1.28 |
| session | opus-5-6 | unknown | UX-3270, UX-3271 | both closed | 255k | 64 | 62.4 m | $5.74 |
