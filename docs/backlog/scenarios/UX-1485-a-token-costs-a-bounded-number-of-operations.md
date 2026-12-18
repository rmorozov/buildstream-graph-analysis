# UX-1485: a token costs a bounded number of operations

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** UX-1456, UX-1484 | **Found by:** the jobserver corner-case scenario doc, 2026-12-01 (Ruslan's thread) | **Serves:** every jobserver capture with token-holding wrappers | **Topic:** capture | **Area:** tools | **Shape:** bounded | **Reading:** container

**Guard:** `tests/unit/test_a_token_costs_a_bounded_number_of_operations.py` — read counts and helper counts, each at most the bound measured after the fix, equal at 4 and 64 tokens.

## Motivation

UX-1484 showed 32 wrapped clients sharing three tokens and finishing.
Nothing counts what a token costs: the pool reads one byte per
operation in `_drain_global` and `note_done`, and each wrapped tool
spawns helper processes whose number nothing bounds. The cost is
invisible to a timing test on a fixture of this size.

## Decomposition

Input classes: a drain of an empty pool; a drain of a pool holding one
token; a drain holding many; a `note_done` with and without a pending
byte; a wrapped tool that runs no helper; one that runs one; one that
runs a helper per input file.

## Required Fix

Replace the per-byte reads in `tools/jobserver/pool.py`'s `_drain_global`
and `note_done` with one bulk read, and bound the helper processes a
wrapped tool starts to a fixed number independent of its input count.
This stacks on round 180's rewrite of `pool.py` and `_common.sh`, so it
starts after round 180 lands and is written against that tree. Measured on that
tree: `_common.sh` already starts a constant helper set (one `timeout`, one `dd`,
no per-token process), so only `pool.py` changed - `_drain_fd`, one bulk read
until EAGAIN, behind `Broker.note_done` and both `_drain_global`s.

## Out of Scope

Timing. A count is the claim; wall time moves with the machine and is
not read. The fifo and pipe auth styles' semantics, unchanged.

## Acceptance Test

Counted, not timed: on a fixed fixture, the number of `read` calls on
the pool descriptor and the number of helper processes started per
wrapped tool are each at most a bound stated in the task file, measured
before and after the change with the command and fixture pasted. The
bound is a measurement taken at landing, not a figure written here.

## Outcome

**Gap measured** (base `0b8b97ee8`; `os.read` spied, calls on the pool's fd, `scratchpad/UX-1485/pm.py`
over `Broker._drain_global`, `AdmissionBroker._drain_global`, `Broker.note_done`'s proxy):

```text
tokens=0  Broker=1  Admission=1  note_done=1
tokens=1  Broker=2  Admission=2  note_done=2
tokens=4  Broker=5  Admission=5  note_done=5
tokens=64 Broker=65 Admission=65 note_done=65
```

Helper processes per wrapped tool (`strace -f -e trace=execve`, `scratchpad/UX-1485/wm.py`, fake
`ld.lld` under the real wrapper, fifo pool, cap 16, held 0/1/4/16), dash: 10 execs each -
`sh, readlink x4, ld.lld, grep, timeout, dd, ld.lld`; bash 10, 10, 8, 10 (the `--help | grep` race).
Constant already: no change to `_common.sh`.

**Close measured** (same script, after `_drain_fd`):

```text
tokens=0  Broker=1  Admission=1  note_done=1
tokens=1  Broker=2  Admission=2  note_done=2
tokens=4  Broker=2  Admission=2  note_done=2
tokens=64 Broker=2  Admission=2  note_done=2
```

Bounds written in the guard: reads <= 2; helpers <= 7 (4 `readlink`, `grep`, `timeout`, `dd`),
exactly one `dd` and one `timeout`, none more at 16 held than at 1. The helpers are counted with
shims first on PATH, not `strace`, so the guard runs wherever the wrappers do.

```text
$ python3 -m pytest -q -p no:randomly tests/unit/test_a_token_costs_a_bounded_number_of_operations.py
15 passed in 0.38s
$ python3 -m pytest -q -p no:randomly tests/unit -k "jobserver or wrapper or pool or make or ninja or lld or cargo or token or fifo or signal" -n 4
1106 passed, 11 skipped in 103.91s
```

**Mutations** (`scratchpad/UX-1485/mut.py`, each reverted from a copy):

| Mutation | Result |
|---|---|
| `Broker._drain_global` back to `os.read(fd, 1)` loop | 3 failed, 12 passed |
| `AdmissionBroker._drain_global` back to the per-byte loop | 2 failed, 13 passed |
| `note_done` back to the per-byte loop | 2 failed, 13 passed |
| `_common.sh`: one `readlink` per held token | 2 failed, 13 passed |
| `_common.sh`: a second `dd` | 2 failed, 13 passed |

**Deviation:** no `_common.sh` change: the helper count was already constant (10 execs at 0, 1, 4 and 16 held tokens under dash), so the wrapper side is a guard only.

### Catch-up with round 180's review fixes

Round 180's acquire (`8a03c24b`, UX-1460 review) splits the read into a `timeout`-bounded `count=0` probe and an unbounded read, so a wrapped tool starts 8 helpers, not 7: 4 `readlink`, `grep`, `timeout`, 2 `dd`. `MAX_HELPERS` is 8 and the `dd` count is 2 at 0, 1, 4 and 16 held; still constant. Mutation: a third `dd` after the read reds both shells (2 failed), reverted green (15 passed).
