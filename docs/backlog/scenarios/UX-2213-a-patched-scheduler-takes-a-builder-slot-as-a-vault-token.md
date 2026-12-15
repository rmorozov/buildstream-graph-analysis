# UX-2213: a patched scheduler takes a builder slot as a vault token, in its own queue order

**Priority:** High | **Status:** 🔴 Not Started | **Depends on:** UX-2211, UX-2212 | **Found by:** Ruslan, 2026-12-15 (the BuildStream integration analysis) | **Serves:** R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** tests/unit/test_the_patched_scheduler_holds_one_token_per_job.py

## Motivation

In 2.8.2 a builder is a counter compare (`Resources.reserve()` for `ResourceType.PROCESS`), so `builders` and the
vault never see each other. Taking the slot as a vault token inside the scheduler keeps BuildStream's own order
(`harvest_jobs()` pops a depth-ordered heap) instead of the kernel's FIFO wake order the `bwrap`-level admission gets.

## Decomposition

surfaces: the launcher module (a `Resources` subclass or wrapper), `_scheduler/scheduler.py`'s `_sched()` wake via
`loop.add_reader` on the pool, `docs/design/jobserver-protocol.md` (a new actor)
guards: scheduler cases with a fake pool: empty, one token, token returned while starved, job failed, job
cancelled, SIGTERM during a job
gap: a builder slot is not a token
track: from UX-2210's Decision

## Required Fix

