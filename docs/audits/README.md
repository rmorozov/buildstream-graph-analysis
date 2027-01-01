# Audits

What was found, and when. Append-only by nature: each round is a
timestamped record, not a statement of current state.
The round register, `tools/dev_round_register.py`, derives which rounds happened
and when, with each one's title and link; CI publishes it to the
[`records` branch](https://github.com/rmorozov/buildstream-graph-analysis/blob/records/docs/audits/round-register.md).
This page's round list is frozen at round 236 (`UX-2413`); later rounds are in the register.

These are not rounds. They stand outside the sequence and are appended
to instead of superseded:

| document | what it records |
|---|---|
| [`architecture-review.md`](architecture-review.md) | every architecture and documentation review the `UX-241` cadence has called; its log table runs newest last, its sections do not (reviews 1-20 roughly in order, then 36 down to 21) — **append-only**, so a superseded finding stays where it was written and the review after it says so |
| [`spec-compliance-review.md`](spec-compliance-review.md) | the original review of the tool against its specification, before the round sequence began |
| [`walk-seed-1.md`](walk-seed-1.md) | `UX-685`'s first seeded walk — 1 element, Plane 2 absent, real Chrome; the seed names it and reruns it |
| [`walk-seed-2.md`](walk-seed-2.md) | `UX-685`'s second seeded walk — the empty-population class, hook-only Plane 2, the static export |
| [`walk-seed-3.md`](walk-seed-3.md) | `UX-685`'s third seeded walk — the process storm, spine on, cold then incremental, real Chrome |
| [`walk-seed-4.md`](walk-seed-4.md) | the 0.5.0 release walk at `74aa14f2` — `macro_micro` standing in for a capture, real Chrome; `UX-1135` filed from it |
| [`walk-seed-5.md`](walk-seed-5.md) | the 0.6.0 release walk at `3e3657a7` — `macro_micro` standing in for a capture, real Chrome; `UX-1341`, `UX-1342` filed from it |
| [`walk-seed-6.md`](walk-seed-6.md) | the 0.6.1 release walk at `ffcb221f` — `same_build_twice_incremental` standing in for a capture, the export read as bytes; `UX-1376`, `UX-1377` filed from it |
| [`walk-seed-7.md`](walk-seed-7.md) | the 0.6.3 release walk at `81f3512d` — `macro_micro` with its Plane 2 report standing in for a capture, the export read as bytes; `UX-1389`, `UX-1390` filed from it |
| [`walk-seed-8.md`](walk-seed-8.md) | the 0.7.0 release walk at `74211953` — the incremental fixture pair standing in for a capture, the export driven in headless Chrome, `bga jobserver doctor` read as a stranger; `UX-1998`..`UX-2001` filed from it |
| [`walk-seed-9.md`](walk-seed-9.md) | the 0.7.1 release walk at `17ddc049` — the incremental fixture pair again, the census without a control drive; no new filing, `UX-1998` and `UX-1999` still read |
| [`walk-seed-10.md`](walk-seed-10.md) | the 0.7.2 release walk at `78f1d598` — `same_build_twice_cold` and `nested_junctions` standing in for a capture, one control per class driven in headless Chrome; `UX-2193` filed from it |
| [`walk-seed-11.md`](walk-seed-11.md) | the 0.8.0 release walk at `bb15f7c8` — `--bst-patch`'s launcher on pip BuildStream 2.8.2 and 2.5.0 venvs, no patched build (no bwrap); `UX-2199`..`UX-2201` filed from it |
| [`walk-seed-12.md`](walk-seed-12.md) | the 0.9.0 release walk at `0e8e0747d` — real builds of example 06 under BuildStream 2.8.1, both planes, `bga reuse` twice; `UX-3721`..`UX-3724` filed from it |
| [`walk-seed-13.md`](walk-seed-13.md) | the 0.10.0 release walk at `acd1462e9` — real builds of example 06 under BuildStream 2.8.2, both planes, eleven runs in one store; `UX-4160`..`UX-4162` filed from it |
| [`walk-seed-14.md`](walk-seed-14.md) | the 0.11.0 release walk at `9f097c90c` — the gate by CPU time and the pilot kit on about 60 real builds under BuildStream 2.8.2, 0.10.0's captures read; `UX-4341`..`UX-4344` filed from it |
| [`walk-seed-15.md`](walk-seed-15.md) | the 0.12.0 release walk at `3292fb3d4` — the new pages of `bga view` read by a recipe's author on 18 real builds under BuildStream 2.8.2, 0.11.0's captures read; `UX-4682`..`UX-4686` filed from it |
| [`agent-runs.md`](agent-runs.md) | what each subagent run cost — tokens, tool calls, wall clock — and its own friction line, one row per run, so a model and a report shape are chosen from numbers (`UX-666`); frozen at round 236, later rows are `runs/round-N.md`, one per round (`UX-2413`) |
| [mutation.md](https://github.com/rmorozov/buildstream-graph-analysis/blob/records/docs/audits/mutation.md) | the weekly mutation run's survivors — a mutant the touched modules' own guards did not kill, one dated section per run. A survivor is a filing, not a failure (`UX-703`); gitignored since `UX-997` T2 — `tools/dev_records.py fetch` writes it locally, `refs/heads/records` carries it |
| [round-register.md](https://github.com/rmorozov/buildstream-graph-analysis/blob/records/docs/audits/round-register.md) | which rounds happened and when, derived from the committed union — every round document, the ledger's round column and every round a task file names, never `git log` — dated by the document's own dateline, titled by its H1 and linked; not committed, `dev_round_register.py --write` derives it locally and CI publishes it to `records` (`UX-744`, `UX-782`, `UX-926`, `UX-2413`) |
| [`directions-arguments.md`](directions-arguments.md) | the full argument behind each direction, as `design/directions.md` carried it until 2026-12-24, when that page was cut to its decisions (`UX-3340`) |
| [`directions-history.md`](directions-history.md) | the round, status and verification chapters `design/directions.md` carried between its Directions, and the round-history table, frozen at round 236 — the round register carries every later round (`UX-1293`, `UX-2413`) |
| [`retro-2026-09-28.md`](retro-2026-09-28.md) | the first weekly retro (`UX-999`) — the week's findings by class, main's CI history, three `optimization` proposals |
| [`retro-2026-10-05.md`](retro-2026-10-05.md) | the second weekly retro — the ledger by class, main's 3.9 cell red since 2026-09-29 on a dev pin above the floor, three `optimization` proposals |
| [`retro-2026-10-12.md`](retro-2026-10-12.md) | the third weekly retro — a quiet ledger, the browser-share guard adopted up 9.2 points in two days, last week's proposals unfiled |
| [`retro-2026-10-26.md`](retro-2026-10-26.md) | the fourth weekly retro, over two weeks — main green, three of three dependabot pip bumps waiting on a hand lock commit, six proposals unfiled |
| [`retro-2026-11-02.md`](retro-2026-11-02.md) | the fifth weekly retro — round 175 closed ten rows with no verifier run, worktree shell refusals in 4 of 6 runs, `PAGE_BUDGET_B` raised 8 times in a month |
| [`retro-2026-11-09.md`](retro-2026-11-09.md) | the sixth weekly retro — the tool's 0 misses 7 closed rows' header `Guard:`, the red ledger has never recorded a catch, and where each of the twelve proposals went |
| [`retro-2026-11-30.md`](retro-2026-11-30.md) | the seventh weekly retro — main red on round 176's squash merge (dateline guard), one nix fetch with no retry, round 176's close asked no retro proposal |
| [`retro-2026-12-07.md`](retro-2026-12-07.md) | the eighth weekly retro — 32 rounds in a week, 14 of 36 main runs red: 5 squash merges and 9 timing guards on cells pull requests skip; 39% of runs unpriced |
| [`retro-2026-12-14.md`](retro-2026-12-14.md) | the ninth weekly retro — main red now on 3.11: `os.unshare` is 3.12+ and pull requests run 3.12 alone; the nix fetch still has no retry; a closed timing row reds again |
| [`retro-2026-12-21.md`](retro-2026-12-21.md) | the tenth weekly retro — 5 of 18 main runs red; the newest is a `lab_root` cell reaching the push-only small-tier step, its skip read from `os.access`; the floor-Python gap closed by `UX-2410` |
| [`retro-2026-12-28.md`](retro-2026-12-28.md) | the eleventh weekly retro — 101 rounds and 549 closes in a week; 26 red and 34 cancelled of 119 main runs; 15 reds on trees their pull request tested green; every open proposal answered |

The rounds themselves:

[`round-2.md`](round-2.md) ·
[3](round-3.md) ·
[4](round-4.md) ·
[5](round-5.md) ·
[6](round-6.md) ·
[7](round-7.md) ·
[8](round-8.md) ·
[9](round-9.md) ·
[10](round-10.md) ·
[11](round-11.md) ·
[12](round-12.md) ·
[13](round-13.md) ·
[14](round-14.md) ·
[15](round-15.md) ·
[16](round-16.md) ·
[17](round-17.md) ·
[18](round-18.md) ·
[19](round-19.md) ·
[20](round-20.md) ·
[21](round-21.md) ·
[22](round-22.md) ·
[23](round-23.md) ·
[24](round-24.md) ·
[27](round-27.md) ·
[40](round-40.md) ·
[41](round-41.md) ·
[43](round-43.md) ·
[44](round-44.md) ·
[45](round-45.md) ·
[46](round-46.md) ·
[63](round-63.md) ·
[64](round-64.md) ·
[74](round-74.md) ·
[75](round-75.md) ·
[76](round-76.md) ·
[77](round-77.md) ·
[78](round-78.md) ·
[79](round-79.md) ·
[80](round-80.md) ·
[81](round-81.md) ·
[82](round-82.md) ·
[83](round-83.md) ·
[84](round-84.md) ·
[85](round-85.md) ·
[86](round-86.md) ·
[87](round-87.md) ·
[88](round-88.md) ·
[89](round-89.md) ·
[90](round-90.md) ·
[91](round-91.md) ·
[92](round-92.md) ·
[93](round-93.md) ·
[94](round-94.md) ·
[95](round-95.md) ·
[99](round-99.md) ·
[100](round-100.md) ·
[101](round-101.md) ·
[102](round-102.md) ·
[103](round-103.md) ·
[104](round-104.md) ·
[105](round-105.md) ·
[106](round-106.md) ·
[107](round-107.md) ·
[108](round-108.md) ·
[109](round-109.md) ·
[110](round-110.md) ·
[111](round-111.md) ·
[112](round-112.md) ·
[113](round-113.md) ·
[114](round-114.md) ·
[115](round-115.md) ·
[116](round-116.md) ·
[117](round-117.md) ·
[118](round-118.md) ·
[119](round-119.md) ·
[120](round-120.md) ·
[121](round-121.md) ·
[122](round-122.md) ·
[123](round-123.md) ·
[124](round-124.md) ·
[125](round-125.md) ·
[126](round-126.md) ·
[127](round-127.md) ·
[128](round-128.md) ·
[129](round-129.md) ·
[130](round-130.md) ·
[131](round-131.md) ·
[134](round-134.md) ·
[135](round-135.md) ·
[136](round-136.md) ·
[137](round-137.md) ·
[138](round-138.md) ·
[139](round-139.md) ·
[140](round-140.md) ·
[141](round-141.md) ·
[142](round-142.md) ·
[143](round-143.md) ·
[144](round-144.md) ·
[145](round-145.md) ·
[146](round-146.md) ·
[147](round-147.md) ·
[148](round-148.md) ·
[149](round-149.md) ·
[150](round-150.md) ·
[151](round-151.md) ·
[152](round-152.md) ·
[153](round-153.md) ·
[154](round-154.md) ·
[155](round-155.md) ·
[156](round-156.md) ·
[157](round-157.md) ·
[158](round-158.md) ·
[159](round-159.md) ·
[160](round-160.md) ·
[161](round-161.md) ·
[163](round-163.md) ·
[165](round-165.md) ·
[166](round-166.md) ·
[168](round-168.md) ·
[169](round-169.md) ·
[170](round-170.md) ·
[171](round-171.md) ·
[173](round-173.md) ·
[175](round-175.md) ·
[176](round-176.md) ·
[177](round-177.md) ·
[178](round-178.md) ·
[179](round-179.md) ·
[180](round-180.md) ·
[181](round-181.md) ·
[182](round-182.md) ·
[183](round-183.md) ·
[184](round-184.md) ·
[185](round-185.md) ·
[186](round-186.md) ·
[187](round-187.md) ·
[188](round-188.md) ·
[189](round-189.md) ·
[190](round-190.md) ·
[191](round-191.md) ·
[192](round-192.md) ·
[193](round-193.md) ·
[194](round-194.md) ·
[195](round-195.md) ·
[196](round-196.md) ·
[197](round-197.md) ·
[198](round-198.md) · [199](round-199.md) · [200](round-200.md) · [201](round-201.md) · [202](round-202.md) · [203](round-203.md) · [204](round-204.md) · [205](round-205.md) · [206](round-206.md) · [207](round-207.md) · [208](round-208.md) · [209](round-209.md) · [210](round-210.md) · [211](round-211.md) · [212](round-212.md) · [213](round-213.md) · [214](round-214.md) · [215](round-215.md) · [216](round-216.md) · [217](round-217.md) · [218](round-218.md) · [219](round-219.md) · [220](round-220.md) · [221](round-221.md) · [222](round-222.md) · [223](round-223.md) · [224](round-224.md) · [225](round-225.md) · [229](round-229.md) · [228](round-228.md) · [226](round-226.md) · [231](round-231.md) · [232](round-232.md) · [230](round-230.md) · [233](round-233.md) · [235](round-235.md) · [236](round-236.md) ·
[the guard census of round 64](guard-census-round-64.md)

## Case studies

Records of real sessions, kept verbatim. They are evidence, not
instructions — their commands are the ones those rounds ran, not the
ones to run today (`UX-139`).

| document | what it records |
|---|---|
| [`case-study-06-macro-micro.md`](case-study-06-macro-micro.md) | the macro-then-micro cycle, **including where the tool did not guide the user** |
| [`optimization-walkthrough-04.md`](optimization-walkthrough-04.md) | the retired `sleep N` proxy walkthrough, kept for provenance |
| [`planted-defect-walk-round-72.md`](planted-defect-walk-round-72.md) | three defects **chosen first**, generated into real projects, and how far the front door gets each reader towards the planted answer (`UX-468`) |
| [`perf-snapshot-view-2026-09-28.md`](perf-snapshot-view-2026-09-28.md) | bga's **own** cost after the build and before the page: the tail's four analyzer runs, a quadratic closure, silent phases, measured at 74, 1,202 and 5,002 elements (`UX-1072`..`UX-1081`) |
| [`quality-gates-2026-09-29.md`](quality-gates-2026-09-29.md) | the gates themselves: CI's 56-minute PR path and where it goes, the push gate's markdown scan, what the suite guards and what no check covers (`UX-1108`..`UX-1122`) |
| [`perf-analyze-profile-2026-09-28.md`](perf-analyze-profile-2026-09-28.md) | `bga analyze` after round 150, per stage: graph-only 4.00 s against Plane 1 7.06 s at 5,002 elements; the blast radius decode is 332 of 469 MB (`UX-1106`) |
| [`perf-snapshot-tail-2026-11-29.md`](perf-snapshot-tail-2026-11-29.md) | the tail at three times freedesktop-sdk: the Plane 2 report is 74% at 1M processes and linear in them; gzip moved beside it (`UX-1430`..`UX-1434`) |
