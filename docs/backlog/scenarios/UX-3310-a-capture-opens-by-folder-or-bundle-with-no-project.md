# UX-3310: a capture opens by its folder or its bundle, with no project

**Priority:** High | **Status:** 🟢 Done | **Found by:** a field report to the owner, 2026-12-24, reproduced on main `68951f237` | **Serves:** R1, R2, R4 | **Topic:** analysis | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_capture_opens_by_folder_or_bundle.py`

## Motivation

A reader who is handed a capture has a snapshot folder or a bundle file. With no project beside it, `analyze`,
`graph`, `floors`, `sweep`, `view`, `compare`, `cutoff` and `cache-trend` on the snapshot folder failed on a missing
`run_context.json`, `whatif` ended in a traceback, a bundle file was "Not a directory", and `bundle --load` refused.
`timeline` was the reverse: it took the snapshot folder and refused `run/`.

## Decomposition

surfaces: `bga/run_store.py` (the one resolver), `bga/bundle.py`, `tools/bga_timeline.py`, and what prints a run's path
inputs: an alias, a run folder, a snapshot folder, a bundle, a cut bundle, a gzipped log, a folder that is no capture
journey: R4 opens what a CI job kept, on a machine with no checkout
gap: the resolver knew aliases alone

## Required Fix

Every argument that takes a run takes any of the three forms, through `run_store.resolve*`. A bundle is unpacked in
a directory deleted at exit, so everything printed names the bundle and not the copy. A path that names no capture is
returned untouched. A folder that is no run gets a sentence, not a traceback.

## Out of Scope

`bundle --load` still needs a project: it writes to a store. `blast --no-cost` with no `bst`. A copy left by `kill -9` or SIGTERM.

## Acceptance Test

The guard runs each reading command on each form from a directory with no project: exit 0, and no unpacked path in
the output. Mutation: the resolver ignores a snapshot folder, or a printed path skips `as_typed`: it reddens.

## Outcome

**Premise:** held, reproduced on `68951f237` from a directory with no `project.conf`.

### The gap, measured

`tests/fixtures/macro_micro` as a snapshot folder and as a bundle, `python3 -m bga.cli COMMAND CAPTURE`:

```text
                 run/        snapshot folder                    bundle file
analyze ... view 0           missing run_context.json           Not a directory
whatif           0           traceback (ingest/loader.py:39)    Not a directory
timeline         2           0                                  2
bundle --load    -           -                                  2, no project
```

### After

23 invocations (every reading command) on each of the three forms: 69 of 69 exit 0, and none prints or writes the
unpacked path. A step printed for a bundle names the bundle and runs. `whatif` and `variant-cost` on a folder that is
no run say so, exit 2.

### Mutations verified red and reverted (11)

| # | mutation | failed |
|---|---|---|
| M1 | `captured_at` ignores a snapshot folder | 28 |
| M2 | `as_typed` returns the path | 20 |
| M3 | the unpacked copy is not removed at exit | 1 |
| M4 | one bundle named twice is unpacked twice | 1 |
| M5 | a folder with run files and a `run/` is a snapshot | 39 |
| M6 | a cut file named like a bundle is not one | 5, after a 20-byte cut was added: green at first |
| M7 | `_loads` catches nothing | 2 |
| M8 | `--history-dir` is not resolved | 2 |
| M9 | `timeline` draws inside the unpacked copy | 2 |
| M10 | `run_token` names the unpacked copy | 5 |
| M11 | any gzipped archive is a bundle | 1, after another archive was added: green at first |

### What the verifier found, and its fix

Held on the unpacked path still printed where a command refused (`timeline` with no log, `correlate` with no Plane 2
report, a report that does not parse), "Run it in ." after a bundle's step, and a flipped byte read with exit 0.
`as_typed` now rewrites a whole message, a step names a project only for a run in a store, and gzip's checksum is read
before any member is written, `--load` included. The guard reads the refusals too: a report or a trace that does not parse, a missing member, a bundle with no `run/`.

Each of the 47 calls of `as_typed` was replaced by its argument in turn. Fifteen stay green, all in handlers no broken
bundle was found to reach: `Analysis failed`, `Not comparable`, a bare `Error:`, `view`'s two, and a chrome timeline with
no span to align on.

### Deviation

`bundle --export` refuses a bundle, since packing it again dropped an anonymised one's key fingerprint. A bundle whose
build produced no `run/` is refused by name. A SIGTERM or SIGHUP leaves the unpacked copy in the temporary directory,
as `compare --bundles` does.
