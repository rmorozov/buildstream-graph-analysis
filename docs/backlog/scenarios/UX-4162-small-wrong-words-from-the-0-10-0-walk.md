# UX-4162: messages that name the wrong thing, from the 0.10.0 walk

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** walk seed 13, findings 2, 4, 6, 7, 9, 11 (2026-12-28) | **Serves:** R1, R4 | **Topic:** cli | **Area:** bga | **Shape:** judgement | **Reading:** container

**Lows:** `report` · message, `capture` · message

**Guard:** none — open, no guard named yet

## Motivation

On `acd1462e9`, real builds:

```text
cli.md, Exit Codes, 4                   names the build-failure gate; it exits 6 (UX-156)
bga timeline RUN with no build.log      "try /tmp/w13/work", which it refuses too; exit 2 both times
bga snapshot prune --keep 1             "kept A, B, C - @last/@prev": A is neither, it is the newest finished run
Key Findings                            "After those edges, start with core.bst" with no edges above it
bga bundle --export -o ../nights/N      "load it with: bga bundle --load N": the directory is dropped, so the command fails
the band's refusal                      "this store holds other 0 runs"
analyze --reader X --format json        the error is printed twice
```

## Decomposition

surfaces: `docs/guides/cli.md`, `bga/cli.py`, `tools/bga_snapshot.py`, `tools/native_to_chrome_trace.py`, `bga/report/text.py`
inputs: each line above

## Required Fix

Each line says what is so, and each printed command runs as pasted.

## Out of Scope

What any of these commands does.

## Acceptance Test

One cell for each line, on the case that printed it (container).
