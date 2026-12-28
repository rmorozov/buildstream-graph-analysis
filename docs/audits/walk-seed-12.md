# Walk, seed 12 - 0.9.0 release gate, 2026-12-25, commit 0e8e0747d

The 0.9.0 release walk (release guide condition 3). Base `0e8e0747d`, 2026-12-25; the candidate is `b8e3ed9d3` (`bga/cli.py`, the same
day), so the walk is after it. Driven on the reporters' model (115k tokens, 27 calls, 6.1 m); judged here: four new findings,
`UX-3721`..`UX-3724`, all Low. 5 is `UX-2000`'s, 7 is `UX-95`'s design (the header names what was built, the `Instance:` line which run), 8 is an answer
and not a finding: the zero stands beside the 28.1 s that a compiler offload would give. Real builds ran: BuildStream 2.8.1 under bwrap, 4 cores.

```text
seed         12 (tools/jobserver, R1 local optimizer, Plane 2 absent, cold, legacy read-only, this host, population many, reader = the export)
capture      A: `bga wrap` + `bga extract`, 11 elements, 30.1 s, no Plane 2. B: `bga snapshot` twice on example 06, 32.8 s cold, 6.8 s after a comment in lib-f, both planes
answer key   core.bst is `notparallel` · lib-a..f are a chain that should fan out · codegen.bst is over-declared
per plane    1 | "core.bst 10.0 s (36.6% of path) -> fixing it saves 8.0 s" | partial | names the element, not why | the chain and the over-declared edges need Plane 2
             2 | "its native build asked for -j1: remove `notparallel`" | match | yes | -
             2 | "18 declared build edges ... never read ... 30.6 s -> 11.1 s" | match, twice | yes | it also lists core.bst -> lib-*, which `optimized/` keeps; worded as evidence
page         headline as the text; 697 controls in 60 sections with one plane, 955 in 70 with two; none clicked
perfetto     no query run
ran as told  doctor, snapshot, analyze (text, json, json-brief), correlate, compare, cutoff ("2 of 3 re-keyed", 2.5 s of 4.5 s), blast, whatif, churn, moves, bundle --export --anonymize,
             a mistyped command; reuse --store: 0 of 9 commands answered, then 9 of 9 after the artifacts were deleted; two `Next:` lines pasted, both exit 0
findings     (raw; verdicts are the judge's)
 1. `bga whatif RUN` · "Refused: No elements selected", exit 0; every other refusal exits 2 -> UX-3721
 2. `bga whatif RUN --element core.bts` · "Not in this run's graph", exit 2, no nearest name, where `--drop-edge` gives one -> UX-3722
 3. `bga blast core.bts` · "Resolved as a url", exit 2, no suggestion -> UX-3722
 4. `bga extract` on the log of a `bst` that failed to load a plugin · "doesn't look like it came from a real `bst build`", exit 1 -> UX-3723
 5. `bga view RUN --export` with no Plane 2 · "This snapshot carries no build log" on a run folder built from one (UX-2000)
 6. `bga compare @prev @last --allow-mismatch`, full against incremental · "core.bst: disappeared" for cached elements, graph "unchanged" -> UX-3724
 7. both runs print one `Run:` id
 8. "Unbounded builders ... 30.6 s -> 30.6 s (0 ms)"
 9. environmental: the first venv had no buildstream-plugins, which `bga doctor` named with its `pip install` line
rows added   4 - UX-3721 (1), UX-3722 (2, 3), UX-3723 (4), UX-3724 (6)
friction     the seed's capture without Plane 2 and the release's own commands need two captures
```
