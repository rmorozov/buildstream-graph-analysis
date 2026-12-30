# Walk, seed 14 - 0.11.0 release gate, 2026-12-30, commit 9f097c90c

The 0.11.0 release walk (release guide condition 3). Base `9f097c90c`, 2026-12-30; the candidate is `c073fae35` (2026-12-29), so the walk is after it.
Driven on the reporters' model (183k tokens, 57 calls, 22.0 m); judged here: `UX-4341` (High, fixed in this round), `UX-4342` and `UX-4344` (Medium), `UX-4343` (Low).
Real builds: BuildStream 2.8.2 under bwrap, 4 cores, all of them of 5 to 30 s.

```text
seed         14 (bga, R4 CI gatekeeper, spine on, incremental, current contract, this host, population 0, reader = headless Chrome in place of the DOM shim)
capture      A: example 08 twice, 3 elements, 2,003 processes, both planes; the second all cached, 0 processes. B: six parallel elements that burn CPU and sleep, 20 builds in one store.
             C: the pilot kit on the same, 25 builds. D: a static C and a static Go program. E: 11 captures by 0.10.0
answer key   storm.bst is the chain and a serial loop of 2,000 `cat` · the second build builds nothing · planted in B and C: more CPU, a longer sleep, fewer elements
per plane    1 | "storm.bst is the first thing to fix, worth 2.6 s" | match | yes | -
             2 | "88.5% of its measured CPU is one binary, `cat` (2,000 processes)" | match | yes | -
             2 | "0.65 cores busy — it is waiting, not computing" of a sequential fork loop | partial | - | the daemon's time is not said there
page         385 controls in 30 classes, and 185 in 25 on the cached build; one of each driven, no page error
perfetto     not driven: no network
ran as told  a normal build exit 0; more CPU exit 4, "c.bst x3.43"; no history exit 8; 1 to 9 earlier builds "10 are needed"; no CPU times "judged by the clock, for 0 earlier builds have ...";
             other elements: efficiency NOT APPLIED, exit 0; correlate: "computes serially" of a busy core, "waiting" of a sleeper; missed CPU 3.44 of 3.44 s (static C), 9.56 of 9.57 s (Go),
             under 1% with the spine; pilot-results: every count right, two copies of a folder counted once, a wrong folder exit 2
upgrade      0.10.0's runs and bundle: analyze, correlate, view, compare; 11 of them as history: more CPU exit 4, from the store and from bundles
findings     (raw; verdicts are the judge's)
 1. x1.84 of the CPU time, headline REGRESSED, exit 0: "the baseline run's confidence is below the 'high' band"; the baseline was a build of 4.7 s -> UX-4341
 2. an element that only sleeps, all elements built: exit 4 by the total, or 5; the same comment says "That fails no gate" -> UX-4343
 3. the kit, nothing slowed, builds of 8 s: two of 17 red (occupancy -10.0pp; +0.9 s), and "can enforce yes" -> UX-4342
 4. "the duration verdict is withheld rather than issued" beside a wall-clock FAIL -> UX-4343
 5. more CPU under both gates: exit 5, stderr names the efficiency gate alone -> UX-4343
 6. the kit: "judged against the elements" of a build that the total failed -> UX-4343
 7. "No Plane 2 capture for the candidate run" of a run judged by its Plane 2 CPU times -> UX-4343
 8. an all-cached build with the spine on: "a capture taken without it", "predates CPU accounting" -> UX-4343
 9. no spine, a static program: "opened no file staged by" the dependency that stages it -> UX-4344
10. the first kept build writes no comment, where pilot.md promises NOT JUDGED -> UX-4343
11. the kit's log prints a `--load` line for a path that is gone after the step -> UX-4343
12. "judged against the none", "1 task are reported SHORTER" -> UX-4343; `host memory` 0.0 GiB, and one id for both runs: seed 13's 8, no promise to hold it to
rows added   4 - UX-4341 (1), UX-4342 (3), UX-4343 (2, 4 to 8, 10 to 12), UX-4344 (9)
friction     whether a gate ran at all depends on a line about confidence that one has to find in the table
```

## The part that moved after it, repeated 2026-12-30

`UX-4341` moves the element gate. The pair of finding 1 exits `4` and names `d.bst`; every other pair of B keeps its exit code; the 97 judged builds of rounds 344, 348 and 352 keep their verdicts.
