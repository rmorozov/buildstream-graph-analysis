# UX-1519: the jobserver is an import boundary only, with its client outside it and one 1,680-line module inside

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** `UX-1511`, `UX-1518` | **Found by:** the jobserver robustness overview of 2026-12-01 (Ruslan's thread "Assess jobserver robustness after hardening", https://claude.ai/artifact/QXCbwkyt7Cs4G8aTQRkhD1) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** test_the_jobserver_package_stands_alone.py · test_the_pool_never_holds_more_than_its_ceiling.py · test_only_the_tracer_reaches_the_jobserver.py

## Motivation

`UX-901` left open whether the boundary is an import or a process. Today the wrappers live
under `tools/native_trace/wrappers/`, `bwrap_shim.py` names the jobserver 96 times, and
`tools/jobserver/pool.py` is 1,680 lines holding controller, broker, admission and shutdown.

## Decomposition

surfaces: `tools/jobserver/`; `tools/native_trace/wrappers/`; `tools/native_trace/bwrap_shim.py`
guards: the package stands alone with its client and shim policy; an import guard per actor module
gap: process or import boundary
track: judgement

## Required Fix

Decide import or process boundary, with a measured cost per tick for each. Move the client
and the shim's jobserver policy into the package. Split `pool.py` along its actors.

## Out of Scope

Moving the code to another repository.

## Acceptance Test

The package runs its own tests with no `bga` import. Mutations: import the tracer from an
actor module (red), leave a wrapper outside the package (red).

## Decision

Architect, 2026-12-02. Premise correction: pool.py is 1,709 lines; 56 test files import `tools.jobserver.pool` directly.

```text
Route:     import boundary unless the track's first step reverses it (a per-tick in-process call against one Unix-socket
           round trip at 1,000 elements); move the wrappers and token.c under tools/jobserver/client/, the shim's policy
           to tools/jobserver/shim_policy.py, split pool.py into _io, audit, controller, broker, admission, shutdown;
           pool.py goes; the harness patches the actor modules through one tuple
Rejected:  process boundary (pid map and CPU sampler become IPC each tick; proxy fds come from the spawning process);
           pool.py as a re-export facade (patching pool.os stops reaching broker.os, silently); splitting early
Files:     tools/jobserver/{_io,audit,controller,broker,admission,shutdown,shim_policy}.py (new); pool.py (removed);
           __init__.py, lifecycle.py, ledger.py; tools/native_trace/wrappers/ and token.c (moved); prebuilt.py; setup.py;
           bwrap_shim.py; the tracer (wrapper path); tests/jobserver_harness.py; tests importing pool;
           tests/unit/test_the_jobserver_package_stands_alone.py; tests/unit/test_only_the_tracer_reaches_the_jobserver.py
Guard:     tests/unit/test_the_jobserver_package_stands_alone.py - the package's tests in a subprocess whose meta-path
           finder refuses bga and the tracer; each actor module imports stdlib and siblings only; no client file outside
Mutation:  import the tracer from broker.py; leave ninja in native_trace/wrappers; harness patches pool only
Class:     product (R4)
Invariant: unchanged - UX-1510's walk passes with only its patch targets moved
```

Estimate ~1,700 moved + 250 new lines, opus. Runs last, after every row editing pool.py.

## Outcome

### The gap, measured

```text
$ git show 81b3ff7e1:tools/jobserver/pool.py | wc -l     # one module, every actor; the title's 1,680 is the filing's
2058
$ git ls-tree -r --name-only 81b3ff7e1 tools/native_trace/wrappers | wc -l     # the client, outside the package
13                                                                            # + tools/native_trace/token.c
$ git grep -lE 'tools\.jobserver\.pool|from tools\.jobserver import .*\bpool\b' 81b3ff7e1 -- tests examples | wc -l
41
$ python3 tests/jobserver_split_measure.py boundary    # one tick's tracer reach, 1,000 elements
in-process call    median     22.1 us  p99     88.1 us     # rerun at the close: 17.6 / 43.1
unix-socket trip   median    675.3 us  p99   1423.4 us     # rerun at the close: 655.4 / 1095.3 (37.3x)
ratio 30.5x; share of a 250 ms tick: 0.009% vs 0.270%
```

The shim's jobserver policy (37 names: the pin rule, the per-kind environment, the auth styles) lived in
`bwrap_shim.py`, which ships alone, so `decisions.py` spelled `JOBSERVER_PINNED` a second time.

The first step does not reverse the route: a process boundary costs 30x per tick and leaves the
Decision's other two reasons (proxy fds from the spawning process, the pid map as IPC) standing.

### The close, measured

```text
$ wc -l tools/jobserver/{_io,audit,controller,broker,admission,shutdown}.py
 501 _io.py  318 audit.py  498 controller.py  637 broker.py  186 admission.py  80 shutdown.py   (2220)
$ python3 -m tests.jobserver_harness 0 1000     # 81b3ff7e1, before
0 red of 1000        real 2m0.1s
$ python3 -m tests.jobserver_harness 0 1000     # after
0 red of 1000        real 1m41.3s
$ python3 tests/jobserver_split_measure.py traces 0 300 [--repo <git archive 81b3ff7e1>]; cmp before after
IDENTICAL            # 300 of 300 walks step for step (37.0 s each): only the patch targets moved
$ git grep -lE 'tools\.jobserver\.pool|from tools\.jobserver import .*\bpool\b' -- tests examples | wc -l
0
```

Shim decision (coordinator, 2026-12-03): splice. `tools/jobserver/shim_policy.py` is the one source;
`write_bwrap_shim` writes it whole between the shim's `# >>> shim_policy` markers, so the sandbox still
ships one file. In the tree the shim imports the 18 of the 37 it uses (no `noqa`, no new suppression); `decisions.py` is gone (`broker.py`
imports `JOBSERVER_PINNED` from `shim_policy`), so no duplicate and no equality test remain.

```text
$ python3 tests/jobserver_split_measure.py shim 81b3ff7e1   # its bwrap_shim.py vs the shim written now
defs old/new: 106 106 same keys: True differing bodies: ['_return_token']   # its docstring: pool._ -> _io._put_tokens
imports only old: 0 only new: 0
$ python3 -m pytest -n 1 -q <the 87 test files naming the shim, shim_policy or decisions>
1659 passed, 26 skipped in 515.56s
$ python3 tools/dev_sizes.py --check      # not adopted
grew: tools/bst_native_build_tracer.py file_lines 11651 -> 11667
grew: tools/native_trace/prebuilt.py file_lines 211 -> 217
```

Every non-blank line of `pool.py` past its imports is in exactly one of the six modules (a counted
diff, 0 missing). The harness's `ACTORS` tuple is the one patch list; `patch_actors` replaces a name in
every module that binds it, so each former `setattr(pool, ...)` in a test kept its reach.

Deviation: `test_only_the_tracer_reaches_the_jobserver.py` now exempts one site, `bwrap_shim.py` ->
`tools.jobserver.shim_policy` (`SHIM_REACHES`): the in-tree shim imports its policy, the written one carries it.

### Mutations verified red and reverted

| # | mutation | reddened | count |
|---|---|---|---|
| M1 | `from .. import bst_native_build_tracer` in `broker.py` | `imports_only_the_stdlib_and_itself`, `runs_its_harness_where_bga_and_the_tracer_cannot_import` | 2 failed, 21 passed |
| M1' | the same import made dynamic (`importlib.import_module`) at module level: the AST scan passes it, the subprocess's import of `broker` raises | `runs_its_harness...` | 1 failed, 22 passed |
| M4 | `import_module("bga")` first in `Broker.poll`: `_run_guarded` swallows it into an `error` row, so `red == []` held; the finder's count does not | `runs_its_harness...`: `refused 302 import(s): ['bga']` | 1 failed, 22 passed |
| M5 | the same in the leaked-refund branch to the global pipe (`broker.py:378`): seeds 0-2 never reach it, 3 and 5 do, so `SEEDS = 6` | `runs_its_harness...`: `refused 14 import(s): ['bga']` | 1 failed, 22 passed |
| M2 | `ninja` left in `tools/native_trace/wrappers/` | `no_client_file_lives_outside_the_package`, two package-data guards | 3 failed, 22 passed |
| M3 | `ACTORS = (_io,)`: the harness patches one module | `harness_patches_every_module_a_worker_runs_in`, `runs_its_harness...`, 73 in the ceiling file | 75 failed, 41 passed |
| S1 | a local `_AUTH_OVERRIDE_STYLES = frozenset(...)` re-added in `bwrap_shim.py` | `the_shim_defines_no_policy_name_and_imports_the_ones_it_uses` | 1 failed, 22 passed |
| S2 | `write_bwrap_shim` drops the splice | `the_spliced_text_is_the_policy_source`, `the_written_shim_runs_alone_and_reaches_its_policy` (`python3 -I`, empty cwd) | 2 failed, 21 passed |
| S3 | `splice_shim_policy` drops its trailing-newline line | `a_policy_without_a_trailing_newline_still_ends_its_line` | 1 failed, 11 passed |
| W1 | `from .refund import refund` (a new `tools/jobserver/refund.py`) at the top of `broker.py`; green under the lifecycle-only reader | `harness_patches_every_module_a_worker_runs_in`: `never patches ['tools.jobserver.refund']` | 1 failed, 11 passed |
| W2 | the same import inside `Broker.poll` | the same | 1 failed, 11 passed |
| W3 | `from . import audit` in `memory.py`, a leaf helper | `harness_patches_every_module_a_worker_runs_in` (helpers import only helpers) | 1 failed, 11 passed |