Under the patch, a `PROCESS` reservation beyond the first (bst's own implicit slot) reads one byte non-blocking from
the vault; on none it registers the pool for read and `_sched()` runs when a token arrives. `release()` writes the
byte back. A job that fails, is cancelled or is terminated releases through the same path. `builders` stays a cap
on elements in flight.

**Invariant:** tokens held by the scheduler equal its running build jobs minus one, never negative, at every
reserve and release.

## Out of Scope

Taking the token only around the sandbox run (`UX-2215`).

## Acceptance Test

`tests/unit/test_the_patched_scheduler_holds_one_token_per_job.py`: a seeded walk with injected faults over
reserve, release, cancel and terminate holds the invariant; mutation: skip the write-back on a cancelled job and
the walk reds (container).

## Outcome (UX-2213 track, 2026-12-15)

### The gap, measured

```text
$ BGA_BST_PATCH=check /tmp/claude-0/brk/py310/bin/python <7b54da8bf:tools/jobserver/bst_patch.py>; echo rc=$?
bga: bst-patch: refused: the scheduler patch did not load: FileNotFoundError: [Errno 2] No such file or directory: '.../bst_scheduler.py'
rc=2
```

### The close, measured

```text
$ BGA_BST_PATCH=check <venv>/bin/python tools/jobserver/bst_patch.py      (py310_280, py310: Python 3.10.20)
bga: bst-patch: check passed on BuildStream 2.8.0; 29 hooked sources matched     rc=0
bga: bst-patch: check passed on BuildStream 2.8.2; 29 hooked sources matched     rc=0
$ <venv>/bin/python real_bst.py tools/jobserver ELEMENTS BUILDERS POOL   (real Scheduler.run, the real BuildQueue wrapped by
  install(), Job.child_action a 0.25 s sleep, a GNU make 4.3 -j on the same vault with 60 targets of sleep 0.3)
2.8.0 12 4 3: peak_concurrent_builds 4, acquire 3, release 3, tool [bst-scheduler], held_after 0, vault_after 3, make_rc 0
2.8.2 12 4 3: peak_concurrent_builds 4, acquire 3, release 3, tool [bst-scheduler], held_after 0, vault_after 3, make_rc 0
2.8.2 16 8 7: peak_concurrent_builds 7, acquire 6, release 6, held_after 0, vault_after 7
2.8.2  6 4 0: peak_concurrent_builds 1, acquire 0, release 0, status 0 (the pool at 0: one build at a time, the run ends)
```

No real `bst build` here: neither `bwrap` nor `buildbox-casd`/`buildbox-run` is installed (`which` finds none), so the
patched capture of examples/13 is the new `bst-examples` CI step's reading. The walk, `python3 sweep.py 0 300` (`walk(...,
scheduler=True)` per seed, a `TokenResources` per `Scheduler.run`, and at each park at `wait` held == running - 1 unless
a settle is queued, and the stock's and the tokens' counts == the jobs): `0 red of 300 in 20.0s`, 1197 `bst-scheduler`
acquire rows, 415 deaths at every park site, 419 exits. `pytest -n 2 <the guard file>`: 38 passed in 3.47s.

### Deviations

1. A vault read's `OSError` refuses (stock undone, `say`), where UX-2210's Route reads "an unexpected error in reserve
   propagates". Real 2.8.2 `Scheduler.run`, `harvest_jobs` raising `OSError(5)` (`raise_in_harvest.py`):
   `handler: BUG [Errno 5] EIO from os.read(vault)` / `after 4 s: loop running = True active jobs = 0 terminated = True`
   - the popped elements lost and bst hung. Superseded.
2. A direct settle (a release to no build running) never defers, where pass 2 reads "settle-now defers behind R". The
   walk with the deferral (M14): 68 of ~399 bst exits held tokens the loop's last batch dropped. Superseded.

### Mutations

Cells name each test by its last word(s): `walk` the 20 seeds, `sites` the park-site sweep. The sweep column is
`sweep.py 0 300` under the mutant. V1-V7 are the verifier's mutants (V6, a failed read arming the reader, survives:
a reader is a wake, never a token).

| Mutation | Reddened | Printed | Sweep |
|---|---|---|---|
| M1 settle drops the write home | failed_job, selftest, sigint, sites, walk | 17 failed, 21 passed in 3.35s | 200 red of 300 |
| M2 release writes home at once | make | 1 failed, 37 passed in 3.67s | 0 red of 300 |
| M3 the first build takes a token | returned, starve_feed, sites, walk, pool_0 | 23 failed, 15 passed in 2.86s | 277 red of 300 |
| M4 arming on the builders cap | cap | 1 failed, 37 passed in 3.32s | 0 red of 300 |
| M5 the byte before the release row | os_exit, sites, walk | 10 failed, 28 passed in 2.79s | 84 red of 300 |
| M6 release re-raising | raise, sites, walk | 22 failed, 16 passed in 3.88s | 286 red of 300 |
| M7 say() lets BrokenPipeError out | raise, sites, walk | 23 failed, 15 passed in 5.09s | 288 red of 300 |
| M8 no write-back once bst is terminated (a cancelled job) | sigint, sites, walk | 7 failed, 31 passed in 2.79s | 80 red of 300 |
| M9 need is running, not running - 1 | failed_job, peek, make, selftest, sites, walk | 7 failed, 31 passed in 2.51s | 44 red of 300 |
| M10 settle never defers behind the harvest | make | 1 failed, 37 passed in 3.52s | 0 red of 300 |
| M14 a direct settle defers too (v2.1's literal) | sites, walk | 4 failed, 34 passed in 2.68s | 66 red of 300 |
| M11 start read from field 21 | start | 1 failed, 37 passed in 3.12s | 0 red of 300 |
| M12 no .acquires byte | selftest, sites | 2 failed, 36 passed in 2.91s | 0 red of 300 |
| M13 a token written home twice (a mint) | failed_job, selftest, sigint, sites, walk | 16 failed, 22 passed in 3.08s | 186 red of 300 |
| V1 failed read propagates (v2.1 literal) | starve_feed, sites, walk | 9 failed, 29 passed in 3.07s | 86 red of 300 |
| V2 EAGAIN refusal skips the stock undo | starve_feed, sites, walk | 21 failed, 17 passed in 4.29s | 291 red of 300 |
| V3 refused release row under audit still writes (mint) | sites, walk | 3 failed, 35 passed in 2.63s | 14 red of 300 |
| V4 peek always True | peek | 1 failed, 37 passed in 3.34s | 0 red of 300 |
| V5 settle keeps one excess (need+1) | failed_job, os_exit, selftest, sigint, sites, walk | 16 failed, 22 passed in 3.23s | 180 red of 300 |
| V6 failed read arms the reader | none (survives) | 38 passed in 3.74s | 0 red of 300 |
| V7 failed read skips the stock undo | starve_feed, sites, walk | 10 failed, 28 passed in 3.30s | 88 red of 300 |
