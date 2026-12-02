# UX-1511: the pool's start, stop and fd teardown live in the tracer, outside the jobserver package

**Priority:** High | **Status:** 🟢 Done | **Depends on:** `UX-1466` | **Found by:** the jobserver robustness overview of 2026-12-01 (Ruslan's thread "Assess jobserver robustness after hardening", https://claude.ai/artifact/QXCbwkyt7Cs4G8aTQRkhD1) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_the_pool_owns_its_fds_from_open_to_close.py`, `tests/unit/test_a_failing_report_step_still_closes_the_pool_fifos.py`, `tests/unit/test_only_the_tracer_reaches_the_jobserver.py`

## Motivation

`tools/jobserver` imports only the stdlib (`UX-1466`), but `tools/bst_native_build_tracer.py`
names the jobserver 235 times and owns the fd teardown and the status write
(`git grep -c jobserver`, 2026-12-01). Two of the six findings open on #362 at 18:22 sit there:
a failed status write skips teardown (five deleted FIFOs still open), and a timed-out
controller join is not propagated. The shutdown class (10 defects) ended in the package only
where `PoolShutdown` took one stop order.

## Decomposition

surfaces: `tools/bst_native_build_tracer.py`'s pool setup and teardown; `tools/jobserver/pool.py`'s `PoolShutdown`; `tools/jobserver/__init__.py`'s exported names
guards: a guard that the tracer calls one start and one stop; a teardown guard on a failing status write
gap: whether the status write and `copy_out` move in or stay outside the stop
track: bounded, after `UX-1494`

## Required Fix

One object in `tools/jobserver` owns the vault, the proxies, the threads and their fds from
start to the last close. The tracer calls `start` and `stop` and nothing between. A stop that
cannot prove its workers exited keeps their fds and says so.

## Out of Scope

Moving the wrappers (`UX-1519`).

## Acceptance Test

`run_traced_build` with `jobserver_status_path=/dev/full` leaves no FIFO open in
`/proc/self/fd`; the tracer names no pool fd. Mutations: close the vault before the join
(red), raise in the status write before teardown (red).

## Decision

Architect, 2026-12-02. #362's last commits already fixed both Motivation defects (UX-1462 Outcome:
an inner `finally` closes the pool fds around every report step; a controller past its join
is `_OUTLIVED`), so this row is the ownership move. It takes UX-1494's items 2-4 (EMFILE leaks
the vault fd, a close error replaces the original, an AST pin only), which sit in this teardown.
`test_only_the_tracer_reaches_the_jobserver.py` checks absolute imports only; the tracer's
relative `from .jobserver.pool import ...` passes it today.

```text
Route:     a context manager `Pool(PoolSpec)` in new tools/jobserver/lifecycle.py (pool.py untouched);
           __enter__ opens vault, controller, proxies, broker, admission and closes what it opened if it raises;
           pool.env() gives the pool's variables; pool.stop() is idempotent (PoolShutdown order) and returns a
           frozen PoolStopped snapshot; tracer order: stop, status writes from the snapshot, copy_out, warnings;
           __exit__ stops if needed, closes proxies, admission proxies and vault via PoolShutdown.close, unlinks;
           an outlived worker keeps its fds; a close error under an in-flight one is add_note'd, never replaces it
Rejected:  start/stop pair (the window before the tracer's finally is UX-1494 item 2 again); status writes and
           copy_out inside stop (tracer format in the package); Pool in pool.py (UX-1510 edits it in parallel);
           folding PoolShutdown into Pool (the harness drives it); ExitStack in the tracer; another AST pin
Files:     tools/jobserver/lifecycle.py (new); tools/jobserver/__init__.py; tools/bst_native_build_tracer.py;
           tests/unit/test_only_the_tracer_reaches_the_jobserver.py; tests/unit/test_the_pool_owns_its_fds_from_open_to_close.py (new);
           tests/unit/test_a_failing_report_step_still_closes_the_pool_fifos.py; retire the AST pins in
           test_a_live_worker_keeps_its_fds.py and test_the_pool_stops_in_one_order.py; renames in tests calling tracer.<pool name>
Guard:     tests/unit/test_the_pool_owns_its_fds_from_open_to_close.py - every FIFO fd Pool opens is closed once, by close
           when no pool thread lives, else by the last thread to exit; a raising start leaves none; the step's own error surfaces
Mutation:  close the vault before stop() joins; close without try/finally; start drops its cleanup; __exit__ raises the
           close error over the in-flight one; copy_out before stop; restore the tracer's relative pool import
Class:     product (R4)
Invariant: each pool fd is closed once - never under a live pool thread that may use it, never twice, never left open;
           seeded walk, 20 seeds, one fault each from {EMFILE at the k-th proxy, a tick past its join, ENOSPC on each
           status path, unlink raising, KeyboardInterrupt in the build}, os.close wrapped to catch a double close
```

Estimate: ~150 production lines, ~170 test lines; implementer on opus, opus verifier plus blind Haiku; breaker after merge.

## Outcome

**Invariant:** each pool fd is closed once - never under a live pool thread that may use it, never
twice, never left open. Held by the seeded walk: `os.open`/`os.close`/`Thread.start`/`_thread_exits`
wrapped, 14 distinct cases (each once): `emfile` k=1..4, `held` controller/broker/admission, `enospc` on
all three status paths, `unlink`, `interrupt`, `report_interrupt` (a KeyboardInterrupt in a report step after
`copy_out`), `start_interrupt` (one from `PoolController.start` inside `__enter__`); `/proc/self/fd` read after.

### The gap, measured

