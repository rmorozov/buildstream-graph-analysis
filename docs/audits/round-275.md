# Round 275 - the build systems the jobserver broke, and bazel's hidden actions

Run on 2026-12-23 on `claude/project-thread-tueomh`. Ruslan asked whether meson, bazel, libtool and other build systems work
under the jobserver, and chose to fix what breaks and to trace bazel, not to give it a pool client.

```text
closed        UX-3060 (a bare JOBS keeps its number), UX-3061 (jobserver_pool.py on our pool), UX-3062 (auto traces bazel),
              UX-3063 (the report names bazel's missing actions and its unset --jobs)
              UX-3065 (a minted cell waits for the recipe it reads; CI on this PR),
              UX-3067 (one architecture log entry for the join with main),
              UX-3068 (a minted cell read one job too many; main's CI after the merge)
filed         UX-3060..UX-3068: 3 High, 4 Medium, 2 Low; UX-3064 open (a pyproject element's ninja or cargo gets no pool),
              UX-3066 open (an interrupted plain make keeps its tokens)
not taken     slots for go, scons, waf and samurai; a pool client for bazel
index         derived: `dev_close_task.py --index` and `--counts` (printed, not committed)
```

## What was measured

BuildStream 2.8.2 on 4 cores, `--max-jobs 4 --builders 4`, five elements of GNOME's shapes, eight gcc compiles each. With
`--jobserver 4` the base fails three of five (rc 255); the branch builds all five with 7 cc1 at once, and 16 with the
jobserver off. Bazel 9.0.0 in one element, `--trace-spine=auto`: 0 of the build's compiles in the base's report, all 25 in the
branch's; the wall is 17 s and 18 s, the cache key the same.

## Checks

Two breaker passes (the design, then the code) and a verifier. The code pass found one High: cmake's `JOBS: -j8` arrives
emptied, so a recipe's own `-j2` was widened to the pool. The verifier held three rows; every hold is fixed or accepted under
`## Attacks` in its task file. 27 mutations, all red. The merge steward attacked it joined with PR 483: one Medium, fixed.

## Agents

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| breaker | opus-5-6 | unknown | UX-3060..UX-3063 design | 15 lines, each fixed or accepted | 145k | 34 | 7.8 m | $1.71 |
| breaker | opus-5-6 | unknown | UX-3060..UX-3063 code | 9 lines, 1 High: 5 fixed, 4 accepted | 150k | 30 | 20.8 m | $1.53 |
| verifier | sonnet-5-6 | unknown | UX-3060..UX-3063 | HOLD on 3 rows, 8 findings: all answered | 108k | 26 | 29 m | $0.66 |
| session | opus-5-6 | unknown | UX-3060..UX-3065 | designed, built, measured in real BuildStream and bazel builds | 935k | 271 | 123.1 m | $18.75 |
