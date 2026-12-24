# UX-3161: a `--diagnose` record that cannot be written fails the build step

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** `UX-2758`'s design, round 281, 2026-12-23, pre-existing | **Serves:** R4 | **Topic:** capture | **Area:** tools/native_trace | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_a_refused_diagnose_record_fails_no_step.py`

## Motivation

Under `--diagnose` the shim copies each sandbox's stderr to a file (`run_teed`). When a write to that file fails, the shim
closes the pipe the sandbox writes to, and the step's next line on stderr fails. A step that prints 19,200 bytes to stderr,
under a file size limit of 8,192 bytes, which stands in for a full disk:

| | exit | stdout | stderr passed on |
|---|---|---|---|
| no `--diagnose` | 0 | `done` | 19,200 bytes |
| `--diagnose` | 1 | nothing | 12,240 bytes |

Where the parent leaves SIGPIPE at its default the step ends with 141 from `UX-2758` on.

## Decomposition

surfaces: `tools/native_trace/bwrap_shim.py`
input classes: the record's file refused at open, at the first write, in mid-run; `buildbox-run`'s own end of stderr closed
gap: a diagnostic fails the build it diagnoses

## Decision

`Route:` the record and the relay are two sinks with two rules. A refused open, write or close of the record drops the record, once, and
the relay goes on. An fd 2 whose reader is gone (EPIPE) closes the pipe, as today: the step then meets the closed stderr it
would have met with no `--diagnose`. A full non-blocking one is waited for, and any other refusal loses the chunk and not the step.
A short write to the record is a refusal, so the record is a prefix. The record is written unbuffered, so a refusal is seen at its write and what landed stays.
`Files:` `tools/native_trace/bwrap_shim.py`, `tests/unit/test_a_refused_diagnose_record_fails_no_step.py`
`Guard:` `tests/unit/test_a_refused_diagnose_record_fails_no_step.py`: the record refused at open, at the first write and in mid-run
(`RLIMIT_FSIZE`, `/dev/full`), and a closed fd 2
`Mutation:` close the pipe on a refused record write; on a refused open; drain a closed fd 2 for ever
`Class:` product
`Invariant:` a step runs once, and its exit and its stderr are the same with `--diagnose` as without, whatever happens to the record
`Proof:` the Motivation's step: exit 0 and 19,200 bytes passed on, with 8,192 in the record.

## Attacks

- High: a shim started with SIGCHLD ignored cannot wait for its child, and ran the step twice. Fixed: the default for the wait, the
  inherited setting back in the child.
- High: fd 2 on `/dev/full`, closed or non-blocking ended the step by SIGPIPE. Fixed.
- Low: a write at the limit is short with no error, and a later one could land after a hole. Fixed.

## Required Fix

`run_teed` in `tools/native_trace/bwrap_shim.py` drops the record at its first refused write and passes stderr on to the end.

## Out of Scope

Saying in the report that a record is cut.

## Acceptance Test

The step above exits 0 under `--diagnose` with all 19,200 bytes passed on, in this container. A mutation that closes the pipe
on a refused write reddens it.

## Outcome (session, 2026-12-24)

**Premise:** held. The guard's step, 19,200 bytes on stderr in 300 lines, run by the shim's own `_exec_or_run`:

```text
record                                    base               branch
cut at 8,192 bytes (RLIMIT_FSIZE)         step fails         0, 19,200 bytes passed on, the record a prefix
a directory, /dev/full, a missing path    step fails         0, 19,200 bytes passed on
none refused; fd 2 on /dev/full           killed by SIGPIPE  0
none refused; SIGCHLD ignored             ran twice          0, ran once
```

**Mutations**, each reverted:

```text
a refused record write closes the pipe    2 failed
a refused open ends the relay             1 failed
a closed fd 2 is drained                  1 failed
any refusal of fd 2 ends the relay        2 failed
a full non-blocking fd 2 is a refusal     1 failed
SIGCHLD left as inherited                 2 failed
the same in `--plan`'s own fork           1 failed
the child not given its SIGCHLD back      2 failed
a short write keeps the record            1 failed
a closed fd 2 is given a pipe             2 failed
```

**Deviation:** wider than the Required Fix by the design pass's two Highs in the same function: fd 2's other refusals, and SIGCHLD, which
`--plan`'s fork had too.
