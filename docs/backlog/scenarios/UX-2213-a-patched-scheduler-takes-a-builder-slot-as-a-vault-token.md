# UX-2213: a patched scheduler takes a builder slot as a vault token, in its own queue order

**Priority:** High | **Status:** 🔴 Not Started | **Depends on:** UX-2211, UX-2212 | **Found by:** Ruslan, 2026-12-15 (the BuildStream integration analysis) | **Serves:** R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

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
