# UX-3314: `bga timeline --help` names the file it writes

**Priority:** Low | **Status:** 🟢 Done | **Found by:** the merge steward, reading PR 510's help on 2026-12-24 | **Serves:** R1, R2 | **Topic:** analysis | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_every_command_says_what_it_needs.py`

## Motivation

`--output`'s help says "Defaults to `timeline.json` inside the snapshot". The default format writes
`timeline.perfetto-trace.gz`; `timeline.json` is `--format chrome`'s. For a bundle the file goes to the current
directory (`UX-3310`), which the help does not say.

## Decomposition

surfaces: `bga timeline --help`
inputs: both formats, and a bundle
journey: a reader looks for the trace the command wrote
gap: the help was written before the default format changed

## Required Fix

The help takes both names from `DEFAULT_OUTPUT`, says which format writes which, and where a bundle's trace goes.

## Out of Scope

Where the trace is written, and its name.

## Acceptance Test

The guard finds each format's default name, and the bundle's place, in `bga timeline --help`. Mutation: the old sentence.

## Outcome

**Premise:** held.

`bga timeline --help` says: "Default: `timeline.perfetto-trace.gz` in the snapshot (`timeline.json` with
`--format chrome`); for a bundle, in the current directory." Both names come from `DEFAULT_OUTPUT`.

```console
$ python3 -m pytest -q -n 0 tests/unit/test_every_command_says_what_it_needs.py
50 passed in 0.62s
$ git show 5baf534a9:tools/bga_timeline.py > tools/bga_timeline.py   # M1: the old sentence
$ python3 -m pytest -q -n 0 tests/unit/test_every_command_says_what_it_needs.py
FAILED tests/unit/test_every_command_says_what_it_needs.py::test_timeline_names_the_file_each_format_writes
1 failed, 49 passed in 0.63s
```

| # | mutation | failed |
|---|---|---|
| M1 | the old sentence | 1 |
