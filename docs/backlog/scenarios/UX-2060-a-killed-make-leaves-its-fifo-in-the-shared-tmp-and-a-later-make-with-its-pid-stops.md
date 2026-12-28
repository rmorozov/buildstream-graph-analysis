# UX-2060: a killed make leaves its fifo in the shared /tmp, and a later make with its pid stops

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** UX-1910 | **Found by:** round 213 push-check 2026-12-13 (flake213) | **Serves:** R4 | **Topic:** guards | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** tests/unit/test_a_killed_makes_fifo_stays_in_its_modules_dir.py

## Motivation

make 4.4.1 creates its fifo pool as `$TMPDIR/GMfifo<pid>` and stops (`jobserver mkfifo: ... File exists`, exit 2) if
the name exists. A SIGKILLed make cannot remove it. This container's `/tmp` held 61 stale `GMfifo*` after two days
of suite runs (pid_max 32768, about 0.19% of fifo-style makes collide). push-check at ec7eab513 failed 2 cells on it
(`test_a_wrapped_tool_matches_the_bare_one` bare run, `test_a_plus_recipe_holds_the_ceiling[16-40]`); 3 of its log's
lines and 1 at f4a6f7e54 read `File exists`. Cell runs in isolation: 1/40 on the branch, 0/40 on main. The fault file
(`test_a_minted_pools_books_hold_under_every_fault.py`) left 1 fifo per run on the branch, 0 on main (58 -> 190 cells
in round 213). Deleting the files only resets the clock.

## Decomposition

surfaces: tests/minted_fault.py and the make-4.4 test files' environments
input classes: a killed top make, a killed sub-make, a clean exit; fifo style and pipe style
guards: GMfifo count in a per-test TMPDIR
track: judgement - per-test TMPDIR for every spawned make, or unlink after a kill

## Required Fix

No test leaves a `GMfifo*` in a TMPDIR another test's make reads.

## Out of Scope

- make's own behaviour on a stale name: declined, upstream's.

## Acceptance Test

After the fault file runs, its TMPDIR holds no `GMfifo*`, and no other file's make shares that TMPDIR.

## Decision

The session's, 2026-12-22, on main 64df99f03 (round 242, lane U).

- make 4.4.1 reads `MAKE_TMPDIR` before `TMPDIR` for its own temporaries (`strings` on the pinned 4.4.1:
  `get_tmpdir`, `MAKE_TMPDIR`). Setting it moves the fifo and nothing else: python's `tempfile`, casd and the
  wrappers keep their `TMPDIR`.
- `tests/conftest.py` gives each test **module** its own `MAKE_TMPDIR` in `os.environ` (an autouse, module-scoped
  fixture over `tmp_path_factory`), so no two files' makes share a directory and pytest removes it.
- A test that builds a child's environment from an empty dict must pass `MAKE_TMPDIR` on; the ones that start a
  4.4 make are found by running the 4.4 files under an empty `TMPDIR` and reading what lands there.

Declined: unlinking after a kill (every kill site would have to know its make's pid, and the tracer's kills do not).

## Outcome (round 242, 2026-12-22)

`tests/conftest.py`'s `make_tmpdir` (autouse, module-scoped) sets `MAKE_TMPDIR` to a `tmp_path_factory` dir.

Method: `unshare -m`, a private `/tmp`, the pinned make 4.4.1 bound over `/usr/bin/make` (CI's version),
`TMPDIR=/tmp/empty`, inotify on both roots, `pytest -n 2`.

**Gap**, without the fixture (`fallback_that_cannot_relay`, `relayed_makes_plain_line`, `minted_pools_books`):

```text
GMfifo created in the shared roots: 7 (5 fallback, 2 fault file)
left: /tmp/empty/GMfifo20278          (the fault file's SIGKILL cell)
13 failed, 227 passed
```

**Close**, with it, the same three files:

```text
GMfifo created in the shared roots: 0
left: (nothing)
.../pytest-0/popen-gw1/make1/GMfifo14885      <- the killed make's, in its module's dir
13 failed, 227 passed                          <- the control's 13: a shell script as /usr/bin/make
```

The 138 test files that name make or a 4.4 pin, under the same sandbox with the fixture: 0 fifos created in
`/tmp` or `TMPDIR`, 0 left; 4965 passed, 19 failed, 22 errors. The failing files rerun outside the sandbox:
380 passed, 5 failed, the 5 `test_the_loop_stays_fast.py` fails on a clean clone of e433d452b too.

No child built from an empty dict lands a fifo in a shared root. The other direction does: `MAKE_TMPDIR`
outranks a `TMPDIR` a test names for its own child. `relayed_makes_plain_line[closed]` went red (peak 24 for
12: make's own pool left the `t m$p` TMPDIR the case is about). That `_setup` and the fault file's `walk`
env now name `MAKE_TMPDIR` beside `TMPDIR`.

| mutation | guard |
|---|---|
| `autouse=False` | 1 failed: fifo in the shared TMPDIR |
| `scope="session"` | 1 failed: two modules share one `MAKE_TMPDIR` |
| the basetemp, not a `mktemp` | 1 failed: two modules share one `MAKE_TMPDIR` |
| `MAKETMPDIR` (misspelt) | 1 failed: fifo in the shared TMPDIR |
| `_setup` without `MAKE_TMPDIR` | `relayed_makes_plain_line[closed]` 1 failed, peak 24 |

**Deviation:** the directory is one a module, not one a test, by the Decision; fifos a killed make leaves stay in it until pytest prunes its base dir.
