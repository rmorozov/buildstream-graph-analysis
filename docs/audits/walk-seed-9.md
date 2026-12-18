# Walk, seed 9 - 0.7.1 release gate, 2026-12-14, commit 17ddc049

The 0.7.1 release walk (release guide condition 3). Base `17ddc049`, 2026-12-14; the candidate is `fde8c8c2`
(2026-12-11), the newest commit touching the inventory's files, so the walk is after it. Driven on the reporters' model
(77k tokens, 13 calls, 1.6 m); judged here: no new finding. 1, 2 and 4 are seed 8's, open as `UX-1998`, `UX-1999` and
a nit; 5 is environmental, 6 is the cut itself. 7 is a gap: no control per class and no Perfetto hand-off were driven,
because `dev_page_census.py` drives nothing and the stranger has no driver, so the page half is the census alone.

```text
seed         9 (bga/structural, R6 CI user, Plane 2 spine on, incremental capture, current contract, host CI only, population 0, reader = DOM shim). `bga doctor examples/08-process-storm`: "[FAIL] bst-present: bst is not on PATH", "[FAIL] bwrap-present: bwrap is not on PATH" -> example 08 not captured (environmental); tests/fixtures/same_build_twice_incremental/run (copied to /tmp/claude-0/walk9/inc/run) and _cold/run stood in, as seed 8. Spine on and population 0 not reached (no Plane 2 in that fixture; 1 of 4 rebuilt).
capture      bare run dir (graph.json, run-context.json, trace.json) · 4 elements · 0 processes · planes: P1 only, trace none · incremental (cache.hit_share 0.75: built 1, cached 3); cold twin compared.
answer key   examples/08-process-storm ships README.md, elements/, project.conf, no `optimized/`; 0 of 0 fixes scorable.
per plane    P1 analyze | "This build is chain-bound, not scheduler-bound: the critical path is 100.0% of the time tasks were running" (headline.top_actions: lib3.bst, 2000000 us) | match | yes | none
             P2 correlate | `bga correlate inc/run --format json`: exit 2, "inc/run has no Plane 2 report: the run was captured without Plane 2 ... Pass a Plane 2 report as the second argument" | n/a | yes | none
             capacity | "The capacity checks did not run - the --max-jobs value, a core count (the host or a CPU budget) missing" (skipped_inputs: native_max_jobs, host_cpu_count/cpu_budget) | miss | no | finding 1
page         headline right (chain_bound, lib3.bst) · macro findable (rail "What to fix first", toc decision) · census: 350 controls, 30 classes, 46 sections, 46 rail entries, 18 tables, 9 drawings, planes {"plane2": false, "trace": "none"}; export 353,233 B, over_budget false · controls driven: 0 of 30 classes (census only; see friction), so K differ from label: not measured
perfetto     0 canned queries (`has_timeline: false`, omitted: "Plane 2 was not captured for this run ..."); census still lists 1 button "Open timeline in Perfetto" and 64 `a` "ui.perfetto.dev". Not driven. Nothing added.
findings     (raw; verdicts are the judge's)
 1. `bga analyze inc/run --format text`: "Capacity checks ... did not run - missing: the --max-jobs value, a core count"; same run prints "Effective CPUs: 1 (source: measured)" (line 71); inc/run/run-context.json holds "max_jobs": 1 and "effective_cpus": 1. Nearest closed row: seed 8 finding 1 (UX-1998).
 2. `bga analyze inc/run --plane2 mm/plane2.json`: line 99 "Plane 2 was not captured for this run, so there is no per-process detail", line 106 "Plane 2 measured this run, so the join can say whether lib3.bst is compute-bound or under-parallelized." Nearest closed row: seed 8 finding 2 (UX-1999).
 3. `bga correlate inc/run mm/plane2.json --format json`: exit 0, schema correlate/v2, no top-level key matching joined/undeclared in my filter (output not inspected further). seed 8's finding 3, folded into UX-1999, not re-measured.
 4. `bga compare cold/run inc/run`: "baseline is a full run and candidate is a incremental run" (seed 8 finding 5, nit, still printed).
 5. environmental: the seed's capture recipe needs `bst` and `bwrap` (doctor lines above); /root/.cache/buildstream/logs absent ("[warn] plane3-logs").
 6. `bga --version` -> "bga 0.7.0" at commit 17ddc049c, the 0.7.1 candidate; the cut bumps it.
 7. Not walked: Perfetto handoff (no trace); one-control-per-class drive (dev_page_census.py drives nothing, and a driver needs reading tests/browser.py, which the stranger rules forbid; the read was denied by the permission classifier); correlate with a real Plane 2 from this run.
 doctor not run (`bga jobserver doctor` unexercised this walk).
rows added   0 - no new finding; findings 1, 2, 4 repeat seed 8's, held as filed
friction     class drive: the census says "drive one instance per class" but the stranger has no driver short of the test helpers; spine-on/population-0 need a real capture (no bst/bwrap here).
```
