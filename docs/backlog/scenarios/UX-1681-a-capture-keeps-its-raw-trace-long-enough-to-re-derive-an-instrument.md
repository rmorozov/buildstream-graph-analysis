# UX-1681: a published capture keeps its raw trace long enough to re-derive a tracer-side instrument

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** round 192's architect, shaping UX-1571/1573/1577 (2026-12-04) | **Serves:** R4 | **Topic:** capture | **Area:** tools/native_trace | **Shape:** judgement | **Reading:** container

**Guard:** test_a_kept_raw_trace_re_derives_the_report.py

## Motivation

UX-1571, UX-1573 and UX-1577 change what the tracer derives at report time, and no published capture can show the change: `real-project-capture.yml` drops the raw log (L: "full log dropped from the tarball: 520386213 bytes; first 4 MB kept"), and `native-report.json` holds no per-window samples. Reading the three rows on real data costs two re-captures, about 6 runner-hours, where re-running `bst_native_build_tracer report` on a kept log would take minutes. Optimization: the cost cut is those runner-hours per tracer-side row.

## Decomposition

Surfaces: `.github/workflows/real-project-capture.yml` (the publish step), `tools/bst_native_build_tracer.py report`. Input classes: log under the artifact limit; over it; a report re-derived from the kept log equal to the in-job one.

## Required Fix

Measure first: the compressed size of L's raw log and whether `report` rebuilds the CPU windows from it. Then keep it as a short-retention compressed artifact (not in the capture branch), and name the re-derive command in the capture's context file.

## Out of Scope

Keeping it in git.

## Acceptance Test

A capture's artifact holds the raw log; `bst_native_build_tracer report` on it reproduces the in-job `native-report.json` byte-for-byte; the measured size and re-derive time are pasted.

## Outcome

### The gap, measured

```text
$ gh api .../actions/runs/46757126385/artifacts      (615ab47f cold, the round-4 walk's capture)
fdsdk-capture  137240502 bytes  expires 2026-12-16
$ git show captures/fdsdk/615ab47f-cold-b4j4-46757126385:capture.tar.gz | tar -xzO ./native-trace.log.omitted
full log dropped from the tarball: 2293358435 bytes; first 4 MB kept as native-trace.head.log
$ gh api .../actions/runs/47211049173/artifacts      (5ec57a69 incremental, LLVM)
fdsdk-capture  39198828 bytes
```

The upload step (`path: capture/`, 14 days) runs before the publish step deletes the log, so the artifact already held
the whole 2.29 GB log, compressed with the rest of the directory into 137 MB. What no copy held: the per-element CPU
samples, written to scratch (`_cpu_samples_path`), and `report` took no samples argument. So the CPU windows UX-1571 reads
could not be re-derived from anything kept, and the note said "dropped" with no pointer to the artifact.

### The close, measured

`run --cpu-samples PATH` keeps the samples (default still scratch, so the snapshot layout is unchanged; hidden from
the nested help, which sits at its 72-line cap); `report
--cpu-samples PATH` passes them to `load_and_summarize`. The workflow writes `capture/element-cpu-samples.jsonl` (artifact
only, excluded from the branch tarball), and the `.omitted` note and `capture-context.txt` name the artifact and the
re-derive command.

```text
$ python3 -m pytest -q -p no:xdist tests/unit/test_a_kept_raw_trace_re_derives_the_report.py
7 passed in 0.93s    (report CLI on the shard fixture's log, invocations, build.log, samples == the in-job call)
```

| mutation | result |
|---|---|
| `report` drops `cpu_samples_path` | 2 failed (equality; the samples change the report) |
| `_cpu_samples_path` ignores `--cpu-samples` | `test_run_keeps_the_samples_where_asked` red |
| drop the missing-samples refusal (breaker find: a typo gave a report with no windows, rc 0) | `test_a_missing_samples_file_is_an_error_not_a_report_without_windows` red |
| Codex on #389: the note names `build.log` after a plain retry (`if false`) | `test_the_note_names_the_traced_builds_log_after_a_plain_retry` red |

### Deviation

Byte-for-byte holds for `load_and_summarize`'s keys; the in-job report adds run-only keys after it (exit code,
`cache_key_set`, the jobserver block, junction `element_projects` from `bst show`), which a re-derive takes from the
published report. Not measured on the real 2.29 GB log: artifact downloads are refused through this container's proxy
(`CONNECT` 403), so re-deriving on a real capture needs a job that can read the artifact - filed as `UX-1770`.
