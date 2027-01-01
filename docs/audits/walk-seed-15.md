# Walk, seed 15 - 0.12.0 release gate, 2027-01-01, commit 3292fb3d4

The 0.12.0 release walk (release guide condition 3). Base `3292fb3d4`, 2027-01-01, the main that the release is cut from but for this round's own rows.
Driven on the reporters' model (220k tokens, 74 calls, 22.5 m); judged here: `UX-4682` (High) and `UX-4683` (Medium), both fixed in this round, `UX-4684` to `UX-4686` (Medium).
Real builds: BuildStream 2.8.2 under bwrap, 4 cores, 5 to 40 s. The repository's own tests ran on the host during some of them (load 4 to 6.7), so the core figures carry that.

```text
seed         15 (viewer, R2 recipe author, hook only, cold, legacy fixtures read-only, this host, real Chrome)
capture      A: example 08, cold and then all cached. B: eight elements made for the walk, 16 snapshots, both planes, one stopped by Ctrl-C and two failed.
             C: a capture and a bundle by 0.11.0
answer key   slow.bst compiles one file at a time | the card and correlate: match | its own page: miss
             gen.bst is needed and never read     | the card and correlate: match | its own page and the first screen: miss
             lib.bst made slower by 9 s           | compare: match
page         27 control classes, one of each driven, no page error; 390 px, light and dark, back and forward; recipe pages, all builds, saved and served
perfetto     not driven: no network
ran as told  every figure of the page that has a command beside it is that command's: 17.4, 14.4, 5.0 and 25.0 s; the slider, the cache, every recipe, one dependency left out
             whatif refuses an unknown element, a share out of range, an edge the wrong way round and a run without Plane 2, each with a reason
upgrade      0.11.0's run and bundle: analyze, view, compare, correlate, whatif, and as history of a comparison: no error
findings     (raw; verdicts are the judge's)
 1. a build with an empty cache, stopped: "2 already cached", "33.3% cache hit ratio" -> UX-4683
 2. "more work than they could run for 100.0%" and "a core stood idle with work to do for 35.2%" of one build -> UX-4684
 3. a recipe's page lacks what its card says is wrong -> UX-4685
 4. +1.6% between two builds of one commit: REGRESSED. The fixed 1% is documented, and a band by history is offered: no row
 5. a 0.11.0 capture opens with the analysis it was kept with, "5 elements" on the path where a new one says 2, and nothing says so -> see below
 6. a recipe's page compares with 25.0 s at rest and with 22.4 s once a slider moves -> UX-4685
 7. a failed and a stopped build: "zero execution was measured on the critical path ... could not run", with 21.3 and 10.4 s of it -> UX-4682
 8. a cached element stands on the path at no time: it is a need of the one that was built, and adds nothing: no row
 9 to 13. eight words and looks -> UX-4686
rows added   5 - UX-4682 (7), UX-4683 (1), UX-4684 (2), UX-4685 (3, 6), UX-4686 (9 to 13)
friction     the example's sandbox has no `sleep`, `cp` or `mkdir`
```

## The part that moved after it, repeated 2027-01-01

`UX-4682` and `UX-4683` move what is said of a build that did not finish. The four such builds of B, analysed again: the path's time is execution in all four, and the stopped one has 4 built and none cached.
The finished builds of B and 45 captures of real projects keep their attribution.

Finding 5 waited for the new version number. At 0.12.0 the page of the 0.11.0 capture says "analysed at capture by bga 0.11.0; this is bga 0.12.0, whose analysis may differ — re-run with bga view RUN --reanalyse".
