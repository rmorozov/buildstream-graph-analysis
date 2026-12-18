# UX-2277: the lab's per-tool cost table reads process accounting

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** UX-2275 | **Found by:** Ruslan, 2026-12-18 (the scenario lab, UX-2270's route) | **Serves:** R4, R5 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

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
Invariant: none (reads files)
Proof:     "whose CPU is this?": the kernel's acct record at that process's exit, or its /proc stat read by the
           sampler before exit
Model:     sonnet high (dev_track_model.py: a written Decision)
```

## Out of Scope

Speed claims and calibration to a real host (the owner's re-scope, UX-2270); contention, which fake work cannot model.

## Acceptance Test

The guard in the block above passes, and its named mutation reddens it (the `falsify` skill).

## Outcome

**Gap measured.** At base cf53f2a6f `ls tools/vcpu` has no `costs.py`; `lab.json` runs carry `costs` (harness facts:
`hook_off`, sampler CPU) and no per-tool rows; nothing turned `acct(2)` on or read a `struct acct_v3`. The first build
(18049a751) was held by a verifier: `tools/vcpu/lab.py` grew 1088 -> 1117 and 28 cases left eight clauses unguarded.

**Built.** `tools/vcpu/costs.py` (697 lines): `read_acct` (64-byte v3 rows with btime and etime), `decode_comp_t`,
`Accounting(path)` (flock at the fixed `/tmp/bga-acct.lock`, a SIGTERM and SIGHUP handler while on, idempotent exit),
`AccountedLab` (a `checks.CheckedLab` whose `execute` runs under `Accounting` and whose `write` adds `acct`), `interval`,
`acct_row`, `sampled_rows`, `hook_row`, `pair_key` and `pair_refusal`, `run_window` and `within`, `element_roots` and
`element_finder`, `comm_miss`, `gross_rows`, `no_charge_spans`, `idle_figures`, `tool_costs`, `annotate`, `write_json`.
`tools/vcpu/lab.py` is 1112 lines before and 1111 after on the merged tree (`dev_sizes.py --check`: `sizes ok`; the ledger route, `--adopt
--force`, was not used). The guard `tests/unit/test_the_tool_cost_table_reads_only_real_tools.py` is 662 lines, 59 cases.

**Held items, fixed.**

1. Size: the wiring moved into `costs.AccountedLab`; `lab.main` builds it (one import line), and four lines shrank to pay
   for it (`--capture-cmd` is `type=str.split`, `a.out or ap.error(...)`, `sys.stdout.writelines` for `--plan`).
   The `--no-acct` flag is gone for want of a line; `BGA_NO_ACCT=1` leaves accounting off.
2. The Outcome facts are re-measured above; the guard docstring now says the lab runs under `AccountedLab`.
3. Guarded: the withdraw clause, the arm refusal inside `tool_costs` (a pair of two non-`off` runs), the annotate key's
   arm (an auto run reads `off arm only`), the TIME_KEYS refusal (a comm `wall`; lab.json left byte-identical).
4. Pairing: `pair_key` is kind (a `hookoff` run stands for `normal`), n, arm, seed, repeat, affinity, all_jobs, route.
   `annotate` looks the twin up by it; `tool_costs` refuses a twin that differs in any field. A c5a run no longer
   takes the all-CPU hook-off run; a hook-off run pairs with repeat 0 only.
5. Elements are a measured join: a record belongs to the element whose root pid it reaches by ppid (roots: the hook's
   START/END rows whose ppid is not in the element's own rows, then the sampler's `BST_TRACE_ELEMENT` pids). Each
   element row is the interval of its own records; the rest is one table-level `unattributed` row (count, bound, by
   comm). Make at 9 x 1 tick in A and 1 x 100 in B prints A [0.09, 0.27] s, B [1.00, 1.02] s; the apportioned 98.1 / 10.9
   is gone. Gross (no acct) rows sum each END line by its own element. Comm: the trace names a process by argv[0]
   (`sh`), the kernel by the script (`configure`) when it was exec'd directly and argv cannot tell the two apart, so
   `trace_rows` carries `script` and `comm_miss` counts END lines whose neither name is in acct, and the interpreter ones.
6. Pid reuse: a run's records are those with `btime >= start - 2 s` and `btime + etime <= end + 2 s`; start and end
   are the meter's mark to the next mark, converted mono to wall by the median offset of the meter's tick rows. No
   mark or tick: acct is unread and the table is gross, `acct_window` says so. The fixture holds pid 200 and 501 of
   T0 - 5000 and a pid 205 that outlived the window: all out. A pid reused inside one window stays unguarded.
7. (a) `Accounting.__enter__` sets `on` before the syscall and its except path calls `acct(None)` (not after a refusal,
   so a foreign `accton` stays); `AccountedLab` holds the handle before entering it, so `execute`'s finally always
   runs `__exit__`; (b) `LOCK` is `/tmp/bga-acct.lock` whatever TMPDIR says; (c) a bare `Accounting` installs a SIGTERM
   and SIGHUP handler (SystemExit 128 + n) while on, only where the signal is still default; SIGKILL leaves acct on.
8. `write_json`: a temp file beside lab.json, then `os.replace`; a failed write leaves the file whole.

**Close measured.** `python3 -m pytest -n 2 -q tests/unit/test_the_tool_cost_table_reads_only_real_tools.py
tests/unit/test_a_lab_run_is_refused_when_its_harness_lagged.py`: `104 passed in 21.59s` (59 and 45); `make lint`
clean (ruff 0.17.6); `python3 tools/dev_sizes.py --check`: `sizes ok`. A real `AccountedLab` execution on UX-2275's
stub-bst rig (one `normal`, one `hookoff`, gcc through the payload) annotated: `gcc` 1 record `[0.00, 0.02] s`, owned by
`chain-00.bst`; `as-real` and `cc1-real` miniature; hook row `[-0.05, 0.07] s` (tick noise: no make, bwrap or hook
ran); tracer 0.77 s from the sampler; `unattributed` 0; `comm_miss` 1 END line, 0 missing.

**Mutation table** (copy of costs.py, mutate, run the guard at `-n 2`, restore; 59 cases):

| Mutation | Count |
|---|---|
| tool rows from the hook-on run / hook row off - on | 2 failed / 2 failed |
| 10 ms bound (utime only) / comp_t width ignored | 7 failed / 3 failed |
| an undefined rate's residual / p50 from one tick / pair tolerance 2 tokens | 1 / 1 / 1 failed |
| withdraw clause removed / a span holding a charge prints | 1 / 1 failed |
| miniature summed / chain takes every record / bst from acct, not the sampler | 3 / 1 / 1 failed |
| auto reads no `off arm only` / tool_costs arm check dropped | 2 failed / 1 failed |
| pair key without arm, affinity, kind, repeat, all_jobs | 1, 2, 2, 2, 2 failed |
| `hookoff` not the `normal` twin / TIME_KEYS refusal disabled | 4 / 1 failed |
| elements: no ppid walk / orphans folded in / no sampler roots | 2 / 1 / 2 failed |
| comm_miss ignores the script / trace_rows reads no script | 1 / 1 failed |
| no window filter / ignores etime / ignores btime / no mono-wall offset | 2 / 2 / 2 / 9 failed |
| write in place / LOCK under `tempfile.gettempdir()` | 1 / 1 failed |
| `on` set after the syscall / refused acct turned off anyway | 1 / 1 failed |
| lab keeps the handle after entry | 7 failed (the leaked lock queues the rest; the case is among them) |
| lab never turns accounting off | 7 failed (same; 362 s run) |
| bare Accounting installs no handler | 1 failed |
| no-acct host aborts the run / BGA_NO_ACCT ignored | 1 / 1 failed |

**Deviations and readings owed.** (1) `lab.py` (outside the declared surfaces, at the owner's request) changes four
lines, one fewer: `lab.main` builds `costs.AccountedLab` (on `checks.CheckedLab`), so the CLI runs under acct(2) unless `BGA_NO_ACCT` is set;
`Lab` itself is untouched and lab.json carries `acct`: `on`, `off` or `no acct: <why>`. `Accounting` refuses (`Busy`)
while another bga user holds the lock; a foreign `accton` is invisible (acct(2) succeeds over it). (2) The per-job
idle rate and residual need a per-pid sample series the lab does not keep: both read `undefined`. (3) The hook's
START/END pids may be a bwrap namespace's; where they are, only the sampler's host pids root an element and the rest
is `unattributed`, counted. (4) ar and ranlib print counts as miniature, no bytes. (5) A record is a run's by window,
then by descent from a sampled pid; orphans re-parented to the lab are not attributed. (6) acct is machine-global:
the real-kernel cases queue on the lock and must not run beside another accounting user.
