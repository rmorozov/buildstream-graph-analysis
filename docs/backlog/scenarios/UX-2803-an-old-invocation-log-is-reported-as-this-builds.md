# UX-2803: an old invocation log is reported as this build's

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** round 260's breaker, on the answer to Codex, 2026-12-23 | **Serves:** R1, R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_capture_reports_its_own_build.py`

## Motivation

`bga capture run --invocation-log inv.jsonl` over an earlier file, and a build that runs no sandbox: the report reads the earlier rows.
Three old rows with `spine_traced: true` gave `spine_policy {'sandboxes': 3, 'spine_traced': 3, 'policy': 'on'}`, exit 0 and no
`lost_records`; with no old file it is `None`. Main does the same, and so does a Ctrl-C before the build. An unnamed invocation log
goes to a fresh scratch path and is not affected.

## Decomposition

surfaces: `_copy_invocation_log` and the report step in `tools/bst_native_build_tracer.py`
inputs: an old `--invocation-log`, an old `--argv-log`; a build with no sandbox, one all cached, one interrupted before it began
gap: the log is copied out only if the shim made one, and the report reads whatever stands at the path

## Decision

One design for this row, `UX-2800` and `UX-2802`: when a capture may touch a file an earlier one left. Revised after the attacks.

```text
Route:     "Begun" is one fact, `Owner.began`: the process that started `bst` sets it on the line after. Under a script the shim
           says so by renaming a mark in its own directory, then and when it passes a second build through; a trace or a row in
           the scratch counts too, for a `bst` no shim saw. Before the pool the raw log and the wrapped log are only opened for
           append, to refuse early what cannot be written, and a file this made goes again. Once the pool is open and the locks
           were waited for, `_claimed` raises for a signal seen by then, empties the raw log and removes every old book; then the
           samplers open theirs. A capture that ends before it began copies nothing out and writes no report: an interrupt is
           `main`'s "Interrupted before the build started", a log refused at its first line "no build was started". At the
           teardown each book is the scratch's or absent; an old one that will not go is a lost record and is not read.
           `UX-2632`'s missing-row note asks for a trace that holds something. A snapshot asks for "began" after an interrupt too.
Rejected:  An empty invocation log for "no sandbox ran": it adds a correlation block to every all-cached report. Every output in
           the scratch until `bst` runs: a live log could not be followed, and a killed capture would leave none. The log as the
           shim's witness: it is there before its build, and the script's to remove.
Files:     tools/bst_native_build_tracer.py tools/bst_run_wrapped.py tools/bga_snapshot.py
Size:      130
Guard:     test_a_capture_reports_its_own_build.py: every named output seeded with old rows
Mutation:  keep an old book at the claim and at the teardown; ignore `began`; empty the logs before the pool; the note without
           a trace; no mark from the shim; a second build that does not count
Class:     product (R1, R4)
Invariant: A capture refused or interrupted before its pool was open and its locks waited for changes no file an earlier one left.
           One whose `bst` ran leaves at each named path its own record or none, and reads no other.
Proof:     "did bst start": `Owner.began` and the shim's mark, each written by the process that started it.
Split:     one track, with UX-2800 and UX-2802
```

Between the claim and `bst`'s start an earlier file is already gone: a log refused at its first line, a `bst` that cannot be
executed, a script that runs no `bst build`. Each ends with its own words and no report.

## Attacks

Breaker design pass (opus, 2026-12-23, main fa46ef014), one new High. "A:" is the answer.

1. **High · unrun-mode** - under a script `Owner.began` was never set, so a Ctrl-C hours in would have lost the trace. A: the shim's mark.
2. **Medium · unrun-mode** - a script with no `bst build` is known only once it is over. A: named above, as on main.
3. **Medium · failed-write** - a direct build's log refused at its first line had no ending. A: "no build was started", exit 1.
4. **Medium · ordering** - a second build beside a first that never starts. A: it marks too.
5. **Medium · ordering** - a log taken back lets a retry be recorded under the first one's refusal. A: the shim takes none back.
6. **Medium · signal** - a shim killed in its lock wait leaves a log. A: the mark is the witness, and that log goes.
7. **Medium · signal** - the bare interrupt became a partial build again once the teardown began. A: it does so only for a build.
8. **Medium · unrun-mode** - `bga snapshot` never asked after an exit 130. A: it does.
9. **Medium · signal** - `bga` killed mid build left earlier books beside this log. A: they go at the claim, not at the teardown.
10. **Medium · ordering** - a wrapped log that is a FIFO is waited for after the claim. A: named above; no report, no partial build.
11. **Medium · identity** - a device is not removed. A: only regular files go.
12. **Low · failed-write** - `bst` cannot be executed. A: named above.
13. **Low · unrun-mode** - the status files and `--diagnose`'s stderr directory. A: both go at the claim.
14. **Low · identity** - a file this made is removed only if it is that inode, and empty.

