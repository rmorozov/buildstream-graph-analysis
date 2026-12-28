# Round 291 - a quiet tie has a price, and a consumer says what it read

Run on 2026-12-24 on `claude/project-thread-ka7pqa`, base main `b52d00810`. Ruslan asked what is next for churn and cutoff, and chose
the coupling lint, then the pricing of a split element. The lint and the hook landed first (PR 517), the split price after it.

```text
closed        UX-1806 (each quiet tie named, and priced by cutting it), UX-1802 (what class of file a consumer opened),
              UX-3290 (filed here: the hook never saw a file read through `fopen`), UX-1803 (what a split of an element would save)
filed         UX-3291 (Medium, open: an open under a directory fd is counted and not named)
              UX-3292 (Medium, open: a dependency only a killed process read looks unread)
              UX-3293 (Low, open: the opens reader pays per process and per staged file, seen by two rounds)
              UX-3294 (Medium, open: the hook asks the loader for `open`, whose lock a plugin or a sharer can hold)
index         derived: `dev_close_task.py --index` and `--counts` (printed, not committed)
```

## What a reader sees

`bga churn` ends its tables with the ties that carry a change too far. On freedesktop-sdk at commit cc867253:

```text
$ bga churn . --since 2025-12-05T08:00Z
Quiet couplings (top 5 of 159; each tie cut alone, its wide side then staying put):
  builds saved commits   reach  if cut  what ties them
         7,877      46     262      87  elements/include/linux.yml and 1 more with the same readers: read by 4 elements, ...
         6,212       3     102      13  components/python3-dbus-deviation.bst build-depends on components/python3-sphinx.bst, ...
```

No tie is worth 2% of the year's 443,985 re-keyed builds, and a source file of its own for each bootstrap tool (python3, pkg-config, rsync)
takes 226 world commits to 221, not to 195 as the filing had it. Early cutoff and a pinned version are what reach the build tools.

A capture with `--trace-opens` says per dependency what was opened by class, and `interface_only` marks a consumer that read headers and
`.pc` files alone. The hook records more opens than it did, so a new capture may list fewer never-read dependencies.

`bga whatif --split libfoo.bst` answers what cutting an element in two would do: who moves to the interface and who stays and why, what one change
rebuilds before and after, the share of interface changes under which it pays, and the critical path. A consumer moves only when its whole
build was seen to read headers and `.pc` files alone, so with static programs in the sandbox and the default spine nobody moves, and it says so.

## Checks

The breaker's pass over `UX-1802`'s design found eight ways to take a link for a header read; the hook's `fopen` gap is one, and main's own.
Its pass over the code found 11 failures, four High, and a second pass three Mediums: fixed, accepted in the task's `## Attacks`, or filed. The
independent review held two rows: 82 of 192 edge prices were low, for the guard's oracle replayed only the commits the code counted. The
oracle replays every commit now, and a random-graph guard cuts every edge of 300 graphs. 108 mutations, all red; the tables are in the
three Outcomes.

The branch joins two open lanes and main. `UX-3101` and `UX-3290` had opposite answers for when the hook asks `dlsym`, git merged them without a
conflict, and `UX-3101`'s guard was red at once. The breaker's pass over the join found 8 failures of this round's wrappers, two High. The
wrappers ask the loader for nothing now, and record before the call; three passes over that found one High, 3 Mediums and 7 Lows, fixed but for
four Lows. The High was a guess at where a table lies that a library over a GiB broke; where the hook cannot tell, it asks the loader.

The review of `UX-1803` replayed 4,000 random graphs with its own model and found no figure apart, and two consumers judged wrongly on real
builds: one whose build had failed before its link, and one behind a stack. 44 more mutations, all red.

Codex found one: a log saved by an older hook, read again, marked a consumer whose `fopen` reads it had never recorded. A block says `stdio=1` now. The breaker's pass over
that found nothing new. One reading it keeps: an old hook's block left under `unknown` in a merged log does not withhold a consumer's mark.

CI redded one timing cell of the minted pool on #517 and passed it on the head before; 75 stops on each of head and main agree. Filed as `UX-3295`.

## Breaker Lows

- low · `tools/bst_native_build_tracer.py` · signal · lost-data · a process with threads that leaves by `_exit`, as lld does, reads as ended without saying what it opened, so its element is never `interface_only` · `run.py "CC h/tex"`
- low · `tools/bst_native_build_tracer.py` · identity · wrong-figure · a library opened under a soname nobody staged gives no doubt · `rd.py, line 3: interface_only`
- low · `tools/native_trace/hook.c` · signal · stops · with opens on, `open` of a pointer it cannot read ends the program, where libc says EFAULT, on main too; `fopen` of a wild pointer past the first page as well · `badpath 7: signal 11`
- low · `tools/native_trace/hook.c` · identity · lost-data · an `LD_AUDIT` auditor that redirects `fopen` only where it binds to libc does not see the wrapper's lookup · `sym/aud.so`
- low · `tools/native_trace/hook.c` · ordering · hangs · an `fopen` a library defines as an ifunc, or any beside a library loaded within 64 GiB of the base it was linked at, is asked of `dlsym` at the first call, so it can still wait for the loader's lock or clear a pending `dlerror` · `env N=1 ./hhiq hp.so; ./hhs hp.so`
- low · `tools/native_trace/hook.c` · capacity · stops · a library that spans over 32 GiB of addresses and was moved by less than twice that ends the program at its first `fopen` · `setarch -R ./mw`
- low · `tools/bst_native_build_tracer.py` · scale · slow · the opens pass takes 5.1 s of CPU for 400,000 processes, 3.3 s before · `gen.py 400000 50`
- low · `tools/bst_native_build_tracer.py` · scale · slow · the aliases of 900,000 staged files hold about 350 MB · `scale.py`

## Agents

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| breaker | opus-5-6 | unknown | UX-1802 design | the first design read a link as interface-only 8 ways; led to UX-3290 | 105k | 18 | 57.8 m | $1.07 |
| breaker | opus-5-6 | unknown | UX-3290, UX-1802 code, two passes | 11 findings, 4 High, then 3 Mediums; fixed, accepted or filed | 343k | 45 | 23.3 m | $3.68 |
| breaker | opus-5-6 | unknown | UX-3290 joined with UX-3101, six passes | 3 High, 5 Mediums and 11 Lows in the wrappers; fixed, accepted as a Low or filed as UX-3294 | 917k | 74 | 45.3 m | $8.27 |
| verifier | sonnet-5-6 | unknown | UX-1806, UX-3290, UX-1802 | PASS on one, HOLD on two; 82 of 192 edge prices low | 718k | 57 | 63.8 m | $2.98 |
| verifier | sonnet-5-6 | unknown | UX-1803 | HOLD: 2 High on real builds, 6 red tests, 11 untested clauses; all fixed | 316k | 44 | 22.9 m | $1.70 |
| session | opus-5-6 | unknown | UX-1806, UX-3290, UX-1802 | designed, built, read on fdsdk and on a real BuildStream build | 837k | 172 | 109.9 m | $15.31 |
