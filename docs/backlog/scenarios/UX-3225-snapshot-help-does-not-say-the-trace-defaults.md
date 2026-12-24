# UX-3225: `snapshot --help` does not say which trace flags are on by default

**Priority:** Low | **Status:** 🔴 Not Started | **Found by:** the agent-skills outsider walk, 2026-12-24, main afdd942fc, examples/06 (/mnt/project-files/agent-skills-walk-2026-12-24/) | **Serves:** R1 | **Topic:** analysis | **Area:** bga | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_snapshot_help_states_its_trace_defaults.py`

## Motivation

The walker needed to know whether to pass `--trace-opens --trace-spine=on`. `bga snapshot --help` gives no default;
`docs/guides/cli.md` says both are on by default, but nothing in the output led there (the walk's one class-b stall,
step 6).

## Decomposition

surfaces: the snapshot parser's help strings in `tools/bga_snapshot.py`
inputs: `bga snapshot --help`
journey: R1 picks capture flags before the first capture
gap: the default lives only in a guide

## Required Fix

`bga snapshot --help` states each trace flag's default, matching `cli.md`.

## Decision

Files: tools/bga_snapshot.py, tests/unit/test_snapshot_help_states_its_trace_defaults.py
Guard: `tests/unit/test_snapshot_help_states_its_trace_defaults.py`
Mutation: remove either phrase; hard-code another default in `_sticky_config`
Model: sonnet, high

- **Cause:** confirmed, `tools/bga_snapshot.py:695-705`.
- **Route:** one module constant, `STICKY_DEFAULTS`. `_sticky_config`, `take_snapshot`'s `config.get` fallbacks, `_capture_context` and the help strings all read it.
  - `--trace-opens`: `Record opened paths. On by default; the last choice is remembered.`
  - `--trace-spine`: `The ptrace spine's policy. Default auto; the last choice is remembered.`
- **Files:** `tools/bga_snapshot.py`. Size ~10. cli.md already agrees.
- **Guard:** `tests/unit/test_snapshot_help_states_its_trace_defaults.py`. Help text against `STICKY_DEFAULTS`, and against what `_sticky_config` returns for a new project.
- **Mutations:** remove either phrase; hard-code a different default in `_sticky_config`.

## Out of Scope

Changing the defaults.

## Acceptance Test

A guard reads the help text and asserts each trace flag's default appears and agrees with what `_sticky_config` applies; removing one reddens it.

## Outcome

### Gap, measured

`bga snapshot --help` at 185e2ed3d: `--trace-opens  Record opened paths (UX-46).` and `--trace-spine
…  The ptrace spine's policy (UX-113).`, no default on either.

### Close, measured

```text
  --trace-opens                    Record opened paths. On by default; the last choice is
                                   remembered.
  --trace-spine {off,on,auto}      The ptrace spine's policy. Default auto; the last choice is
                                   remembered.
```

67 lines, inside `test_help_is_short.py`'s cap. `test_help_is_short.py` and the new file: 121 passed.

### Mutations

| mutation | reddened |
|---|---|
| `--trace-opens` phrase removed | 1 failed, 2 passed |
| `--trace-spine` default removed | 1 failed, 2 passed |
| opens default hard-coded off in `_sticky_config` | 1 failed, 2 passed |
| spine default hard-coded `on` in `_sticky_config` | 1 failed, 2 passed |
| `_capture_context` falls back to `on` | 1 failed, 2 passed |

### Deviation

`--capacity` and `--no-inject` help shortened to hold the 67-line cap.
