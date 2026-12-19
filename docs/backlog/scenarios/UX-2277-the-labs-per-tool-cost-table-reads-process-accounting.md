# UX-2277: the lab's per-tool cost table reads process accounting

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** UX-2275 | **Found by:** Ruslan, 2026-12-18 (the scenario lab, UX-2270's route) | **Serves:** R4, R5 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** tests/unit/test_the_tool_cost_table_reads_only_real_tools.py

## Motivation

The owner's scenario lab (UX-2270) runs real bst, make, ninja and the LLVM and GCC tools with fake work at N
virtual cores, to find corner cases and per-tool costs across graph topologies, with no speed claims. This row is
the owner's "measure every tool impact on full build".

## Decomposition

surfaces: tools/vcpu/costs.py, tests/unit/test_the_tool_cost_table_reads_only_real_tools.py
guards: the one named below, plus the lane's shared walk guard
gap: the row does not exist
track: an implementer track on the model its block names, in a worktree

## Required Fix

Build the row the Decision below names, to its Guard and Mutation.

## Decision

The row as UX-2270's Decision v4.3 shapes it; "v4's", "v3.1's" and the lettered sections name parts of that
Decision, which is the full record:

```text
UX-2277    the lab's per-tool cost table reads process accounting
Files:     tools/vcpu/costs.py, tests/unit/test_the_tool_cost_table_reads_only_real_tools.py
Size:      ~500 (costs ~300, guard ~200)
Route:     (c) above: the hook-off run's acct by comm, mapped to elements through the hook-on run; the hook row on -
           off per class on `off`-arm pairs only, `off arm only` under auto and patched (v4.3); bst, casd, tracer and sampler from the sampler's last /proc stat, acct beside; sums with
           count x 20 ms bounds; idle rate and residual or `undefined`; miniature rows apart; wall only for
           no-charge spans; with no acct, gross hook-END rows labelled `hook included`
Guard:     200 acct records of 0 ticks print [0, 4.0 s] and no p50; a comp_t past 81.9 s decodes to its rounded
           value and the bst row prefers the sampler's ticks; make's row equals the hook-off record, and the hook
           row is the on - off difference by comm; no quiet window prints `undefined`; no acct prints gross with
           the label and no hook row; a pair whose control rows differ by more than one token is refused
Mutation:  take the tool rows from the hook-on run (the hook counted in them: reds); also the 10 ms bound (reds),
           a residual from an undefined rate (reds)
Class:     product
Invariant: without --acct the host's acct state is untouched; with --acct the lab owns acct for the run and
           leaves it off after (the session's ruling on pass 6 #1: an explicit takeover, by design)
Proof:     "whose CPU is this?": the kernel's acct record at that process's exit, or its /proc stat read by the
           sampler before exit
Model:     sonnet high (dev_track_model.py: a written Decision)
```

## Out of Scope

Speed claims and calibration to a real host (the owner's re-scope, UX-2270); contention, which fake work cannot model.
A pid reused within the 1.01 s join window can join a stranger's records: the measured pid wrap is 8.1 s at 4036
forks/s, so the window is not proof.

## Acceptance Test

The guard in the block above passes, and its named mutation reddens it (the `falsify` skill).

## Outcome

**Gap measured.** At base 1fc16efce `costs.py` is 683 lines; the rebuilt guard's 89 non-root cells ran against it:
`22 failed, 47 passed, 20 errors` (the `kernel` fixture patches `ACCT_DIR`, `_root`, which did not exist). Read off the
base: lock `/tmp/bga-acct.lock` `O_RDWR`; a bare `Accounting` installed `_terminate`, so TERM stayed undeferred; records
joined by a 2 s window (`SLACK_S`), chained by pid alone, so a reused pid took a stranger's rows; no owner record.

**Built** (on UX-2275's head 1fc16efce; `lab.py` untouched). `tools/vcpu/costs.py`, 849 lines:

- `Accounting`: root only (CapEff bit 20; any other uid raises `Unavailable` before the lock or record is touched);
  `lock()` takes flock(`/run/bga-lab/acct.lock`, `O_RDONLY`) held for the whole on-span, polled `LOCK_NB` for
  `acct_wait` s, then settles `acct.json` (`{pidns, pid, start, path}`): a live or other-namespace owner is `Busy`; a dead
  owner's acct is turned off on the record alone (L4: no growth read) and the record removed. `turn_on()` writes the
  record, then acct(2), inside `lab.critical()`, then the `acct_on` seam; `close()`, one section and repeatable, runs
  the `acct_off` seam, acct(NULL), unlinks the record only when acct(NULL) succeeded. No signal handler is installed.
- `AccountedLab.execute` (only with `acct=True`): `install_handlers`, `lock()` (before the sweep flock, P9-6), `start()`,
  `turn_on()`; `Unavailable` and `Busy` print gross (`no acct: ...`); the finally tears down, then `release()`s acct.
  `run_one` brackets each run with two sentinels (`acct_sentinels`) and the lowest statvfs (`acct_free_min`).
- `join()` (F8, A6): a record is a sampled pid's when the pid is equal and `|btime - start| < 1.01 s` (+ the measured
  CLOCK_BOOTTIME shift when `sampler.boot_shift` moved by more than 0.1 s, labelled `suspended: acct join widened by
  <shift> s`); a child chains only while its parent's `[btime, btime + etime]` (+-2.02 s) holds its btime.
- `suspension()` (A10): a sentinel missing from the file, statvfs under 4%, or an `acct: on` run with no sentinel recorded
  prints the hook's gross rows, `acct suspended: <why>`. `charged` reads `peer_nspid[-1]`. Retired: `LOCK`, `_lock`'s
  O_RDWR, `run_window`, `within`, `SLACK_S`, `_terminate`, `chain`, `_growing`, `PACCT_PATHS`, `BGA_NO_ACCT`.

**Pass 10 (fixups).** acct is opt-in: `tools/vcpu/lab.py --acct` (cli.md, jobserver.md) is the only way the lab calls
acct(2); with it the lab takes the host's accounting over for the run and turns it off after (a suspended foreign
accton cannot be told from none, so growth refuses nothing). Without it lab.json says `acct not requested` and
`annotate` prints the hook's gross rows so labelled, whatever acct.v3 lies beside. `release()` retries `close()` until
the lock is gone and re-raises the first signal; `AccountedLab.close()` releases too, so `drive`'s finally repeats it.
`document()` adds `acct`: lab.json is replaced once. gap.sh at close's entry (2nd TERM, real kernel): before, the record
stayed and acct.v3 grew 1216 -> 1408 after exit; after, rc 143, no record, 896 -> 896.

**Close measured.** Pinned ruff 0.17.6. `-n 2`, root: the cost guard `105 passed` (95 + 10 root cells); with the walk
and the lab guard, `189 passed` (`-m "not lab_root"`) and `22 passed` (`-m lab_root`). As uid 65534 in a chowned
cgroup, `-m "not lab_root"`: `189 passed`. Real kernel: 60 children, btime - sampled start in [-0.891, +0.089] s (bound
1.01); A10 on a 4 MiB tmpfs: 100% free sentinel in file, low 99.9%; 1.6% free sentinel missing, low 1.56%.
`make lint` rc 0 (645 findings match the baseline); `dev_sizes.py --check` ok after adopting lab.py 1306 -> 1339;
`dev_close_task.py --check` rc 0. Codex pass 3: spans, `charged` and the acct join go through `tools/vcpu/ident.py`.

**Pass 6, 7 (fixups).** Under `--acct`, a `HOST_PACCT` file grown across a sentinel makes lab.json's note `acct: taken over`
(a live owner record stays `Busy`). A default root start with a dead owner's record (and the lock free) removes the
record, and calls acct(NULL) only when the record's own `path` grows across a sentinel (pass 7: an admin's later accton
was switched off, 640 -> 640 after the lab; now 1280 -> 1472); no record, it touches nothing. Cost guard `110 passed`.
`lab_root_census` counts body skips whatever BGA_EXPECT_DEV says.

