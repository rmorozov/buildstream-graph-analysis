# UX-2276: the invariant checkers read every modelled capture

**Priority:** High | **Status:** 🟢 Done | **Depends on:** UX-2275 | **Found by:** Ruslan, 2026-12-18 (the scenario lab, UX-2270's route) | **Serves:** R4, R5 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** tests/unit/test_every_modelled_capture_is_checked_for_six_invariants.py

## Motivation

The owner's scenario lab (UX-2270) runs real bst, make, ninja and the LLVM and GCC tools with fake work at N
virtual cores, to find corner cases and per-tool costs across graph topologies, with no speed claims. This row is
the corner cases the owner asked the lab to find, as checker verdicts C1 to C6.

## Decomposition

surfaces: tools/vcpu/checks.py, tests/unit/test_every_modelled_capture_is_checked_for_six_invariants.py
guards: the one named below, plus the lane's shared walk guard
gap: the row does not exist
track: an implementer track on the model its block names, in a worktree

## Required Fix

Build the row the Decision below names, to its Guard and Mutation.

## Decision

The row as UX-2270's Decision v4.3 shapes it; "v4's", "v3.1's" and the lettered sections name parts of that
Decision, which is the full record:

```text
UX-2276    the invariant checkers read every modelled capture
Files:     tools/vcpu/checks.py, tests/unit/test_every_modelled_capture_is_checked_for_six_invariants.py
Size:      ~600 (checks ~340, guard ~260)
Route:     (b) above: C1 and C3 from raw rows, the product's verdicts beside, judged under fixed from the bind ledger and close vault with `no controller` beside (v4.3); C2
           pool-wide; C4 Graham's deadline plus measured per-element overhead on CP; C5a over three affinity
           points, one c-form across all; C5b suspects; C6 reaps; each verdict with its k-of-k bound; "what C5
           cannot see" written beside every C5 verdict.
Guard:     v4.1's fixtures with C5 split: C5a flags a tool reading 8, 4, 6 and passes one reading 8, 4, 8;
           C5b lists a tool with 4 threads at N 13 on 4 online CPUs and not one whose 8 equals max-jobs 8; a
           fixed-arm capture with one unreleased acquire reads C3 fail, `no controller` beside; a 64-deep chain of 0.1 s units passes C4 with
           its overhead term; k 3 prints 63%.
Mutation:  read C1 and C3 `not applicable` under fixed (the leak case: reds); also flag on two of three points (8, 4, 8 flags: reds), C5b
           without the explained-bound exclusion (max-jobs 8 is suspect: reds)
Class:     product
Invariant: none (reads files)
Proof:     v4.1's
Model:     sonnet high (dev_track_model.py: a written Decision)
```

## Out of Scope

Speed claims and calibration to a real host (the owner's re-scope, UX-2270); contention, which fake work cannot model.

## Acceptance Test

The guard in the block above passes, and its named mutation reddens it (the `falsify` skill).

## Outcome

**Gap measured.** At base cf53f2a6f `ls tools/vcpu` has no `checks.py`; lab.json `runs[i].checks` holds C6 alone, and
`c5a`/`c5b` print `cannot_see` but no k-of-k bound.

**Built.** `tools/vcpu/checks.py`: `c1` (seed + control adds - withdraws against the vault's FIONREAD at close,
`vault_close` from the wrapped stamp, else the final row; the product's `balanced`, `unknown`, `pool` printed as
`product_says`, a disagreement fails), `c2` (hook START/END swept in order, work processes of joined sandboxes against
pool + one slot per running sandbox, the ceiling under patched; `jobserver_escapes`; unread escapes read `unjudged`),
`c3` (acquires paired per holder (pid, start, else inv and pidns) by a release or a leaked/closed refund row, each
unpaired holder's exit named, the `.acquires` count against the rows), `c4` (exit 0, `lab.deadline_s` plus per-element
overhead x elements on CP, no 10 s span with no charge, hook row or bst log line before the summary line), `bounded`
and `c5a_verdict`/`c5b_verdict` (delegate to `lab.c5a`/`lab.c5b`, add `k`, the bound and `lab.CANNOT_SEE`), `reading`
(k 3 prints 63%), `summarize` (per (N, arm), C1-C4 and C6 over judged normal runs), `read_run` (one run from its files).
Under `fixed` C1 and C3 judge the bind ledger and the close vault, `no controller` beside; only arm `off` reads
`not applicable`. `CheckedLab` (a `lab.Lab`, as `costs.AccountedLab` is): its `checks` writes C1-C4 into `runs[i].checks`
after C6, a refused harness (also after `settle`) reads `unjudged`, a hook-off run keeps `{judged: none}`; `write` adds
`verdicts` and bounds every C5 entry; `checks.render` prints both.

**Close measured.** `python3 -m pytest -n 2 -q tests/unit/test_every_modelled_capture_is_checked_for_six_invariants.py`:
`24 passed in 1.28s`. Fixtures are ledger, trace and meter rows, plus `CheckedLab.judge` driven with a fake meter and sampler
over a wrapped capture file. `make lint` clean (ruff 0.17.6, `dev_baseline.py --check` clean). Not run here: a real
bst, the hook's clock against the meter's (`wall - mono` from tick rows is assumed), a real `acct`; the `.acquires`
file is not copied out of the bind, so `acquires_landed` is None in a real run and that check is dormant.

**Mutation table** (copy of the file, mutate, run the guard at `-n 2`, restore from the copy; 24 cases):

| Mutation | Reddened | Count |
|---|---|---|
| C1 and C3 read `not applicable` under fixed | C1 fixed, C3 fixed leak, `Lab.judge` | 3 failed, 13 passed |
| C5a flags on two of three points (`lab.c5a`) | 8, 4, 6 flags and 8, 4, 8 passes | 1 failed, 15 passed |
| C5b without the explained-bound exclusion (`lab.c5b`) | max-jobs 8 not a suspect | 1 failed, 15 passed |
| k bound exponent 1/(k+1) | 63% at k 3, C5 bound text | 2 failed, 14 passed |
| C3 pairs by pid alone | a reused pid is another holder | 1 failed, 15 passed |
| C4 drops the overhead term | 64-deep chain passes with it | 1 failed, 15 passed |
| `read_run` judges a hook-off run | hook-off judged none | 1 failed, 15 passed |
| `CheckedLab.checks` judges a hook-off run | refused hook-off run | 1 failed, 23 passed |
| C2 drops the implicit slot | 3 work processes at pool 1 | 1 failed, 15 passed |
| C1 skips its own vault != pool finding | vault 2 of 3 | 1 failed, 15 passed |
| C2 judges with no hook START row | no START row reads `unjudged` | 1 failed, 21 passed |
| C4 judges with no hook START row | same case | 1 failed, 21 passed |
| C3 passes `acquires_landed` 0 with no rows | unjudged with no acquire row | 1 failed, 21 passed |
| C2 judges a missing ledger file | missing file is not an empty one; undeclared seed | 2 failed, 22 passed |
| C1 judges an empty ledger or one with no control or final row | unjudged | 1 failed, 23 passed |
| seed invented as N - 1 when undeclared | wired case, C1 and C2 `unjudged` | 1 failed, 23 passed |
| C3 passes whenever a leaked row exists | a real holder beside another's refund fails | 1 failed, 23 passed |
| no 50 ms bound on tick wall - mono | the clock join reads None | 1 failed, 23 passed |
| control row outside the meter's window accepted | C2 `unjudged` | 1 failed, 23 passed |
| control rows without `t_us` dropped | C2 `unjudged` | 1 failed, 23 passed |
| every C5 entry gets k = 1 | C5b's k is the 3 seeds it was fed, 63% | 1 failed, 23 passed |
| k from seeds run, not runs read | C5a reads 1 run: k 1, `C5 read 1 run`, no 63% | 1 failed, 23 passed |
| Codex #427 3: an exec START adds, not replaces | collect2 exec'ing as at pool 1 | 1 failed, 26 deselected |
| Codex #427 4: C2 keyed by pid / by element / `inv` unread | pid 2 in sandboxes x, y of a.bst | 1 failed each |
| breaker: `inv=none` kept as a sandbox id | hook lines, pid 2 and 3 in a.bst and b.bst at pool 1: work 4, bound 3 | 1 failed |
| Codex #427 pass 2, 2: the sweep holds hook rows only | work 4 in one sandbox, pool 3 -> 2 -> 3 between hook rows: bound 3 | 1 failed, 1 passed |
| Codex #427 pass 3: `ident.proc_key` drops the sandbox / drops the start (C3 `exited` by pid) | hook lines, pid 5 in boxA and boxB, an exec, a reuse: C2 peak 1 not 2 / the reused holder read `exited` | 2 failed / 4 failed |

Review fixes: no hook START row, a missing ledger file, an undeclared seed (never `ceiling - 1` or `N - 1`) or a
ledger with no control and no final row (`fixed` needs only rows) read `unjudged`; `acquires_landed` 0 with no
acquire row too. The clock join needs the tick rows' wall - mono spread under 50 ms and every control row inside the
meter's mark-to-drop window, else C2 is `unjudged`; a control row without `t_us` does too. A skew that keeps every
row inside the window (a uniform offset) is not detectable from the files. `Lab.write` passes k = the distinct seeds of the runs
fed to each C5 verdict (`seeds_read`; C5a reads the first seed only: k 1, `C5 read 1 run`).
A run's verdict is its harness with every checker (`lab.run_verdict`: `failed` on any fail, else `unjudged` on any
unjudged), through `settle` too; C5 and the cost table still read every run whose harness passed. C2 reads the pool
at each control row as well as at each hook row, so a dip between two hook rows is judged.
C2's process and C3's `exited` go through `ident.proc_key` (Codex pass 3): an END closes only its own lifetime.

**Deviation.** `tools/vcpu/lab.py` is edited, a surface the Decision's Files line does not list for this row: `Lab.checks`
takes the facts `judge` read, each C5 verdict carries `seeds_read`, `main` builds a `CheckedLab`; 1112 lines before and
after (`main`'s `expand` call and `--out` check folded to hold it). Otherwise none. Choices it left open: the pool at an instant is the control row's `pool` after
each tick (seed before the first); `per_element_s` is `PER_ELEMENT_S = 0.0` until a reference run measures it (the
64-deep fixture passes it as 1.0); a dtlto-route run writes no modelled capture, so C1-C4 read `unjudged` there.
