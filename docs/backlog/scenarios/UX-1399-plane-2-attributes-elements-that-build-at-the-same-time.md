# UX-1399: Plane 2 attributes elements that build at the same time

**Priority:** High | **Status:** 🟢 Done | **Depends on:** — | **Found by:** outsider walk round 3 on fdsdk, 2026-11-28 (Ruslan's thread) | **Serves:** R2, R1 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_overlapping_sandboxes_resolve_by_their_commands.py`

## Motivation

fdsdk sets `build-root: /buildstream-build`. On `783dba2b-cold-b4j4-45353008659`, 62.4% of processes are attributed; 42 of 42
unattributed elements over 1 min overlapped another, 6 of 6 that ran alone were attributed. At `--builders 1`
(`783dba2b-incremental-b1j4-46138924901`) attribution is 100%. openssl and icu, the elements whose contention UX-1397 measures, are
invisible exactly when they matter.

## Decomposition

Input classes: build-root override with overlapping sandboxes; with serial sandboxes; no override. Surfaces:
`tools/native_trace/bwrap_shim.py`, `tools/bst_native_build_tracer.py` (`resolve_junction_names`, the UX-56 correlation). The
shim sees each sandbox's argv; the key that survives the override is the judgement.

## Required Fix

Attribute each sandbox to its element by a per-sandbox key that a build-root override does not collapse, falling back to timing only
when the key is absent; the coverage line names how many sandboxes each mechanism resolved.

## Out of Scope

Junction naming (UX-1320's); spine coverage.

## Acceptance Test

A tracer unit fixture of two overlapping sandboxes under one build-root resolves both to their elements; a mutation removing the
per-sandbox key reddens it. Field reading: a cold fdsdk capture dispatched from the branch reads attribution ≥ 95%.

## Decision

```text
Route:     the shim writes `commands_digest` (sha256 of the sandbox command's stripped, non-blank lines, from argv before
           rewrite) into each invocations.jsonl row; the tracer computes the same digest from each element's BuildStream
           build log (path from Plane 1's BUILD START line) and resolves by digest, timing (UX-56) only to break ties or
           when the digest is absent; the coverage line counts sandboxes per mechanism
Rejected:  cas-tmpdir staging dir - unique but Plane 1 never names it; --setenv/--chdir/PWD - the collapsed build root
           (95 of 107 dir_tag `buildstream-build`); "Running commands" sub-spans - 5 of 32 at builders 4; Plane 1 main-log
           command detail - cut at 20 lines, 10 of 32 unique; hook `cmd=` - capped at 4096 B; patching bst - invasive
Files:     tools/native_trace/bwrap_shim.py; tools/bst_native_build_tracer.py (`element_command_digests`, key-first
           `correlate_invocations`, coverage line, `--element-logs DIR` for offline report);
           tests/unit/test_overlapping_sandboxes_resolve_by_their_commands.py; this file's Outcome
Guard:     that file: two sandboxes, same dir_tag, ends inside both BUILD spans, resolve to their elements
           (`by_commands: 2`); the shim's digest of a batched argv equals the tracer's digest of the log block
Mutation:  ignore `commands_digest` in `correlate_invocations` (both ambiguous); drop `.strip()` on one side
Class:     product
Split:     one track, ~150 lines; opus past 150 (UX-1039)
Question:  none
Evidence:  offline, the 32 recorded argvs of 783dba2b-cold resolve 32/32 by digest (7 timing-resolved agree); without
           fdsdk's ELEMENT_NAME lines 23/32; timing alone 5/32. The >=95% field reading needs a fresh cold capture.
```

## Outcome

Round 177, 2026-11-28. Field data `783dba2b-cold-b4j4-45353008659`: `bwrap-argv.jsonl` (32 argvs), `bst-element-logs.tar.gz`.

**Gap measured**, the capture's own `native-report.json` (timing only, UX-56/UX-64 intervals):

```text
invocation_correlation, all 107 sandboxes: resolved 20, ambiguous 87, unmatched 0
the 32 with a recorded argv:               resolved 6,  ambiguous 26, unmatched 0
element_attribution.attributed_share: 0.6244993349098433
```

**Close measured**: the shim's `commands_digest` of each recorded argv, `element_command_digests` over the unpacked
logs, key-first `correlate_invocations` (`offline.py <worktree> cap783/x arch1399/el`, start instants only), then the
offline `report --invocations <rows + digest> --plane1-log build.log --element-logs el`:

```text
element build logs missing or unreadable 0 without a complete block 0 complete with no sandbox 23
sandboxes 32 digests present 32 log digests 104
{'by_commands': 32, 'by_commands_and_timing': 0, 'by_timing': 0} resolved 32 ambiguous 0 unmatched 0
timing alone (start instants): 4 resolved
field report resolved 6 of these 32 by timing+intervals; key-first agrees on 6
Sandboxes attributed: 41 of 107 - 32 by their commands, 0 by commands then timing, 9 by timing alone; 66 ambiguous, 0 unmatched; 0 element build log(s) missing or unreadable, 0 without a complete Running commands block, 23 complete with no sandbox
```

75 rows carry no digest only because that capture recorded argvs under `BST_TRACE_ARGV_MAX=32`. The `>= 95%` field
reading is **not measured**: it needs a fresh cold fdsdk capture from the branch.

The rule has two parts. An element *holds* a sandbox when the sandbox starts no earlier than the element's BUILD span
start minus `DIGEST_SPAN_TOLERANCE_S` (1.0 s; UX-64 measured leads to 0.46 s) and ends no later than the span end plus
it. A digest resolves only when exactly one holding element carries it and every other holder has digests of its own.
A holder whose log is missing, unreadable, cut inside a block, or ends without its terminal Build line makes the
sandbox ambiguous. A log that reaches its terminal `SUCCESS`/`FAILURE ... : Build` line with no block at all is that
element running no sandbox: it is no holder, counted `element_logs_no_sandbox`. A plain batch item digests as
`shlex.join`.

| mutation | red (of 19) |
|---|---|
| M1 ignore `commands_digest` / M19 time veto dropped | 10 / 4 |
| M2, M3 no `.strip()` tracer, shim / M9 block ends at blank / M11 blanks digested | 12, 9 / 13 / 12 |
| M4 `main()` drops the kwarg / N11 `main()` passes `None` / N10 the row writes a null | 1 / 1 / 1 |
| M5 a shared digest takes the first fit / M16 no-start digest unmatched | 1 / 1 |
| M6 every resolution `by_commands` / M13 `by_timing` not counted | 1 / 1 |
| M7 unreadable log raises / M7b, N6 missing not counted, report sets it 0 | 3 / 3, 1 |
| M8 BUILD stage filter dropped / N12 `.log` suffix filter dropped | 4 / 5 |
| M10 only `sh -c` order / N9 `-c` anywhere / N8 `return commands` | 1 / 1 / 1 |
| M12 report passes `command_digests={}` / R5 report drops `no_sandbox=` | 1 / 1 |
| M14 no batch parse / M15 no inner-shell unwrap / M21 plain item space-joined | 11 / 11 / 1 |
| M17 element from the message group / M18 dedupe removed | 9 / 1 |
| M20 tolerance 0.0 / N4 tolerance 5.0 (a 1.5 s lead) / N5 `finished = started` | 1 / 2 / 1 |
| M22, R10 counts off the line / N7 line swaps ambiguous and unmatched | 1, 1 / 1 |
| M23, N13, R6 a count off the report | 1, 1, 1 |
| N1 a holding sibling without digests ignored / R1 no-sandbox elements still hold | 2 / 2 |
| N2 a cut block still digested / N3 `without_commands` not counted | 1 / 4 |
| R2 any blockless log is no-sandbox / R3 terminal line never seen / R4 `FAILURE` not terminal | 4 / 2 / 1 |
| R7, R8, R9 no-sandbox despite digests / a missing log / an unended log | 1, 1, 1 |
| N14, N15, R11 `bga/disclosure.py` drops a new key | 1, 1, 1 |

All 50 were applied from a copy and restored byte-identical; control 19 passed. The `.log` filter is not equivalent:
Plane 1's own `[build:x] START Running commands` line would otherwise be opened as a log and counted missing.

**Deviation**: two departures.

- **The Decision's route.** A digest needs a time-consistent holder, and every other holder must be known; the session
  ruled this after two verifier holds. A complete log with no block excludes its element from the holders (the session's
  ruling); under "no block is unknown" the field reading was 31/32, with sandbox 3760 held by two zero-length import spans.
- **`bga/disclosure.py` (+6), outside the Files.** `bga bundle` refuses the whole bundle when a `plane2.json` path is
  unnamed by its policy (`bga/bundle.py:775-778`, UX-1060). Unnamed, the six new `invocation_correlation` keys would
  refuse every correlated capture. `disclosure.gaps` in the report test guards it.

Also: `record_invocation`'s optional fields became `**fields` (PLR0913). `--element-logs` is on `report` only, because
on `run` it pushed `capture run --help` to 75 > 72 lines. `dev_sizes.py --check` grows four cells, left to the session.

**Field reading:** cold run 46253745001 (783dba2b, b4j4, AMD EPYC 9V74, tracer at `edc78ff5`), `captures/fdsdk/783dba2b-cold-b4j4-46253745001`: `invocation_correlation` resolves 107 of 107 sandboxes (103 by commands, 4 by commands and timing, 0 ambiguous, 0 unmatched, logs missing/unended 0); `element_attribution.attributed_share` 1.0 over 1,082,555 processes; matched 1,081,137 (99.87%). Every digest was recorded, so the second review's rule-out path does not fire on this capture.

**Review (Codex, #354)**: (a) a holder is `settled` only when every log of it reaches its terminal Build line. An unended log with a complete block (counted `element_logs_unended`) blocks any sandbox it holds unless the digest is its own, so the reviewer's configure-then-make case is ambiguous. (b) `_read_named_log` reads only a regular file whose `realpath` lies under the root's; `../`, an absolute path, a sibling `logs-*` dir, an escaping symlink and a FIFO count as unreadable. 57 mutations from a copy, all red (A1-A7, B1-B5 new; 23 tests); offline still 32/32.

**Second review**: (a) `_format_sandbox_attribution` tests each count key on its own, so a report saved at 483e95a7 renders without `element_logs_unended`. (b) A digest no settled log records rules every settled holder out of the timing branch; timing chooses among the rest, none left is unmatched, counted `ruled_out_by_logs` (an absent digest still falls to timing). 8 new tests (31); 9 mutations from a copy, all red; M1 rules out only when ALL holders are settled 1 (settled and unsettled holders), then: saved-report key gated, read unconditionally 1, 1; settled not excluded 1; absent digest also excluded 2; every holder ruled out 2; count not kept 1, not rendered 1; `bga/disclosure.py` key dropped 1. Offline 783dba2b still 32/32 by commands.
