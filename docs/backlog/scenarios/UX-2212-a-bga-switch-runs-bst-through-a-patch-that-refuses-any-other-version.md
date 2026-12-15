# UX-2212: a bga switch runs bst through a runtime patch that refuses a BuildStream whose hooked code moved

**Priority:** High | **Status:** 🔴 Not Started | **Depends on:** UX-2210 | **Found by:** Ruslan, 2026-12-15 (the BuildStream integration analysis) | **Serves:** R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

The experiment must not edit the installed wheel or the project: bga starts `bst` in its own interpreter, imports
the patch, then calls `buildstream._frontend:cli`. Patching private code is safe only against the code it was read
from, and a silent no-op elsewhere would read as "the patch did nothing". Ruslan's projects run 2.8.0 to 2.8.2
(2026-12-15); `git diff --stat 2.8.0 2.8.2` over `_scheduler/resources.py`, `scheduler.py`, `queues/queue.py`,
`queues/buildqueue.py` and `_frontend/__init__.py` is empty, `jobs/job.py` differs by one trailing comma, and
`sandbox/_sandboxbuildboxrun.py` by its result-file read (UX-2214's hook, not this row's).

## Decomposition

surfaces: a new launcher module under `tools/` (entry, hash check), `bga/cli.py` (`capture run`'s switch),
`tools/bga_snapshot.py` (`take_snapshot`, the same switch on `bga snapshot`),
`docs/guides/jobserver.md`, `docs/guides/cli.md`
guards: launcher cases: a known hash set, one hooked function's source changed, bst not a Python entry point,
switch absent
gap: no way to run bst with our patch
track: from UX-2210's Decision

## Required Fix

`bga capture run --bst-patch jobserver ... -- bst ...`, and `bga snapshot --bst-patch jobserver` alike, resolves `bst` to its console script, reads its interpreter,
and runs that interpreter on the launcher with bst's argv. Before patching, the launcher hashes the source
(`inspect.getsource`) of every function it replaces and compares each with the hashes read from 2.8.0, 2.8.1 and
2.8.2; any mismatch exits 2 naming the function and the installed version, never a partial patch. With the switch
absent bst runs stock. A release whose hooked sources match (a 2.8.3 that leaves them alone) runs patched; the
Monday release-watch routine re-reads the hashes on each new release and adds it, or files a row when they moved. One stderr line says the patch is live, the version, and which hooks it installed. The CI
smoke runs the patched examples on 2.8.0 and 2.8.2.

## Out of Scope

The hooks themselves (`UX-2213`, `UX-2214`).

## Acceptance Test

`tests/unit/test_the_bst_patch_refuses_moved_code.py`: a stub `buildstream` whose `Resources.reserve` source differs
exits 2 naming that function and patches nothing; the known sources print the hooks; mutation: compare
`__version__` instead of the hashes and the moved-source case reds (container).
