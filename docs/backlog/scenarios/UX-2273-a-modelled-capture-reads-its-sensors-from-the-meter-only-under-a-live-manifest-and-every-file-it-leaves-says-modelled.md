# UX-2273: a modelled capture reads its sensors from the meter, only under a live manifest, and every file it leaves says modelled

**Priority:** High | **Status:** 🔴 Not Started | **Depends on:** UX-2270 | **Found by:** Ruslan, 2026-12-18 (the scenario lab, UX-2270's route) | **Serves:** R4, R5 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** tests/unit/test_a_modelled_capture_reads_only_the_accountants_sensors.py, tests/unit/test_every_core_count_reader_is_named_by_the_model.py

## Motivation

The owner's scenario lab (UX-2270) runs real bst, make, ninja and the LLVM and GCC tools with fake work at N
virtual cores, to find corner cases and per-tool costs across graph topologies, with no speed claims. This row is
the controller's sensors swapped at one seam, so no modelled number can pass for a real one.

## Decomposition

surfaces: tools/jobserver/model_sensors.py, tools/vcpu/readers.py, tools/vcpu/wrap.py, tools/bst_native_build_tracer.py, bga/cli.py, docs/design/jobserver-protocol.md, tests/unit/test_a_modelled_capture_reads_only_the_accountants_sensors.py, tests/unit/test_every_core_count_reader_is_named_by_the_model.py
guards: the one named below, plus the lane's shared walk guard
gap: the row does not exist
track: an implementer track on the model its block names, in a worktree

## Required Fix

Build the row the Decision below names, to its Guard and Mutation.

## Decision

The row as UX-2270's Decision v4.3 shapes it; "v4's", "v3.1's" and the lettered sections name parts of that
Decision, which is the full record:

```text
UX-2273    a modelled capture reads its sensors from the meter, only under a live manifest, and says so
Files:     tools/jobserver/model_sensors.py, tools/vcpu/readers.py, tools/vcpu/wrap.py,
           tools/bst_native_build_tracer.py, bga/cli.py, docs/design/jobserver-protocol.md,
           tests/unit/test_a_modelled_capture_reads_only_the_accountants_sensors.py,
           tests/unit/test_every_core_count_reader_is_named_by_the_model.py
Size:      ~580
Route:     v3.1's row, with BST_TRACE_LTO_CAP typed N under the flag (readers.py's -flto row now `manifest`);
           v4.3: --model-no-hook drops only the hook from LD_PRELOAD, refused unless the pool mode is off; under
           the flag the bind's jobserver_ledger.jsonl is copied in every pool mode, with the vault's FIONREAD at
           the Pool's close
Guard:     v3.1's cases, plus: under the flag a wrapper's environment carries BST_TRACE_LTO_CAP = N; a fixed
           modelled capture holds the ledger and a close vault count; --model-no-hook on auto exits non-zero
           naming P6-1, and on off leaves the gate preload in LD_PRELOAD and the hook out
Mutation:  v3.1's, plus: leave BST_TRACE_LTO_CAP unset (the wrapper falls to nproc: reds); copy the ledger in
           dynamic only (the fixed case reds); accept --model-no-hook on auto (reds)
Class:     product
Invariant: no token moved by this row's code; controller.py and memory.py byte-identical
Proof:     v3.1's
Model:     sonnet high (dev_track_model.py: a written Decision)
```

## Attacks

The lane was attacked as one design in UX-2270's `## Attacks`, passes 1 to 6 (UX-1904); pass 6's
P6-1 (the hook-off mode) and P6-3 (the fixed-arm ledger) land in this row, answered by v4.3.

## Out of Scope

Speed claims and calibration to a real host (the owner's re-scope, UX-2270); contention, which fake work cannot model.

## Acceptance Test

The guard in the block above passes, and its named mutation reddens it (the `falsify` skill).

## Outcome

**Built.** `tools/jobserver/model_sensors.py` (manifest, refusals, `verify`, `sampler`, `vault_count`, `replaced`),
`tools/vcpu/{__init__,readers,wrap}.py`, the hidden `--model-manifest PATH` and `--model-no-hook` on the tracer
(`SUPPRESS`ed), `bga/cli.py` resolving `--jobserver auto` at the manifest's N and typing `--jobserver-capacity N`,
the protocol section. `controller.py` and `memory.py` are byte-identical; the seam is `bind_cpu_sampler` and
`psi_paths`. Absent the flag, `model_sensors` and `tools.vcpu.wrap` are never imported (guard: a fresh interpreter).

**Gap measured.** `ls tools/vcpu tools/jobserver/model_sensors.py` at 77d8d380e: absent; `--model-manifest` absent.
The grep over tools/, bga/, examples/ and tests/ helpers (comments and docstrings stripped) finds 43
(file, function, call) triples, 56 reads; `readers.SITES` has 56 rows, one per read (accountant 3, manifest 12, real 41).

**Close measured.**

```text
$ python3 -m pytest -n 2 -q tests/unit/test_a_modelled_capture_reads_only_the_accountants_sensors.py \
    tests/unit/test_every_core_count_reader_is_named_by_the_model.py \
    tests/unit/test_a_file_the_sandbox_replaced_in_the_bind_freezes_no_reader.py \
    tests/unit/test_only_the_tracer_reaches_the_jobserver.py
70 passed in 7.13s
```

26 + 11 cases in the two guards. The 76 existing files naming `run_traced_build`, `tracer.main(`, the cli
translators, the protocol doc, `PRELOAD_SO` or the register: 1834 passed, 30 skipped, 6 failed; the same six fail
at 77d8d380e in a clean worktree (`test_the_loop_stays_fast` x5, `test_the_documented_invocations_parse` x1:
`docs/audits/mutation.md` and `tests/ci_reference.json` are absent from the base). `dev_sizes.py --adopt --force`
took 8 cells (tracer +109 lines, longest function 665 -> 676; cli +25; jobserver `__init__` +8; five new files).

**Mutation table.**

| Mutation | Reddened | Run |
|---|---|---|
| read_sample adds `affine_*` keys | the 12.0 case and the no-affine-keys case | 2 failed, 22 passed |
| `run_dir` dropped from the refused flags | `test_a_refused_flag_exits_2[run-dir]` | 1 failed |
| the `.modelled.json` output rule off | `test_an_output_without_the_modelled_name_exits_2` | 1 failed |
| resource profile written to the unmodelled name, `wrap`'s name check off | the listing, the measured-key case, the unwrap case | 3 failed |
| `BST_TRACE_LTO_CAP` left unset under the flag | `test_a_wrapper_environment_carries_the_lto_cap_at_n` | 1 failed |
| ledger path set in dynamic only | `test_a_fixed_modelled_capture_holds_the_ledger_and_a_close_vault_count` | 1 failed |
| `note_close` skipped | the same fixed case (`vault_close == 3`) | 1 failed |
| `--model-no-hook` accepted on a controlled pool | `test_no_hook_on_a_controlled_pool_exits_2_naming_p6_1` | 1 failed |
| the hook kept in `LD_PRELOAD` under `--model-no-hook` | `test_no_hook_on_fixed_leaves_the_gate_in_the_preload_and_the_hook_out` | 1 failed |
| cli resolves `auto` at the host's cores | `test_the_cli_resolves_auto_at_the_manifests_cores_and_types_the_capacity` | 1 failed |
| `--model-no-hook` refused whatever the jobserver | `test_no_hook_with_no_jobserver_runs_and_drops_the_hook` | 1 failed |
| a second `os.cpu_count()` in `usable_cpus` | `test_the_scan_finds_exactly_the_sites_readers_names` | 1 failed |
| ledger path `(True)`, flag or not | `test_a_fixed_pool_without_the_flag_writes_no_ledger_output` | 1 failed |
| planted `cpu[0-9]`, `devices/system/cpu`, `SC_NPROCESSORS_ONLN`, `/proc/cpuinfo` site, unlisted (one run each) | `test_the_scan_finds_exactly_the_sites_readers_names` | 1 failed each |
| `PATTERNS["cpuinfo"]` weakened | the exact-sites case and `test_a_planted_unlisted_site_is_found[cpuinfo]` | 2 failed |
| (round 226) `args.jobserver_capacity = model.cores` removed | `test_the_report_names_the_manifests_n_when_no_capacity_is_typed` | 1 failed, 39 passed |
| typed capacity other than N accepted | `test_a_typed_capacity_other_than_n_exits_2_naming_the_manifests_n` | 1 failed, 39 passed |
| the listener never dropped | the drop case, the interrupt case, the real-accountant fd case | 3 failed, 37 passed |
| the sampler bound before the `try` | `test_an_interrupt_right_after_the_bind_leaves_the_host_sampler_bound_and_drops` | 1 failed, 39 passed |
| diagnostics stderr names left unmarked | `test_the_diagnostics_stderr_files_carry_the_mark` | 1 failed, 39 passed |
| the summary ignores the `.modelled.stderr` name | `test_a_modelled_stderr_file_is_found_by_the_summary` | 1 failed, 39 passed |
| a `.modelled.` name accepted without the flag | `test_a_modelled_name_without_the_flag_exits_2_and_writes_nothing` (five rows) | 5 failed, 35 passed |
| the `listen` path sent unescaped | the bind-directory case, the real-accountant case | 2 failed, 38 passed |
| `EmptyTraceError` re-raised under the model | `test_a_no_hook_capture_with_no_start_end_lines_fails_closed_without_a_report` | 1 failed, 40 passed |
| the capacity appended after the positionals, as before | the three positionals-and-`--` arms and the translation-order case | 4 failed, 41 passed |
| (2nd pass) no HUP or QUIT handler; handlers left installed | `test_hup_and_quit_unwind_the_capture_and_drop_the_listener` | 2 failed each |
| an inherited SIG_IGN overridden | `test_a_signal_the_parent_left_ignored_is_still_ignored_and_the_capture_completes` | 1 failed |
| only the five named flags checked for the mark | `test_every_path_flag_is_checked_for_the_mark_without_the_model` | 2 failed |
| (3rd pass) QUIT out of `_DEFERRED`; SIG_DFL QUIT swapped; every option scanned; restore out of its `finally`; drop unheld | `TestTheThirdBreakerPass` | 1, 2, 2, 1, 1 failed |

**Breaker pass on round 226's head (e7cefdea7), findings 2, 3, 7, 9, 10 and the tracer's half of 11.** The report's
`jobserver_pool.capacity` is the manifest's N (a typed `--jobserver-capacity` other than N exits 2 naming it);
`_model_sensors` binds inside its `try` and `drop`s the listener in the `finally`; the diagnostics stderr files are
renamed `<stem>.modelled<ext>`; an output or log named `.modelled.` without the flag exits 2; `listen`'s path is
percent-escaped. Suspect, answered: a `--model-no-hook` run with no START/END lines did end in an uncaught
`EmptyTraceError` (no report); it now exits 1 with `left no START/END lines`, host paths unchanged.
Lab finding: `bga capture run --model-manifest M PROJECT OUT -- bst ...` exited 2, `cli.py` appended `--jobserver-capacity N`
after the positionals; it now sits beside `--model-manifest`, one flag, and the tracer refuses a typed one other than N.
Second pass: HUP and QUIT unwind a modelled capture like INT (handlers scoped to the model run, restored after, skipped when inherited ignored), so the listener is dropped and `bst` stopped. Third pass: QUIT in the teardown waits for the books like HUP (`_DEFERRED`; a SIG_DFL QUIT still kills); the no-flag name scan reads the seven outputs only, so `--plan x.modelled.json` runs; a second Ctrl-C waits for the `drop`, and the handlers return in their own `finally`. Not done: QUIT in `_io._HELD`, which moves the UX-1700 check-point walk onto a restore-loop escape 6f7e6da6d already has (seeds 141, 151, 263 of 300).
Pre-existing, not fixed: a non-UTF-8 byte in the project path fails in `bst_run_wrapped.emit`, with or without the model.

**Deviation.**

- `--model-no-hook` is refused only where a PoolController runs (a jobserver on a non-`fixed` pool, naming P6-1); no `--jobserver`, or `--jobserver-pool fixed`, accepts it.
- The refused-name rule also covers `--argv-log` and `--host-samples`, beyond the four of v3.1.
- The resource profile is `<output>.plane2-resource.json` (wrapped), not the fixed `plane2-resource.json` beside the output, which carries no `.modelled.`.
- Undeclared surfaces touched: `tools/jobserver/__init__.py` (`load_model_sensors`, the import boundary's declared way to a lazy submodule), `tests/unit/test_a_file_the_sandbox_replaced_in_the_bind_freezes_no_reader.py` (two CONSUMERS rows: `_model_sensors`, `model.note_close`), `tests/quality_reference.json` (the size cells). `pyproject.toml` lists `bga._tools.vcpu` (the tracer imports it under the flag; `payload.c` stays DEV_ONLY).
- The stub meter's manifest is `bga-vcpu-manifest/4` (t_cap, real_cpus, jitter, pid); the loader accepts any `bga-vcpu-manifest/*`. No import of UX-2271's module.
