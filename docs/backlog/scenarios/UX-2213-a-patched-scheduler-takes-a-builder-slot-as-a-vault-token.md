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
scheduler=True)` per seed): `0 red of 300 in 18.1s`, 1197 `bst-scheduler` acquire rows, 415 deaths at every park site,
419 exits. `pytest -n 2 tests/unit/test_the_patched_scheduler_holds_one_token_per_job.py`: 35 passed in 4.46s.

### Mutations

| Mutation | Reddened | Printed |
|---|---|---|
| settle drops the write home | a_failed_job_releases_and_its_settle_writes_the_excess_home, selftest_installs_on_a_stub_and_reads_its_rows_back, sigints_terminate_brings_every_token_home, the_walk_kills_bst_at_each_park_site, the_walk_with_bst_patched_holds_the_books | 17 failed, 18 passed in 2.85s |
| release writes home at once | a_release_then_a_harvest_spends_the_token_while_make_waits | 1 failed, 34 passed in 3.00s |
| the first build takes a token | a_token_returned_while_starved_wakes_one_sched_and_drops_the_reader, the_walk_kills_bst_at_each_park_site, the_walk_with_bst_patched_holds_the_books, with_the_pool_withdrawn_to_0_one_build_runs_and_the_loop_never_stops_with_one_ready | 21 failed, 14 passed in 3.52s |
| arming on the builders cap | the_builders_cap_arms_no_reader_with_tokens_idle | 1 failed, 34 passed in 3.00s |
| the byte before the release row | os_exit_mid_reserve_or_mid_settle_mints_nothing_under_the_real_audit, the_walk_kills_bst_at_each_park_site, the_walk_with_bst_patched_holds_the_books | 10 failed, 25 passed in 2.69s |
| release re-raising | a_raise_in_release_or_settle_with_stderr_gone_still_completes_the_job, the_walk_kills_bst_at_each_park_site, the_walk_with_bst_patched_holds_the_books | 22 failed, 13 passed in 4.15s |
| say() lets BrokenPipeError out | a_raise_in_release_or_settle_with_stderr_gone_still_completes_the_job, the_walk_kills_bst_at_each_park_site, the_walk_with_bst_patched_holds_the_books | 23 failed, 12 passed in 5.29s |
| no write-back once bst is terminated (a cancelled job) | sigints_terminate_brings_every_token_home, the_walk_kills_bst_at_each_park_site, the_walk_with_bst_patched_holds_the_books | 7 failed, 28 passed in 3.41s |
| need is running, not running - 1 | a_failed_job_releases_and_its_settle_writes_the_excess_home, a_release_then_a_harvest_spends_the_token_while_make_waits, selftest_installs_on_a_stub_and_reads_its_rows_back | 3 failed, 32 passed in 3.50s |
| settle never defers behind the harvest | a_release_then_a_harvest_spends_the_token_while_make_waits | 1 failed, 34 passed in 3.32s |
| a direct settle defers too (v2.1's literal) | the_walk_kills_bst_at_each_park_site, the_walk_with_bst_patched_holds_the_books | 4 failed, 31 passed in 2.58s |
| start read from field 21 | its_start_and_frame_are_the_pools | 1 failed, 34 passed in 3.21s |
| no .acquires byte | selftest_installs_on_a_stub_and_reads_its_rows_back, the_walk_kills_bst_at_each_park_site | 2 failed, 33 passed in 3.54s |
| a token written home twice (a mint) | a_failed_job_releases_and_its_settle_writes_the_excess_home, selftest_installs_on_a_stub_and_reads_its_rows_back, sigints_terminate_brings_every_token_home, the_walk_kills_bst_at_each_park_site, the_walk_with_bst_patched_holds_the_books | 16 failed, 19 passed in 3.38s |

