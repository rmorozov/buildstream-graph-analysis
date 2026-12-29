# UX-4162: messages that name the wrong thing, from the 0.10.0 walk

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** walk seed 13, findings 2, 4, 6, 7, 9, 11 (2026-12-28) | **Serves:** R1, R4 | **Topic:** cli | **Area:** bga | **Shape:** judgement | **Reading:** container

**Lows:** `report` · message, `capture` · message

**Guard:** `tests/unit/test_seven_messages_of_the_0_10_0_walk_say_what_is_so.py`

**Raises:** `bga/cli.py`, `bga/findings.py`, `bga/logging_config.py`, `tools/bga_snapshot.py`, `tools/bga_timeline.py`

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

## Outcome

```text
$ python3 -m pytest -q tests/unit/test_seven_messages_of_the_0_10_0_walk_say_what_is_so.py
10 passed in 9.47s
```

```text
cli.md, Exit Codes      the build-failure gate is under 6, with the other refusals that a gate makes; 4 has two causes left
bga timeline RUN        "try DIR" only where DIR has a build.log; else "but DIR holds no build.log either"
bga snapshot prune      "kept 02, 03 - @last/@prev, ..." and "kept 01 - the newest build that finished, ..."
Key Findings            "After the never-read build edges, start with core.bst"
bga bundle --export     "load it with: bga bundle --load ../nights/N"
the band's refusal      "this store holds 0 other runs"
analyze, compare        an error is on stderr once; `--log-file` still has its record
```

| mutation | reddened |
|---|---|
| the gate's words out of code 6 | the table's cell |
| the parent always offered; never offered | one timeline cell each |
| every kept snapshot called @last/@prev | the prune cell |
| "those edges" | the edges cell |
| the name without its directory | the bundle cell, which runs the printed command from another project |
| "other 0 runs" | the band cell |
| the record on stderr too; no record at all | both error cells; the log file's |

**Not covered:** an unexpected error still prints its traceback and its last line again.
