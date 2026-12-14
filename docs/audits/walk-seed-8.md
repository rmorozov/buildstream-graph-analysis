# Walk, seed 8 - 0.7.0 release gate, 2026-12-07, commit 74211953

The 0.7.0 release walk (release guide condition 3). Base `74211953`, 2026-12-07, which is also the candidate (`#404`,
the newest merge touching the inventory's files). Driven on the reporters' model (115k tokens, 24 calls, 2.8 m); judged
here: no blocking finding; 1, 2-3, 4 and the doctor's (a)/(c) filed, 5 is a nit, 6 environmental, 7 is the cut itself.

```text
seed 8 (bga/viewer, R4 CI gatekeeper, Plane 2 spine on, incremental capture, legacy contract read-only, host CI only, population 0, reader = real Chrome). No `bst` or `bwrap` on the box ("[FAIL] bst-present", "[FAIL] bwrap-present"), so example 08 was not captured: `tests/fixtures/same_build_twice_incremental/run` and `_cold/run` stood in. Spine on not reached (no Plane 2 in that fixture); population 0 not reached (1 of 4 rebuilt).
capture      bare run dir · 4 elements · 0 processes · planes: P1 only, trace none · incremental (processed 1, skipped 3); cold twin compared.
answer key   examples/08-process-storm ships no `optimized/`; the stand-in is not that project, so 0 of 0 fixes scorable.
per plane    P1 analyze | "chain-bound ... lib3.bst 2.0 s (100.0% of path) -> fixing it saves 2.0 s" | match | yes | none
             P2 correlate | without a report: exit 2, "inc/run has no Plane 2 report ... Pass a Plane 2 report as the second argument" | n/a | yes | none
             capacity | "Capacity checks ... did not run for this run - missing: the --max-jobs value, a core count" | miss | no | finding 1
page         headline right (chain_bound, lib3.bst) · macro findable (rail "What to fix first") · 350 controls in 30 classes, one per class driven: 18 changed state, 12 changed nothing measurable · plane2 false, trace none · 46 sections · export 353,233 B, over_budget false
perfetto     0 canned queries (`has_timeline: false`); an enabled "Open timeline in Perfetto" button and an `href="#"` ui.perfetto.dev link remain. Nothing added.
findings     (raw; verdicts are the judge's)
 1. non-blocking → UX-1998 - `bga analyze inc/run --format text`: the capacity Note says the --max-jobs value and a core count are missing; `run-context.json` holds `"max_jobs": 1` and `effective_cpus: 1`, and the report prints "Effective CPUs: 1 (source: measured)".
 2. non-blocking → UX-1999 - `bga analyze inc/run --plane2 macro_micro/plane2.json` (no shared element): line 98 "Plane 2 was not captured for this run", line 106 "Plane 2 measured this run, so the join can say ...".
 3. folded into UX-1999 - `bga correlate inc/run macro_micro/plane2.json --format json` exit 0, stderr empty, `joined_elements: 9, plane1_elements: 4`, 9 `undeclared_plane2_elements`: a join of 0 reports 9.
 4. non-blocking → UX-2000 - with no trace, "Open timeline in Perfetto" is enabled and does nothing; the ui.perfetto.dev link titled for the hand-off has `href="#"`. The copy buttons' one console exception ("Document is not focused") is headless Chrome's, not the page's.
 5. nit - `bga compare cold/run inc/run`: "candidate is a incremental run". No row.
 6. environmental - the seed's capture recipe needs `bst` and `bwrap`.
 7. non-blocking (release) - `bga --version` -> "bga 0.6.3"; the cut bumps it (UX-2004).
 doctor  `bga jobserver doctor`: exit 0 trusted, 1 refused ("no auth", "missing fifo") as cli.md says. (a) make 4.3's pipe pair `3,4` reads "one FIFO 15:63263" and (c) `jobserver.md` has no doctor section → UX-2001. `bga doctor DIR --jobserver` stops at `bst-present` here, its hazard rows unobserved.
rows added   0 - each filing's answer-key row rides its fix
friction     spine-on and population-0 classes need a real capture; plane2/v4's jobserver keys are in no fixture the seed draws.
```