Code passes (opus, 2026-12-23): twelve new Highs in the build and its answers, each answered with a guard.

15. **High · identity** - a directory named as a record was removed whole. A: a regular file alone goes.
16. **High · failed-write** - a mark that could not be renamed made a finished build none. A: the log's words are a second witness.
17. **High · failed-write** - a refused log beside a `bst` no shim saw: the log went, and the report failed on it. A: a sandbox's trace
    counts as a build, and a report needs no build log. A Ctrl-C there had no report on main either.
18. **High · identity** - a link a sandbox left in the stderr directory cost what it led to. A: the link itself is unlinked.
19. **Medium · ordering** - a script that ends before its background build starts lost its log. A: at a script's end any log is a build's.
20. **Medium · unrun-mode** - a script no shim heard of lost its samples and `--diagnose` file. A: both are kept, as on main.
21. **Medium · identity** - a FIFO or a device at `--wrapped-log` was replaced under a script, on main too. A: `UX-3022`.

22. **High · unrun-mode** - a log the script wrote itself, of a `bst` it ran by its path, was removed. A: see below 30.
23. **Medium · identity** - a FIFO the script made at that path was opened and waited for. A: it is not opened.
24. **Medium · failed-write** - a sandbox's link that cannot be unlinked ended the capture. A: it stays, and the build runs.

25. **High · signal** - an interrupt removed the empty log of a by-path `bst` that loaded in its own session. A: see below.
26. **High · unrun-mode** - a script's own log that begins as a shim's does was taken for a head without a build. A: see below.
27. **Medium · identity, scale** - so was one bga may not read, and one whose first line passes 64 KiB. A: see below.
28. **Medium · signal** - a shim killed in its lock wait, then a `bst` by its path, lost its report and snapshot. A: see below.
29. **High · signal** - 25 and 26 again, after a shim that gave up its wait. A: see below.
30. **High · failed-write** - a log refused in its head, then a retry that appends to it, was no build. A: see below.

31. **High · signal** - where every signal is ignored no owner is kept, so a shim took a finished build's log back. A: see below.
32. **Medium · ordering** - a writer that had the log open when its shim took it back. A: see below.
33. **High · ordering** - a `bst build` by its name after a shim gave up: its own shim found no mark to rename. A: it renames that one too.

These, 17 and 22 came of one guess: the capture read the log to tell who wrote it. The guess is gone. The one process that knows, the
shim, says so when it ends without a `bst` started: it renames its mark to its log's inode, size and time as it leaves them. Any other
log is a build's, and so is that one once anybody wrote in it. Only an interrupt removes a log still as its shim left it.

### The advisor's review (2026-12-23, asked for by the owner)

No redesign. Taken: samples under a script are kept whatever is known of a build, the words claim no more than bga saw, and the refusal of
a FIFO, a device or a directory at `--wrapped-log` (21) is out, as a change to what main does: `UX-3022`. Not taken: the stderr links and
the status files (13, 18, 24) stay, since they are built, guarded and quiet for two passes. The rule from here: a fix may widen what
counts as a build or drop an inference, never add one; a High that needs one means the books are replaced at the teardown alone.

## Required Fix

No row of an earlier build's invocation log is read as this one's: a capture whose shim wrote none leaves none at that path.
A missing file must not trip the note of `UX-2632` about cut sandboxes on an all-cached build.

## Out of Scope

The samples files (`UX-2633`) and the build log.

## Acceptance Test

A capture that runs no sandbox beside an old `--invocation-log`: `spine_policy` is what a first run gives; a mutation that keeps the old
file reddens it (container).

## Outcome (round 272, 2026-12-23) — 🟢 Done

**Premise:** held.

### The gap and the close, measured

A capture with every named output seeded with three old rows, a build that runs no sandbox (`tests/capture_cells.py`, fake `bst`):

```text
main   `spine_policy` {'sandboxes': 3, 'spine_traced': 3, 'policy': 'on'}, exit 0, no `lost_records`
here   `spine_policy` None, as on a first run; the old `--invocation-log` and `--argv-log` are gone
```

14 of the first 24 cells of `test_a_capture_reports_its_own_build.py` were red on main's code.

### Mutations verified red and reverted

44 over the three rows as they were built, 42 red: among them the old book kept at the claim and at the teardown, `began` ignored, the
note without a trace, a sandbox's link followed. Two were green: a condition that was redundant and is out, and the compressed trace
not looked at, a second look before a directory is removed, which stays. Then 11 on the last form of the rule, all red: no log ever
given up, given up without an owner, after a build or with another's words in it, the name without its place, the mark or the log no
witness, the log left after an interrupt, a missing log read, a script's samples dropped, a direct build's kept.

### Deviation from the Required Fix

Wider: every output a capture names, not the invocation log alone.
