# Walk, seed 10 - 0.7.2 release gate, 2026-12-15, commit 78f1d598

The 0.7.2 release walk (release guide condition 3). Base `78f1d598`, 2026-12-15; the candidate is `7d7f6b55`
(2026-12-15, `UX-2187`), the newest commit touching the inventory's files, so the walk is after it. Driven on the
reporters' model (~85k tokens, 33 calls, 3.8 m); judged here: one new finding, `UX-2193`. 1 and 8 are seed 8's, open
as `UX-1998` and a nit; 2 and 9 are environmental, 7 is the cut itself; 5 and 6 are the census tool's labels, not the
page's promise. Round 221's junction surfaces were read on `nested_junctions` and a copy with a top-level namesake.

```text
seed         10 (tests, R4 CI gatekeeper, Plane 2 absent, cold capture, current contract, host CI only, population 0, reader = real Chrome). `bga doctor examples/08-process-storm`: "[FAIL] bst-present", "[FAIL] bwrap-present"; no capture possible
capture      stand-ins: tests/fixtures/same_build_twice_cold/run (4 elements, P1 only); tests/fixtures/nested_junctions/run (16 elements, junctioned, P1 only); nj2 = a copy with apps/one.bst renamed pkgs/e.bst, a top-level namesake of junctions/platform.bst:pkgs/e.bst
answer key   examples/08-process-storm ships no `optimized/`; 0 of 0 fixes scorable. Junction runs scored against real-project.md's Junctions section.
per plane    P1 analyze | headline chain_bound, lib0.bst | match | yes | none
             capacity | "Capacity checks ... did not run - missing: the --max-jobs value, a core count" beside "Effective CPUs: 1 (source: measured)" | miss | no | finding 1
junctions    `bga blast pkgs/e.bst nj2` / `bga whatif nj2 --element pkgs/e.bst`: "This is the top project's; junctions ship the same name too: junctions/platform.bst:pkgs/e.bst", JSON `namesakes` (UX-2188) | match
             `bga blast pkgs/e.bst nj`: "Nothing matched ... Did you mean junctions/platform.bst:pkgs/e.bst?", exit 0; `bga whatif nj --element pkgs/e.bst`: "Refused: Not in this run's graph ... Did you mean ...", exit 0 | partial | finding 3
page         headline right · macro findable (rail "What to fix first") · census: 359 controls (counter 413), 30 classes, 46 sections, 46 rail entries, 19 tables, 10 drawings; export 360,063 B; one instance per class driven by a click script in headless Chrome
perfetto     0 canned queries (`has_timeline: false`, "Plane 2 was not captured for this run"). Not driven.
findings     (raw; verdicts are the judge's)
 1. `bga analyze cold --format text`: capacity checks skipped for a missing --max-jobs and core count; run-context.json holds max_jobs 1, effective_cpus 1. Seed 8/9's finding 1, open as UX-1998.
 2. `bga extract <synthetic_multi_subproject> wrapper_log.txt ex1`: "Could not find a 'Targets:' line ... Refusing to guess", exit 1, also with --target. UX-2186's Pipeline path needs a real bst log; environmental.
 3. a short name only a junction ships: blast and whatif print the full name offered and exit 0; `bga blast nosuch.bst nested_junctions/run` also exits 0 ("No element of that name is in this run"). The guide says "refused"; a gate scripting `bga blast X || fail` passes. -> UX-2193
 4. folded into 3 (whatif's half).
 5. census labels: "Show the command" and "Price dropping the chain edge" not found by that text; counter 413 against 359 summed over classes. The census tool's, not the page's.
 6. clicks: twin-toggle "As table" text "" after the click; th-sort relabels to "Sort by Claim, descending"; focus/mark change the hash; copy buttons read "✓ copied"; "Collapse all" 46 -> 0 sections. No promise contradicted.
 7. `bga --version` -> "bga 0.7.1" at 78f1d598, the 0.7.2 candidate; the cut bumps it.
 8. `bga compare cold inc`: "baseline is a full run and candidate is a incremental run", exit 6 (seed 8 nit, still printed).
 9. environmental: no bst, no bwrap, no /root/.cache/buildstream/logs; headless Chrome's 403 for redirector.gvt1.com.
rows added   1 - UX-2193 (finding 3)
friction     the guides name no page driver, so the walker wrote its own click script; UX-2187 (an annotation on a junctioned element) and UX-2186 end to end need a real bst capture.
```
