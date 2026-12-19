# UX-2271: the vCPU meter runs N virtual cores by processor sharing, the real running processes counted

**Priority:** High | **Status:** 🟢 Done | **Depends on:** UX-2270 | **Found by:** Ruslan, 2026-12-18 (the scenario lab, UX-2270's route) | **Serves:** R4, R5 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** tests/unit/test_the_accountant_never_runs_more_than_n_virtual_cores.py

## Motivation

The owner's scenario lab (UX-2270) runs real bst, make, ninja and the LLVM and GCC tools with fake work at N
virtual cores, to find corner cases and per-tool costs across graph topologies, with no speed claims. This row is
(a) to (c) of UX-2270's Decision: the accountant every payload charges through.

## Decomposition

surfaces: tools/vcpu/__init__.py, tools/vcpu/accountant.py, tests/unit/test_the_accountant_never_runs_more_than_n_virtual_cores.py
guards: the one named below, plus the lane's shared walk guard
gap: the row does not exist
track: an implementer track on the model its block names, in a worktree

## Required Fix

Build the row the Decision below names, to its Guard and Mutation.

## Decision

The row as UX-2270's Decision v4.3 shapes it; "v4's", "v3.1's" and the lettered sections name parts of that
Decision, which is the full record:

```text
UX-2271    the vCPU meter runs N virtual cores by processor sharing, the real running processes counted
Files:     tools/vcpu/__init__.py, tools/vcpu/accountant.py,
           tests/unit/test_the_accountant_never_runs_more_than_n_virtual_cores.py
Size:      ~560 (accountant ~310, walk and cases ~250)
Route:     v4's, with the lookup of P4-2: (kind, element, key) in bga-topology.json, else the probe class for a
           key under /tmp/cc* or CMakeFiles/, else the kind's default, each miss counted per kind; `err nokind`
           only for an unknown kind; jitter per (seed, kind, element, key) when the plan turns it on
Guard:     v4's, plus: an `as` with key /tmp/ccAb12.o charges probe (0 s) and counts one probe miss; an lto1
           `ltrans3` charges the declared partition seconds; an undeclared cc1 key charges cc1's default and
           counts it; kind `foo` answers `err nokind`
Mutation:  answer `err nokind` on a miss (the /tmp and default cases red); also T uncapped (reds), busy from R +
           B (reds)
Class:     product
Invariant: the Decision's accountant clauses. Seeded walk: this guard
Proof:     v4's
Model:     sonnet high (dev_track_model.py: a written Decision, no CONCURRENT path)
```

## Out of Scope

Speed claims and calibration to a real host (the owner's re-scope, UX-2270); contention, which fake work cannot model.

## Acceptance Test

The guard in the block above passes, and its named mutation reddens it (the `falsify` skill).

## Outcome

Built: `tools/vcpu/accountant.py` (the `Meter`: processor sharing at N virtual cores, one selectors loop, an
event-driven clock that advances exactly between completions, ticks and tenant edges) and `tools/vcpu/__init__.py`.

Choices the Decision left open, for UX-2272..2275 to read:

- Topology file the meter reads (`--topology`, hashed into the manifest's `profile`):
  `{"defaults": {kind: s}, "probe_s": 0, "steps": {"<element>.bst": {kind: {key: s}}}}`, the layout UX-2274
  fixed (coordinator message; guard fixtures use it, no import of topology.py).
- A width-w charge's declared seconds are its total CPU, split equally over w threads (width 0 = N).
- Lookup order: exact (kind, element, key), else the probe class (key starts `/tmp/cc` or has a `CMakeFiles`
  component; `probe_s`), else `defaults[kind]` (0 when absent); misses counted per kind as `probe` and `default` in
  the closing row; jitter `exp(gauss(0, sigma))` per (seed, kind, element, key), never on a probe.
- T is the mean of the last ten 10 ms samples of min(max(runnable - 1, 0), t_cap); `--t-cap` defaults to the real
  CPUs and may exceed them (P5-2, P6-5). The manifest carries `t_cap`, `real_cpus`, `jitter`, `pid`.
- Rows in records.jsonl: `charge` (one of `done`, `eof`, `drop` as a key holding its mono time, `start_lag_ms`),
  `closed` (done-to-EOF), `tick` per 100 ms, `mark`, `drop`, `closing` (own CPU, misses, write errors, selftest).
  The connection stays open after `done` until the payload's exec closes it.
- `stop` drops listeners, writes the closing row, then answers `ok`; the closing row is the last row.
- `selftest K` answers `ok <cpu_ns per charge>` (the meter's side only).

Measured (this container, 4 CPUs shared with three other tracks): the guard's 37 cases pass in 12-37 s with other
tracks running (the walk alone ~0.7 s per seed idle). `dev_sizes.py --check` ok.

Gap measured: the row did not exist (`ls tools/vcpu` before: no such directory).

Close measured:

```text
$ python3 -m pytest -n 0 -q tests/unit/test_the_accountant_never_runs_more_than_n_virtual_cores.py
37 passed
```

Mutation table (each applied to a copy of accountant.py, run, restored from the copy, green after):

| Mutation | Reddened | Count |
|---|---|---|
| answer `err nokind` on a miss | the lookup case (/tmp and default keys), 20 walk seeds | 21 failed, 16 passed |
| T uncapped (`max(r - 1, 0)`) | runnable-13-on-4 case, held t_cap case, walk | 22 failed, 15 passed |
| busy from R + B (`busy` in `_advance`) | walk integral(busy), runnable-3-at-N16 case | 20 failed, 17 passed |
| read_sample without extrapolation | the between-writes case | 1 failed, 36 passed |
| R counts a connection, not its threads | walk R oracle | 20 failed, 17 passed |
| an EOF'd charge kept live | walk | 20 failed, 17 passed |
| `done` also sent on drop | walk (a reply after its end) | 19 failed, 18 passed |
| control socket under the model dir | the 120-byte process case | 1 failed, 36 passed |
| `CMakeFiles` tested as a substring, not a path component | lookup case (`x/CMakeFilesBar/a.o`), walk | 21 failed, 16 passed |
| listener looked up by index after a drop in the same batch (KeyError) | the event-after-drop and -stop case | 1 failed, 36 passed |
| rows written after the closing row | the nothing-follows-closing case | 1 failed, 36 passed |
| EMFILE on accept not paused | the full-fd-table case | 1 failed, 36 passed |
| `state()` busy ignores T | runnable-3-at-N16 case, walk (stat busy_rate, tick row) | 16 failed, 21 passed |
| stat file `busy_rate` ignores T | walk (written busy) | 15 failed, 22 passed |
| rate not capped at 1 | closed forms, walk | 19 failed, 18 passed |
| (round 226) no `flock` on `meter.lock` | second-meter and second-process cases | 2 failed, 50 passed |
| `real_cpus` bound off; `t_cap` bound off | the refusal case | 1 failed each |
| only SIGTERM; inherited SIG_IGN overridden; handlers installed in `serve()` | the signal, SIG_IGN and before-serve cases | 2; 2; 3 failed (+2 errors) |
| `check_topology` not called; `isfinite` dropped; negatives allowed; OverflowError uncaught | the bad-seconds and huge-integer cases | 6; 3; 2; 1 failed |
| jitter unchecked; cores unchecked | the jitter and cores cases | 3 failed each |
| `drop` leaves `vcpu.sock`; `drop` unlinks whatever `vcpu.sock` is there | the relisten and successor cases | 1 failed each |
| `listen`'s dir not unescaped; `MAX_REQ` 4096 | the escape and long-request cases | 1 failed each |
| one `os.write`; exit 0 after a torn file; closing row not on stderr | the short-write and `/dev/full` cases | 1 failed each |
| `meter.lock` opened blocking | the FIFO case | 1 failed |
| control dir kept on close; `serve()` closes only on a clean stop | the autouse leak fixture and the failing-loop case | 7 failed + 53 errors; 1 failed + 1 error |
| CI 3.12 exit 120: `sys.exit(main())` back, the exit flush of a buffered stderr fails | dead stderr, PYTHONUNBUFFERED unset | 2 failed (buffered cells) |

**Breaker passes on round 226's head (e7cefdea7, then 259207504).** One `meter.lock` flock per directory, a FIFO or link
at its name refused; `real_cpus` above the affinity and `t_cap` above the online CPUs refused. T's cap stays `t_cap`:
P5-2 and P6-5 let a held `t_cap` exceed the real CPUs, which the brief's `min(t_cap, real_cpus)` would void; the
Decision is chosen. TERM stops always, INT and HUP unless inherited ignored, all installed before `start()`; the
manifest stays after any stop. `check_topology`, jitter and cores validated at `Meter()`; `drop` unlinks only the
socket it bound; `listen`'s dir percent-escaped, `MAX_REQ` 16384; a short write is finished, a failed record file
exits 1 with the closing row on stderr. The guard's autouse fixture stops every accountant a case started and demands
its control directory gone: the 41- and 56-minute survivors came from the no-flock mutation (a second meter that
never exits). RC is `min(4, affinity)`. A control-dir root from the environment was not added (the 100-byte bound).

**Third pass (d0fddad06).** `close()` releases the socket and its directory in a `finally` (a closing row printed to a full or dead stderr raised first); `--jitter` past `JITTER_MAX` 75 exits 2 (exp of the largest draw, 9.42 sigma, stays finite).
Mutated: release out of the `finally` 2 failed; no bound, bound doubled 1 failed each; `m.close()` dropped from `main`'s failed start 1 failed (the child prints its `mkdtemp` path; records.jsonl a directory).

Deviation: accountant.py is 739 lines after `ruff format`, against the Decision's ~310; the guard is 551.
No `err nokind` on a miss, per v4.3 (P4-2). On EMFILE or ENFILE a listening socket is unregistered for 100 ms (`resume_paused`), not accept-and-close. After the closing row no row is written. Not done: no `counts` control command (misses are in the closing row).
