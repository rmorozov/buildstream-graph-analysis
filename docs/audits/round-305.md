# Round 305 - two builds that a shared pool got wrong

Run on 2026-12-24 on `claude/project-thread-lm4x0p`, base main `dd13dd959`. Ruslan picked this lane, the shared pool, from the backlog overview.

```text
closed        UX-3362, a cargo element told one job runs one rustc
              UX-3360, each sandbox's make answers for itself, on its own row
filed, open   UX-3540, a cargo told one job in another kind's element is widened by the pool
              UX-3541, the shim takes a descriptor or a line for what it expected; UX-3542..UX-3559 unused
index         derived: `dev_close_task.py --index` and `--counts` (printed, not committed)
```

## What a reader sees

Both show only under `--jobserver`. Real bubblewrap 0.9.0 and cargo 1.97.0, three tokens beside the slot
([`shared_root.py`](data/round-305-shared-root/shared_root.py)):

```text
                                                       base          here
make 4.4.1, then make 4.3, one build-root              path, path    path, none    make 4.3 stops on a path
make 4.3, then make 4.4.1, one build-root              none, none    none, path    the second had lost the pool
a cargo element with CARGO_BUILD_JOBS=1, rustc at once 4             1
```

A project whose elements all build in one directory had the first element's make decide for every later one, and the capture named that make on each.
A `cargo` element that BuildStream told to run one job ran as many as the pool had.

## Checks

- **Design attack**: 12 findings, two High, on a rule that pinned every `cargo` element told one and hid the pool from every other kind. The rule was
  narrowed; the rest is `UX-3540`.
- **Verifier**: `UX-3360` passes. `UX-3362` was held on one High, the breaker's own: `MAKEFLAGS=-j` or `-kj8` was read as no width. Fixed.
- **Breaker**: on the built head one High, two Mediums, four Lows; on the fix one Medium and one Low, the same width in a declared name and in
  `GNUMAKEFLAGS`; on that fix nothing, over 29,650 combinations. All fixed but the four Lows below, one of a class seen before and now `UX-3541`.
- **Mutations**: 22 of 22 rows red.
- **Not measured**: a whole `bst` build of a project with one build root.

## Breaker Lows

- low · `tools/bst_native_build_tracer.py` · unrun-mode · message · a wheel's scrubbed auth is not warned about · `pyproject, MAXJOBS=4, make 4.3`
- low · `tools/native_trace/bwrap_shim.py` · capacity · message · a make that times out is asked twice and scrubbed unsaid · `make --version over 5 s`
- low · `tools/native_trace/bwrap_shim.py` · signal · lost-data · a shim killed in the make probe leaves no decision row · `TERM during make --version`
- low · `tools/native_trace/bwrap_shim.py` · identity · message · the row names the first line make prints, whatever it is · `a note before the version line`

## Agents

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| breaker | opus-5-6 | high | UX-3360, UX-3362 | design pass: 12 findings, two High; the pin narrowed, UX-3540 filed | 164k | 24 | 7 m | $1.69 |
| breaker | opus-5-6 | high | UX-3360, UX-3362 | three code passes: one new High, then none, none; every fix read again | 302k | 34 | 14.3 m | $2.95 |
| verifier | opus-5-6 | high | UX-3360, UX-3362 | PASS on one, HOLD on one, the High the breaker found too; one unguarded branch, guarded | 130k | 33 | 9.1 m | $1.31 |
| session | opus-5-6 | unknown | UX-3360, UX-3362 | designed, built, read with real sandboxes | 446k | 82 | 38 m | $7.51 |

The agents' wall is their run time as the harness reported it; first to last line of a transcript reads 155 to 184 minutes, idle time included.
