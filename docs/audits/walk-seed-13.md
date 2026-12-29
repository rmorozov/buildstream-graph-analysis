# Walk, seed 13 - 0.10.0 release gate, 2026-12-28, commit acd1462e9

The 0.10.0 release walk (release guide condition 3). Base `acd1462e9`, 2026-12-28; the candidate is `01145549d` (2026-12-27), so the walk is after it.
Driven on the reporters' model (200k tokens, 64 calls, 15.6 m); judged here: three new rows, `UX-4160` (High), `UX-4161` (Medium), `UX-4162` (Low). 5 is
`UX-4009`'s design (a build type is a name of the project's own), 8 is `UX-95`'s (seed 12, finding 7), and 10 has no promise to hold it to.
Real builds: BuildStream 2.8.2 under bwrap, 4 cores.

```text
seed         13 (tools/jobserver, R8 engineering lead, Plane 2 absent, cold, current contract, CI host, population 1, reader = the DOM shim)
capture      A: `bga wrap` + `bga extract`, example 08's toolchain.bst, 1 element. B: `bga snapshot` on example 06, 11 runs of 11 elements, both planes: cold, incremental, lib-c.bst
             made 13 s slower, one build failed on purpose, two releases of three builds
answer key   lib-a..f are a chain that should fan out · codegen.bst and siblings are over-declared · core.bst is `notparallel` · planted: lib-c.bst +13 s
per plane    1 | "18 never-read build edges ... 26.6 s becomes 11.1 s" | match | yes | -
             2 | "core.bst asked its native build for -j1" | match | yes | -
             2 | "lib-c ... opened no file staged by 3 declared build dependencies" | match | yes | -
             compare | "lib-c.bst: +13.00s (3.00s -> 16.00s)" | match | yes | the gate passed the same pair: finding 1
page         A: 249 controls, one driven for each class, no error; the headline says that nothing can be named, which is so of one element. B: 925 controls, no error, queue wait and release shown
perfetto     not driven: no network; `bga timeline @last` exit 0, both planes
ran as told  doctor; snapshot and its list; release-trend (no type, unknown type, too few, 2 x 3 builds: "+13.0 s, lib-c"; from bundles the same table); analyze --reader; json-brief 30.6 KB
             against 181.6; Compute Cost; Queue Wait 152.1 s; @class with "passed over: 1 failed, 1 of another kind"; whatif and blast with a typo; prune without a limit; four `Next:` lines pasted
findings     (raw; verdicts are the judge's)
 1. `bga compare A B --band-from-class --fail-on-regression` · 30.29 s -> 41.60 s, band 24.10 .. 35.89 s, exit 0; the same members as --baseline-run exit 4 -> UX-4160
 2. a failed build under a gate exits 6; cli.md, Exit Codes, says 4 -> UX-4162
 3. `bga correlate` · "1.13 cores busy - it is waiting, not computing" of a shell loop with 12.2 CPU s -> UX-4161
 4. `bga timeline` on a run with no build.log names a folder that it refuses too -> UX-4162
 5. an anonymized bundle renames the build type, so `release-trend --type night` finds none in it
 6. `bga snapshot prune` calls the newest finished run "@last/@prev" -> UX-4162
 7. Key Findings · "After those edges, start with core.bst" with no edges above -> UX-4162
 8. every compare prints one id for both runs
 9. the page's decision panel prices nothing on A, where no fix is found; the terminal says "this run prices no fix"
10. `bga capture run --jobserver auto` prints nothing of the pool; its report has it
11. an error printed twice, "other 0 runs", and a `--load` line without its directory -> UX-4162
12. environmental: no zstd reader for the example's toolchain, no `sleep` in the sandbox
rows added   3 - UX-4160 (1), UX-4161 (3), UX-4162 (2, 4, 6, 7, 11)
friction     two rules for one band: the report draws it, and the gate beside it passes what is over it
```

## The part that moved after it, repeated 2026-12-28 on c60e67b69

`examples/ci/bga-pilot.sh`, `bga snapshot prune` (PR 589) and the class gate (`UX-4160`) changed after the walk. No new finding.

```text
kit          shared_machine.sh (round 343) with main 78f1ffd4a, real BuildStream 2.8.2, two jobs of one machine: two reviews that overlap each report their own build (+5.0 s, +0.0 s);
             two builds of one second are both kept (163728Z, 163728Z-01); recording impossible: exit 0, `unready`; four cancelled builds: exit 143, 0 programs left; 0 snapshots left
kept machine setup with acd1462e9, then with 78f1ffd4a: the second is the one installed
no install   setup that failed: every build ran, exit 0, `unready`
prune        the walk's store of 9 runs, --dry-run: --keep 1 keeps @last, @prev and one more, named as what the next build of its class, kind and host is judged by;
             --older-than 0 and --max-store 600K take that one too, and the budget takes it last
gate         finding 1's pair on the branch: exit 4; the same after the gate was narrowed to builds of the same elements
```
