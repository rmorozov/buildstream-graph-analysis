# UX-3225: `snapshot --help` does not say which trace flags are on by default

**Priority:** Low | **Status:** 🔴 Not Started | **Found by:** the agent-skills outsider walk, 2026-12-24, main afdd942fc, examples/06 (/mnt/project-files/agent-skills-walk-2026-12-24/) | **Serves:** R1 | **Topic:** analysis | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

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

## Out of Scope

Changing the defaults.

## Acceptance Test

A guard reads the help text and asserts each trace flag's default appears and agrees with the parser's default; removing one reddens it.
