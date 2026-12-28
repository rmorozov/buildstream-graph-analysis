# UX-3731: the wait in the queue is recorded and only `--list --format json` prints it

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the role audit of 2026-12-26, chosen by the owner | **Serves:** R6, waiting for a result, and R7, who plans with build times | **Topic:** cli | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** tests/unit/test_the_queue_wait_reaches_the_terminal.py

## Motivation

`UX-594` records the wait. `bga analyze` and `bga snapshot --list` print neither it nor, for a capture without `tail.json`, the build's own time:

```text
$ bga snapshot --list
  20260307T091500Z      59.0K  @last
$ bga snapshot --list --format json | grep -c queue_wait_us
6
```

## Decomposition

surfaces: `bga/analyzer.py`, `bga/ingest/`, `bga/report/text.py`, `bga/schemas.py`, `tools/bga_snapshot.py`; `cli.md`, `json-contracts.md`
gap: a published fact the terminal does not say
track: bounded

## Required Fix

`--list` prints the build's time and `queued Ns`; a store with no wait says how to record one. `analyze` prints `Queue Wait:` under the duration, and
`run_instance.queue_wait_us` carries it. An absent wait is never printed as zero, and a measured zero is.

## Out of Scope

Why a queue was long; the page, whose store trend has the field already.

## Acceptance Test

On a store of two captures: a wait of 665 s, of 0 s and none. Each of the three printed parts removed reddens it.

## Outcome (round 322, 2026-12-26)

**Premise:** held.

```text
$ bga snapshot --list                 (a store with waits)
  20260307T091500Z      59.0K  build 27.8s, queued 665.0s  @last
```

The verifier fed it a damaged record: `analyze` and `--list` ended in a traceback, where `main` printed both. What is no whole number of 0 or more is now an
absence, and a request later than the start is named.

| # | mutation | reddened |
|---|---|---|
| M1 | a wait of zero read as none, 2 | `test_the_queue_wait_reaches_the_terminal.py` |
| M2 | the build's time left out without `tail.json` | `test_the_queue_wait_reaches_the_terminal.py` |
| M3 | `analyze` prints no wait | `test_the_queue_wait_reaches_the_terminal.py` |
| M4 | `run_instance` carries none, or drops a zero, 2 | `test_the_queue_wait_reaches_the_terminal.py` |
| M5 | a damaged, negative or late record read as a wait, 4 | `test_the_queue_wait_reaches_the_terminal.py` |
