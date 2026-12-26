# Parked ideas

Ideas that were proposed, judged on 2026-12-26 and not filed. The owner asked to keep them, so that they can be judged again (round 324).
None is a row and none is planned. When a line's condition comes true, file the row and delete the line. When it is judged and refused for good, delete it too.

## Build analysis

| idea | why not now | look again when |
|---|---|---|
| Finish the analysis in the background after the build returns | `UX-1437` and `UX-1438` already work on that time | they are closed and the tail is still felt |
| Say how long the report itself took to build | the same two rows | the same |
| Measure python3 and pkg-config updates for early cutoff | about 340 minutes of build for each arm, and it would hardly change the next step | early cutoff is to be switched on for a real project |
| Measure the arrival rate of builds instead of typing it | the settings that carry it exist and are hard to find | the role help has landed and it is still typed by hand |
| Allow more memory-heavy jobs as large elements finish | the model gains 1.33x against 1.23x without it | the memory reading on the owner's real build is in |

## Job pool

| idea | why not now | look again when |
|---|---|---|
| Slots for go, scons, waf and samurai, and a bazel client | the owner put them out of scope on 2026-12-23 | a project of ours builds with one of them |
| Change the slot size during a build | modelled, and not worth it | a real build shows memory left idle by a fixed slot |
| A standing group of builds with the pool off, to compare with | there is no pilot yet | the pilot runs |

## Reading and discovery

| idea | why not now | look again when |
|---|---|---|
| Measure whether the `AGENTS.md` block helps an agent | the question test of rounds 318 and 319 covers most of it | an agent misses a feature the block names |
| Item 5 of the discoverability proposal of 2026-12-25 | the owner did not choose it | the same |
| A first card for each role on the page | part of the role work of round 322 | that work has landed without it |
| A count beside each chapter in the rail; a shorter footer (round 115) | no reader has reported the problem | a walk finds one |

## Tests and tools

| idea | why not now | look again when |
|---|---|---|
| Type checks for the page's JavaScript, which `eslint` already lints; stricter Python types and rules; an accessibility scanner; a coverage floor for each package; a shared CI setup step | each adds upkeep, and no escaped defect was found that one would have caught | such a defect escapes |
| Check the dev pins against the Python floor; derive the styleguide's guard table; count a filing once in the retro; quote a refusal at its source | bookkeeping about bookkeeping | one of them reddens main |
| The "hundred short spinners" test failing once (2026-12-24), and a browser harness reading `result` of nothing once (2026-12-08) | one sighting each, not reproduced | a second sighting |
| A project path with a byte that is not UTF-8 | a simple capture in such a directory finished, with a stand-in for `bst` | a real build fails there |
| One shared `.tmp` name and a slow parent scan in the recc sidecar (round 208); a page probe that cannot read compressed blocks | no effect on a real run was shown | one is shown |

## The breakers' Low lines

The `- low ·` lines under `## Breaker Lows` in the round documents, 182 on this day, are parked by rule and stay where they are: a second sighting files a row
(`UX-2414`). `grep -h '^- low' docs/audits/round-*.md` lists them. `UX-3751` changes this: grouped by effect, and a group that repeats becomes a Medium or a High.
