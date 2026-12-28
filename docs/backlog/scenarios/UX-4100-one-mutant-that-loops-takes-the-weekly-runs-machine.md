# UX-4100: one mutant that loops takes the weekly mutation run's machine

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the merge steward, on the scheduled run 52101762322 of 2026-12-27, the first after `UX-3380` | **Serves:** a session reading the mutation ledger | **Topic:** guards | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_mutant_stays_inside_its_memory.py`

## Motivation

All four shards of the weekly run ended with no result, and the week has no section in the ledger:

```text
shard   ended      said
1       14:15      The hosted runner lost communication with the server ... starves it for CPU/Memory
2       14:25      the same
3       15:04:45   The runner has received a shutdown signal; exit 143
4       12:34      the same as 1
```

Shard 3's log is whole: `tools/host_preflight.py` ended at 15:01:51, so the machine was lost three minutes into the next module, `tools/jobserver/audit.py`.
That module, run here on the same commit (4 cores, 16 GB, as the runner):

```text
17:36:20  [mutmut: tools.jobserver.audit.x__less_newest__mutmut_2]    5.0 GB
17:36:25                                                             10.0 GB
17:36:30  killed by the kernel at 13.7 GB
```

The mutant turns `<` in a loop that appends into one that never ends. `mutmut` ends a mutant on its CPU time, which this one spends in more seconds than the machine has gigabytes.

## Decomposition

surfaces: `tools/dev_mutation.py`
inputs: a worker that grows; a command a guard started that grows; a browser, which maps far more than it holds; a process that was there before the run
track: judgement: a limit on each process, or a watcher

## Decision

The run is watched: every 0.25 s each process below it is measured, and one that holds more than half the machine divided by the workers is ended alone. Its mutant reads as one that ended
by a signal, and the run goes on.

Refused: a limit set on each process. `RLIMIT_AS` and `RLIMIT_DATA` count what is mapped: Chromium under `prlimit --data=2GB` did not draw a page in 40 s, against 0.46 s without, so each guard
with a page would have read as red.

## Required Fix

No mutant takes the run's machine: the process that grows is ended, the log names its mutant, and the shard goes on.

## Out of Scope

`mutmut`'s own time limit for a mutant.

## Acceptance Test

`tools/jobserver/audit.py` on a 16 GB machine is read past `x__less_newest__mutmut_2`. A process of the run past its share is ended and one of its neighbours is not; one that was there before is not.

## Outcome (round 342, 2026-12-27) — 🟢 Done

**Premise:** held for shard 3, which left its log. The logs of the other three end before a module is named, so their mutant is not known; the message GitHub gave for them is the one for a machine out of CPU or memory.

### After

The same module on the same commit and machine, with the run watched:

```text
ended at 2151 MB of 2010: mutmut: tools.jobserver.audit.x__less_newest__mutmut_2
```

and the run went on to the next mutant; the machine kept over 9 GB free. `bga/findings.py` over 20 min, with browsers among its guards, ended nothing: its largest process was 473 MB.

### Mutations verified red and reverted (6)

| # | mutation | reddened |
|---|---|---|
| G1 | no process is measured | 1 failed, 9 passed |
| G2 | the whole run ends with the one that grew | 1 failed, 8 passed |
| G3 | only the run's own session is ended at the end | 1 failed, 8 passed |
| G4 | what was there before the run is ended too | 1 failed, 9 passed |
| G5 | each worker may take the whole machine | 2 failed, 7 passed |
| G6 | the dead ones are not collected while the run goes on | 1 failed, 9 passed |

G4 passed at first: the test looked before the signal had arrived. It waits now.

### Deviation from the Required Fix

None. The scheduled run itself is read after the merge: a dispatch off main publishes nothing.