```text
$ python3 -m pytest -q -p no:xdist tests/unit/test_the_pool_owns_its_fds_from_open_to_close.py \
    tests/unit/test_a_failing_report_step_still_closes_the_pool_fifos.py \
    tests/unit/test_only_the_tracer_reaches_the_jobserver.py      # the three, on a git archive of 80ac608cf
FAILED ...open_to_close.py::test_each_pool_fd_is_closed_once_never_under_a_live_thread_never_left_open[0,5,10,15]
FAILED ...pool_fifos.py::test_a_close_error_behind_a_failing_step_is_a_note_on_the_steps_own
FAILED ...jobserver.py::...::test_the_tracer_reaches_no_submodule_and_no_undeclared_name
6 failed, 28 passed in 33.98s
E   AssertionError: left open: [.../bind/admission_proxies/leaf-a.bst.fifo, .../bind/jobserver,
    .../bind/proxies/giant.bst.fifo, .../bind/proxies/leaf-a.bst.fifo] (emfile, 4)
```

EMFILE at proxy k leaked the vault and the k-1 proxies opened before it (UX-1494 item 2); the
unlink's EACCES replaced the status write's ENOSPC (item 3); `from .jobserver.pool import` passed the
boundary guard. The held/enospc/unlink/interrupt seeds were green at base (UX-1462's fixes).
`grep -c jobserver tools/bst_native_build_tracer.py`: 235 -> 212; `grep -oE "jobserver_fd|proxy_fds|PoolShutdown|
close_jobserver|create_jobserver_proxies" | wc -l`: 29 (25 lines) at 80ac608cf -> 2 (`_fit_proxy_fds`, its def and
call); `test_the_tracer_names_no_pool_fd` holds it, `_fit_proxy_fds` the one allowed name.

### The close, measured

```text
$ python3 -m pytest -q -n 2 tests/unit/test_the_pool_owns_its_fds_from_open_to_close.py \
    tests/unit/test_a_failing_report_step_still_closes_the_pool_fifos.py tests/unit/test_only_the_tracer_reaches_the_jobserver.py \
    tests/unit/test_a_refused_release_row_mints_no_token.py tests/unit/test_a_live_worker_keeps_its_fds.py \
    tests/unit/test_the_pool_stops_in_one_order.py tests/unit/test_the_proxies_fit_under_the_open_file_limit.py
82 passed in 10.50s
$ python3 -m pytest -n 2 -q $(python3 tools/dev_touching.py --base 80ac608cf --list)    # 184 files
1 failed, 4717 passed, 64 skipped in 380.44s
```

The one red was `test_every_doc_path_a_help_string_names_exists`: `docs/audits/mutation.md`, an
ignored record absent from the worktree; copied in, the file reads 8 passed.

### Mutations verified red and reverted (14)

| # | mutation | reddened |
|---|---|---|
| M1 | `Pool.stop` closes the vault before `PoolShutdown.stop` joins | 20 (every seed: closed under a live thread, then twice) |
| M2 | the tracer's teardown after its steps, not around them (`Pool.__enter__()`, `__exit__` last in the `finally`) | 8 (seeds 1, 6, 11, 16; the three `/dev/full` params; the note test) |
| M3 | `__enter__` drops its cleanup | 4 (seeds 0, 5, 10, 15) |
| M4 | `_close` raises the close error over the in-flight one | 1 (the note test: EACCES, not ENOSPC) |
| M5 | `copy_out()` before `pool.stop()` | 1 (the copied ledger has no `final` row) |
| M6 | the tracer's `from .jobserver.pool import opening_seed` restored | 1 (the boundary guard) |
| M7 | `_close_fds` closes each fd directly, no hand-off to a live worker | 4 (seeds 2, 7, 12, 17: the `held` seeds) |
| M8 | `Pool.stop` not idempotent | 1 (one `PoolShutdown.stop` per capture) |
| M9 | `Pool.env` never names the auditor | 3 (`controller audits`, `broker`, `fixed, broker`) |
| MX | `__exit__` returns early, no `_close`, when the error is not an `Exception` | 1 (`report_interrupt`, seed 11) |
| MV | `__enter__` catches `except Exception` for `BaseException` | 1 (`start_interrupt`, seed 12) |
| MN | the tracer calls `close_jobserver(-1)` directly | 1 (`test_the_tracer_names_no_pool_fd`) |
| MB | the tracer: `from . import jobserver as _js_pkg`, then `_js_pkg.pool.opening_seed` | 1 (the boundary guard) |
| MB2 | the tracer: `from tools import jobserver as _js_pkg`, then `_js_pkg.memory.opening_share` | 1 (the boundary guard) |
| MC | the scanner stops reading `from X import name` as `X.name` | 2 (the bypass self-tests) |

M1-M9 were run on the 20-seed walk, their seed numbers are that walk's; the review's walk is 14 cases, one seed each.
Review fixes restored: the seven guard files plus the context map read 116 passed. `Pool._close` keeps its
`getattr(error, "add_note", None)`: `pyproject.toml` pins pyright's `pythonVersion = "3.9"`, where `add_note` is unknown. The retired AST pins - `test_run_traced_build_closes_the_pool_fds_only_through_the_shutdown`,
`test_run_traced_build_stops_the_pool_only_through_the_shutdown`, `test_run_traced_build_names_the_auditor_only_through_that_step` -
are M1/M2/M7, M8 and M9's guards now.

**Deviation:** the Files list missed three pins (the auditor AST pin in test_a_refused_release_row_mints_no_token.py, the proxies text pin, the broker test's tracer import) and the quality_reference cells; 8 names joined jobserver __all__; the controller now starts after rank_admission, so the ledger has fewer rows and the final row's sampled_s/idle_token_s describe the build only (breaker r182 measured 20 -> 9 rows; kept as the better reading); add_note stays behind getattr because pyright reads 3.9.
