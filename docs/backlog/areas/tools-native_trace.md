# tools/native_trace

Printed by `dev_area_pages.py --areas` (`UX-688`, `UX-1000`) from each task's `**Area:**` header. 15 row(s); the module tree is the fixing guide's §6.

Mechanism: [docs/design/areas/tools-native_trace.md](../../design/areas/tools-native_trace.md)

| Task | Topic | Guard |
|---|---|---|
| [UX-11](https://github.com/rmorozov/buildstream-graph-analysis/blob/a57ee90acc439539159325876c427e7ff6dafe1e/docs/backlog/scenarios/UX-0011-native-build-system-profiler-tool.md) | capture | `test_bwrap_shim.py`, `test_native_build_tracer.py`, `test_bst_extract_run.py`, `test_bst_extract_run_strict.py`, `test_bst_checkout_cost.py` · inferred r149 |
| [UX-23](https://github.com/rmorozov/buildstream-graph-analysis/blob/a57ee90acc439539159325876c427e7ff6dafe1e/docs/backlog/scenarios/UX-0023-cross-element-native-trace-tagging-and-redundant-operation-detection.md) | capture | `test_bwrap_shim.py`, `test_native_build_tracer.py` · inferred r149 |
| [UX-46](https://github.com/rmorozov/buildstream-graph-analysis/blob/a57ee90acc439539159325876c427e7ff6dafe1e/docs/backlog/scenarios/UX-0046-detect-declared-but-unused-build-dependencies.md) | capture | `test_declared_vs_used.py` · inferred r149 |
| [UX-63](https://github.com/rmorozov/buildstream-graph-analysis/blob/a57ee90acc439539159325876c427e7ff6dafe1e/docs/backlog/scenarios/UX-0063-measured-per-task-memory.md) | capture | `test_peak_memory.py` · inferred r149 |
| [UX-106](https://github.com/rmorozov/buildstream-graph-analysis/blob/a57ee90acc439539159325876c427e7ff6dafe1e/docs/backlog/scenarios/UX-0106-a-process-spine-that-the-linker-cannot-hide-from.md) | capture | `test_process_spine.py` · inferred r149 |
| [UX-119](https://github.com/rmorozov/buildstream-graph-analysis/blob/a57ee90acc439539159325876c427e7ff6dafe1e/docs/backlog/scenarios/UX-0119-the-spines-pid-1-story-is-untested-in-the-shape-it-ships-in.md) | capture | `test_process_spine.py` · inferred r149 |
| [UX-128](https://github.com/rmorozov/buildstream-graph-analysis/blob/a57ee90acc439539159325876c427e7ff6dafe1e/docs/backlog/scenarios/UX-0128-three-more-unguarded-cont-sites-reopen-the-hang-one-branch-over.md) | capture | `test_process_spine.py` · inferred r149 |
| [UX-129](https://github.com/rmorozov/buildstream-graph-analysis/blob/a57ee90acc439539159325876c427e7ff6dafe1e/docs/backlog/scenarios/UX-0129-the-millisecond-does-not-reconcile-the-figures-it-claims-to.md) | docs | none — no guard named at close |
| [UX-131](https://github.com/rmorozov/buildstream-graph-analysis/blob/a57ee90acc439539159325876c427e7ff6dafe1e/docs/backlog/scenarios/UX-0131-the-status-table-and-the-task-files-can-disagree-silently.md) | guards | `test_docs_links_and_commands.py` · inferred r149 |
| [UX-132](https://github.com/rmorozov/buildstream-graph-analysis/blob/a57ee90acc439539159325876c427e7ff6dafe1e/docs/backlog/scenarios/UX-0132-figures-a-later-fix-invalidated-need-a-convention-not-luck.md) | docs | none — no guard named at close |
| [UX-1681](https://github.com/rmorozov/buildstream-graph-analysis/blob/a57ee90acc439539159325876c427e7ff6dafe1e/docs/backlog/scenarios/UX-1681-a-capture-keeps-its-raw-trace-long-enough-to-re-derive-an-instrument.md) | capture | `test_a_kept_raw_trace_re_derives_the_report.py` |
| [UX-2758](https://github.com/rmorozov/buildstream-graph-analysis/blob/a57ee90acc439539159325876c427e7ff6dafe1e/docs/backlog/scenarios/UX-2758-a-traced-sandbox-starts-with-two-signals-ignored.md) | capture | `test_a_traced_sandbox_keeps_the_signals_it_was_started_with.py` |
| [UX-3084](https://github.com/rmorozov/buildstream-graph-analysis/blob/a57ee90acc439539159325876c427e7ff6dafe1e/docs/backlog/scenarios/UX-3084-one-of-a-hundred-short-spinners-ends-with-no-window.md) | guards | `test_a_process_wall_splits_into_run_queue_and_blocked.py` |
| [UX-3161](https://github.com/rmorozov/buildstream-graph-analysis/blob/a57ee90acc439539159325876c427e7ff6dafe1e/docs/backlog/scenarios/UX-3161-a-diagnose-record-that-cannot-be-written-fails-the-build-step.md) | capture | `test_a_refused_diagnose_record_fails_no_step.py` |
| [UX-3826](https://github.com/rmorozov/buildstream-graph-analysis/blob/a57ee90acc439539159325876c427e7ff6dafe1e/docs/backlog/scenarios/UX-3826-a-spinners-wait-was-held-against-the-schedulers-share.md) | guards | `test_a_process_wall_splits_into_run_queue_and_blocked.py` |

covered 13 / 15 (none 2, inferred r149 8, no line 0)
