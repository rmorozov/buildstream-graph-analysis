# UX-1591: opening the pool under a signal storm once read an empty seed

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** none | **Found by:** the round-186 breaker (`poolspam.py`, first version), 1 occurrence; perhaps also CI on #368 at `83aff22a2` (no storm: `test_the_leak_example_refunds_only_the_dead_holder.py::test_the_capture_audits_the_dead_holder_with_or_without_a_broker[1]` read `EAGAIN` from the seed, run 47302281332; green on re-run, same cause unconfirmed) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** test_the_pool_owns_its_fds_from_open_to_close.py

## Motivation

Under SIGINT spam with a handler that does not raise, one `Pool` open failed in `open_jobserver` with
`RuntimeError: jobserver FIFO ... holds 0 readable bytes after seeding 3`. Suspect: `_put_tokens` or `FIONREAD` meets
`EINTR` in a way the seed check reads as zero. Seen once; not chased.

## Decomposition

surfaces: `open_jobserver` and `_put_tokens` in `tools/jobserver/_io.py`
guards: a seed written under a signal storm reads back its own count
gap: unknown until reproduced
track: bounded once reproduced

## Decision

The architect's, round 202, 2026-12-05, on main 973fd4d6.

```text
Route:     reproduce both suspects first. (A) the row's: 10,000 `open_jobserver` under a 50 us SIGINT storm with a
           non-raising handler - 3,000 opens, 9,470 signals, 0 errors here (storm_open.py). (B) fd-number reuse: a
           leftover thread still reading a closed vault fd's number when the next open gets it - the row's exact
           error in 15 of 200 (stale_fd.py). poolspam.py does B: it closes leaked fds while a pool thread lives.
           os.write retries EINTR (PEP 475), `_put_tokens` catches InterruptedError, FIONREAD on a pipe never sleeps.
           A green at 10,000: no product change, the row closes as the harness's; A red: the row's EINTR retry.
Rejected:  the EINTR retry while A is green; fd-identity checks per tick; 10,000 opens in the suite.
Files:     close-out: the task file only. A red: tools/jobserver/_io.py and a new guard file.
Guard:     close-out: test_the_pool_owns_its_fds_from_open_to_close.py's walk (UX-1511) holds a pool fd closed under
           a live pool thread.
Mutation:  close-out: UX-1511's "close the vault before stop() joins", red and pasted. A red: the read-back retry.
Class:     product (R4)
Invariant: a vault fd number is read only by its own pool's threads; UX-1511's walk.
```

## Required Fix

Reproduce first (a storm of a non-raising handler around `open_jobserver`, 10,000 opens); then make the seed and
its read-back retry on `EINTR`.

## Out of Scope

A handler that raises: that interrupt is the caller's.

## Acceptance Test

10,000 opens under the storm: 0 `RuntimeError`. Mutation: the read-back without its retry (red).

## Outcome (round 202, 2026-12-05) — 🟢 Done

**Premise:** falsified — a signal storm does not empty the seed; a thread still reading a closed vault fd's
number, when the next `open_jobserver` gets that number, does. `poolspam.py` closes leaked fds under a live
pool thread: the harness's, not `_io.py`'s.

### The gap, measured

The architect's two probes (`/tmp/claude-0/arch-1590/`), pointed at this tree at `973fd4d6`, run niced:

```text
$ nice -n 10 python3 -I storm_open.py 10000          # (A) the row's: SIGINT every 50 us, handler returns
10000 opens; signals handled 16611 errors {}
real 0m4.362s
$ nice -n 10 python3 -I stale_fd.py 200              # (B) a thread reads the closed vault's fd number
{'same_number': 197, 'ok': 197, 'RuntimeError': 3}
jobserver FIFO .../runs/tmprbsk6u6q/jobserver holds 0 readable bytes after seeding 3
```

(A) is the Motivation's suspect at the Acceptance Test's 10,000: 0 `RuntimeError`. (B) is the row's exact
message at a rate that varies run to run, 2 of 600 to 7 of 200 over four runs (this one 3/200; the round's
verifiers read 2/600, 6/200, 7/200): the next open reuses the closed fd's number and the outlived reader drains its seed
before `FIONREAD`. `os.write` retries EINTR itself (PEP 475), `_put_tokens` catches `InterruptedError`, and
`FIONREAD` on a pipe never sleeps, so there is no EINTR for a retry to absorb.

The row's second sighting (CI on #368, `EAGAIN` from the seed, no storm) is not reproduced. The fd-reuse
class could explain it only if an earlier test in the same xdist worker left a pool thread reading a closed
vault fd's number: unmeasured.

### After

No product change. The invariant (a vault fd number is read only by its own pool's threads) is UX-1511's
walk, which already reddens when a pool fd is closed under a live pool thread:

```text
$ python3 -m pytest -n 2 -q tests/unit/test_the_pool_owns_its_fds_from_open_to_close.py
25 passed in 2.02s
```

### Mutations verified red and reverted (1)

| # | mutation | reddened |
|---|---|---|
| A1 | UX-1511's M1: `Pool.stop` runs `os.close(self._vault)` before `PoolShutdown.stop` joins | 23 failed, 2 passed (each walk case: `.../bind/jobserver closed under 3 live pool thread(s)`; the once-and-after test) |

### Deviation from the Required Fix

The EINTR retry is not made: (A) is green at 10,000 opens, so the row closes as the harness's (the Decision).
The Acceptance Test's mutation (the read-back without its retry) does not apply: no retry was written.
