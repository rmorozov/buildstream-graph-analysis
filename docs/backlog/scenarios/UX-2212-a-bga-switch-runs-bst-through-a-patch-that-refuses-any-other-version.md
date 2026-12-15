# UX-2212: a bga switch runs bst through a runtime patch that refuses a BuildStream whose hooked code moved

**Priority:** High | **Status:** 🔴 Not Started | **Depends on:** UX-2210 | **Found by:** Ruslan, 2026-12-15 (the BuildStream integration analysis) | **Serves:** R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** tests/unit/test_the_bst_patch_refuses_moved_code.py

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

## Outcome (UX-2212 track, 2026-12-15) — 🟡 In Progress

**Premise:** held. The Decision (v2.1, UX-2210) was followed; deviations are the last block.

### The gap, measured

```text
$ python3 -m bga.cli capture run --jobserver 4 --bst-patch jobserver PROJ out.json -- bst build a.bst     (at 0b7543d5a)
bga capture: error: unrecognized arguments: --bst-patch
$ ls tools/jobserver/bst_patch.py
ls: cannot access 'tools/jobserver/bst_patch.py': No such file or directory
```

The digests, `BGA_BST_PATCH=digests <venv>/bin/python tools/jobserver/bst_patch.py` (one `sha256(inspect.getsource)` per object),
compared with `bst_patch.DIGESTS` (pip venvs under /tmp/claude-0/brk; 2.8.1 made with `uv`):

```text
python 3.10.20 buildstream 2.8.0: 29 rows, table sha256 6e6a8577ac79f510, all in DIGESTS: True
python 3.12.3  buildstream 2.8.1: 29 rows, table sha256 6e6a8577ac79f510, all in DIGESTS: True
python 3.10.20 / 3.11.18 / 3.12.3 / 3.13.18, buildstream 2.8.2: 29 rows, table sha256 6e6a8577ac79f510, all in DIGESTS: True
```

### The close, measured

Real bst through a scratch copy of `tools/jobserver/` with a stub `bst_scheduler.py` (UX-2213's file does not exist yet):

```text
$ preflight + launch on py310_280 (2.8.0), then BGA_BST_PATCH=jobserver ... bst --version
rc 0  2.8.0
bga: bst-patch: jobserver live on BuildStream 2.8.0; BuildQueue builders past the first take a token from <vault>; 29 hooked sources matched
(py310 = 2.8.2 the same.)  The repo as committed, capture run --jobserver 4 --bst-patch jobserver ... -- bst build a.bst:
bga: bst-patch: refused: the scheduler patch did not load: FileNotFoundError: ... tools/jobserver/bst_scheduler.py
$ --jobserver off / --jobserver-pool fixed / --plan x.json / -- make / BGA_ADMISSION=1 / a #!/bin/bash bst:  rc 2, one line each
```

`pytest tests/unit/test_the_bst_patch_refuses_moved_code.py`: 50 passed, 1 skipped (no pip BuildStream in the test interpreter; with
the 2.8.2 venv's site-packages on PYTHONPATH it runs and passes). `dev_touching.py --base 0b7543d5a` selected 476 files; with
`dev_records.py fetch` they pass, and without it the same 39 fail at the base commit as at the tip. `make lint` is green once the
forced `S603` (UX-2212, `preflight`'s `subprocess.run`) is committed. `dev_sizes.py --adopt --force` moved the cells this grew.

### Mutations (first pass 14 rows, each reverted from a copy; fixup rows below)

| Mutation | Reddened | Printed |
|---|---|---|
| `__version__` compared instead of digests | moved source, moved class, script run | 3 failed |
| trampoline split on whitespace | each quoting, uv short form | 4 failed |
| always / never drop `sys.path[0]` | five / the script's-directory case | 5 / 1 failed |
| unreadable source passes; no cli-import check; env python off bst's PATH | one case each | 1 failed each |
| `main()` on import | the module's import (collection `SystemExit`) | no tests ran |
| check mode installs; admission or fixed pool not refused; preflight skipped in the tracer | one case each | 1 failed each |
| `run_wrapped` ignores `Launched`; snapshot drops the flag | one case each | 1 failed each |
| preflight: no check run / returncode ignored / rc 2 not passed through | passing-check, rc cases, snapshot case | 5 / 2 / 1 failed |
| preflight: timeout, did-not-start not caught; `BGA_BST_PATCH=check` not set | one case each | 1 failed each |
| FIFO named `bst` opened; unreadable `bst` raises; relative `bst` read at bga's cwd | one case each (the cwd one twice) | 1 / 1 / 2 failed |
| tracer: `BGA_BST_PATCH` never set; ledger `""`; either stale pop removed; Popen branch drops `launch` | launched or plain case | 2 / 2 / 2 / 1 failed |
| snapshot skips its preflight (junk `.bga`) | wrapper and refusing-check cases | 2 failed |
| digests mode raises on an unreadable row; non-FIFO vault passes; install error uncaught | one, one, three | 1 / 1 / 3 failed |
| a digest of the table wrong (2.8.2 site-packages on PYTHONPATH) | the real-table and 29-name cases | 2 failed |

### Deviation

- `run_wrapped` takes no `launch=` (a sixth argument is a new `PLR0913`): `Launched(list)` is a `cmd` recorded as itself, started as `.launch`.
- An unreadable source prints `unreadable (<error>)` where the Decision's line says `moved`; `BGA_BST_PATCH=digests` is a third mode.
- Beyond the Decision's Files: `tools/jobserver/__init__.py` (the boundary), `tests/unit/test_help_is_short.py` (cap +1),
  `test_a_docs_only_diff_runs_its_guards.py` (`bst-patch` is HEAVY), the bind-path classification test, `tests/conftest.py` (one skip reason),
  `tests/quality_baseline.json`, `tests/quality_reference.json`.
- `bga snapshot` runs the preflight itself before its run directory exists, and the tracer runs it again (about 1 s twice).
- The CI job is `setup-python` 3.10 venvs on 2.8.0 and `BST_VERSION`, check mode only; it is green only with UX-2213's `bst_scheduler.py`.
- The flag is `argparse.SUPPRESS`ed in the tracer and in `snapshot`; `capture run --help`'s epilog names it. `bga/cli.py` has no seed logic (UX-2211).
- Not done: the selftest of the scratch ledger and the stub `BuildQueue` is `bst_scheduler.selftest` (UX-2213); here a stub records the call.
