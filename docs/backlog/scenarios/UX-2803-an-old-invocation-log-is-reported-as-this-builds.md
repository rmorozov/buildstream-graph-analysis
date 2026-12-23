# UX-2803: an old invocation log is reported as this build's

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 260's breaker, on the answer to Codex, 2026-12-23 | **Serves:** R1, R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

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

Code passes (opus, 2026-12-23): six new Highs in the build and its answers, each answered with a guard.

15. **High · identity** - a directory named as a record was removed whole. A: a regular file alone goes.
16. **High · failed-write** - a mark that could not be renamed made a finished build none. A: the log's words are a second witness.
17. **High · failed-write** - a refused log beside a `bst` no shim saw: the log went, and the report failed on it. A: a sandbox's trace
    counts as a build, and a report needs no build log. A Ctrl-C there had no report on main either.
18. **High · identity** - a link a sandbox left in the stderr directory cost what it led to. A: the link itself is unlinked.
19. **Medium · ordering** - a script that ends before its background build starts lost its log. A: a live shim beside a log counts as a build.
20. **Medium · unrun-mode** - a script no shim heard of lost its samples and `--diagnose` file. A: both are kept, as on main.
21. **Medium · identity** - a FIFO or a device at `--wrapped-log` was replaced under a script, on main too. A: refused, exit 2.

22. **High · unrun-mode** - a log the script wrote itself, of a `bst` it ran by its path, was removed. A: a log no shim began is a
    build's, and once a script has ended nothing removes its log.
23. **Medium · identity** - a FIFO the script made at that path was opened and waited for. A: it is not opened.
24. **Medium · failed-write** - a sandbox's link that cannot be unlinked ended the capture. A: it stays, and the build runs.

So "no build began" is said only on all of: the mark still stands, no word of `bst` in a log its shim began, no trace, no live
shim. Only an interrupt removes such a log, once every shim is stopped.

## Required Fix

No row of an earlier build's invocation log is read as this one's: a capture whose shim wrote none leaves none at that path.
A missing file must not trip the note of `UX-2632` about cut sandboxes on an all-cached build.

## Out of Scope

The samples files (`UX-2633`) and the build log.

## Acceptance Test

A capture that runs no sandbox beside an old `--invocation-log`: `spine_policy` is what a first run gives; a mutation that keeps the old
file reddens it (container).