**Mutation table** (a copy of costs.py or lab.py, one mutation, the guard at `-n 2` with root cells, restore; 99 cases, 105 after pass 10):

| Row | Mutation | Failed |
|---|---|---|
| F6 non-root / costs-O_RDWR | the CapEff check removed / lock opened `O_RDWR` | 2 / 1 |
| item 9 / P9-6 | lock wait ignored (`acct_wait` 0) | 4 (the two-lab cell among them) |
| F6 | a live owner not `Busy` / the record never read | 2 / 5 |
| L4 | dead owner turned off only if its file exists | 2 (fake kernel, real umount cell) |
| P10-1 | acct on by default / `main` asks it without `--acct` / unasked run joined | 2 / 1 / 1 |
| P10-1 | a foreign accton refused, not taken over | 13 |
| P10-3 | `release()` closes once / `AccountedLab.close` does not release | 2 / 1 |
| P10-5 | lab.json replaced a second time for `acct` | 1 |
| F6 | other pid namespace judged dead / record written after acct(2) / unlinked though acct(NULL) refused | 1 / 8 / 5 |
| v4.7, P9-6 | a TERM handler / none / `lock()` after `start()` / no `acct_on` / no `acct_off` seam | 2 / 1 / 1 / 4 / 1 |
| P9-6 | `Busy` raises out of the lab | 7 |
| A6 | window 0.9 s / window 1.5 s | 4 / 2 |
| A6 | sampler start from /proc/stat's integer btime (lab.py) | 1 |
| F8 | join by pid alone / chain by ppid alone | 8 / 5 |
| costs-L2 | shift never read / any shift widens | 1 / 2 |
| A10 | no sentinel check / no statvfs check / unrecorded sentinel trusted | 3 / 1 / 1 |
| A10 | no statvfs poller / resume level 0.5% | 2 / 2 |
| contract | `charged` from `peer_pid` / `SLACK_S` back | 1 / 1 |
| P6-1 | note always `on` / `_recording` never read / any known pacct counts, grown or not | 1 / 1 / 1 (110 cases) |
| P6-4 | `settle_dead` not called / settles a live record / reads with no record present | 1 / 1 / 1 (the pass 5 cell) |
| P7-1, P7-2 | settles any dead record / never turns off / growth `True` / census body skips only under BGA_EXPECT_DEV | 1 / 2 / 1 / 1 |
| Codex #427 pass 3 | `no_charge_spans` keyed by pid (base) / `proc_key` drops the start: make at pid 5 in boxA, boxB and reused (hook lines) reads `{}` | 2 / 1 |

**Deviations.** (1) Surfaces beyond the two declared: `tests/conftest.py` (two declared skip counts, re-measured as uid
65534 with `-rs` after pass 10: 65 and 22), `docs/guides/cli.md` and `jobserver.md` (`--acct`), `tools/vcpu/lab.py` (the flag) and `tests/quality_reference.json` (costs.py's cell). (2) The statvfs
reading is `Accounting`'s own 0.2 s poller, not a per-tick Sampler read (the Sampler is UX-2275's); the cells read it at each sentinel and at close. (3) The 10 real-kernel cells carry `lab_root`: `make test` deselects them, the serial
`Lab root cells` step runs them. (4) `AccountedLab.execute` calls `start()` itself, so an empty plan now makes a cgroup:
the cells that execute an empty plan take `lab_cgroup`. (5) Pass 10 reverses v4.6's foreign-accton refusal: `--acct` is
the consent, and the docs say the host's accounting is taken over.
