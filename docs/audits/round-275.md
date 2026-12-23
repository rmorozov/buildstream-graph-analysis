# Round 275 - the build systems the jobserver broke, and bazel's hidden actions

Run on 2026-12-23 on `claude/project-thread-tueomh`. Ruslan asked whether meson, bazel, libtool and other build systems work
under the jobserver, and chose to fix what breaks and to trace bazel, not to give it a pool client.

```text
closed        UX-3060 (a bare JOBS keeps its number), UX-3061 (jobserver_pool.py on our pool), UX-3062 (auto traces bazel),
              UX-3063 (the report names bazel's missing actions and its unset --jobs)
filed         UX-3060..UX-3064: 3 High, 2 Medium; UX-3064 open (a pyproject element's ninja or cargo gets no pool)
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
`## Attacks` in its task file. 24 mutations, all red.

## Agents

Every run is a row in [`runs/round-275.md`](runs/round-275.md).
