# Round 255 - UX-2440 built: the sandbox daemons' CPU is read, joined and said

Run on 2026-12-23 on `claude/project-thread-iswo1e`, base main `25f6d2875`. Round 246 designed the row; it was built once
lane T (round 241) was on main, since both edit where `run_traced_build` enters its samplers.

```text
closed        UX-2440 (buildbox-fuse's and buildbox-casd's CPU, per element, with what was not read),
              UX-2634 (six attach tests that failed when their worker held some twenty files open, found by this PR's CI)
filed         UX-2633 (an old samples file that cannot be replaced is reported as this build's)
index         derived: `dev_close_task.py --index` and `--counts` (printed, not committed)
```

## The reading

A toy of four write storms and two compute elements on this container: 12.43 s of traced CPU, and 5.92 s in the two
daemons that no element showed, with up to 0.07 s more not read. Each storm element used about 1.4 s itself and its
buildbox-fuse 1.44-1.48 s more. No real project has been read yet: that is UX-2631, which also gained the owner's
16-core figure for a write-heavy generator (13 s outside the sandbox, about 54 s inside).

## The gates

- **Verifiers**: both held. A failed read left the bound at 0, a report with no traced process lost the whole block, and
  15 mutations stayed green between them.
- **Breaker**: three passes on the code, no High. Each answer drew fewer findings: 4 Mediums, 2, 1. The last answer has
  been read by no pass, only by its guard and five mutations.
- **Walker**: the page used five names for two daemons and never said what they are; it now uses one name each.
- **Guard auditor**: two tolerances wide, two clauses with no guard; the walk's spacing now has one.
- **Not run**: a real project, a kill of bga itself, one bst restarting its casd.

## Agents

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| implementer | sonnet-5-6 | high | UX-2440 | built, then fixed 14 review findings; 69 mutations red | 3320k | 226 | 212.5 m | $14.77 |
| breaker | opus-5-6 | high | UX-2440 | code pass 1: 0 Highs, 4 Mediums | 166k | 53 | 18.4 m | $2.82 |
| verifier | sonnet-5-6 | high | UX-2440 | HOLD: a lost block, 9 mutations green | 151k | 55 | 22.4 m | $1.33 |
| verifier-haiku | haiku-5-5 | high | UX-2440 | blind, HOLD: a false zero, 6 mutations green | 311k | 51 | 35.8 m | $0.59 |
| walker | sonnet-5-6 | medium | UX-2440 | 8 findings, the wording ones taken | 85k | 23 | 3.2 m | $0.47 |
| guard-auditor | haiku-5-5 | high | UX-2440 | 2 of 45 guards weak, 2 clauses unguarded | 103k | 15 | 4.6 m | $0.09 |
| breaker | opus-5-6 | high | UX-2440 | code pass 2: 0 Highs, 2 Mediums in the answers | 129k | 34 | 13.7 m | $1.80 |
| breaker | opus-5-6 | high | UX-2440 | code pass 3: 0 Highs, 1 Medium in the answers | 75k | 20 | 8.7 m | $0.85 |
| session | opus-5-6 | unknown | UX-2440 | briefed, ruled on findings, fixed the last three, closed | 622k | 139 | 251 m | $9.96 |

The size ledger adopts nine cells of growth in its own commit. This document's commit ran with `BGA_SKIP_SELECTOR=1`: its
dateline guard reads the first commit, which an uncommitted document cannot have.

## Breaker Lows

- low · `tools/sandbox_daemons.py` · identity · wrong-element · `build-root: /build` without `--wrapped-log` joins every fuse to an element "build", as traced CPU does · `a project with that option`
- low · `tools/sandbox_daemons.py` · identity · wrong-element · two sandboxes with one invocation id, a recycled pid, share one fuse figure; traced CPU merges too · `an edited invocation log`
- low · `tools/sandbox_daemons.py` · failed-write · wrong-figure · a refused row stays in Python's buffer and is written twice; the reader keeps one · `RLIMIT_FSIZE mid-build`
- low · `tools/sandbox_daemons.py` · unrun-mode · wrong-figure · one unreadable sibling faults every tick, so `daemon_reads` is 0 beside a good figure · `hidepid=1 and a setuid sibling`
- low · `tools/sandbox_daemons.py` · capacity · wrong-figure · CPU spent inside the last long wait shows only in `longest_gap_us` · `3,000 live fuses, 4.59 of 7.64 s read`
- low · `tools/bst_native_build_tracer.py` · capacity · hangs · a samples write that blocks holds the teardown, before this round too · `a 4 KiB pipe nobody reads`
- low · `bga/floors/cpu.py` · unrun-mode · wrong-figure · nothing traced publishes `lb_cpu_us` 0, before this round too · `an all-static sysroot`
