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

The 29 digests (`BGA_BST_PATCH=digests <venv>/bin/python tools/jobserver/bst_patch.py`, one `sha256(inspect.getsource)` per object;
`cmp.py` compares the printed rows with `bst_patch.DIGESTS`), pip venvs under /tmp/claude-0/brk and a 2.8.1 venv made with `uv`:

```text
python 3.10.20 buildstream 2.8.0: 29 rows, table sha256 6e6a8577ac79f510, all in DIGESTS: True
python 3.12.3  buildstream 2.8.1: 29 rows, table sha256 6e6a8577ac79f510, all in DIGESTS: True
python 3.10.20 buildstream 2.8.2: 29 rows, table sha256 6e6a8577ac79f510, all in DIGESTS: True
python 3.11.18 buildstream 2.8.2: 29 rows, table sha256 6e6a8577ac79f510, all in DIGESTS: True
python 3.12.3  buildstream 2.8.2: 29 rows, table sha256 6e6a8577ac79f510, all in DIGESTS: True
python 3.13.18 buildstream 2.8.2: 29 rows, table sha256 6e6a8577ac79f510, all in DIGESTS: True
```

One digest per object on all six: the table holds one tuple entry per label.

### The close, measured

The launcher against real bst (a scratch copy of `tools/jobserver/` with a stub `bst_scheduler.py`, since UX-2213's file does not exist yet):

```text
$ bga's preflight + launch, PATH=/tmp/claude-0/brk/py310_280/bin, then `BGA_BST_PATCH=jobserver ... bst --version`
rc 0  2.8.0
bga: bst-patch: jobserver live on BuildStream 2.8.0; BuildQueue builders past the first take a token from <vault>; 29 hooked sources matched
(the same on py310 = 2.8.2: rc 0, 2.8.2)
$ PYTHONPATH=. python3 -m bga.cli capture run --jobserver 4 --bst-patch jobserver PROJ out.json -- bst build a.bst   (the repo as committed)
bga: bst-patch: refused: the scheduler patch did not load: FileNotFoundError: ... tools/jobserver/bst_scheduler.py
$ ... --jobserver off / --jobserver-pool fixed / --plan x.json / -- make / BGA_ADMISSION=1 / a #!/bin/bash bst
bga: --bst-patch: needs --jobserver auto|N, which is off; nothing was captured          (rc 2, each of the five and the wrapper line)
```

`python3 -m pytest -n 2 -q tests/unit/test_the_bst_patch_refuses_moved_code.py`: 32 passed. The 476 files `dev_touching.py --base 0b7543d5a`
selects, with `dev_records.py fetch` run: the 15 files that were red are green (473 passed), and without the records the same 39 fail
at the base commit as at the tip. `make lint` is green once the forced `S603` (UX-2212, `bst_patch.preflight`'s `subprocess.run`) is committed.
`dev_sizes.py --adopt --force`: 8 cells up (the new file 255 lines, the tracer +43, snapshot +18, cli +1, wrapped +8, init +4, track_model +1).
CI: the step's script run against two scratch venvs prints `check passed on BuildStream 2.8.0 / 2.8.2; 29 hooked sources matched`, rc 0.

### Mutations

| Mutation | Reddened | Printed |
|---|---|---|
| compare `__version__` against 2.8.0-2.8.2 instead of the digests | the moved-source, moved-class and script-run cases | 3 failed, 29 passed |
| whitespace split of the trampoline's line 2 | each quoting, uv's short form | 4 failed, 28 passed |
| always drop `sys.path[0]` | five (stub unimportable) | 5 failed, 27 passed |
| never drop `sys.path[0]` | the script's-directory case | 1 failed, 31 passed |
| an unreadable source passes | the sourceless-module case | 1 failed, 31 passed |
| no `from buildstream._frontend import cli` check | script without the import | 1 failed, 31 passed |
| `main()` runs on import | the module's own import (collection `SystemExit`) | no tests ran |
| check mode installs | check mode's marker file | 1 failed, 31 passed |
| env shebang resolved off bst's PATH | `#!/usr/bin/env python3.12` | 1 failed, 31 passed |
| `BGA_ADMISSION=1` / `--jobserver-pool fixed` not refused | the five-refusals case | 1 failed each |
| the preflight skipped | `tracer.main` with a bash `bst` | 1 failed, 31 passed |
| `run_wrapped` ignores `Launched.launch` | the stock-versus-launched case | 1 failed, 31 passed |
| the snapshot drops `--bst-patch` | `take_snapshot` forwarding | 1 failed, 31 passed |

Each reverted from a copy and re-run: 32 passed.

### Deviation

- `run_wrapped` takes no `launch=` argument (`PLR0913` would be a new baseline entry): `tools/bst_run_wrapped.py` has `Launched(list)`,
  a `cmd` recorded as itself and started as its `.launch`; the tracer wraps `cmd` after the preflight.
- An unreadable source prints `<name> unreadable (<error>) on BuildStream <v>; nothing patched`; the Decision's one line says `moved`.
- `BGA_BST_PATCH=digests` (a third mode) prints the table's rows for the release-watch run; not in the Decision.
- Not in the Decision's Files: `tests/unit/test_help_is_short.py` (CAPTURE_RUN_CAP + 1 for the epilog line), `tests/unit/test_a_docs_only_diff_runs_its_guards.py`
  (`bst-patch` is a HEAVY job), `tests/unit/test_a_file_the_sandbox_replaced_in_the_bind_freezes_no_reader.py` (one classification),
  `tools/jobserver/__init__.py` (the import boundary: `BstPatchRefused`, `bst_patch_preflight`), `tests/quality_baseline.json`, `tests/quality_reference.json`.
- `bga/cli.py` changes one epilog line only; `UX-2211` owns the seed logic. The tracer's flag and `bga snapshot`'s are `argparse.SUPPRESS`ed (help caps).
- The CI job uses `actions/setup-python` 3.10 venvs, not uv, and runs check mode on 2.8.0 and `BST_VERSION`; it needs UX-2213's `bst_scheduler.py` to be green.
- Not done: check mode's selftest of the scratch ledger and the stub `BuildQueue` is `bst_scheduler.selftest` (UX-2213); here a stub scheduler records the call.
