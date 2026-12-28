# Round 299 - a capture keeps its report on bad input (the tracer's tail)

Run on 2026-12-24 on `claude/project-thread-vn0vtf`, base main `5c050cb6e`, `efd9f3b4d` merged in. Ruslan queued these rows from the backlog overview.

```text
closed        UX-3087, an odd row in the jobserver's log no longer costs the report
              UX-3083, the out-of-memory note asks for a signal 9
              UX-3021, a script's CPU samples outlive a refused wrapped log
              UX-3022, a script's log path that is a device is refused, not removed
              UX-3020, a run directory holds this build's files or none
              UX-2964, no helper thread takes a capture's signal
              UX-3200, two sandboxes of one shim pid are two in every block
              UX-3088, what no pid could settle is counted and listed
              UX-3433, an outer capture's SIGTERM is no second Ctrl-C (filed here, from its CI)
filed, open   UX-3430, a sandbox nothing names leaves its element's dependencies "never read"
              UX-3431, a sandbox with no trace record leaves its tokens to another element
              UX-3432, a Ctrl-C inside a weakref callback is swallowed (seen in PR 527's CI)
              UX-3434, a stalled terminal turns one Ctrl-C into a kill
index         derived: `dev_close_task.py --index` and `--counts` (printed, not committed)
```

## What a reader sees

One bad row in the jobserver's log ended a capture with a traceback and no report; it is now left out and counted. Elements built in sandboxes
that shared a process id get their own names. A capture in which no pid is shared has the same report, byte for byte. No real `bst` was run: the
builds are the fake one's.

## Checks

- **Breaker**: a design pass, 25 attacks answered in the task files, then the code. First code pass two new Highs, second none, third one: a
  capture with no Plane 1 log lost its report to the second pass's own fix. All fixed, with a guard.
- **Verifier**: seven rows conform; `UX-3088` was held on a guard no task file names, and is fixed. Three behaviours had no guard; all have one.
- **Guard auditor**: 41 guards, one a proxy: the thread sweep matched names. It now ties each thread made to its start.
- **Codex**: clean on two heads; on the third, clearing a linked run file removed what the link leads to. A breaker pass on
  the fix found two Highs of the same step, neither on main: it was rebuilt, and an extraction is now renamed into place.
  A pass on that found one Medium, fixed: `run/` was there before it was whole.
- **CI**: one failure on the joined head was a race that main has too, `UX-3433`; forced on both trees, then fixed. On
  `bc2203af5` two: a guard of the call's shape, now of what lands in the run directory; and a kill step slowed by the runner's
  other processes, 0.02 s to 1.01 s under six churners on both trees, so the cell now sees its own alone.
- **Mutations**: 91 of 91 red.

## Breaker Lows

- low · `tools/bst_native_build_tracer.py` · signal · mixed-files · a second SIGINT over 1 s after the first, while a refused extraction is cleared, keeps the cut files · `two SIGINTs 1.2 s apart at the extraction`
- low · `tools/bst_native_build_tracer.py` · ordering · wrong-element · an OPENS block before its sandbox's first START or END goes to the earlier sandbox of its pid, uncounted · `a second sandbox whose first line is OPENS`
- low · `tools/bst_native_build_tracer.py` · unrun-mode · mixed-files · SIGKILL during a build leaves the last build's run files · `kill -9 <capture>`
- low · `tools/bst_native_build_tracer.py` · signal · mixed-files · a SIGINT just as the extraction's directory is made or removed leaves a `.extracting-` directory · `SIGINT at mkdtemp's return`
- low · `tools/bst_native_build_tracer.py` · failed-write · mixed-files · a full disk at a rename, then a SIGINT while that is cleared, leaves some of the four files · `ENOSPC at the second rename, then SIGINT`
- low · `tools/bst_native_build_tracer.py` · identity · mixed-files · an old run file's mode is not kept: 0600 comes back as the umask gives · `chmod 600 run/graph.json, then a capture`
- low · `tools/bst_native_build_tracer.py` · ordering · mixed-files · two captures into one run directory mix their files (pre-existing), and one refused clears the other's · `two captures, one --run-dir`
- low · `tools/bst_native_build_tracer.py` · unrun-mode · mixed-files · SIGKILL between the renames into a new run directory leaves some of the four there; pre-existing, wider · `kill -9 at the second rename`
- low · `tools/bst_native_build_tracer.py` · failed-write · mixed-files · a refused extraction leaves the missing parents it made · `--run-dir a/b/run, no a`
- low · `tools/process_tree.py` · ordering · slow · the kill step looks again after any process of the machine died, so a busy host holds it up to its 5 s; pre-existing · `six loops of short-lived processes`
- low · `bga/disclosure.py` · unrun-mode · lost-data · the policy does not name `binary_cost.<element>.note`, so `disclosure.gaps` refuses the member; pre-existing · `an element whose binary_cost holds only a note`
- low · `tools/bst_run_wrapped.py` · ordering · interrupt · a Ctrl-C within PAIR_S of a SIGTERM absorbed as the grace runs out is dropped as its twin · `INT, lapse, TERM in the gap, INT 0.5 s later`

## Agents

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| breaker | opus-5-6 | high | UX-3200 | design pass over the eight rows | 156k | 31 | 4.4 m | $1.43 |
| breaker | opus-5-6 | high | UX-3200 | three code passes: two new Highs, none, one | 750k | 57 | 35 m | $6.32 |
| verifier | opus-5-6 | high | UX-3088 | seven rows conform, one held; three behaviours unguarded | 451k | 40 | 32.2 m | $3.16 |
| guard-auditor | haiku-5-5 | high | UX-3200 | 41 guards, one a proxy | 131k | 44 | 6.2 m | $0.21 |
| session | opus-5-6 | unknown | UX-3200 | eight rows closed, two filed | 1119k | 226 | 87.2 m | $19.51 |
| breaker | opus-5-6 | high | UX-3433 | one line of the stop path: no new High, an older Medium filed | 81k | 18 | 10 m | $1.02 |
| breaker | opus-5-6 | high | UX-3020 | the first link fix: two new Highs, so the step was rebuilt | 55k | 12 | 28.4 m | $0.58 |
| breaker | opus-5-6 | high | UX-3020 | the rebuilt step: no High, one new Medium, fixed | 106k | 20 | 40.3 m | $1.05 |
| breaker | opus-5-6 | high | UX-3020 | a new run directory made at the end: three Lows | 82k | 12 | 2.6 m | $0.72 |
