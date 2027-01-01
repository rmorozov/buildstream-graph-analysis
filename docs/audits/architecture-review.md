# Architecture and documentation review

A round type, and its log. Feature audits happen here on a cadence —
twenty-eight rounds of them when `UX-241` was filed on 2026-08-23, and
[`directions-history.md`](directions-history.md)'s round table (in
`directions.md` until `UX-1293`) has carried every round since — and documentation review did not, which is
why one drifted a whole axis and the other did not (`UX-241`).

## What a review is

| | |
|---|---|
| **input** | everything that landed since the last row in the log below |
| **output** | filings, in `docs/backlog/scenarios/` — and this document's next row |
| **produces no code** | a review that fixes what it finds is a fix session wearing a review's name, and stops being able to see the next thing |
| **done when** | every item on the checklist has been answered with a measurement or a filing |

The stream table in
[`../contributing/fixing-guide.md`](../contributing/fixing-guide.md)
§6a carries it beside the other six.

## The checklist

Per architecture chapter, per guide:

1. **Does the code still do what it says?** Not "is it plausible" —
   open the module the chapter names and check the mechanism.
2. **Does every published contract have a home?**
   `test_the_documents_keep_up_with_the_contracts.py` guards the
   mechanical half (`UX-233`); the review asks whether the *prose*
   around each one is still true.
3. **Is any figure invalidated?** `git grep` the number. A figure a
   later round moved and an earlier document still quotes is the defect
   `UX-132` named.
4. **What shipped since the last review that no document names?** The
   inventories are `bga --help`, `schemas.names()`, and the closed rows
   added since the last log entry.
5. **Does each document's own "last updated" claim match reality?**
   `git log -1 --date=short -- <file>` against what the file says.

The spec's Part text is out of scope: it is ground truth, and a review
that finds it wrong files against it rather than editing it.

## The cadence, and why it is measured in closed rows

The trigger is a number, not a memory:
`tests/unit/test_the_review_has_a_cadence.py` reddens when more than
**25 scenarios** have closed since the last row below.

Closed rows rather than commits, because a commit is not a unit of
change here — one round is anywhere from one to nine of them — and
because the count is in the tree, so the guard needs no git and gives
the same answer on every machine. 25 is chosen against the drift that
was actually missed: the viewer axis ran from `UX-193` to `UX-226`, 34
closed rows, with nothing in the process to notice. A bound below that
would have caught it; a bound at it would only just have.

## The log

<!-- UX-332: the commit column is gone. It cited the branch commit each
     review ran against, and this repository merges pull requests - so a
     hash that names a branch tip is only as durable as the branch.
     Measured on the four rows it carried: three of the four are **not
     reachable from `origin/main`**, so a reader with an ordinary clone
     cannot resolve them, and the one that is (`b17d741`) is reachable
     by luck of which pull request kept its commits rather than by
     anything the column guaranteed.

     "Closed rows at review" is the merge-stable identity and was
     already here: a count in the tree, what the cadence guard measures
     distance in, and immune to any merge strategy. -->

| review | date | closed rows at review | findings |
|---|---|---|---|
| 1 | 2026-08-23 | 237 | `UX-245`, `UX-246`, `UX-247` |
| 2 | 2026-08-24 | 263 | `UX-273`, `UX-274` |
| 3 | 2026-08-25 | 290 | `UX-294`, `UX-295` |
| 4 | 2026-08-26 | 318 | `UX-322`, `UX-323` |
| 5 | 2026-08-28 | 346 | `UX-352`, `UX-353` |
| 6 | 2026-08-29 | 379 | `UX-386`, `UX-387` |
| 7 | 2026-08-29 | 406 | `UX-416`, `UX-417` |
| 8 | 2026-08-30 | 432 | `UX-446`, `UX-447` |
| 9 | 2026-09-01 | 458 | `UX-471`, `UX-472` |
| 10 | 2026-09-01 | 484 | `UX-492`, `UX-493` |
| 11 | 2026-09-02 | 510 | `UX-516`, `UX-517` |
| 12 | 2026-09-02 | 537 | `UX-548`, `UX-549`, `UX-550`, `UX-551`, `UX-552` |
| 13 | 2026-09-03 | 560 | `UX-563`..`UX-586` — every document group read against the tree; [`round-82.md`](round-82.md) |
| 14 | 2026-09-03 | 587 | four filings — the registry row `UX-565` falsified, two hard gates no document names, a Python floor in no prose, and a verification-log clause read against the entry below it; [`round-83.md`](round-83.md) |
| 15 | 2026-09-04 | 617 | six filings — closing a row writes `🟢 Done Open` in 17 files with `--check` clean, five published keys no document names, `compare/v2`'s required set grown under an unchanged id, two undocumented env-var input surfaces, `bga/report/rate.py` outside the map guard's population, and the `4s` touching figure the round beside it disproved; [`round-84.md`](round-84.md) |
| 16 | 2026-09-04 | 645 | six filings, three of them a green guard reading the wrong population *shape* — the spec's Part 32 block two ids behind and read by nothing, the currency guard comparing dates on a day that held nine substantive commits, `analyze/v6`'s three new keys one nesting level below the key population — plus a dated log record a guard made every `analyze` bump rewrite, `format.js` still saying nine hints of nineteen, and a red gate on the base; two restorations; [`round-87.md`](round-87.md) |
| 17 | 2026-09-05 | 671 | three filings, all the same shape the last four reviews found — a sentence no guard reads: the `review` skill named by neither `CLAUDE.md` nor the checklist the cadence guard sends a stopped session to, the orchestrator's 73 % share carried bare in `CLAUDE.md` and measuring 46.9 % today, and *fifteen viewer modules* in an undated passage against 22 on disk; two claims checked and found sound (the `479` touching spread, `fifteen live contracts`) |
| 18 | 2026-09-06 | 698 | three filings, and for the fifth review running the shape is a sentence no guard reads — three counted figures each derivable from a population already in the tree (`UX-734`: *Twenty hints* beside a table held equal to the schemas in both directions, *the twenty-four rows* against 26, *Parts 0-40* against 45), the attachment guide's **82 KiB** measured on a capture that is not in the tree and cannot be reproduced (`UX-735`; the one export this repository can measure is 488 KiB), and a third hand-maintained copy of a fact `UX-131` guarded twice — 75 status rows in `architecture.md` outside the guard's population, one of them drifted (`UX-736`); four document groups read in parallel, every finding re-run by the session before filing |
| 19 | 2026-09-07 | 724 | four filings, and the shape moved one step on: not a sentence no guard reads but a sentence **inside** a guarded document and **outside** its guard's population — a range checked at its endpoints, a verification log that credits a commit and never re-derives a figure, a freshness guard that only reads a fence starting `$ bga ` (`UX-748`). Plus a documented example that crashes the tool (`UX-747`), four workflows on no map with the map's own guard unable to see them (`UX-746`), and nine citations formatted as paths that do not resolve (`UX-749`) |
| 20 | 2026-09-07 | 750 | five filings, and the shape is one the log has not carried before: **a record that says a thing happened, checked against the tree that would show it.** `UX-777` — `UX-650` found the page-built sections were thirteen, fixed the code, and left both sentences saying nine. `UX-778` — `UX-584` derived the enforced-rule count and the derivation reads one of the two documents that state it. `UX-780` — the §6 map cites `UX-698/UX-699` for a workflow that runs `UX-699` alone, `UX-698` being 🔴. `UX-779` — the README's `21s`/`5m11s` predate `UX-551`, which established that a wall clock is a property of the machine. And the review caught the session that commissioned it: **round 107's document listed `UX-764` under *What closed* while both its markers correctly read 🔴** — the two-marker guard was green because the markers agree with each other, and nothing reads the round document against them |
| 21 | 2026-09-08 | 780 | two filings, both the shape review 20 named — a record no guard reads, beside the tree that shows it. `UX-798` — `directions.md`'s round-109 row says *fourteen closed, ten filed*; the round document's own list closes 13 (`UX-789` is filed and open in that same section) and `Found by: round 109` finds 11. `UX-799` — the §6 map's `dev_baseline.py` row names the finding baseline and not the pyright mode `UX-697` gave it. Sound: `CLAUDE.md`'s advisory reproduces from `dev_process_bands.py --runs 58`; round 109's *What closed* list is 🟢 in both markers for all 13; `dev_touching.py --size` prints the figure both guides carry |
| 22 | 2026-09-12 | 808 | two filings, both review 20's shape one turn further: a record a guard *does* read, with the guard's population narrower or self-cancelling. `UX-813` — round 111's history row derives *sixteen closed* from a bullet walk that counts `UX-695` twice (a trailing bullet with no em dash) and never sees `UX-806` (closed, listed under *In progress*); an over-count and an omission cancel to the row's number. `UX-814` — §6's `dev_commit_bodies.py` row names `UX-696` and not the App-author skip `UX-811` shipped. The area pages, the contract counts, the advisory, the capture flags and every round's closed ids reproduce |
| 23 | 2026-09-13 | 834 | three filings, two of them review 22's shape one turn further — a guard whose presence-check is satisfied by the sentence stating a delta, not the table it should hold equal to it: `UX-838` — `UX-829`'s `fan_in[uid].direct` ships in round 116 with no document naming it and no guard able to, because `additionalProperties`-shaped rows are invisible to both of `_row_keys`'s two cases; `UX-840` — §3e's two reference tables sit one to three deltas behind `UX-830`'s own guarded bound, and `test_the_style_guide_states_every_budget` is green throughout because the missing number is present anyway, inside the narrative paragraph beside the stale table. `UX-839` — the shape review 20 named: a bare figure with no guard at all, the README's clone-size claim flagged undated by reviews 21 and 22 and now measured roughly 2x-9x what it states |
| 24 | 2026-09-15 | 862 | one finding in two facets, both `UX-858`'s own gap - `cli.md`'s jobserver flag list has no line for `--jobserver-seed N`, and `run_instance.jobserver`'s documented four keys are five in the schema hint (`seed` missing), invisible to the coverage guard because `run_instance` is typed as a bare `object` in the published schema: `UX-866`; the context map's `UX-846 (open)` label two rounds after the row closed: `UX-867`; and `UX-863`'s merged-edge selector fix that reddens no guard, named by its verifier: `UX-868` |
| 25 | 2026-09-20 | 889 | one filing, and the shape is reviews 23 and 24's third turn: `UX-909` - round 132's five `lb_cpu_*` keys shipped under `floors` and no clause could go red, because `_consumer_surface()` walks top-level properties and rows and never a top-level object's own scalars (302 such keys, `certified_headroom` among them); `analyze/v6` stays at 62 properties across the round, which is why the count check sees nothing. The same row notes that `_named_in_the_documents()` excludes paths and not arguments, so a `**Status:** proposed` design document counts as a documented home - latent, 0 surface keys rest on one today. Three document gaps in the round's own uncommitted diff were closed in the round rather than filed, none having reached `main`: the §6 floors row, `architecture.md`'s floors line and `cli.md`'s missing `lb_cpu_*` section. Sound: the contract counts, the 309-key sentence, the viewer file count, the §6 tree's paths and `macro_micro`'s pasted capacity block all reproduce |
| 26 | 2026-09-23 | 914 | five filings, and three of them are one shape: **a check that moved, and a document that described the old one.** `UX-910` replaced `11-serial-giant`'s `auto < off` step with a width check and its README still argues for the step: `UX-978`. `UX-925` emptied the stager's toolchain array and four sentences still install or copy a host toolchain: `UX-975`. `UX-744` renamed a guard class and §7a still sends a closing session to the old name, because the link guard resolves a citation's path and not what follows `::`: `UX-979`. Plus two figures: `cli.md`'s coverage section states the surface twice, the guard reads the bold one and `UX-899` moved only that one (563 against 562 fourteen lines down): `UX-977`; and the README's *37-path closure* is 35 paths by `nix_closure --plan`, the 37 being the staged tree with the two `make` pins: `UX-976`. Sound: the contract counts, the §6 map's nine new modules, the touching spread, the spec line figures, `ci-comment.md`'s 33 % and the exit codes `--help` prints |
| 27 | 2026-09-23 | 945 | one bookkeeping line filed, no task file — a skill's citation names the wrong section and the wrong document: `retro/SKILL.md:7` quotes "a drift you notice is a line" as fixing-guide.md §2, and the phrase is rules.md's row, with fixing-guide's own rule at §2.5 (the guard that reads a skill checks only that the guide's filename appears in it, not the section it names). Sound: `_consumer_surface()` still 563 and undoubled in `cli.md`, the contract counts, the §6 map's new tool and record rows all resolve, `dev_process_bands.py --runs` reproduces `CLAUDE.md`'s 73-of-160/318k-228k line exactly, `dev_bst_examples_spread.py` reproduces `ci.yml`'s pasted 26-run clock, `dev_records.py fetch`'s `records` branch carries `docs/audits/mutation.md` at the link `docs/README.md` now points to, and every push-gate/CI-matrix sentence in `CLAUDE.md`, `rules.md`, `verify` and `decompose` matches `Makefile`'s `push-check` target and `ci.yml`'s matrix condition; the §6 map's `(open)` labels on `UX-997`/`998`/`999`/`1000` are known and being fixed in this round's own close |
| 28 | 2026-09-27 | 982 | two bookkeeping lines filed, no task file, and five plain mismatches fixed in place - all review 20's shape, a record no guard reads beside the tree that shows it: the `UX-1018` guard commit `round-142.md` and `agent-runs.md` cite is not reachable from `HEAD`, a rebase having landed it under another hash; `directions.md`'s round-142 row says *no verifier ran* against the round document's seven; `architecture.md`'s `format.js` row says *nine* `bga:` keys against 18, the copy `UX-654` did not reach; §6 credits `pairs.js`'s split to `UX-268`, not `UX-1028`; the styleguide's rule index says §3j's guard is not filed while its §7 names it. Sound: the contract counts, `_consumer_surface()` 580, 23 viewer modules, 21 hints, the §3e budgets, round 142's counts and spread |
| 29 | 2026-09-28 | 1009 | two mismatches fixed in place, no task file - both shipped-but-undocumented (checklist item 4) on the anonymized-bundle rows this round closed (`UX-1060`..`UX-1071`): `cli.md`'s bundle section documented `--export`/`--load`/`--no-plane2` and said nothing of `--resolve --key-fingerprint FP` (`UX-1064`, merged the same day), and never named `bundle-manifest/v1` where the manifest it already describes is introduced - both one paragraph, added beside the existing bundle prose. Two named gaps, left open. `test_the_verification_log_is_true.py::test_nothing_landed_after_the_commit_the_entry_credits` (item 5's own guard) has been silently **skipped**, not green, since the entry it checks was written: `closing_commit()`'s regex requires the credited id to be the only one in the closing commit's subject (`^(?:\w+\()?UX-NNN\)?:`), and `UX-898` closed jointly, subject "UX-898, UX-903: the declaration flags live in the shared producer module" - no subject matches alone, `_closing_commit` returns `None`, and the clause that would catch a stale entry never runs (`pytest -rs`: 1 skipped, `NO_HISTORY`). In the window this left unchecked, `UX-1064` (2026-09-28) rewrote the very bundle row the `after UX-898` entry was written to describe, and nothing said so. Second: `docs/design/anonymized-bundle.md`'s section 1 says `run_store.CAPTURE_LAYOUT` is "13 rows under one snapshot"; the bundle's own filter (`bundle._layout_relative()`) gives **14**, both on this tree and against the base the document names itself as read against - miscounted at the moment it was written, not drifted since. Both are left as filings: the first needs a guard change (widen the regex, or require every closing id to resolve on its own), the second edits an owner-decided document (`**Status:** decided`) rather than a guide. Sound: the CLI table's "remaining eleven" aliases (32 total - 13 subcommands, 19 `tools/` aliases, 8 individually described) reproduces exactly; every other live contract already named a guide; the styleguide's §3l row's three guards all cite §3l in their own docstrings; `dev_process_bands.py --runs 200` reproduces `CLAUDE.md`'s 318k/246k, 82-of-200 line exactly; 23 viewer modules, all named in `architecture.md` |
| 30 | 2026-09-29 | 1039 | five bookkeeping lines filed, no task file, nothing fixed - rounds 147-150 (29 closed), and the shape is review 22's: **a guard that reads a sentence against a proxy for what the sentence names.** `docs/README.md:97` says *the other ten* contracts have a command that prints them; 9 do, and `test_a_counted_figure_is_derived.py` holds the word to `contracts.printable()`, which is `schemas.names()` and took `tail/v1` in (`UX-1078`), while the same block's *last seventeen* is held to a list that also has it - 17 + 10 over 26 rows, both guards green. `dev_process_bands.py` multiplies every tokens cell by 1000 and 24 ledger rows of rounds 145-148 carry raw counts: integrator/sonnet reads an 84154k median, mechanical 261k against 193k. Plus three records: `directions.md`'s round-148 row says no verifier ran against `round-148.md:37` and its ledger row (the r142 line, swept by a prose rule no guard reads); `anonymized-bundle.md`'s *13 rows* is 15 (review 29 named it at 14); `CLAUDE.md`'s *81 of 189* cites `--runs` bare, which exits 2, and reads 83 of 227 one round on. Sound: the contract counts, `_consumer_surface()` 584, `analyze/v6` 63 properties, 23 viewer modules, `bga/fingerprint.py` in §6, all 29 closes 🟢 in both markers |
| 31 | 2026-09-29 | 1079 | three bookkeeping lines filed, no task file, nothing fixed - rounds 151-152 (40 closed) and the shape is a *later row's deviation that no document restates*: `UX-1066` ships the three raw logs' `ts=`/`wall=`/wrapper stamps verbatim while `anonymized-bundle.md:62` still says time is shifted to epoch 0, and the same file's stage 8 (`:233`) lists the row as still to do; and `decompose/SKILL.md:167` keeps `make test-touching` as the per-item loop that `verify` and `implementer.md` now say a worktree hook refuses. Sound: 27 ids, 10 printable, 10 superseded, so *seventeen live*, *last seventeen*, *other ten* (10 commands, `junction-cost/v1` included) and *seven* unprintable all reproduce; `analyze/v6` 63 properties; `_consumer_surface()` 602 as `cli.md` says; `dev_process_bands.py --runs 251` gives 83 runs, 318k and 249k as `CLAUDE.md` says; `--spread` 34-178 of 715; `bga --help` lists `junction-cost`, which refuses one run as `cli.md` says; 1079 closed in both markers |
| 32 | 2026-09-30 | 1109 | two bookkeeping lines filed, no task file, nothing fixed - rounds 153-155 (30 closed, `UX-1136`..`UX-1160`) and the shape is review 22's one turn on: **guards that landed without a section to be found from.** 11 of the 19 tests the window added cite no § and appear in no §7 row, so the ledger guard, which reads section to test, cannot see them (`UX-1150`'s boolean rule, `UX-1155`'s accessible names, `UX-1157`'s compact width among them); and §6e.2.1 says every word is read off `TERMS` while *Peak tasks at once* is a schema title (`UX-1151`) with no `TERMS` key. Sound: 27 ids, 10 printable, 10 superseded, 11 schemas; `_consumer_surface()` 604 as `cli.md` says; 22 hints in the table and `format.js`'s *of the 22*; 23 viewer modules; the §3e headroom figures (353/87 px and words, 67/696 compact) sum to the guard's 38,200/13,200 and 8,500/11,400; `CLAUDE.md`'s 102 judgement runs at `--runs 232` and 318k/249k; 1109 closed in both markers |
| 33 | 2026-10-01 | 1142 | one bookkeeping line filed, no task file, nothing fixed - rounds 156-158 (33 closed, `UX-1161`..`UX-1193`) and the shape is review 32's again: **guards that landed without a section to be found from.** 14 of the 23 tests the window added read 0 in `styleguide.md` and cite no §, so the ledger guard, which reads section to test, cannot see them (`UX-1177`'s rail mark, `UX-1179`'s print and find, `UX-1190`'s sortable header among them); review 32's `r155` line is still open and this one is its continuation. Sound: 27 ids, 10 printable, 10 superseded, 11 schemas; `_consumer_surface()` 606 as `cli.md:1150` says; 24 `bga:` hints emitted, 24 table rows in the styleguide, `format.js`'s *21 of the 24*; 23 viewer modules; `PAGE_BUDGET_B` 160,000 in `bga_view.py:782` and `cli.md`; §3e's 38,226 and 43,158 + 1,129 px sit under the guard's 38,400 and 44,629; `CLAUDE.md`'s 115 of 302 and 318k/249k at `--runs 232`; every test and path the diff's added sentences name exists; 1142 closed, 16 open in `dev_close_task.py --counts` |
| 34 | 2026-10-01 | 1169 | one bookkeeping line filed, no task file, nothing fixed - round 160 and `UX-1240`..`UX-1241` (27 closed) and the shape is review 33's again: **guards that landed without a section to be found from.** 7 of the 8 tests the window added read 0 in `styleguide.md` and cite no §, and the `r155` and `r158` lines on 25 more are still open; this is `r160`. Sound: 27 ids, 10 printable, 10 superseded, 11 schemas; `analyze/v6` 64 properties as the new `architecture.md` entry says; `_consumer_surface()` 607 as `cli.md:1150` says; 24 `bga:` hints emitted and *of the 24* in `format.js`; 23 viewer modules; `PAGE_BUDGET_B` 160,000; `CLAUDE.md`'s 117 of 330 and 318k/249k at `--runs 232`; `report.json` 57 sections; 1169 closed, 18 open in `dev_close_task.py --counts` |
| 35 | 2026-10-02 | 1202 | one bookkeeping line filed, no task file, nothing fixed - round 161 (`UX-1219`..`UX-1236`) and round 163 (`UX-1244`..`UX-1257`; 33 closed) and the shape is review 34's again: **guards that landed without a section to be found from.** 12 of the 14 tests the window added read 0 in `styleguide.md` and cite no §, the `r155`, `r158` and `r160` lines on 32 more are still open; this is `r163`. Sound: 28 ids, 10 printable, 11 superseded, 11 schemas (`analyze/v6` moved to superseded, `analyze/v7` published); `analyze/v7` 65 properties as `architecture.md:514` says; `_consumer_surface()` 611 as `cli.md:1157` says; 24 hint rows in the styleguide and *of the 24* in `format.js`; 23 viewer modules; `PAGE_BUDGET_B` 165,000 at `tools/bga_view.py:782` and `cli.md:2268`; `CLAUDE.md`'s 117 of 353 and 318k/249k at `--runs 232`; `bga/consistency.py` in the fixing guide §6 map; 1202 closed, 14 open in `dev_close_task.py --counts` |
| 36 | 2026-10-02 | 1234 | four rows filed, `UX-1296`..`UX-1299`, nothing fixed - rounds 165, 166 and 167 (32 closed, `UX-1258`..`UX-1295`), scoped to the documents round 167 created or changed, and the shape is a **new page whose sentences describe the code's neighbour rather than the code**: `pilot.md` says the band refuses below three kept runs and exit 6 posts no comment, and the kit judges the band at four prior runs and comments on exit 6 (`UX-1296`); its two-week readings are kept by no step of the shipped workflow on a pull request (`UX-1297`); `UX-1285`/`UX-1286` put the band's skipped-for-host count and its tree in the comment and in no `compare/v2` key (`UX-1298`); and `UX-1293`'s move left two pointers at the old round table and the audits index says the review log is newest last (`UX-1299`). Sound: 28 ids, 10 printable, 11 superseded, 3 read; `json-contracts.md`'s *last eighteen*, *eleven*, *other ten*; the pilot's switch table, overhead and jobserver figures against `real-project.md:355-358` and `jobserver.md:14-54`; `COMPARED_FIELDS` as `ci-comment.md` says; doctor's `c-compiler`; `--anonymize` refusing `--no-plane2`; README 339 lines; 118 round links both ways; 1234 closed, 14 open in `dev_close_task.py --counts` |
| 37 | 2026-10-03 | 1264 | three rows filed, `UX-1332`..`UX-1334`, nothing fixed - round 170 (30 closed, `UX-1296`..`UX-1331`), scoped to the documents it moved, and the shape is review 31's: **a later row's rename or addition that the neighbouring prose does not restate.** `UX-1327` renamed `junction-cost` to `variant-cost` in `cli.md`, `architecture.md`, `docs/README.md` and `graph-owner.md`, and `json-contracts.md:23,717,722` and `schemas.py:7041` (the published `emitted_by`) still name the old command (`UX-1332`); `UX-1323`'s fifth verdict, `different work`, is in `cli.md`, README and `real-project.md` and not in the `compare/v2` schema description (`UX-1333`); `UX-1322`, `UX-1325`, `UX-1328`, `UX-1329` and `UX-1331` are in no guide (`UX-1334`). Sound: 28 ids, 10 printable, 11 superseded, 11 schemas; `analyze/v7` 66 properties as `architecture.md` says; `_consumer_surface()` 639 as `json-contracts.md:183` says; `bga --help` lists `variant-cost` and opens with *Start here*; 1264 closed, 13 open in `dev_close_task.py --counts` |
| 38 | 2026-10-11 | 1292 | one row filed, `UX-1355`, nothing fixed - rounds 171-173 (28 closed), and the shape is review 31's: **a later row's change that the sentences under an earlier row do not restate.** `UX-1348` cut push-to-main's matrix to three Pythons (`ci.yml:105`) and `CLAUDE.md:16`, `fixing-guide.md:144` and `:673`, and the `decompose` and `verify` skills still say *all four* (`UX-1355`). Sound: 28 ids, 10 printable, 11 superseded, 11 schemas; `_consumer_surface()` 640 as `json-contracts.md:183` says; 23 viewer modules; `bga release-notes` flags as `release-guide.md` says; `CLAUDE.md`'s 141 judgement runs and 241k/230k at `--runs 232`; 1292 closed, 7 open in `dev_close_task.py --counts` |
| 39 | 2026-11-05 | 1311 | two rows filed, `UX-1380`..`UX-1381`, nothing fixed - the rows closed between markers 1292 and 1311 (19 closed, `UX-1352`..`UX-1378`), scoped to the documents they moved, and the shape is review 31's: **a later row's change that the sentence under an earlier row does not restate.** `UX-1374` made the compiler `$CC` then the first of `cc`, `gcc`, `clang`, and `UX-1373` let a matching prebuilt hook stand in for one, while `cli.md:643` (`UX-1287`'s doctor clause) still says `c-compiler` resolves `cc` then `gcc` (`UX-1380`); `UX-1352`'s `triager` is named by the `decompose` skill and its agent file only, in no guide and not in `CLAUDE.md`'s pipeline (`UX-1381`). Sound: 28 ids; `CLAUDE.md`'s 141 judgement runs and 241k/230k at `--runs 232`; `cli.md:144`'s `CC` row as `real-project.md:271` says; version 0.6.1 in `pyproject.toml` and `bga/__init__.py` as `CHANGELOG.md`'s newest row says (marker 1311); README 339 lines; 1311 closed, 11 open in `dev_close_task.py --counts` |
| 40 | 2026-11-27 | 1325 | two rows filed, `UX-1392`..`UX-1393`, nothing fixed - the rows closed between markers 1313 and 1325 (12 closed, `UX-1358`..`UX-1388`), scoped to the documents they moved, and the shape is review 31's: **a later row's change that the sentence under an earlier row does not restate.** `UX-1367` made a stored analysis from another `bga` version stale, while `viewer.md:140` still says staleness is "not a version comparison" (`UX-1392`); `UX-1386`/`UX-1387` declare Ubuntu 24.04 and 26.04, while `examples/README.md:180` warns on any host outside 24.04 and its pasted figures are 24.04's unlabelled (`UX-1393`). Sound: 28 ids; consumer surface 646 as `json-contracts.md:183` says; `CLAUDE.md`'s 141 judgement runs and 241k/230k at `--runs 232`, and "all four on push to main" as `ci.yml` runs; `UX-1381`'s `triager` in `CLAUDE.md`; `UX-1384`'s `dev_lock_check.py` in `fixing-guide.md:449`; `UX-1385`'s six tools as `cli.md:246-250` says; version 0.6.2 in `pyproject.toml` and `bga/__init__.py` as `CHANGELOG.md`'s newest row says (marker 1313); README 339 lines; 1325 closed, 7 open in `dev_close_task.py --counts` |
| 41 | 2026-11-30 | 1352 | two rows filed, `UX-1442`..`UX-1443`, three sentences fixed - the rows closed between markers 1325 and 1352 (27 closed, `UX-1392`..`UX-1441`), scoped to the documents the Plane 2 report's sharding, the raw log's copy-out and gzip, and `tail.json`'s `parts` moved, and the shape is review 31's: **a later row's change that the sentence under an earlier row does not restate.** `tail/v1`'s `phases` row in `json-contracts.md` and `architecture.md:326` still said one row per *post-build* phase with wall, RSS and calls, naming neither `stage` (a `before` row is measured and kept, summed by nothing) nor `parts` (`UX-1438`), while `_TAIL_HINTS` in `bga/schemas.py` says both - fixed from that hint; `CLAUDE.md:30` quoted 241k and 230k where `dev_process_bands.py --runs 232` prints 242k and 231k at the same 142 of 443 - fixed from the command. The unfixed two are larger: no document outside the audits names `FoldShards`, `shard_records`, `RawLogCompressor`, `JobserverReads` or the `raw log copy-out` phase (`git grep -l` over `docs` less the backlog and audits: none before this row; `UX-1442`), and `real-project.md:91` and `:99` say an interrupted capture is analyzed and that the post-build extraction is the one interrupt with a next step, while `UX-1434`'s copy-out interrupt exits 130 with no Plane 2 analyzed and the trace kept in the private scratch (`UX-1443`). Sound: 28 ids; `analyze/v7` 66 top-level properties as `architecture.md:437` says; consumer surface 657 as `json-contracts.md:183` says; the ten `tail_phase` names and six `tail_part` names in `bga/disclosure.py`; `tail/v1` rows in the spec at `:1525`, `:1682` and `:1799`, which say `before`/`after` and name no part list; `plane2.log.gz` conditional at `:1795`; the `tools/native_trace/` members `architecture.md:97` names, as `ls` lists them; version 0.6.3 in `pyproject.toml` and `bga/__init__.py` as `CHANGELOG.md`'s newest row says; README 339 lines; 1352 closed in `dev_close_task.py --counts` |
| 42 | 2026-12-01 | 1381 | five rows filed, `UX-1495`..`UX-1499`, nothing fixed - the rows closed between markers 1352 and 1381 (29 closed: round 178's tail `UX-1432`..`UX-1441`, round 179's `UX-1451` and `UX-1456`, round 180's `UX-1457`..`UX-1466`, round 181's `UX-1480`..`UX-1487` and the Codex and breaker rows `UX-1490`..`UX-1493`), scoped to the documents they moved, and the shape is review 31's: **a later row's change that the sentence under an earlier row does not restate.** `UX-1460` moved the wrapper's trap ahead of its read while `wrapper-contract.md:91` still says *immediately after acquiring*, `UX-1466` took the jobserver package's one foreign import while `tools-native_trace.md:49` still names it, `CLAUDE.md:30` quotes 242k and 228k where `dev_process_bands.py --runs 232` prints 240k and 223k at the same 146 of 455, and `architecture.md`'s newest log entry reads 2026-11-28 against a last change on 2026-12-01 (`UX-1495`). Two shipped behaviours reach no reader of the status or the page: `UX-1486`'s SIGTERM exit 143 against `bga_snapshot.py:987`'s `== 130`, `cli.md:1976` and `real-project.md:91` (`UX-1496`), and `UX-1464`'s open-file refusal and `UX-1465`'s refusal of `--jobserver 0`, in no guide (`UX-1499`). The two process rows `UX-1491`..`UX-1493` have no line on `rules.md` (`UX-1497`), and the Codex gate passes `gh pr merge 361` with exit 0, measured through the hook's own stdin (`UX-1498`). Sound: 28 ids, `printable()` 10, `superseded()` 11, `names()` 11; `analyze/v7` 66 top-level properties; consumer surface 657 as `json-contracts.md:183` says; `bga --version` 0.6.3 in `pyproject.toml:7` and `bga/__init__.py:15`; the 23 viewer modules; `BST_TRACE_JOBSERVER_AUDITED`, `BGA_COMPAT_DIR`, `BGA_WRAPPER_FORK`, `BGA_CODEX_BLOCKED` each named in a guide; the `jobserver_pool.conservation`, `leaks_by_cause` and `token_seconds` keys in `cli.md:1348`; 1381 closed in `dev_close_task.py --counts` |
| 43 | 2026-12-04 | 1407 | four rows filed, `UX-1592`..`UX-1595`, nothing fixed - the rows closed between markers 1381 and 1407 (26 closed: round 182's `UX-1511`, `UX-1518`, `UX-1521`; round 183's `UX-1514`, `UX-1515`, `UX-1526`..`UX-1528`, `UX-1531`, `UX-1532`; round 184's `UX-1512`, `UX-1513`, `UX-1516`, `UX-1522`..`UX-1524`, `UX-1529`, `UX-1530`, `UX-1542`, `UX-1543`; `UX-1517`, `UX-1519`, `UX-1554`; round 186's `UX-1535`, `UX-1537`, `UX-1558`), scoped to the documents they moved (92 files, 7,688 insertions since review 42), and the shape is review 31's: **a later row's change that the sentence under an earlier row does not restate.** `UX-1519` put the client and the shim's policy inside `tools/jobserver/` while `tools-native_trace.md:44` and `architecture.md:98` still call the tracer its only caller, and `bwrap_shim.py:273` imports from it (`UX-1594`); `UX-1543`'s `make` wrapper and relay, and `bga-token as`, are in no line of `wrapper-contract.md` (`UX-1595`); `UX-1512` took `dd` and `timeout` out of the wrapper while `examples/README.md:436` and `stage_applets.sh:2` still stage them, beside `UX-1542`'s three new `10-jobserver` elements and a "Six real BuildStream projects" over 18 (`UX-1592`). One shipped behaviour reaches no reader: `jobserver_holds`, `jobserver_waits`, `jobserver_pool.decisions` and `jobserver_rows_rejected` are in `plane2.json` and read by no `bga` module, and no guide names any of them (`UX-1593`). `UX-1495` is still open and is smaller: its trap sentence was rewritten with `UX-1512` and `CLAUDE.md:30` reads 239k and 223k at `--runs 232`, leaving `tools-native_trace.md:49` and `architecture.md`'s newest log entry (*Updated 2026-11-28*, 28 emitted ids, against a last change on 2026-12-03 and `ids()` 29). Sound: 29 ids, `printable()` 10, `superseded()` 12, `names()` 11, `unprintable()` 19, as `json-contracts.md:14`, `:48` and `architecture.md:364-367` say; `analyze/v7` 66 top-level properties; consumer surface 657 as `json-contracts.md:184` says; `bga --version` 0.6.3 in `pyproject.toml:7` and `bga/__init__.py:15`, with `CHANGELOG.md`'s Unreleased row naming `plane2/v4` and `bga jobserver`; `bga jobserver doctor` exiting 1 on no auth and on a missing FIFO as `cli.md:1461` says, its nine refusals as `token.c:210`; the 14 controller causes, 0.25 s, 1 s, 0.1 s, 5 s and 512 bytes on `jobserver-protocol.md`; every `BST_TRACE_*` and `BGA_*` name added in the window in a guide; the 14 `tools/jobserver/` modules in `fixing-guide.md`'s map; README 339 lines; fixing guide 68,687 B against its `~70 KB`; 1407 closed, 53 open in `dev_close_task.py --counts` |
| 44 | 2026-12-04 | 1434 | three rows filed, `UX-1659`..`UX-1661`, nothing fixed - the rows closed between markers 1407 and 1434 (27 closed: round 187's `UX-1536`, `UX-1541`, `UX-1545`, `UX-1546`, `UX-1553`, `UX-1555`, `UX-1641`, `UX-1642`, `UX-1645`, `UX-1646`; round 188's `UX-1525`, `UX-1550`, `UX-1557`, `UX-1564`; round 189's `UX-1538`, `UX-1549`, `UX-1556`, `UX-1561`, `UX-1565`, `UX-1566`; round 190's `UX-1551`, `UX-1559`, `UX-1560`, `UX-1562`, `UX-1563`; round 191's `UX-1510`, `UX-1640`), scoped to the documents they moved (33 files since review 43's commit), and the shape is review 31's: **a later row's change that the sentence under an earlier row does not restate.** `UX-1549`, `UX-1561` and `UX-1566` changed what the `pool-escape` finding says and bounds while `cli.md:821` names a make and CPU over wall (`UX-1659`); `UX-1550` writes opened paths before each exec while `tools-native_trace.md:14` says once at exit (`UX-1660`); `UX-1545` and `UX-1645` read a truncated or replaced shim file again from its start while `jobserver-protocol.md:167` says from where the last read stopped (`UX-1661`). `UX-1592`..`UX-1595` and `UX-1495` are unmoved by the window and still open. Sound: 29 ids; `ids()` 29; the protocol's escape paragraph against `pool_escapes.py` (`_NO_CLIENT`, `_DRIVERS`, `SLACK` 1.0, `longest_job_us`); `UX-1560`'s `jobserver.md:173-177` and the protocol's `unavailable` row against `_common.sh:960-990` and `token.c`'s `relay_uncapped`; `real-project.md`'s untraced-cause paragraph against `tools/bst_untraced_cause.py`; `cli.md:145` and `real-project.md:277-288` against `prebuilt.py`'s `wheel_platform`; the seventh `unknown` string in `_io.py:77` as the protocol's table has it; rounds 187-191 in `directions-history.md` against the closed rows (27 of 27); the 14 `tools/jobserver/*.py` in the guide's map; README 339 lines; fixing guide 68,894 B against its `~70 KB`; 1434 closed, 57 open in `dev_close_task.py --counts` |
| 45 | 2026-12-05 | 1461 | five rows filed, `UX-1724`..`UX-1728`, nothing fixed - the rows closed between markers 1434 and 1461 (27 closed: round 185's `UX-1533`, `UX-1534`, `UX-1544`, `UX-1547`, `UX-1552`; round 193's `UX-1648`, `UX-1650`, `UX-1655`, `UX-1656`, `UX-1657`; round 194's `UX-1631`, `UX-1632`, `UX-1635`; round 195's `UX-1581`..`UX-1586`, `UX-1720`; round 196's `UX-1600`, `UX-1643`, `UX-1664`; the DTLTO lane's `UX-1651`, `UX-1652`, `UX-1654`; the steward's `UX-1670`), scoped to the documents they moved (38 files since review 44's commit, 6 of them documents outside the audits), and the shape is review 31's: **a later row's change that the sentence under an earlier row does not restate.** `UX-1657` writes a `dead_holder` `closed` row from the controller's audit while the protocol's `closed` row names the `Broker` and `sandbox_exit` (`UX-1724`); `UX-1656` stops the unclaimed expiry after a decisions start-over while the `claimed` row promises it one read later (`UX-1725`); `UX-1642` and `UX-1643` added two of the protocol's eight `unknown` strings that `cli.md:1354`'s list of three never names (`UX-1726`); `UX-1586` adds a fifth term to the broker's `balanced` against the page's four (`UX-1727`); `UX-1632` reads a command-line `MAKEFLAGS` width the escape paragraph's `-jN` in argv does not (`UX-1728`). `UX-1659`..`UX-1661`, `UX-1592`..`UX-1595` and `UX-1495` are unmoved by the window and still open; `UX-1495`'s `CLAUDE.md` sentence is now exact (244k and 224k, 171 of 518, `--runs 600`). Sound: 29 ids, `ids()` 29; the protocol's DTLTO row against `token.c`'s `dtlto_main` (`--slots` default 1, `--cap` the CPUs, exit 2 on a malformed job file or an empty compiler, `unavailable` rows); `jobserver.md`'s DTLTO section and `cli.md`'s `--jobserver-lto` against `_common.sh`'s `bga_dtlto`, the flag's `choices` and default in `bst_native_build_tracer.py:11352`; `BGA_TOKEN_START` against `token.c:173-178`; `BST_TRACE_JOBSERVER_LTO` in `tools-native_trace.md`; every `BST_TRACE_*` and `BGA_*` name the window's code added in a guide; `bga --version` 0.6.3 in `pyproject.toml:7` and `bga/__init__.py:15`; the 14 `tools/jobserver/*.py` in the guide's map, and `tests/dtlto_arms.py` in it; rounds 185 and 193-196 in `audits/README.md` and `directions-history.md` against the closed rows (22 of 22 named in their `closed` lines); README 339 lines; fixing guide 69,001 B against its `~70 KB`; 1461 closed, 60 open in `dev_close_task.py --counts` |
| 46 | 2026-12-05 | 1488 | four rows filed, `UX-1753`..`UX-1756`, nothing fixed - the rows closed between markers 1461 and 1488 (27 closed: round 200's `UX-1442`, `UX-1443`, `UX-1497`, `UX-1499`, `UX-1592`, `UX-1593`, `UX-1659`..`UX-1661`, `UX-1751`, `UX-1752`; round 192's `UX-1571`..`UX-1580`; round 197's `UX-1613`, `UX-1620`, `UX-1747`; `UX-1667`, `UX-1689`, `UX-1746`, in no round document), scoped to the documents they moved (51 files since review 45's commit), and the shape is review 31's from the other side: **a code row that changed a published surface, and the guide sentence under an earlier row it did not restate.** `UX-1578`'s `upstream-exposure` is in no row of `cli.md`'s findings table, whose guard reads 8 of the 43 ids `findings.py` emits (`UX-1753`); `UX-1579` reads a cross-host total against the median element ratio, so a +0.0% total reads REGRESSED while `cli.md:1279` keeps the 1% rule and the gate exits 0 (`UX-1754`); `UX-1571`'s sibling-free `starved` reference against `json-contracts.md:869`'s free-core rate (`UX-1755`); the round-197 history row omits `UX-1747` (`UX-1756`). Sound: round 200's nine docs rows against their code; 29 ids, `ids()` 29; `analyze/v7` 66 top-level properties; `json-contracts.md`'s 658 keys; `CLAUDE.md:30` 244k and 224k at 171 of 524; README 110 lines of `bga analyze` on the golden fixture; fixing guide 70,491 B against its `~70 KB`; 1488 closed in `dev_close_task.py --counts` |
| 47 | 2026-12-06 | 1519 | four rows filed, `UX-1900`..`UX-1903`, nothing fixed - the rows closed between markers 1488 and 1519 (31 closed: round 198's `UX-1630`, `UX-1666`, `UX-1668`; round 199's `UX-1407`, `UX-1498`, `UX-1500`, `UX-1684`; round 201's `UX-1376`, `UX-1496`, `UX-1681`, `UX-1688`, `UX-1771`; round 202's `UX-1494`, `UX-1590`, `UX-1591`, `UX-1649`, `UX-1663`, `UX-1665`, `UX-1700`, `UX-1701`, `UX-1721`..`UX-1723`, `UX-1730`; round 204's `UX-1658`, `UX-1863`; round 205's `UX-1539`, `UX-1540`, `UX-1644`, `UX-1647`; `UX-1885`, in no round document), scoped to the documents they moved (35 files since review 46's commit, 17 of them documents), and the shape is review 46's again: **a code row that changed a published surface or a rule, and the sentence or figure under an earlier row it did not restate.** `UX-1376`'s `correlate` refusal in JSON is a bare `{"refused", "reason"}` that `json-contracts.md` and the contract ids never name (`UX-1900`); `UX-1688` changed the rebuild closure to cache keys while `capture-workflow.md` and the workflow's header keep the 25 elements the build-edge rule gave (`UX-1901`); `UX-1863` and `UX-1885` are in no round's `closed` block (`UX-1902`); `UX-1663`'s give-back of unclaimed tokens as `drain_back` is a third end the protocol's `claimed` row does not give (`UX-1903`). Sound: the exit 143 against `bst_native_build_tracer.py`; the Codex hook's nine probes against `codex-reviews.md`; the CPU samples' artifact and tarball against the workflow; 29 ids, `ids()` 29; `analyze/v7` 66 top-level properties; README 110 lines of `bga analyze` on the golden fixture and 339 lines; fixing guide 70,604 B against its `~70 KB`; `CLAUDE.md:30`'s 244k and 223k; 1519 closed in `dev_close_task.py --counts` |
| 48 | 2026-12-07 | 1545 | three rows filed, `UX-1939`..`UX-1941`, nothing fixed - the rows closed between markers 1519 and 1545 (26 closed: round 197's `UX-1740`, `UX-1780`..`UX-1785`, `UX-1787`, `UX-1788`; round 206's `UX-1799`, `UX-1853`..`UX-1855`, `UX-1857`, `UX-1862`, `UX-1912`; round 207's `UX-1904`..`UX-1908`; round 209's `UX-1797`, `UX-1826`, `UX-1850`, `UX-1930`; `UX-1662`, in no round document), scoped to the documents they moved (50 files since review 47's commit, 25 of them documents), and the shape is review 31's: **a later row's rule or default that the sentence under an earlier row does not restate.** `UX-1906` replaced the 150-line `opus` rule in `CLAUDE.md:30` and the `decompose` skill and `fixing-guide.md:32` still carry it (`UX-1939`); `UX-1662` made `--jobserver-capacity`'s default the usable CPUs while `cli.md:1365` says `os.cpu_count()` (`UX-1940`); `UX-1662` is in no round document and the priced ledger starts at round 208 in the rule and 209 in the history (`UX-1941`). `UX-1900`..`UX-1903`, `UX-1756` and `UX-1495` are unmoved by the window and still open. Sound: 29 ids, `ids()` 29; `analyze/v7` 66 top-level properties; `jobserver-protocol.md` version 6 against the `attach` relay, `fifo:/proc/self/fd/N` at fd 700 and the injected-pool paragraph in `token.c` and `bwrap_shim.py`; `bga doctor --help` against `cli.md`'s `--jobserver` entry and the preflight's `jobserver-*` ids and last line; the ten `BST_TRACE_*` and `BGA_*` names the window's code added, each in a guide; `tools-native_trace.md`'s `_exit` and `_Exit` writes against `hook.c:1227-1234`; `UX-1855`'s variable against the shim; `CLAUDE.md:30`'s 240k, 223k and 180 of 544; README 110 lines of `bga analyze` on the golden fixture and 339 lines; fixing guide 71,317 B against its `~70 KB`; 1545 closed in `dev_close_task.py --counts` |
| 49 | 2026-12-11 | 1574 | nothing filed, one instance added to `UX-1902`, nothing fixed - the rows closed between markers 1545 and 1574 (29 closed: round 208's `UX-1808`, `UX-1813`, `UX-1970` and its steward passes `UX-1977`..`UX-1979`, `UX-1983`..`UX-1986`, `UX-1989`..`UX-1992`; round 210's `UX-1814`, `UX-1861`, `UX-1864`, `UX-1865`, `UX-1954`, `UX-1860` declined; round 211's `UX-1997`, `UX-2004`; `UX-2005`; round 212's `UX-1996`, `UX-2002`, `UX-2006`, `UX-2008`, `UX-2010`, `UX-2015`), scoped to the documents they moved (50 files since review 48's commit, 20 of them documents). The shape is review 47's `UX-1902` again: closes a round made that no round's `closed` line names (eight named only in a body, five in no round document). Sound: 29 ids, `ids()` 29; `analyze` 66 top-level properties, no change to `bga/schemas.py` or `bga/contracts.py`; `CLAUDE.md:30`'s 240k, 223k and 184 of 555; README 110 lines of `bga analyze` on the golden fixture and 339 lines; fixing guide 71,773 B against its `~70 KB`; the three `BST_TRACE_*` names the window added, each in `tools-native_trace.md`; `architecture.md:431` *Updated 2026-12-07* against `git log -1`; round 212's safe-cap floor restated in `jobserver.md` and `examples/README.md` by its own row before this review; 1574 closed in `dev_close_task.py --counts` |
| 50 | 2026-12-12 | 1600 | nothing filed, one instance added to `UX-1902`, two sentences fixed, one red guard listed - the rows closed between markers 1574 and 1600 (26 closed: round 213's `UX-1856`, `UX-1926`, `UX-1798`, `UX-1942`, `UX-2040`, `UX-1910`, `UX-1911`, `UX-1859`, `UX-1919` and `UX-2053`; round 214's `UX-1821`, `UX-1822`, `UX-1828`, `UX-1832`, `UX-1834`, `UX-1835`, `UX-1838`; round 215's `UX-1936`..`UX-1938`, `UX-1944`, `UX-2014`; round 216's `UX-2018`, `UX-2120`; round 217's `UX-2016`; round 218's `UX-2017`), scoped to the jobserver gate's documents. The shape is review 31's: **a later row's retirement that a sentence under an earlier row does not restate** - `UX-1856` retired the `jobserver-eval` check and `cli.md:659` still names `--eval` a hazard, and `directions-history.md`'s round-213 row still says `UX-1859` and `UX-1919` *held* after the closer closed them (both fixed). Sound: the protocol document's gate, probe, `attached` and `closed`/`leaked` rows against `token.c`, `jsgate.c` and `broker.py`; `ids()` 29 and 66 properties with `bga/schemas.py` and `bga/contracts.py` unchanged; `CLAUDE.md:30`'s 184 of 572; README 110 and 339; round 213's 48 agent rows and their per-role costs; 1600 closed in `dev_close_task.py --counts` |
| 51 | 2026-12-15 | 1614 | nothing filed, one instance added to `UX-1902`, one sentence fixed, one queued for 0.7.2's head - the rows closed between markers 1600 and 1614 (14 closed: round 219's `UX-2059`, `UX-1927`, `UX-2012`, `UX-2013` and `UX-2054`; round 220's `UX-2181`..`UX-2185`; round 221's `UX-2186`..`UX-2189`), scoped to the documents they moved (108 files since review 50's commit, 19 of them documents). The shape is review 31's: **a later row's change that a sentence above it does not restate** - `UX-2188` added an optional `namesakes` key to `blast/v2` and `whatif/v1` in `bga/schemas.py` after 0.7.1, so a `Contract delta: none` line would be false though the kind stays `patch` (ids, commands and flags unmoved; queued for 0.7.2's head); `UX-2054` is in `round-219.md`'s prose and on no `closed` line (`UX-1902`); `round-221.md:3` said a closer closed it and the ledger holds none (fixed). Sound: `ids()` 29 and `analyze` 66 properties; `CLAUDE.md:30`'s 240k, 223k and 184 of 576; README 110 and 339; fixing guide 71,996 B against `~70 KB`; 0.7.1's head (43 rows, 1567 -> 1610, five open rows still open); `real-project.md`'s Junctions section (ten rows) and its ids against the tree; rounds 219-221's ledger rows and sums; 1614 closed in `dev_close_task.py --counts` |
| 52 | 2026-12-16 | 1620 | nothing filed, one guard red and waived, one instance added to `UX-1902` (fixed on the line), one date fixed - the rows closed between markers 1614 and 1620 (6 closed: round 222's `UX-2210`, `UX-2212`, `UX-2213` and `UX-2224`, PR #423; round 223's `UX-2194` and `UX-2196`), scoped to the documents they moved (59 files since review 51's commit, 15 of them documents). The shape is review 31's: **a later row's change that a sentence above it does not restate** - round 223 was renumbered at the catch-up, so `round-223.md` entered through a merge commit that `git log --diff-filter=A` cannot see and `test_a_run_is_priced.py`'s round-223 dateline went red (waived, `DATE_MISMATCH_WAIVER["223"]`); `UX-2224` was on no round's `closed` line (added to round 222's and its history row); `UX-2196`'s catch-up note named the round by its old number. `--bst-patch` is new since v0.7.2 on `capture run` and, hidden, `snapshot`; `ids()` 29, `schemas.py` and `contracts.py` unmoved, so 0.8.0's kind comes from the flag (`UX-2197`). Sound: `CLAUDE.md:30`'s 243k, 223k and 187 of 579; 1456 ledger rows and rounds 222-223's per-role costs; the jobserver guide's patched section (29 hashes, 30 s check, 2.8.0-2.8.2, the seed formula, its anchor) against `bst_patch.py` and the tracer; protocol version 7; README 110 and 339; 1620 closed in `dev_close_task.py --counts` |
| 53 | 2026-12-19 | 1648 | one row filed, `UX-2288`; one instance added to `UX-1902` (fixed on the line); eight sentences fixed - the rows closed between markers 1620 and 1648 (28 closed: round 223's `UX-2197` and `UX-2198`; round 224's `UX-2199`..`UX-2201`, `UX-2217`, `UX-2220`, `UX-2222`, `UX-2223`, `UX-2225` and `UX-2252`; round 225's `UX-2215`, `UX-2216` and `UX-2250`; round 226's `UX-2270`..`UX-2277`, the scenario lab; round 228's `UX-2011`, `UX-2062` and `UX-2065`; round 229's `UX-2235`, `UX-2310` and `UX-2311`), scoped to the documents they moved (163 files since review 52's commit, 21 of them documents outside the backlog). The shape is review 31's: **a later row moved a flag, a default or a refusal and the sentence beside it that no guard reads still says the old one** - `UX-2252` made the pool's capacity the CPUs the build may use and `cli.md` kept `os.cpu_count()` on `--jobserver-capacity` and "the host's cores" on `auto`; `UX-2220`'s `/proc` refusal reached `jobserver.md`'s table and not `cli.md`'s; `UX-2273`'s `--model-no-hook` is refused where a controller runs and the protocol page said "unless `--jobserver-pool fixed`" (`--jobserver off` passes, which is the lab's `off` arm); `jobserver.md` named a `dynamic` lab arm (`off`, `auto`, `patched`, `fixed`) and read `jobserver_tokens_unmapped` as 0 where a patched capture counts each `bst-scheduler` acquire (`UX-2222`); `real-project.md` said six rows wait on the 16-core host when `UX-2215` and `UX-2216` are closed and `UX-2250` carries the leg; `CLAUDE.md`'s `make test` row said the whole suite where the Makefile deselects `lab_root` (`UX-2275`). `UX-2225` and `UX-2235` were on no round's `closed` line (added, with their history rows). `architecture.md` and `areas/` name none of `bst_patch.py`, `keeper.py`, `model_sensors.py` or `tools/vcpu/` (`UX-2288`: the Verification Log needs a closing item, so a review cannot make the edit). Sound: `CLAUDE.md`'s 242k, 223k and 188 of 592; the jobserver guide's patched section (29 hashes, 30 s check, 2.8.0-2.8.2, the keeper's 15 s and 45 s) against `bst_patch.py` and `keeper.py`; the lab section's 5 s reap, N 13 and its three affinity points; protocol version 8 and its keeper and latch rows against `controller.py`; every path in the fixing guide's §6 (the three gitignored records files aside) and every file added since; `ids()` 29, `schemas.py` moved by two `run_instance` hint keys that `json-contracts.md` names; 1648 closed in `dev_close_task.py --counts` |
| 54 | 2026-12-20 | 1675 | two rows filed, `UX-2490` and `UX-2491`; twelve sentences fixed, one bullet added - the rows closed between markers 1648 and 1675 (27 closed: round 230's `UX-2312`, `UX-2313`, `UX-2330`..`UX-2332` and `UX-2334`; round 231's `UX-2221` and `UX-2141`; round 232's `UX-2370`; round 233's `UX-2063` and `UX-2290`..`UX-2296`; round 235's `UX-2226`, `UX-2356` and `UX-2236`; round 236's `UX-2333`, `UX-2335`, `UX-2336` and `UX-2450`; round 237's `UX-2410`, `UX-2413` and `UX-2414`; no round 234), scoped to the documents they moved (227 files since review 53's commit, 28 of them documents outside the backlog), read on the merge-steward chain of lanes S, T, F, Q and C. The shape is review 53's: **a later row moved a register, a gate or a flag and the sentence beside it that no guard reads still says the old one** - `UX-2413` froze `agent-runs.md` at round 236 and `CLAUDE.md`, the `self-review` and `design-review` skills and four agents' friction lines still sent a run's row there (fixed to the round's fragment under `docs/audits/runs/`); `docs/README.md` sent *what is still open* to the scenarios README, which holds no table now (fixed to `--index`); `UX-2410` runs a pull request's own test files on the floor Python under load and `CLAUDE.md`'s `make test` row and fixing guide §7a step 7 said the primary Python alone (fixed; the guide's doubled *the* with it); `jobserver.md`'s lab synopsis lacked `--reference` and `UX-2332`'s `--kill S,S` (added, with a bullet from `lab.py`'s help) and its verdict line named two of `run_verdict`'s four values (`failed` and `unjudged` added, pre-existing). Lane S (`UX-2063`) and lane F's `UX-2226` moved no document: neither the closed-stdio lift nor `as --hold` is on any page (`UX-2490`), nor a replayed failure's lead or `build_outcome` (`UX-2491`). `UX-2288` stays open. Sound: `CLAUDE.md`'s 242k, 223k and 190 of 607 (`dev_process_bands.py --runs 600`); protocol version 8 against its bump rule (`own`, `target` and `from` are fields, `outside_load` and `own_demand` causes); `cli.md`'s `jobserver_pool.tickets_booked` and `BGA_BST_PATCH_TICKETS` against `UX-2356` and `UX-2221`; `jobserver.md`'s `--reference` paragraph and `UX-2236`'s dead-bst row; the area page's three `UX-2354` variables; every closed id on its round's `closed` line; `ids()` 29, `names()` 11, `schemas.py` and `contracts.py` unmoved, `bga` 0.8.0; 1675 closed in `dev_close_task.py --counts` |
| 55 | 2026-12-22 | 1707 | two rows filed, `UX-2655` and `UX-2656`; one instance added to `UX-1902`; ten stale statements fixed - the rows closed between markers 1675 and 1707 (32 closed: round 238's `UX-1860` and `UX-2371`; round 239's `UX-1800` and `UX-1801`; round 240's `UX-1520`, `UX-1548` and `UX-2500`..`UX-2504`; round 241's `UX-1825`, `UX-1931`, `UX-2232`..`UX-2234`, `UX-2431` and `UX-2432`; round 243's `UX-2283`; round 244's `UX-1807` and `UX-2590`; round 249's `UX-2610` and `UX-2660`..`UX-2666`; the steward's `UX-2435` and `UX-2651`..`UX-2653`; rounds 245 and 246 closed none), scoped to the documents they moved (237 files since review 54's commit, 37 of them documents outside the backlog), read on the local join of PRs 454 and 458. The shape is review 54's: **a row closed or a mechanism moved, and the sentence beside it that no guard reads still says the old one** - `real-project.md` had four rows waiting on a 16-core x86 host when only `UX-1280`'s `memgiant` leg does; `jobserver.md` called `UX-2501` and `UX-1012` open, both closed, and left its `max-jobs: 3` x86 row unmarked as read on the old generator; the protocol page's keeper row sent HUP on as sent (`UX-2234` sends TERM) and lacked the `D` of a bst that never execs (`UX-2232`); the Plane 2 area page wrote rusage in the destructor alone (`UX-1860`) and had four records where `UX-2283` made five; `CHANGELOG.md`'s Unreleased upgrade note said none where `UX-1931` moved two exit codes; `pilot.md` said the memory gate does not read a cgroup limit (`UX-1282`, closed; pre-existing, met reading `UX-2665`); `CLAUDE.md`'s 242k reads 241k. `UX-2435` and `UX-2651`..`UX-2653` are in no round document (`UX-1902`). No guide says the pool holds or narrows for memory (`UX-2655`); no design page names the capture's signal owner (`UX-2656`). `UX-2288`, `UX-2490` and `UX-2491` stay open. Sound: the protocol page's memory sums against `memory.py`; `cli.md`'s `bga cutoff` block, re-run; the x86 tables' percentages, recomputed; 189 of 612 (`dev_process_bands.py --runs 600`); each round document's agent rows against its fragment; `ids()` 31, `names()` 13, `analyze` 66 properties; 1707 closed in `dev_close_task.py --counts` |
| 56 | 2026-12-23 | 1734 | no row filed; one instance added to `UX-1902`; fourteen statements fixed - the rows closed between markers 1707 and 1734 (27 closed: round 242's `UX-1953`, `UX-2060`, `UX-2231`, `UX-2550`, `UX-2551` and `UX-2555`; round 250's `UX-2670`; round 252's `UX-2690`..`UX-2695`; round 253's `UX-2003`, `UX-2230`, `UX-2592`, `UX-2710`..`UX-2712`, `UX-2714` and `UX-2716`..`UX-2718`; round 254's `UX-1831`, `UX-2043` and `UX-2083`; `UX-2657`, from round 241's last breaker), scoped to the documents they moved (125 files since review 55's commit, 19 of them documents outside the backlog). The shape is new beside review 55's: **a sum written from the rule next to it** - the protocol page said memory binds at `pool + 3` and `jobserver.md` at the slots plus two, 3.6 GB on 124 GB and 32 slots, where `MemoryGate._reading` asks `pool + 2`: with 31 tokens out it reads `False` at 3.75 GB and `True` at 3.76 (`pool + 3` is the add's). The rest is a later row beside an older sentence: the protocol page closed a live holder's hold at the stop alone and paid every `unclaimed` token as a gone holder's (`UX-2083`), judged a relay gone by its pid (`UX-2043`) and left `scarce` out of the control row's fields; `anonymized-bundle.md` had every other date in a raw log read `2000-01-01`, where an epoch and a bare year do not, the residue scan look for a name that is only a number, and three kept macros CMake does not document unnamed; `sharing-a-capture.md` kept every delta in the raw logs, where a date that is not the capture's own stamp keeps none; `real-project.md`'s `TMPDIR` sentence read against `bga doctor`'s new `tmpdir-executable` remedy. Closed rows still called open, pre-existing: `UX-589` in the `verify` skill, `UX-1005` in two example READMEs. `UX-2657` is on no `closed` line (`UX-1902`). `UX-2288`, `UX-2490`, `UX-2491`, `UX-2655` and `UX-2656` stay open. Sound: `cli.md`'s two new variables against `lifecycle.py`; the floor `max(2, ceiling // 4)` and the 0.05 s grace; the memory page's add and short sums against `memory.py`; `CLAUDE.md`'s 241k, 223k and 191 of 614 (`dev_process_bands.py --runs 600`); `ids()` 31, `names()` 13; 1734 closed in `dev_close_task.py --counts` |
| 57 | 2026-12-23 | 1761 | no row filed; two statements completed - the rows closed between markers 1734 and 1761 (27 closed: round 251's `UX-1610`, `UX-1611`, `UX-1682`, `UX-1796`, `UX-1827`, `UX-1836`, `UX-2510`, `UX-2632`, `UX-2650`, `UX-2681` and `UX-2682`; round 255's `UX-2440` and `UX-2634`; round 256's `UX-2658`; the steward's `UX-2659`; round 248's `UX-1880`, `UX-1884`, `UX-2211`, `UX-2355` and `UX-2611`; round 259's `UX-2287`, `UX-2289`, `UX-2471`, `UX-2697`, `UX-2731`, `UX-2750` and `UX-2751`), scoped to the documents they moved (249 files since review 56's commit, 17 of them documents outside the backlog). Both are one shape: **a value a later row made absent or null, on a page that lists only its other values** - `json-contracts.md` gave `joined` and `verdict` four words each where a lost decisions file or an unread ledger makes them `null` (`correlate._withhold_unread`, `UX-1827`), and said a dependency with no opens is uncovered where a cut opens block now makes the whole element so (`UX-1611`). Sound: every backticked path, flag, environment name and constant on the seventeen pages exists in the tree, 0 absent but the ones a page names as gone or as not ours; no page still offers sandbox admission; the 29 functions `cli.md` counts (`bst_patch.OBJECTS`); two minutes against `controller.NO_RETURN_S` 120.0; the malformed-row, shortfall and verdict rows against `_io.py` and `broker.py`; `CLAUDE.md`'s 241k, 223k and 191 of 617; `ids()` 31, `names()` 13. Named only in the changelog: an absent `element-path` (`UX-2510`), which now reads as BuildStream reads it |
| 58 | 2026-12-23 | 1767 | no row filed; five stale statements fixed - the rows closed between markers 1761 and 1767 (6 closed: round 262's `UX-2840` and round 263's `UX-2570` and `UX-2841`..`UX-2844`), scoped to the documents they moved (260 files since review 56's commit, 12 of them documents outside the backlog and the audits), read by the session that closed round 263. The shape is review 54's again: **a mechanism moved and the sentence beside it that no guard reads still says the old one** - `architecture.md`, `json-contracts.md` (twice) and `cli.md` still gave the critical path as what a fix is worth on every run, and the page's prefix as read from the plan on every run, after `UX-2841`; `git grep -niE 'admission'` over the guides, the design pages and the examples finds the removed mode only where it is named as removed or in a dated paste. Not read: `docs/design/graph-narrowing.md` and the spec |
| 59 | 2026-12-23 | 1801 | `UX-2937`; four stale statements fixed - the rows closed between markers 1767 and 1801 (34 closed: rounds 267 and 268's `UX-2920`..`UX-2936`, and the rows main brought beside them: `UX-2754`, `UX-2755`, `UX-2761`, `UX-2762` and review 57's `UX-2287`..`UX-2751` tail), scoped to the 16 documents that moved since review 58's commit and the guides that name what rounds 267 and 268 changed, read by the session that closed them. The shape is review 58's: **a mechanism moved and the sentence beside it that no guard reads still says the old one** - `viewer.md` folded the chain in the middle after `UX-2924` and refused the timeline for want of the raw Plane 2 log, where `has_timeline` asks for `build.log`; `cli.md`'s severity table gave neither `wait-category`'s bands nor `capacity-recommendation`'s `info` under a graph limit (`UX-2923`). Read and true: `analyze/v7`'s 66 properties, 31 emitted ids, the three `BGA_*` rows (`git grep` finds each in `bst_run_wrapped.py`, and the three removed ones nowhere), 742 keys. Not read: `jobserver-protocol.md`'s measured rates |
| 60 | 2026-12-23 | 1817 | `UX-2822`; eight stale statements fixed - the rows closed between markers 1801 and 1817 and those review 59 names only by round: round 260's `UX-2530`, `UX-2531`, `UX-2552`, `UX-2554`, `UX-2633`, `UX-2684` and `UX-2715`; the jobserver's `UX-2390`..`UX-2393` and `UX-2672`; round 261's `UX-2613`, `UX-2654`, `UX-2671` and `UX-2730`; round 270's `UX-2612` and `UX-2760`; rounds 271 and 274's `UX-2680`, `UX-2685`, `UX-2752`, `UX-3000`, `UX-3002`..`UX-3004`, `UX-3008` and `UX-3009`; scoped to the documents outside the backlog and the audits those rounds moved and a `git grep` of docs/ for the mechanisms, read by the sessions that closed rounds 261, 271 and 274 on the join of PRs 474 and 483. Two shapes. **A mechanism moved and the sentence beside it still says the old one** - `architecture.md` gave builder slots as what sets the wall where any slot can (`UX-2841`; its own row, `UX-2822`, for the Verification Log); `jobserver.md` and `CHANGELOG.md` had ready elements wait longer beside several relays (`UX-2760`). **A later row added a case, and the sentence that lists the cases kept its old list** - `cli.md` closed the `unknown` reasons at three of the protocol's and bounded `unread_us` by what casd reaped (`UX-2685`); `jobserver-protocol.md` read a token taken with no row as `false` in every build (`UX-2654`); `anonymized-bundle.md` kept every class C value where a string is refused (`UX-2715`); the native-trace chapter counted four occasions of the hook's block (`UX-3003`). Not read: `docs/design/graph-narrowing.md`, the spec, and the relay's rates in `jobserver-protocol.md` against a run |
| 61 | 2026-12-23 | 1829 | no row filed; five stale statements fixed - round 264's own rows, `UX-2845`..`UX-2855` and `UX-2938` (12 on top of review 60's marker), scoped to the documents they moved (8 outside the backlog and the audits) plus `README.md`, read by the session that closed round 264. The shape is review 58's once more: **a mechanism moved and an unguarded sentence kept the old one** - `README.md` still compared with the previous run after `UX-2851` and gave the host-speed verdict to differing hosts alone after `UX-2850`; `json-contracts.md` gave `replayed_delta_us` to the builders row alone, and `cli.md` did not say where `joint-saving` and `latent-heavies` are absent, after `UX-2841`. Not read: `docs/design/graph-narrowing.md` and the spec |
| 62 | 2026-12-23 | 1854 | no row filed; five stale or missing statements fixed - the rows closed between review 61 and this marker (round 265's `UX-2900`..`UX-2905`, PR 497's `UX-2800`..`UX-2803`, PR 484's `UX-2683`, and `UX-2195`, `UX-2940`, `UX-2941`, `UX-3005`..`UX-3007`, `UX-3060`..`UX-3063`, `UX-3065`, `UX-3067`, `UX-3120`) and `UX-3068` as main holds it, scoped to the documents they moved and a `git grep` of docs/ for the mechanisms. **A mechanism shipped and the page beside it does not say it**: no guide or changelog named the `Next:` block's commands (`cli.md`, `CHANGELOG.md`), and the changelog had neither the killed `bst`'s exit `1` nor the refused capture's kept files; `cli.md` promised a pre-build Ctrl-C under a script that nothing was left; the two area pages gave `--trace-spine=auto` to the census alone after `UX-3062`. Not read: `docs/design/graph-narrowing.md` and the spec |
| 63 | 2026-12-24 | 1861 | no row filed; five stale or unclear statements fixed - the rows closed since review 62's marker that it did not read (`UX-3068`, `UX-3085`, `UX-3080`, `UX-2756`..`UX-2759`), scoped to the documents they moved and a `git grep` of docs/ for the mechanisms, and `docs/design/graph-narrowing.md` against the code. **A later row moved a case, and the sentence that no guard reads kept the old one**: `graph-narrowing.md` gave `--jobserver auto` an fd pair everywhere after `UX-878` and `UX-1862`, listed `bga churn`'s unjudged files without the two refs files, and had the open `UX-1811` fitting the tax. Two that read wider than the code: `CHANGELOG.md` did not say the refused export was the anonymized one (`UX-3085`), and `jobserver-protocol.md` could be read as a make's tokens lost on `QUIT` (`UX-2758`). Not read: `graph-narrowing.md`'s measurements and what it says of BuildStream, recc and lld, and the spec |
| 64 | 2026-12-24 | 1883 | no row filed; five stale statements and one missing one fixed - the 22 rows closed since review 63 (PR 502's `UX-1786`, `UX-3010`..`UX-3013`; PR 500's `UX-1972`..`UX-1976`, `UX-1980`..`UX-1982`, `UX-1987`, `UX-1988`, `UX-1993`, `UX-3202`; PR 499's `UX-1812`, `UX-2007`, `UX-2218`, `UX-3181`; PR 492's `UX-2667`), read on the join of the four, scoped to the documents outside the backlog and the audits they moved and a `git grep` of docs/ for the mechanisms. **A later row moved a case, and an unguarded sentence kept the old one**: `jobserver-protocol.md` let one more token in by the largest job ever seen after `UX-2667` capped it at 4 GiB, and had every resting token read as unread; `cli.md` listed four of the reasons `recc-compiled-elsewhere` prints a bound for after `UX-1988` added `partial`; `jobserver.md` said every reading in it was taken without recc beside `UX-3181`'s with it, and `graph-narrowing.md` said its §7 was not run. One missing: no guide named `bga doctor`'s `hook-calls` check (`UX-3013`). Not read: `graph-narrowing.md`'s other sections, the spec, and no figure against a run |
| 65 | 2026-12-24 | 1909 | no row filed; eight stale statements and one missing one fixed - the 26 rows closed since review 64 (`UX-2960`, `UX-2961`, `UX-2963`, `UX-2965`, `UX-3041`, `UX-3042`, `UX-3044`, `UX-3081`, `UX-3082`, `UX-3084`, `UX-3101`, `UX-3220`..`UX-3229`, `UX-3310`..`UX-3313`, `UX-3340`), read on the join of main and PRs 516, 509, 511 and 510, scoped to the documents outside the backlog and the audits they moved and a `git grep` of docs/, README.md and CHANGELOG.md for the mechanisms. **The text moved and the pointer to it did not**: `UX-3340` left decisions in `directions.md`, while `architecture.md` (twice), `viewer.md` and the fixing guide's map still sent a reader there for the argument; **and a command learned a new input** (`UX-3310`): `cli.md` still said every command's help names `run/`, that `correlate` outside a project takes both artifacts by name, and that the sharing page has five steps; `jobserver.md`, which `snapshot`'s hidden `--bst-patch` sends a reader to, did not name `slot-memory` or `--jobserver-fit`, and `viewer.md`'s pasted `Next:` block was not what the seed store prints. The short `directions.md` was read whole against `directions-arguments.md`: no decision the argument does not hold, its anchors cited from other pages match its headings, Direction 21's open and closed rows and `UX-92`'s block match the task files. **Not read**: `graph-narrowing.md` beyond the hunk these rows added and a grep for `--drop-edge`; `recc-cache-and-farm.md`; `in-step-parallelism.md`'s quote of the old restructuring sentence, a dated record; the pasted outputs other than that block; no `bst` capture, so `--fresh-cache`, the signal cases and the hook were not run. |
| 66 | 2026-12-24 | 1930 | no row filed; six stale statements and one missing one fixed - the rows closed since review 65, from PRs 517, 519, 520, 521, 522, 523, 524 and 525 and `UX-3314`, read on main at efd9f3b4d, scoped to their diffs in docs/ and `bga/`, `tools/` and the workflow, and a `git grep` of docs/ and README.md for the mechanisms. **A new case joined a mechanism, and an unguarded sentence kept the old list**: `cli.md` left `pyproject` out of the elements whose auth becomes a `fifo:` or is dropped, and out of the preflight's warning (`UX-3064`; `lto_preflight_warnings` run over a `pyproject` row), and did not say that `whatif --split` offers the next step a dropped edge does; `real-project.md` and `areas/bga-replay.md` said a split is not modelled (`UX-1803`); `recc-cache-and-farm.md` left the hung server open (`UX-3274`); the fixing guide's map gave the weekly mutation run the touched modules alone (`UX-3140`). `architecture.md`: its new hunks against the module names, nothing to change. **Not read**: the spec; `graph-narrowing.md` beyond its new hunks and the move and row tables; the new guide text's figures and pasted outputs; `hook.c` beyond the top of its diff; no `bst` capture, so nothing under a sandbox was run. |
| 67 | 2026-12-24 | 1957 | no row filed; five stale sentences and one missing one fixed - the rows closed since review 66 (`UX-3450`..`UX-3452`; PR 528's `UX-2964`, `UX-3020`..`UX-3022`, `UX-3083`, `UX-3087`, `UX-3088`, `UX-3200`, `UX-3433`; PR 529's `UX-3043`, `UX-3291`, `UX-3294`; round 298's `UX-3414`..`UX-3423`), read on round 298's head and PR 529's, scoped to their diffs in `bga/` and `tools/` and a `git grep` of docs/guides, docs/design, docs/contributing, README.md and CHANGELOG.md's Unreleased part for the mechanisms. **A verdict learned to say less, and three pages kept the old reason**: `ci-comment.md`, `json-contracts.md` and README.md gave `no change beyond host speed` only where the unchanged elements moved by one ratio (`UX-3415`); `cli.md` gave a pin's worth without its cap at the CPU floor (`UX-3418`), and `real-project.md` called a blast the element's closure (`UX-3414`). Missing: the note of `compare` that two reports recorded peak memory differently (`UX-3043`). **Not read**: the spec; `graph-narrowing.md`, `viewer.md` and `styleguide.md` beyond grep hits; README's pasted blocks were not run again. |
| 68 | 2026-12-25 | 1977 | no row filed, one clause added to `UX-1754`; ten stale or missing statements fixed - the 20 rows closed since review 67 (`UX-2962`, `UX-3230`..`UX-3232`, `UX-3292`, `UX-3360`, `UX-3362`, `UX-3410`..`UX-3413`, `UX-3424`, `UX-3426`, `UX-3432`, `UX-3434`; round 314's `UX-1495`, `UX-1753`, `UX-1755`, `UX-1790`, `UX-2655`) and PR 539's two (`UX-3182`, `UX-2278`), read on its head, scoped to their diffs in `bga/`, `tools/` and docs/, and a `git grep` of README.md, docs/guides, docs/design and docs/contributing for the mechanisms. **A gate learned what the machine did, and the pages that teach why not to use it kept the old reason**: `cli.md`'s measured table and its threshold note, `cli.md`'s exit 4, `pilot.md`'s exit 4 and `real-project.md` had the duration gate fire on a repeat capture (`UX-3424`). `cli.md` gave exit 1 to every build whose recorder was killed (`UX-2962`). Missing: a dependency set aside because a process was killed (`UX-3292`), in `json-contracts.md` and `tools-native_trace.md`; there too, that a sandbox's commands decide before its timing, and how far before its START line it may begin (`UX-1399`, `UX-3426`). `graph-narrowing.md` called the shared cache and the farm designed only. **Left for `UX-1754`**: `ci-comment.md`'s "not normalised across hosts", beside lines that PR 540 changes. **Not read**: the spec; PR 540 and PR 542 beyond the lines they share with these pages; `viewer.md` and `styleguide.md` beyond grep hits; no pasted block was run again. |
| 69 | 2026-12-25 | 2006 | no row filed; four missing statements added - the 29 rows closed since review 68 (`UX-1754`, `UX-1792`, `UX-1849`, `UX-1900`, `UX-1933`, `UX-1999`, `UX-2045`, `UX-2193`, `UX-2278`, `UX-2630`, `UX-2713`, `UX-2906`, `UX-2907`, `UX-3040`, `UX-3182`, `UX-3425`, `UX-3427`, `UX-3428`, `UX-3430`, `UX-3431`, `UX-3560`, `UX-3600`, `UX-3601`, `UX-3669`, `UX-3700`..`UX-3704`), read as their Outcomes, the diff of docs/ since review 68, and a `git grep` of README.md, docs/guides, docs/design and docs/contributing for each mechanism. The lanes had corrected the pages they touched; what was missing sat on a page beside: a report of another build joins nothing (`UX-1999`) and an element that may own a nameless sandbox names no never-read dependency (`UX-3430`), in `json-contracts.md`; who may own a sandbox of a killed build (`UX-3427`, `UX-3430`), in `tools-native_trace.md`; and that the gate is preloaded beside the hook (`UX-2045`), in `real-project.md`. **Not read**: the rows' code beyond their Outcomes, except round 318's; the spec; `viewer.md` and `styleguide.md` beyond grep hits; no pasted block was run again. |
| 70 | 2026-12-26 | 2152 | no row filed; five statements with a case missing and one stale one fixed - the 146 rows closed since review 69: eleven that changed code or a release (`UX-3180`, `UX-3392`, `UX-3393`, `UX-3620`, `UX-3621`, `UX-3705`..`UX-3707`, `UX-3709`, `UX-3710`, `UX-3720`), read as their Outcomes, the diff of docs/ since review 69 and a `git grep` of README.md, AGENTS.md, docs/guides and docs/design for each mechanism; and round 325's 135, which changed no code: 134 joined or gone, read as a `git grep` of docs/, `.claude/`, `bga/` and `tools/` for each id, and `UX-3751`. **A verdict got a second cause, and every page that defines it kept the first**: `different work` is also said where one run took stored output for elements that the other built (`UX-3621`), and `cli.md` had that in its own section only; its definition of the verdict, README.md, `json-contracts.md`, `ci-comment.md` and `real-project.md` now name it. `parked.md` still sent a reader to `grep` for the Low lines and filed a row on a second sighting (`UX-3751`). No page called a joined row open. **Not read**: the eleven rows' code beyond their Outcomes; the spec; `viewer.md` and `styleguide.md` beyond grep hits; no pasted block was run again. |
| 71 | 2026-12-26 | 2181 | no row filed; four stale and five missing statements fixed - the 29 rows closed since review 70 (`UX-1361`, `UX-1437`, `UX-1438`, `UX-1858`, `UX-3001`, `UX-3295`, `UX-3330`, `UX-3382`, `UX-3390`, `UX-3580`..`UX-3582`, `UX-3667`, `UX-3708`, `UX-3725`, `UX-3726`, `UX-3730`..`UX-3735`, `UX-3749`, `UX-3752`, `UX-3777`, `UX-3780`, `UX-3800`, `UX-3820`, `UX-3821`), read as their Outcomes, the diff of docs/ since review 70 and a `git grep` of README.md, docs/guides, docs/design and docs/contributing for each mechanism. **An answer that a reader got was written on the page that gives it, not on the page that says who has none**: `what-the-viewer-answers.md` still gave R5 to R8 no place to look, though `snapshot --list`, `--aggregate` and core-hours serve them (`UX-3731`, `UX-3735`). `cli.md` said that an earlier run directory's files go when the build begins; they stand aside until it ends (`UX-3752`). `json-contracts.md` had an element in one run or in both, without the two values for one that a run did not build (`UX-3777`), and a price a day in agent-hours alone (`UX-3735`). `jobserver.md` pasted a line with a task number that no output prints now (`UX-3733`). Missing: who a sandbox is not given to (`UX-3580`, `UX-3581`), in `tools-native_trace.md`, and in `CHANGELOG.md` the captures' and `compare`'s changes. **Not read**: the rows' code beyond their Outcomes, except round 327's; the spec; `viewer.md` and `styleguide.md` beyond grep hits; of the pasted blocks only the one in `jobserver.md` was run again, on another capture. |
| 72 | 2026-12-27 | 2207 | no row filed; one stale and six missing statements fixed, one left - the 26 rows closed since review 71 (`UX-1680`, `UX-1844`, `UX-1848`, `UX-2042`, `UX-2044`, `UX-3293`, `UX-3622`, `UX-3662`, `UX-3741`, `UX-3743`, `UX-3744`, `UX-3771`..`UX-3774`, `UX-3776`, `UX-3778`, `UX-3781`..`UX-3783`, `UX-3826`..`UX-3828`, `UX-3920`, `UX-3921`, `UX-3940`), read as their Outcomes, the diff of docs/ since review 71 and a `git grep` of README.md, docs/guides and docs/design for each mechanism. **A file that got new fields was described anew on the page of its flag and not in the two lists of files**: `host-samples/v1` was memory, swap and CPU in `json-contracts.md`, and is memory and swap in `architecture.md`; it holds the network and the disks too (`UX-3744`). The second is left for the next task that edits that page, since each edit of it needs a task of its own to credit. Missing: `capture-workflow.md` did not say that a published capture's report is used where it lies (`UX-1680`); `roles.md` had no line for R5 on what a disk or another machine took. In `CHANGELOG.md`, four: both of those, what a make with a `MAKEFLAGS=` word does with no gate and which makes the report stopped naming (`UX-2042`, `UX-1848`, `UX-2044`, `UX-3920`, `UX-3921`), and the report's memory and time (`UX-3782`, `UX-3293`, `UX-3781`). **Not read**: the rows' code beyond their Outcomes, except round 336's two; the spec; `viewer.md` and `styleguide.md` beyond grep hits; no pasted block was run again. |
| 73 | 2026-12-27 | 2223 | no row filed; two stale and four missing statements fixed, one of review 72 still left - the 16 rows closed since review 72 (`UX-1383`, `UX-1830`, `UX-3381`, `UX-3661`, `UX-3666`, `UX-3668`, `UX-3742`, `UX-3746`, `UX-3750`, `UX-3779`, `UX-3923`, `UX-3941`, `UX-3942`, `UX-3980`, `UX-4007`, `UX-4100`), read as their Outcomes, the diff of docs/ since review 72 and a `git grep` of README.md, docs/guides, docs/design, docs/contributing and `examples/ci` for each mechanism. **A thing said not to be measured stayed said after it was**: `jobserver-protocol.md` listed the two rows that make and ninja now write (`UX-3742`), and a page earlier still had their wait as not recorded. `fixing-guide.md` held `UX-1383` open. Missing: `roles.md` had no line for R5 on who held or waited for the pool's slots, nor for R7 that a capture keeps its release (`UX-4007`); `pilot.md` told of the build's type and variant and not that its kit sets no release; `fixing-guide.md`'s map had the failed-tests reader without the rows it names (`UX-3750`). `architecture.md`'s samples are memory and swap there still (review 72): no task has edited that page since. **Not read**: the rows' code beyond their Outcomes, except round 342's; the spec; `viewer.md` and `styleguide.md` beyond grep hits; no pasted block was run again. |
| 74 | 2026-12-29 | 2250 | no row filed; three stale and two missing statements fixed - the 27 rows closed since review 73 (`UX-2412`, `UX-2470`, `UX-3943`, `UX-3960`, `UX-3961`, `UX-4000`..`UX-4006`, `UX-4008`, `UX-4009`, `UX-4020`, `UX-4021`, `UX-4040`, `UX-4101`, `UX-4120`, `UX-4140`, `UX-4141`, `UX-4160`, `UX-4180`, `UX-4181`, `UX-4183`..`UX-4185`), read as the head of their Outcomes, the diff of docs/ and `examples/` since review 73 and a `git grep` of README.md, docs/guides, docs/design, docs/contributing and `examples/ci` for each mechanism. **The rule for which earlier builds count reached the page that states it, and not the lines that only use it**: `viewer.md` still drew a run against "the run before", README's first commands against "the last run that built something". Missing: `pilot.md` said that `@class` is the newest build and not that it passes over a slow one (`UX-4160`); `real-project.md`'s `prune --keep 5` left out the last run of each class, kind and host (`UX-4021`). `architecture.md`'s samples, left by reviews 72 and 73, get CPU, network and disks in the 0.10.0 cut (`UX-4163`), whose commit its log can credit. `release-trend` was run on a store: with no type, an unknown type and no project it exits as `cli.md` says; its schema's keys are all in `json-contracts.md`. **Not read**: the CHANGELOG, which the 0.10.0 cut writes next; the spec; the unchanged parts of the guides beyond grep hits; no guard was run for a figure that one derives. |
| 75 | 2026-12-30 | 2273 | no row filed; three stale and eight missing statements fixed - the 22 rows closed since review 74 (`UX-2696`, `UX-3747`, `UX-3770`, `UX-4142`..`UX-4144`, `UX-4161`, `UX-4162`, `UX-4182`, `UX-4200`, `UX-4220`..`UX-4222`, `UX-4240`, `UX-4260`, `UX-4261`, `UX-4281`, `UX-4282`, `UX-4300`, `UX-4302`, `UX-4320`, `UX-4360`), read as the head of their Outcomes, the diff of docs/ and `examples/` since review 74 and a `git grep` of README.md, docs/guides, docs/design, docs/contributing, `.claude` and `examples/ci` for each mechanism. **The new gate reached the pages of the comment and the pilot, and not those that list the gates**: `cli.md` gave exit 4 two causes and said that one total is all that is gated, and its efficiency section, README, `real-project.md` and `areas/bga.md` did not say that the efficiency gate judges builds of the same elements only (`UX-4142`). `areas/tools-native_trace.md` called the hook's reading the only CPU time anywhere (`UX-4320`); the verify skill and README had `make lint` without shellcheck (`UX-3747`). `roles.md` lacked the element gate and `pilot-results` for R4, `ci-comment.md` two of the four causes for judging by the clock. `architecture.md`'s row of `bga compare` gets the gate in the 0.11.0 cut (`UX-4340`), whose commit its log can credit. No page still holds reviews back from `PILOT_ENFORCE`; the limits in the prose are those of `by_element.py`. **Not read**: the CHANGELOG, which the cut writes next; the spec and the unchanged parts of the guides beyond grep hits; no pasted block was run again. |
| 76 | 2026-12-30 | 2299 | no row filed; three stale and two missing statements fixed - the 26 rows closed since review 75 (`UX-1405`, `UX-2282`, `UX-3748`, `UX-4280`, `UX-4301`, `UX-4321`, `UX-4340`, `UX-4341`, `UX-4380`, `UX-4381`, `UX-4420`, `UX-4421`, `UX-4443`..`UX-4446`, `UX-4480`..`UX-4489`), read as their closed lines, the heads of nine Outcomes that change what a user reads, the diff of docs/ since review 75 and a `git grep` of README.md, docs/guides, docs/design, docs/contributing, docs/cases, `.claude` and `examples` for each mechanism. **What the comment and the gate no longer do was put right on the comment's own page, and `cli.md` still said the old thing**: that the comment lists the elements a change moved onto the critical path, whatever the two runs built (`UX-4380`); that a low confidence of either run opens the gate, the element gate among them (`UX-4341`); that a replay knows nothing of CPU, where `--plane2` takes off the wait for a core (`UX-1405`). Missing in `roles.md`: the program behind the added CPU time for R4 (`UX-4381`), the build drawn over its time for R1 (`UX-4482`). Run again: `analyze/v7` has 67 top-level properties and there are 35 contracts, as `architecture.md` says; "chain-bound, not scheduler-bound" in README and `real-project.md` is still a line the tool prints. **Not read**: the rows' code; the spec; the styleguide beyond grep hits; the test-only rows beyond their closed line; no other pasted block was run again. |
| 77 | 2026-12-31 | 2325 | no row filed; six incomplete or missing statements fixed - the 26 rows closed since review 76 (`UX-4342`..`UX-4344`, `UX-4440`, `UX-4460`..`UX-4469`, `UX-4490`..`UX-4492`, `UX-4520`..`UX-4523`, `UX-4540`, `UX-4600`..`UX-4603`), read as the heads of their Outcomes and a `git grep` of README.md, docs/guides, docs/design, docs/contributing, docs/cases, `.claude` and `examples` for each mechanism. **No sentence was reversed; six said less than the code does**: that the critical path passes over what a cached element was made from (`UX-4468`), that a stopped build is refused as a failed one is (`UX-4469`), both in `cli.md`; that a build's log also ends with its FAILURE line (`UX-4467`, `areas/tools-native_trace.md`); that `cores_busy` goes by the kernel's count where that is more (`UX-4464`, `json-contracts.md`); that a table of 12 rows is not cut (`UX-4491`, `viewer.md`); that `can enforce` wants builds of 30 s (`UX-4342`, `cli.md`). Run again: `analyze/v7` has 67 top-level properties and there are 35 contracts, as `architecture.md` says. **Not read**: the rows' code; the spec; the styleguide beyond grep hits; the test-only rows beyond their headers; no pasted block was run again. |
| 78 | 2026-12-31 | 2352 | no row filed; seven stale statements fixed - the 27 rows closed since review 77 (`UX-3727`, `UX-4494`..`UX-4499`, `UX-4524`, `UX-4604`, `UX-4620`..`UX-4635`, `UX-4640`, `UX-4642`), read as the heads of their Outcomes, the diff of docs/guides and docs/design since review 77, `viewer.md` to its ceilings table against an export of `tests/fixtures/macro_micro/run` in a browser, and a `git grep` of docs/ and README.md for each mechanism. **The page moved and its guide kept the old places beside the new ones**, six in `viewer.md`: that the evidence header and a waterfall of the time stand above the sections, where they are in the chapters on trust and on time (`UX-4496`, `UX-4626`, `UX-4635`); that the rail groups by `decide`, `act`, `prove`, where it lists the chapters; that a row carries a link called *Inspect*, and that it opens Perfetto; that elements are a list of rows of their own (`UX-4620`); that the drawn path is boxes sized by share (`UX-4623`). One in `json-contracts.md`: where the *Why #n* folds stand (`UX-4624`). Run again: `analyze/v7` has 67 top-level properties, as `architecture.md` says. **Not read**: the rows' code beyond the viewer; the spec; the styleguide beyond grep hits; `viewer.md` below its ceilings table; no pasted block was run again. |
| 79 | 2027-01-01 | 2376 | `UX-4681` (Low) filed; twenty-two stale and four missing statements fixed - the 24 rows closed since review 78 (`UX-4525`, `UX-4561`, `UX-4641`, `UX-4643`, `UX-4650`..`UX-4665`, `UX-4670`..`UX-4673`), read as the heads of their Outcomes, `viewer.md` whole against an export of `tests/fixtures/macro_micro/run` and a served store of two runs in a browser, and a `git grep` of README.md, docs/guides, docs/design, docs/contributing and `.claude` for each mechanism. **The page was replaced and its guide still told of the one before**, seventeen times in `viewer.md`: the rail, its jump box and its picker, where the header holds the search and the **⋯** menu (`UX-4654`); the band and the trend as dots and crosses, where they are bars; an evidence header; a chapter *What if I change this?*; labels that the buttons no longer have; chips and a popover that are drawn nowhere (`UX-4681`). The same in `json-contracts.md`, `what-the-viewer-answers.md`, `areas/bga-viewer.md`, `architecture.md`, and in the styleguide's §3h, which bound the page to the old rail. Missing in `viewer.md`: the recipe's page (`UX-4665`), the page of all builds (`UX-4661`, `UX-4663`) and the header's tools; in the fixing guide, how a file that no tier names is placed (`UX-4641`). Run again: `analyze/v7` has 67 top-level properties, there are 35 contracts and 35 viewer modules, as `architecture.md` says; `bga whatif --left` is in `cli.md` as its `--help` has it. **Not read**: the rows' code beyond the viewer; the spec; the styleguide beyond grep hits; the Perfetto sections of `viewer.md` and its dated measurements; no pasted block was run again. |

### Review 11 — 2026-09-02

Twenty-six rows since review 10, which is what tripped the cadence —
round 75's tail and all of round 76. Run against `architecture.md`, the
three guides, and the eight published contracts.

**1. Does the code still do what it says?** The window shipped one CLI
change: `bga baseline --exclude` (`UX-96`). `architecture.md:56`
describes the command as "refusing a set whose captures are not
comparable", which is still what it does — the table carries one line
per command, not per option, so it is not wrong. The chapters this
window touched are `capture-workflow.md`'s cold-mode paragraph, which
`UX-96` corrected from the same measurement that falsified it, and
`real-project.md`'s Step 3, rewritten by `UX-511`.

**2. Does every published contract have a home?** Eight schema ids
against both inventories:

```text
analyze/v4   architecture=4 spec=4      store/v1            architecture=1 spec=2
blast/v2     architecture=1 spec=2      store-aggregate/v1  architecture=1 spec=2
compare/v2   architecture=1 spec=2      sweep/v1            architecture=1 spec=2
correlate/v2 architecture=1 spec=2      whatif/v1           architecture=5 spec=2
```

None is zero, and no contract version moved this window.

**3. Is any figure invalidated?** One, and it is this round's own doing.
`UX-507` emptied the `unclassified` bucket, and `UX-501`'s Outcome
states "**223 of the 489** closed rows predate the header" as a fact
about the tree. Filed as `UX-517`. `git grep -n '223 ' -- docs README.md`
returns one other hit and it is the task id `UX-223`.

**4. What shipped since the last review that no document names?**
`--exclude` reaches `docs/design/capture-workflow.md` and nothing else.
That document's own header says it is *not* the usage guide and points
a CI owner at `ci-comment.md` — which teaches a `bga baseline` block
that exits 6 on this repository's published refs and offers no next
line. Filed as `UX-516`.

**5. Does each document's own "last updated" claim match reality?** No
document carries one:

```text
architecture.md      claims: none   git: 2026-09-01
ci-comment.md        claims: none   git: 2026-08-28
real-project.md      claims: none   git: 2026-09-02
capture-workflow.md  claims: none   git: 2026-09-02
fixing-guide.md      claims: none   git: 2026-09-01
README.md            claims: none   git: 2026-09-02
```

Nothing to contradict, which is the answer `UX-492` and `UX-511` chose
deliberately: the blocks carry a capture's date rather than the file's.

**Produced no code**, per this document's own rule. Both findings are
filings.

### Review 3 — 2026-08-25

Twenty-seven rows closed since review 2, which is what tripped the
cadence. Run against `docs/design/architecture.md`, the three guides
and the seven published contracts.

**1. Does the code still do what it says?** The CLI table checked
against `cli.create_parser()`: twelve subcommands, twelve rows, plus
the alias row `UX-67` added — no drift. The viewer section checked
against `bga/viewer/`: the schema-driven claim, the width rule and the
presets are all still what the modules do, and the chapters `UX-286`
added were missing from it and were written in by `UX-247` the same
day.

**2. Does every published contract have a home?**

```text
contract              named in architecture.md   named in a guide
analyze/v2                     4                        2
blast/v1                       1                        1
compare/v1                     1                        1
correlate/v1                   1                        1
store-aggregate/v1             1                        1
store/v1                       1                        1
whatif/v1                      3                        0
```

Six of seven are reachable from a guide. `whatif/v1` is not — the
*command* is documented in two guides and the *contract* in none, so a
consumer holding a payload stamped with it has nowhere to look. Filed
as `UX-295`.

**3. Is any figure invalidated?** One, and it was this round's own:
`UX-285` and `UX-286` recorded their after-measurements against
"macro_micro" when the export measured was the golden
`mixed_task_kinds` fixture. Corrected in place, with a note in `UX-285`
saying so — the two fixtures are different documents and a reader
comparing rounds would have been comparing two runs.

Direction 13's own figures (48 sections, 18.8 and 20.1 screens) are
*not* invalidated: they are dated round-38 measurements and the round
that moved them is named beside them.

**4. What shipped since the last review that no document names?** The
inventories: `bga --help` (twelve subcommands, nineteen aliases),
`schemas.names()` (seven contracts) and the twenty-seven closed rows.
The commands and contracts are covered. The **modules are not** — the
architecture names `app.js` and `chapters.js` and none of the other
ten viewer modules, including the 2,411-line `views.js` that draws
every section. Filed as `UX-294`.

**5. Does each document's "last updated" claim match reality?**
`architecture.md` claims 2026-08-25 and was last changed 2026-08-25.
It is still the only document making the claim, which is what `UX-247`
recorded — and that clause is now guarded rather than checked by hand,
which is why this review could answer it in one command.

**No code was written in this review.** `UX-294` and `UX-295` are the
output, plus this row.

### Review 1 — 2026-08-23

The first one, run against `docs/design/architecture.md` and the three
live guides. Three findings, each measured:

**The architecture's CLI table is two subcommands behind.** Checked
against `cli.create_parser()`:

```text
subcommands in `bga --help`, absent from "## Real current CLI surface":
  blast    (shipped round 19, UX-172)
  whatif   (shipped round 28, UX-230)
```

`--explain` (`UX-229`) appears nowhere in the document either, although
the provenance mechanism it prints is described. Filed as `UX-245`.

**The end-to-end guide never reaches the command for its own last
step.** `docs/guides/real-project.md` walks capture → read → go inside
→ join → act → gate, and `bga whatif` — which prices the act step — is
named nowhere in it. Filed as `UX-246`.

**The architecture's own Verification Log is stale about itself.** It
says *"Updated 2026-08-18 (after `UX-76`)"*; `git log` says the file
was last written on 2026-08-23, with five commits touching it since
that line was written. A log that does not move when the document does
is worse than no log, because it is read as a claim. Filed as `UX-247`.

**What was checked and found current:** every published schema id
appears in spec Part 32.5 and the architecture inventory (guarded since
`UX-233`); the three planes' chapters match the modules they name; the
33% five-capture noise figure and the band derived from it are the ones
the round-9 audit measured; `docs/guides/cli.md` names every subcommand
and every `tools/` alias. `optimization-walkthrough.md` names almost no
command, which is correct — it is a tombstone pointing at
`real-project.md` (`UX-139`), not a guide.

### Review 2 — 2026-08-24

Twenty-six rows closed since review 1 — `UX-248`..`UX-272`, the
contract-versioning round, the first recorded release, and rounds 34-36
of the viewer axis. Run against `docs/design/architecture.md` and
`docs/contributing/fixing-guide.md`. Two findings, and one recurrence.

**The rule that draws every nested value is written in one task file.**
Round 36 replaced 34 `<details>object</details>` cells with a rule that
chooses inline / bounded table / fold by **width, not depth**, and it
now governs every object- or array-valued field in every published
schema. Where a maintainer would find it:

```text
$ git grep -c "width, not depth" -- docs/
docs/backlog/scenarios/UX-0267-...md:1
```

The architecture's viewer chapter describes the *hint* half of
schema-driven rendering in detail — `bga:quantity`, `bga:columns`,
`bga:rail` — and says nothing about what becomes of a field's value, so
a schema author reading the chapter learns that adding a field is free
and does not learn that its shape decides its rendering. Same shape as
`UX-244`. Filed as `UX-273`.

**The context map is guarded on `bga/` and `tools/` and nowhere else.**
`UX-239` regenerated §6 of the fixing guide and gave it a guard;
`_real_modules()` globs two roots, so the **Tests and docs** block has
been unguarded prose ever since, and it has drifted exactly as far as
an unguarded figure does:

```text
map says                                    tree says
tests/unit/  218 files, ~3,100 tests        240 files, 3,327 tests
closed.md    the 233 closed rows            263 closed rows
entries named under tests/:  5              real entries:  12
```

The seven absent entries include both harnesses this axis just built —
`tests/dom_shim.mjs` (`UX-264`) and `tests/cdp.mjs` + `tests/browser.py`
(`UX-257`) — so a session that needs to assert something about the page
is pointed at neither, which is how twenty-five inline shims got
written in the first place. Filed as `UX-274`.

**`UX-247` recurred, wider.** The architecture's Verification Log still
opens *"Updated 2026-08-18 (after `UX-76`)"*; `git log -1 --date=short`
now says `2026-08-24`, with **12** commits touching the file since that
line was written — five at review 1. The finding is unchanged and the
gap grew by six days and seven commits while the item sat open, which
is the argument for its clause 2 (guard the mechanical half) rather
than for re-editing the date by hand a third time.

**Review 1's three findings are all still open** (`UX-245`, `UX-246`,
`UX-247` — all 🔴). A review that files and never closes is a review
that produces a longer list, not a truer document; that is a fact about
this round's ordering rather than a finding, but the next review should
read it as one if it is still true.

**What was checked and found current:** the contracts table names all
nine published schemas and the mechanical half is guarded
(`test_the_documents_keep_up_with_the_contracts.py`, 6 passed); the
`producer` block and the release mechanism (`UX-249`..`UX-252`) reached
`architecture.md`, `docs/guides/cli.md` and
`docs/contributing/release-guide.md`; the viewer chapter's CSP
paragraph is current to `UX-265`, naming the pre-flight, the private-
network header and the style-attribute consequence, which is round 34's
work correctly landed in prose; the `bga/` and `tools/` halves of the
context map pass their guard (7 passed) and gained `contracts.py`,
`producer.py` and `bga_release_notes.py` in the rounds that shipped
them. `UX-245`'s measurement is unchanged — `bga blast` and `bga whatif`
are still the two rows the CLI table lacks, and `--explain` still
appears nowhere — so it needs no re-filing, only doing.

### Review 4 — 2026-08-26

Twenty-eight rows closed since review 3, which is what tripped the
cadence — and it tripped mid-round, on the closure of `UX-315`, which
is the mechanism working: the trigger is a number in the tree rather
than a memory.

**1. Does the code still do what it says?** The CLI table checked
against the parser and against `bga --help`, by running every command
the table names and every command the tool has:

```text
rows in the architecture's table   18   all name a real command
commands that work                 20
missing from the table              2   bga view, bga timeline
```

Filed as `UX-322`. It is a recurrence of `UX-245` — the same table, two
commands behind, three reviews later — and this time the two missing
are `bga view`, the entry point for the whole viewer axis from `UX-193`
to `UX-320`, and `bga timeline`, `UX-298`'s native Perfetto emitter.
Both are named in the document's prose and absent from the list built
to be read as a list. The filing asks for a guard as well as the rows,
because a hand-maintained table against a parser that knows the answer
will drift a fourth time.

**2. Does every published contract have a home?**

```text
contract              architecture   guides
analyze/v2                      4        2
blast/v1                        1        1
compare/v1                      1        1
correlate/v1                    1        1
store-aggregate/v1              1        1
store/v1                        1        1
whatif/v1                       5        1
```

Seven of seven, both columns. Review 3's one finding here — `whatif/v1`
documented as a command and not as a contract — is closed by `UX-295`,
and this is the check confirming it.

**3. Is any figure invalidated?** One, and it is the round-41 claim
this round spent two items on. `docs/audits/round-41.md` line 86 still
states, unqualified, that "175 KB of the 196 KB page is commented
JavaScript, because `--export` inlines modules verbatim". Both halves
are false: `_uncommented` has stripped comments since `UX-205`,
`UX-320` measured the page at 89% code, and `UX-307` this round
removed what was actually left — 153 B. Nothing in the file marks it.
Filed as `UX-323`.

It is not an inert error. It is the stated reason the `UX-287` ratio
threshold went 4x → 3.5x, and the threshold has since moved again to
3.3x — twice restated against a misattributed cause. `architecture.md`
was checked and is **not** affected: it reports the falsification
rather than repeating the claim.

**4. What shipped since the last review that no document names?** The
inventories: `bga --help` (20 commands), `schemas.names()` (7
contracts) and the twenty-eight closed rows. The contracts are
covered; the commands are `UX-322`. The viewer module map, which
review 3 filed as `UX-294`, gained `tablefocus.js` in round 44 and it
was written into the map in the same round — so the guard `UX-294`
produced is holding, which is what a closed finding should look like
one review later.

**5. Does each document's "last updated" claim match reality?**
`architecture.md`'s Verification Log carries a round-44 entry dated
2026-08-26 and the file was last changed 2026-08-26. It remains the
only document making the claim, and `UX-247`'s guard now checks it
rather than a reviewer doing so by hand — this review confirmed the
guard is in the suite and green rather than re-deriving its answer.

**No code was produced by this review**, per the rule above. The two
findings are filings.

### Review 6 — 2026-08-29

Thirty-three rows closed since review 5 — the furthest past the bound
of any review so far, because round 61 landed eight items before the
guard was answered. Run at 379 closed rows, against `bga/`, `tools/`,
the architecture document, the specification's Part 32, the docs index
and the four guides.

**Checklist item 5 — currency claims.** Clean. Neither
`docs/design/architecture.md`'s `2026-08-16` nor `docs/README.md`'s
`2026-08-15` is a "last updated" claim: the first dates an audit round
and the second a closed tracker. No document asserts a currency it
does not have.

**Checklist item 3 — invalidated figures.** Clean, and one moved
correctly. `git grep` on the figures round 61 changed — the two export
bounds and the contract count — found each restated where it lives and
quoted nowhere else. `docs/README.md`'s "Eighteen ids" was the one
count in prose and moved to twenty with the table it counts, held by
`test_the_count_matches_the_inventory`.

**Checklist item 4 — what shipped that no document names.** Four
capabilities: `resource_pressure` and `process_outcomes` (`UX-379`,
`UX-378`), the redundancy findings cap (`UX-375`) and the census's
unassessable count (`UX-376`). Three are the page half of `UX-383`,
already filed. The fourth is a documentation gap of the same shape and
is folded into `UX-386` below, because the sentence that would have to
name them is the sentence that finding is about.

**Checklist item 2 — is the prose around each contract still true?**
One finding, `UX-386`. Two documents call `plane2/v2` "per-element
reductions"; measured on the committed fixture, 3 of its 24 top-level
keys are element-keyed. The sentence has been wrong since `UX-297`
retired the per-process record list — "and nothing else" was about what
was removed and reads as a claim about the shape of what is left — and
`UX-378`/`UX-379` moved the ratio further in the round that found it.

**Checklist item 1 — does the code still do what it says?** One
finding, `UX-387`. `tools/dev_close_task.py --check` is the fast
command a contributor runs before committing a closure and it does not
check the property `UX-131` created it for: reproduced deliberately,
a tree with a task file at 🔴 and its index row at 🟢 gets
`0 problem(s)` from `--check` and a failure from the suite. Round 61
hit it live on `UX-382`.

**What this review did not do, and did.** A review produces no code.
It produced none. But the full-suite run it started with was red on six
clauses — all of them round 61's own, and all of them invisible to the
targeted runs each item had been verified with — and those were fixed
in their own commit before the review's own findings were filed. The
distinction the log cares about: the fixes are the round's, the
findings are the review's.

### Review 5 — 2026-08-28

Twenty-eight rows closed since review 4, which is what tripped the
cadence — on `UX-344`'s closure, mid-round again. Run against
`docs/design/architecture.md`, `docs/design/roles.md`, the three
guides, `docs/README.md` and the eight published contracts.

**1. Does the code still do what it says?** The CLI table is now
guarded (`test_the_architecture_names_the_commands.py`, `UX-322`'s
answer to three reviews of the same drift): 21 rows, 21 commands, and
the guard is green in the suite rather than re-derived here. The
viewer chapter was read against `bga/viewer/` after the round that
moved most of it, and one sentence does not survive the module:

```text
$ node -e 'import("./bga/viewer/chapters.js").then(
      m => console.log(m.CHAPTERS.length, m.CHAPTERS.map(c => c.id).join(",")))'
8 decide,change,compare,time,machine,elements,believe,run

architecture.md:718   groups them into seven chapters
```

Filed as `UX-352`. It has been eight since `3c4a96b`, the commit that
introduced the module and wrote the sentence, so this is not drift —
the number was never true, and three reviews read past it. The filing
asks for a guard rather than a correction, on the same argument
`UX-322` made: a count in prose is read by nothing but a human.

**2. Does every published contract have a home?**

```text
contract               architecture   guides
analyze/v4                        4       12
blast/v2                          1        2
compare/v2                        1        1
correlate/v2                      1        3
store-aggregate/v1                1        1
store/v1                          1        2
sweep/v1                          1        1
whatif/v1                         5        2
```

Eight of eight, both columns — `sweep/v1` is new since review 4
(`UX-339`) and arrived documented. The prose check found the other
finding: `docs/design/roles.md`'s "bga today" column serves role R2
with `correlate/v1`, which `UX-341` superseded in round 51. Every
other document says v2, or says v1 is read-never-written; this one is
present tense and points a reader at a payload nothing writes. Filed
as `UX-353`, with the guard's population widened to the one design
document that names a contract id — which is why the mechanical half
missed it.

**3. Is any figure invalidated?** Two candidates, one of them a
finding. `architecture.md`'s chapter bullet also carries "forty-eight
sections averaging 0.24 screens" and "18.51 screens to 18.10", which
`UX-347` moved a long way — but both are attributed to `UX-286`,
round 39, and a dated measurement a later round moved is a record.
The chapter count in the same bullet is not dated and is `UX-352`.

The second candidate is this document. Review 4's own text says the
page/data ratio threshold "has since moved again to 3.3x"; it is
**2.8x** now, moved by `UX-342`'s reclassification and this round's
`UX-348`. That sentence is a dated row in a log rather than a claim
about today, so it is not re-filed — but the current number is written
here, where the next review will read it, and
`tests/unit/test_the_report_you_can_attach.py` carries the split that
justifies it round by round.

**4. What shipped since the last review that no document names?** The
inventories: `schemas.names()` (8 contracts, all homed, see above),
the architecture's command table (guarded), and the twenty-eight
closed rows. `analyze` went to **v4** this round (`UX-344`) and the
version reached `architecture.md`'s contracts table, the spec's Part
32 registry, `docs/README.md`, `CHANGELOG.md` and two guides in the
same round. The viewer module map and the `bga/`/`tools/` context map
pass their guards (37 passed), and `bga/viewer/` gained no module this
round — the three items moved code inside the ones that exist.

**5. Does each document's "last updated" claim match reality?**
`architecture.md`'s Verification Log is still the only document making
the claim; its newest entry reads "Updated 2026-08-28 (after
`UX-344`)" and `git log -1 --date=short` on the file returns
2026-08-28. `UX-247`'s guard checks this, and this review confirmed
the guard is in the suite and green rather than re-deriving it.

**No code was produced by this review**, per the rule above. The two
findings are filings.

## Review 7 — 2026-08-29, at 406 closed rows

Input: the twenty-seven rows closed since review 6 — round 63's tail
(`UX-383`–`UX-387`) and the whole of round 64 (`UX-388`–`UX-410`, plus
`UX-400`, `UX-401`, `UX-402`, `UX-404`). The axis of the round is the
*reader*: what reaches a browser, what a control does, and what a guard
freezes.

**1. Does the code still do what it says?** The two chapters this
round moved under are `The viewer axis (rounds 21-26)` and
`The published contracts`. Opened both against the modules they name.

The viewer chapter's `bga view` bullet describes the server's document
table and says "**two** endpoints take a parameter -
`blast.json?target=` and `whatif.json?elements=`". `tools/bga_view.py`
now has three: `UX-394` added `?run=<stamp>`, which builds and caches
another snapshot's documents on demand. The chapter is not wrong about
the two it names; it is a count that a round moved. Filed as
**`UX-416`**, with the guides that carry the same sentence.

The contracts chapter's `analyze/v4` row survives `UX-407`, which
published `restructuring` into that document: the versioning rule
written three paragraphs below the table says an *addition* does not
bump the version, and the row describes what the contract is for
rather than enumerating its keys. Not filed.

**2. Does every published contract have a home?** Eight printable
contracts, twelve unprintable or superseded, and the mechanical half is
green:

```text
$ PYTHONPATH=. python3 -m pytest \
    tests/unit/test_the_documents_keep_up_with_the_contracts.py -q
8 passed in 0.21s
```

The prose around each was re-read. `plane2/v3`'s row still counts "21
of its 24 top-level blocks answer for the whole run and 3 are keyed by
element uid"; `bga/plane2.py`'s `DESTINATIONS` now declares 25 entries
and `resource_pressure` is declared-and-absent from the committed
fixture by design, so the row's 24 is the number a capture writes and
the two are consistent. Not filed.

**3. Is any figure invalidated?** Yes, and it is the biggest single
drift this cadence has caught. `docs/guides/cli.md`'s `--export`
section says:

> Measured on `examples/06`'s real 46 s two-plane capture: **158 KiB**,
> of which the page is 90,611 B.

Re-measured on a fresh 28 s two-plane capture of the same project,
taken by `UX-402`'s journey guard:

```text
example 06 cold export: total=518,578 B (506 KiB)
  source (modules+css) = 282,247 B
  contract (schemas)   =  81,681 B
  data (payload+trace) = 154,650 B
```

3.2x the total and 3.1x the page — and a third term the sentence has no
word for, the embedded contracts, which `UX-342` split out in the guard
and `UX-404` grew again this round. Filed as **`UX-417`**.

The page/data ratio review 6 recorded as "2.8x" now reads 3.81
(source over data, `macro_micro`) and 15.06 on `golden`, which is the
same story from the other end: the source half grew by six rounds of
viewer work while the golden fixture's data did not. That sentence sits
in a dated log row rather than as a claim about today, so per review
4's own precedent it is not re-filed — the current numbers are written
here, where the next review will read them.

**4. What shipped since the last review that no document names?** The
inventories: `schemas.names()` is eight and all eight are homed (item 2
above); `bga --help` gained no subcommand this round. Of the
twenty-seven closed rows, the capability that reaches no document is
`UX-394`'s run selector — filed above as `UX-416`. Two guards' own
declarations are new and internal (`TERMINAL_ONLY` in `app.js`,
`CONTRACT_RUNS` in the unit census) and are documented where they live,
which is the rule for a mechanism no user meets.

**5. Does each document's "last updated" claim match reality?**
`architecture.md`'s Verification Log is still the only document making
the claim. Its newest entry reads "Updated 2026-08-25 (after
`UX-296`)"; `git log -1 --date=short -- docs/design/architecture.md`
returns **2026-08-29**. The file moved this round without the log
gaining an entry — which `UX-247`'s guard permits, because the guard
asserts the newest *dated* entry is not in the future rather than that
every edit adds one. Recorded here rather than filed: the entries are
re-groundings, not a changelog, and this round re-grounded nothing in
that document.

**No code was produced by this review**, per the rule at the top. Both
findings are filings.

## Review 8 — 2026-08-30, at 432 closed rows

Input: the twenty-six rows closed since review 7 — round 68's tail
(`UX-411`–`UX-420`), round 69 (`UX-421`–`UX-428`, `UX-432`, `UX-439`)
and round 70 so far (`UX-441`, `UX-442`, `UX-431`, `UX-434`, `UX-430`).
Two axes: **the instrument that checks the suite** (the drift gate, its
reference, its log) and **the trace the handoff carries**.

**1. Does the code still do what it says?** The chapters these rounds
moved under are the viewer/Perfetto boundary and the published
contracts. Opened `tools/bga_timeline.py` against the flow paragraph at
`architecture.md:1117`, which names `dependency_edges` /
`_plane1_flows` / `_plane2_flows`: all three still exist and still do
what the paragraph says, and `_plane1_flows`'s return changed shape
this round (`UX-431`) without changing what the paragraph claims about
it. The streaming-render paragraph at line 663 — "the timeline is
*offered* from a file test and rendered at the first request for its
bytes" — is still exactly true, and is the reason `UX-443` had to be
filed rather than fixed.

**2. Does every published contract have a home?**
`test_the_documents_keep_up_with_the_contracts.py` is green over eight
schemas. The prose: `docs/spec/trace-dictionary.md` gained two
sentences this round (`UX-434`) stating that `depth` collides with
`slice.depth` and that `on_critical_path` is the text `true`/`false` —
both are facts a reader writing a query needs and neither was there
before, which is the half a mechanical guard cannot check.

**3. Is any figure invalidated?** One, and it is this round's own debt.
`docs/design/styleguide.md` §3g opens "`tools/bga_view.py:601` carries
**the only bound** the Perfetto handoff has", and `docs/guides/cli.md`
publishes the export ceilings as a two-row table whose second row calls
the trace's byte figure "the only part either ceiling singles out".
`UX-430` added a third bound, in tracks, five hours earlier. Both
sentences were true when written; neither is now. Filed as **`UX-446`**
rather than annotated in place, because the fix is a table that cannot
fall behind the constants again rather than one more sentence.

`git grep` over the other figures round 70 moved — the two export
bounds, the page half, `flows_dropped` — finds each quoted only where
it was measured, and §4e's `flows_dropped` example is a quotation of
the defect with a "closed in round 70" note beside it.

**4. What shipped since the last review that no document names?**
`bga --help`'s twelve subcommands are all in `cli.md`; `schemas.names()`
is eight and all eight are homed. Two mechanisms are not:

- `TRACE_TRACK_BUDGET` — part of `UX-446` above, since the ceiling and
  the table are one fix.
- **The route by which `tests/ci_reference.json` gets refreshed.**
  `UX-420` built the reference, `UX-427` made CI print the numbers and
  `UX-441` moved them into an artifact — and `git grep
  ci-reference-candidate -- docs .claude` returns nothing. The tool
  tells a contributor to "re-record with `--record` and commit" on a
  machine whose seconds `UX-418` established cannot be compared to
  CI's. Filed as **`UX-447`**.

`bga timeline --planes` / `--only-element` are documented (`cli.md`, by
the item that added them); `CI_DRIFT_RUNS`'s rule is in the `verify`
skill; `graph_depth` is a column name inside one query and needs no
home beyond the dictionary row that explains why it exists.

**5. Does each document's "last updated" claim match reality?**
`architecture.md`'s Verification Log is still the only document making
the claim, and its newest dated entry is 2026-08-26 (after `UX-309`)
against a file that moved 2026-08-30. Same reading as review 7's:
`UX-247`'s guard asserts the newest entry is not in the future rather
than that every edit adds one, the entries are re-groundings rather
than a changelog, and this round re-grounded nothing in that document.
Recorded here rather than filed, for the second review running - if a
third repeats it, the convention itself is what needs deciding.

**No code was produced by this review.** Both findings are filings, and
the one that is this round's own §3.10 debt is filed rather than
quietly fixed, so the next round can see that the debt existed.

## Review 9 — 2026-09-01, at 458 closed rows

Input: the twenty-six rows closed since review 8 — round 70's tail
(`UX-441`, `UX-442`, `UX-444`, `UX-445`, `UX-440`, `UX-453`), round 71
(`UX-454`, `UX-449`, `UX-450`, `UX-443`, `UX-448`, `UX-451`, `UX-452`,
`UX-446`, `UX-447`) and round 72 (`UX-457`, `UX-455`, `UX-456`,
`UX-462`, `UX-463`, `UX-464`, `UX-466`). One axis dominates: **where
fixtures come from**, and the instruments that say whether they cover
anything.

**1. Does the code still do what it says?** The chapter these rounds
moved under is the one at `architecture.md:91`, which opens *"One
script in `tools/` is not part of that pipeline and needs no `bst` at
all"* and then describes `gen_synthetic_scale_run.py`. Opened the
module: everything the paragraph says about it is still true — 1202
elements, 14 levels, 16 builders, byte-reproducible under `--seed`.
What is no longer true is the sentence's *first six words*. Round 72
added `tools/bga_gen_project.py`, which is in `tools/`, is not part of
that pipeline, and needs `bst` to build what it writes — the opposite
of the property the sentence generalises. Filed as `UX-472`.

**2. Does every published contract have a home?**
`test_the_documents_keep_up_with_the_contracts.py` is green over eight
schemas. The prose: round 72 nearly added a ninth by accident.
`tools/bga_gen_project.py` first stamped `project-spec/v1`, and
`test_the_contract_inventory_is_derived.py` reddened — `bga.contracts`
walks the `bga` package, so an id in `tools/` needs an owner there
(`UX-248`, and `run_store.OWNED` is the precedent). The right answer
turned out to be that a dev tool's *input* format is not part of the
release surface at all, so it takes a plain `spec_version: 1` and
claims no contract id. That is the mechanical guard doing exactly what
the review is meant to check by hand, one round earlier.

**3. Is any figure invalidated?** One, and it is in the first file
every session reads. `CLAUDE.md`'s tree map says
`docs/backlog/scenarios/   421 task files`; the tree has **468**, and
`closed.md` has 458 rows. Forty-seven out — `UX-132`'s defect in the
day-one summary. Filed as `UX-471`, with the observation that it is
the only figure in that file which decays on every close, so the fix
is probably to remove it rather than to guard it.

Checked and *not* invalidated: `UX-463`'s covering-set table, which
`UX-464` corrected in the same round rather than leaving to a review
(`certified-headroom` moved from T3 to T1, and "five specs for ten
findings" was annotated as looser than it read); and the census
figures, which live only in the rows that measured them.

**4. What shipped since the last review that no document names?**
Four tools: `dev_finding_coverage.py`, `dev_trace_coverage.py`,
`bga_gen_project.py` and `tests/fixtures/topologies.py`'s covering
set. All four are on the fixing guide's §6 context map — that guard
held. None is in `docs/design/architecture.md`, which is the second
half of `UX-472`. `bga --help` gained nothing: all four are dev
instruments, correctly outside the CLI.

**5. Does each document's own "last updated" claim match reality?**
Only this document carries dated rows, and its last row is the one
above. `docs/design/architecture.md` last changed 2026-08-31 and makes
no dated claim about itself. No drift.

**Deliberately not filed.** The trace census reports
`trace.spans[].task_key` as dropped because the trace decomposes it;
that reads like a finding and is not one, and `UX-466`'s docstring
already declares it. A review that filed it would be filing against a
declared limit, which is how a backlog fills with rows nobody can
close.

## Review 10 — 2026-09-01, at 484 closed rows

Input: the twenty-six rows closed since review 9 — round 72's tail
(`UX-465`, `UX-467`, `UX-458`, `UX-468`, `UX-480`, `UX-482`) and round
73 (`UX-459`, `UX-460`, `UX-473`, `UX-477`, `UX-479`, `UX-475`,
`UX-478`, `UX-474`, `UX-484`, `UX-471`, `UX-472`, `UX-481`, `UX-469`,
`UX-470`, `UX-476`, `UX-487`, `UX-486`, `UX-483`, `UX-485`, `UX-488`).
Two axes: **what a plane can capture and what its records carry**, and
**the sentences the graph-shape findings print**. The second is where
both findings are.

**1. Does the code still do what it says?** Three chapters moved under
this round and all three were checked against the modules:

- the spine's counters, `architecture.md:274` — *"the spine records
  `minflt`/`majflt` from the `/proc` read it already did, and
  `inblock`/`oublock` from the task's own"*. Opened `spine.c`:
  `read_cpu_times` parses both fault counts out of the `stat` buffer it
  already read, and `read_io_blocks` reads `/proc/%d/task/%d/io`. True,
  including the word *task's own*, which is the distinction `UX-487`
  had to make after `/proc/<pid>/io` folded in reaped children.
- the trace dictionary's `resource` row against `bga_timeline.py`'s
  `task_resources`: the four queue names and the `UX-469` reference
  are what the emitter writes.
- `what-the-viewer-answers.md` says *seventeen questions*;
  `bga/viewer/questions.js` holds 17. No drift.

**2. Does every published contract have a home?**
`test_the_documents_keep_up_with_the_contracts.py` — 8 passed. The
prose: this round published no new contract id. `dev_plane_capability.py`
and `dev_refresh_analysis.py` claim none, correctly — they are dev
instruments over `tools/` and `tests/fixtures/`, and neither emits a
document anybody consumes.

**3. Is any figure invalidated?** Yes, and by this round's own work.
`UX-0479`'s Outcome says *"golden's 406,000 stands"*; `UX-0469` moved
it to 411,000 hours later in the same round and did not annotate the
earlier file, which fixing guide §3.6 asks for and
`git grep 406,000 docs/backlog/scenarios` would have found. Filed as
`UX-493`.

Checked and *not* invalidated: `CLAUDE.md`'s task-file count, which
`UX-471` removed rather than guarded — the grep is empty, and the fix
held; `macro_micro`'s 458,000, which the tree still carries; and the
finding-census lines, which live only in the rows that measured them
and are dated by the row they sit in.

**4. What shipped since the last review that no document names?** Two
tools, `dev_plane_capability.py` and `dev_refresh_analysis.py`. Both
are on the fixing guide's §6 context map. Neither is in
`architecture.md`, and that is the *stated* policy there — the census
paragraph at `architecture.md:134` says dev instruments "are listed
with the rest in the fixing guide's §6 context map rather than here".
Checked whether the same paragraph's *count* had gone stale, since
that is the shape `UX-472` was filed for one review earlier: it says
"two censuses exist to say what a clone can actually reach" and names
the finding and trace censuses. `dev_plane_capability.py` does not
answer that question — it compares a plane's capability with its
records — so the sentence is still true and is **not** filed. `bga
--help` gained nothing.

**5. Does each document's own "last updated" claim match reality?**
No document outside this one carries a dated self-claim; this one's
last row is the one above. No drift.

**The finding that matters most is in the front door.** `README.md`
introduces its real-project block as *"verbatim"* and then prints, at
line 170:

```text
    Note: 77% of elements have zero slack - this graph is a mesh of near-equal chains, so
```

`UX-475` closed this round and split that slot in two, and **neither**
branch can produce that line any more: `mesh-graph` now carries
`{off_path} of them off the critical path`, and a graph with none
prints `chain-graph` and a different sentence entirely. `UX-326` made
printed sentences contracts; this is one, quoted as evidence, in the
file an outside reader meets first. Filed as `UX-492`. Nothing caught
it because the block came from a real 3614-second freedesktop-sdk run
that no guard can re-run — which is also the hard part of fixing it.

**Deliberately not filed.** `UX-0075` and `UX-0076` quote the same old
sentence, and `planted-defect-walk-round-72.md` quotes it as the defect
it was reporting. All three are inside closed history, where the
sentence is correct as history; §3.6 is about a figure a document
presents as *current*. A review that filed those would be asking a
later round to rewrite the record of what was true when it was
written.

## Review 13 — 2026-09-03, at 560 closed rows

Input: the twenty-three rows closed since review 12 (`UX-538`..
`UX-562`, rounds 80-81), and — the user's brief — every document in
the tree, read against the implementation by five researchers. The
full round is [`round-82.md`](round-82.md); this row answers the
checklist.

**1. Does the code still do what it says?** Where a guard reads the
sentence, yes, to the digit: the CLI table, the contract inventory,
the viewer's 23 rows, the trace dictionary's 37 keys, the spec's Part
32, the README's block. Where none does, no: `architecture.md:3`
counts 75 scenarios, `capture-workflow.md` is three steps and eight
files behind its yml, `ingestion-pipeline.md` confirms its facts on a
`bst` this machine no longer has, the spec's Part 29 is wired to
`None`, and `roles.md` denies a mechanism that shipped two rounds
ago. `UX-569`..`UX-572`, `UX-565`, `UX-580`.

**2. Does every published contract have a home?** Yes — 23 ids in the
spec, the architecture inventory and `docs/README.md`, guarded both
ways, and the 32.6 layout row-for-row against a real capture. What
the guard leaves unheld: 32.1 lists 6 input fields where the loader
reads 24, and 32.4's key list omits four `AnalysisResult` fields
(`UX-568`).

**3. Is any figure invalidated?** Thirteen in the process layer alone
— `analyze/v2` in §3.7, a small tier at 11 s that runs 22 s, "421
task files" in the researcher agent, "fourteen questions",
"twelve contracts", a 34 KB guide at 38 KB (`UX-584`); the question
count three ways in the guides (`UX-576`); two byte figures for one
trace (`UX-578`); spec:1714's "all three" (`UX-566`).

**4. What shipped since the last review that no document names?**
Nothing new in `bga --help` since review 12. Older and unnamed:
`tools/native_trace/`'s four members and `dev_run.sh`, in neither
map (`UX-573`); Part 28's `fetch_build_overlap`, published and named
by no test (`UX-568`).

**5. Does each document's own "last updated" claim match reality?**
The ingestion document's "against `bst` 2.7.0" is its dated claim,
and the machine runs 2.8.0 (`UX-571`); the styleguide's §7 ledger
dates seven sections as unguarded that have been guarded since
rounds 59-70 (`UX-582`); the round-history table has no row for
round 81 (`UX-583`).

**The finding that matters most:** the tool moved faster than prose,
and every drift above is in a sentence no guard reads. The filings
do not ask for the prose to be rewritten — they ask for each
sentence to derive from, or be dated against, the thing it copies.

## Review 14 — 2026-09-03, at 587 closed rows

Input: the twenty-seven rows closed since review 13 — `UX-563`..
`UX-588` and `UX-592`, which is round 83 executing round 82's slate —
and the commits between them, `b100beb..ff3e08e`. Round 83 was a round
of guards: 23 new files under `tests/unit/`, most of them reading a
document against the tree. The full round is
[`round-83.md`](round-83.md); this row answers the checklist.

**1. Does the code still do what it says?** Where a guard reads the
sentence, yes. The 106 files under `tests/unit/` that open a path
below `docs/` were run as one selection: **1786 passed, 13 skipped, 2
failed**, and neither failure is a chapter wrong about a mechanism —
one was this row's own absence, the other `architecture.md`'s opening
counting 598 scenario files against git's 601. Both are repaired here
and the same selection is **1788 passed, 13 skipped, 0 failed**; the
second was repaired by `dev_close_task.py --check --write`, which the
merge runs again, because every filing below moves that count.

Where no guard reads the sentence, one is now false, and it is this
round's own doing. 32.7.2's mapping row says `duration_variability` is
*"computed as `DiagnosticsResult.duration_variability`, reaching no
consumer - not a `signals` key"*. `UX-565` writes
`signals['duration_variability']` at `bga/analyzer.py:2163`, publishes
it under `elements`, and draws two columns from it in
`bga/viewer/element.js`. `UX-564` wrote the row and `UX-565` falsified
it inside one round, from two tracks that branched from the same
commit and merged in that order — and the row's own guard cannot see
it, because the clause it checks is the one naming a `signals[...]`
key and this cell names none. The Part-index guard *did* see it:
`test_every_part_has_a_guard.py` carries a comment saying Part 29 left
its allowlist "in the same round". One of the two records moved.

**2. Does every published contract have a home?** Yes, and nothing
moved. `bga.contracts`: **23 emitted ids, 9 superseded, 3 read and
never written**, 8 printable and 15 not — the figures both
`architecture.md`'s log and `docs/README.md`'s table carry, each
guarded. `schemas.names()` is the same eight live ids as at review 13,
`analyze/v5` among them. The one commit that touched `bga/schemas.py`
this window added keys, which 32.5's own rule makes an addition rather
than a bump. Every superseded id a live document names is presented as
read-and-never-written, checked row by row.

**3. Is any figure invalidated?** Not by a number this round moved:
`dev_close_task.py --figures` over the whole diff reports 5 figures
removed and 4 still written, and all four sit in closed rows where
they are history — `UX-584`'s Outcome annotates the one that was
current. The figures a document presents as current were re-measured
and hold: 56 `analyze/v5` top-level properties, 22 modules in
`bga/viewer/`, 17 questions in `questions.js`, and `rules.md`'s
*"it is 40 KB"* against a 41,358-byte guide.

**4. What shipped since the last review that no document names?**
`bga --help` gained no command. Two mechanisms did, and neither has a
home. `UX-567` added `occupancy_within_capacity` to `hard_gates`,
which a real run now publishes six members of; Part 33.1 lists three
plus the blame-chain one, and neither that gate nor
`run_identity_consistent` is named anywhere in the spec or in the 36
tracked `.md` files outside `docs/backlog/` and `docs/audits/`.
`UX-588` guards a Python floor that `pyproject.toml` sets at `>=3.9`
and CI matrixes to 3.12 — and those same 36 documents, the README's
Install section included, name no Python version at all.

**5. Does each document's own "last updated" claim match reality?**
One document carries a currency claim, and its date was right while
its sentence was not. `architecture.md`'s Verification Log said
*Updated 2026-09-03 (after `UX-549`), covering round 81's three
changes to this document*, and `git log -1 --date=short --` on that
file also gives 2026-09-03 — so `test_the_verification_log_is_true.py`,
which reads the date and not the item, stayed green across two further
changes by `UX-569`. A round-83 entry is added by this review. Every
other dated string in the tree is a capture's date or a "Written"
date, which `UX-492` and `UX-511` chose deliberately.

The same guard's other half does not discriminate either, found by
mutating the entry this review wrote. `_claimed()` returns a **fixed
1200-character window** from the newest entry's date, and
`test_the_entry_says_what_it_was_grounded_in` looks for
*"re-grounded in"* anywhere inside it. Measured: the newest entry is
1045 characters and the phrase occurs at offsets **237 and 1169** — the
second belongs to the entry below. Deleting the clause from the newest
entry leaves the test green. It was already so at review 13's tree, at
800 and 837. Any entry shorter than about 1186 characters is checked
against its predecessor's sentence.

**The finding that matters most:** round 82 found prose that had
drifted from the tool, and round 83 gave that prose guards. What is
left is the same shape one layer up — a decision written in two places
where only one of them is read. Part 29's mapping row and its
allowlist row said the same thing, and `UX-565` moved one. Part 33.1
and `hard_gates` say the same thing, and `UX-567` moved one. Neither
is a sentence nobody reads: both are inside the registry the last
review built to stop exactly this.

## Review 15 — 2026-09-04, at 617 closed rows

Input: the thirty rows closed since review 14 — `UX-589`..`UX-621`,
which is round 84 executing round 83's slate and round 85 still in
flight — and the commits between them, twenty-seven. The contracts
track (`UX-610`, `UX-612`) merged *during* this review, so the window
recorded here is three rows longer than the one it was called on.
Round 84 is [`round-84.md`](round-84.md); round 85 has no document yet.

**1. Does the code still do what it says?** The 109 files under
`tests/unit/` that open a path below `docs/` (`git grep -l "docs/" --
tests/unit/`) run as one selection: **1867 passed, 3 skipped, 1
failed**, and the one failure is this review's own trigger —
`test_the_review_has_a_cadence.py`, *"30 scenarios have closed since
review 14 (2026-09-03), against a bound of 25"*. No chapter is wrong
about a mechanism a guard reads. Two are wrong where none does.
`fixing-guide.md:191` says `bga/report/  text.py, json.py,
ci_comment.py - renderers, no analysis`; `git ls-files bga/report/`
returns five modules — `_shared.py` and `UX-596`'s new `rate.py` are
unnamed, and `rate.py` converts rather than renders.
`architecture.md:946` ends `compare/v2` at *"the candidate's diagnosis
chain"* and `:1011` ends `run-context/v9` at *"the resolved
`native_max_jobs`"*; both contracts gained keys this window.

**2. Does every published contract have a home?** Every id, yes; no
key. `bga.contracts`: **23 emitted ids, 9 superseded, 3 read and never
written**, 8 printable and 15 not — unchanged from review 13 and 14.
`schemas.names()` is the same eight live ids. `bga/schemas.py` moved
87 insertions and **one** deletion, and that deletion is a
`description` string, so the window is additions and no bump — with
one qualification the rule does not cover: `_COMPARE_REQUIRED` went
**13 keys to 14**, so `schema('compare/v2')['required']` is now 15
entries against 14 at `147a49c`. A `compare/v2` document written
yesterday no longer validates against `compare/v2` today.
`additionalProperties: true` does not protect that, and §3.7 names
only rename and removal as breaking (`UX-629`). Five keys shipped —
`verdict_provenance`, `queue_wait_us`, `queue_wait_absent_reason`,
`requested_at_us`, `requested_at_source` — and `git grep -l <key> --
'docs/**/*.md' README.md ':!docs/backlog' ':!docs/audits'` returns
**nothing for any of the five** (`UX-628`).
`test_the_documents_keep_up_with_the_contracts.py` stays green because
it reads ids.

**3. Is any figure invalidated?** `dev_close_task.py --figures` over
the window's 20,186-line diff reports **0 figures removed** — and that
is the tool's whole answer, because `_FIGURE` at
`tools/dev_close_task.py:502` is `\d{1,3}(?:[,_]\d{3})+`: it can only
see comma-grouped numbers over a thousand. Re-measured by hand, the
figures documents present as current hold: **56** `analyze/v5`
top-level properties, **22** modules in `bga/viewer/`, **17**
questions in `questions.js`, and `architecture.md`'s opening counts.
`rules.md`'s *"it is ~40 KB"* reads against a **43,113**-byte guide,
up 1,755 from review 14's 41,358 — still true at a tilde, drifting.
One figure is invalidated, in the same table as the round that
invalidated it: `fixing-guide.md` lines 59 and 74 and `CLAUDE.md`
line 17 all price `make test-touching` at **4s on a one-module
diff**, entered `2026-08-28` (`bc15935`) from `bga/store_aggregate.py`.
`UX-606` closed this window by replacing exactly that one-module
sample in the *guard* with a distribution. Measured today via
`dev_touching.select`: `store_aggregate.py` selects **24 of 461** test
files, `cli.py` **118 of 461**. The prose beside the fixed guard still
quotes the sample (`UX-632`).

**4. What shipped since the last review that no document names?**
`bga --help` gained no command: 32 commands, and the context map's
block matches them exactly, both directions, with
`test_the_context_map_is_the_tree.py` holding it (`UX-608`).
`schemas.names()` gained none. Three mechanisms have no home. The five
contract keys from item 2. `bga/report/rate.py`, whose only mention
outside `docs/backlog/` is its own source — and the guard cannot see
it, because `_real_modules` maps a `bga/` package to its directory,
26 modules in that blind spot (`UX-631`). And an input surface no
inventory on this checklist can see: `BGA_RATE` and
`BGA_REQUESTED_AT`, both new this window. Of the eight `BGA_*`
variables in `bga/` and `tools/`, **six are named in no document**
outside `docs/backlog/` and `docs/audits/`. `rate.py:22` chose the
variable on the grounds that it *"costs no help line"* — which is also
why `bga --help` cannot report it (`UX-630`). Review 14's two findings
are closed and verified here: all six `hard_gates` keys are now in the
spec and in the docstring, and `README.md:21` names the 3.9 floor
against `ci.yml:25`'s `["3.9","3.10","3.11","3.12"]`.

**5. Does each document's own "last updated" claim match reality?**
The claim is right and the checklist's instrument is now wrong.
`architecture.md`'s newest entry says *Updated 2026-09-03 (after
`UX-569`)*; `git log -1 --date=short --` on that file says
**2026-09-04**. `UX-620`'s `only_the_count_moved` is why that is not a
defect, and it is neither too wide nor too narrow: of the **33**
commits touching the document, **7** are excused, and reading all
seven diffs, every one changes nothing but the digits in *"from N
`docs/backlog/scenarios/` files"*. Five of the seven are in this
window. `UX-604` also closed review 14's other half: `_claimed()` now
ends at the next `Updated` heading, and the newest entry measures 1045
characters bounded correctly. What is left is that item 5's own
command no longer answers item 5's question for the one document that
carries a currency claim.

**The finding that matters most:** round 83's was that a sentence with
a guard is true; round 84's was that a filing is a sentence no guard
reads. This window is the next step, and it is about the guards
themselves: **a guard is written against the vocabulary that existed
when it was written, and the enumeration inside it ages exactly like
the prose it replaced.** Three, measured. `close_status_line`'s
`STATUS_WORDS` names four words; `🔴 Open` entered the tree on
2026-09-03 and **17 task files now say `🟢 Done Open`**, sixteen of
them closed in this window, while `dev_close_task.py --check` reports
*"0 problem(s) over 5 propert(ies)"* and `status_words()` returns
`['Done']` — this is `UX-454`'s "Done Done" defect reproduced by the
fix for it, and the guard against it enumerates five literal status
lines, none of which is the form six open rows carry today
(`UX-627`). `test_the_context_map_is_the_tree.py`'s population is 104
paths and `bga/report/rate.py` is not one of them (`UX-631`).
`test_the_documents_keep_up_with_the_contracts.py` enumerates schema
ids, and five keys walked past it (`UX-628`). Review 14 found a
decision written in two places where only one is read; this window has
the guard reading the right place and the wrong population. The
counter-example is inside the window: `UX-606` deleted a one-module
sample and put a derived distribution over the whole population in its
place. That is the technique the other three need.

## Review 16 — 2026-09-04, at 645 closed rows

Input: the 28 rows closed since review 15 — `closed.md` rows 618-645,
which is round 86's tail (`UX-597`, `UX-613`, `UX-622`..`UX-635`, the
release tags, the environment inventory and all six of review 15's own
filings), all of round 87 (`UX-638`..`UX-644`, the `bga view` walk, and
`UX-641`'s `analyze/v5` → `v6` bump), and round 88 so far (`UX-636`,
`UX-637`, `UX-643`, `UX-645`, `UX-648`, `UX-649`) — and the 73 commits
between `18d390a` and `a5030a4`, 130 files, 10,337 insertions. Rounds 86
and 87 are [`round-86.md`](round-86.md) and
[`round-87.md`](round-87.md); round 88 has no document yet.

**1. Does the code still do what it says?** The 113 files under
`tests/unit/` that open a path below `docs/` (`git grep -l "docs/" --
tests/unit/`) run as one selection: **1932 passed, 13 skipped, 16
failed**. One failure is this review's own trigger, *"28 scenarios have
closed since review 15"*. The other 15 are the machine, not the tree:
every one shells out to `bst`, and `bst` returns 255 with *"Cache too
full"* against `df -h /` reading **93% used, 2.7G available**. No
chapter is wrong about a mechanism a guard reads. Where none does, one
is: `architecture.md`'s Verification Log entry dated 2026-08-25 says
*"the contracts table's `analyze/v6` row is checked"*, and on that date
the table carried `analyze/v2` — the sentence has been carried forward
by all four `analyze` bumps since (`git log --reverse -G "the contracts
table's .analyze/v" -- docs/design/architecture.md`: `12bdecd`,
`f859e6f`, `fab3307`, `6235fc9`). Restored here to `v2`, and the
restoration named the mechanism: it reddened
`test_no_document_serves_a_retired_contract.py`, whose rule is that a
retired id in a live document sits in a paragraph saying so. A dated
entry naming the id that was live when it was written turns red on the
day that id retires, and sweeping the id forward is the cheapest green.
The guard asked for all four rewrites (`UX-653`). One more red is on
the base and is not this review's: `test_the_register_is_terse.py`
reports `UX-0643`'s Outcome at **88 lines against a cap of 80**
(`UX-656`) — and that file is not in the 113, which is the selection's
own limit and a note for review 17. Reviews 13-15 all selected on the
literal `"docs/"`; `git grep -l '"docs"' -- tests/unit/` finds 12 files
building the path from segments, **2 of them outside the 113**
(`test_the_register_is_terse.py` and
`test_the_jump_box_offers_what_it_knows.py`), and one of the two is red.

**2. Does every published contract have a home?** Every id, yes — in
32.5 and in the architecture inventory, both guarded. Not in the third
copy. `bga.contracts`: **25 emitted ids, 10 superseded, 3 read and
never written**, 9 printable and 16 not — up from review 15's 23/9/3,
8/15, by `capacity-model/v1` (`UX-613`) and `analyze/v6` (`UX-641`).
`schemas.names()` is nine live ids, `analyze/v6` where `analyze/v5`
stood. The spec's **Part 32 opening block** is two of those behind:
`set(contracts.ids()) - <ids named in the block>` is
`['analyze/v5', 'capacity-model/v1']`, and its retired line still reads
*"(read, never written - UX-535)"* when the retired set now begins at
`analyze/v5` under `UX-641`. Nothing reads that block — `git grep -n
"Part 32 — Data Contracts" -- tests/unit/ tools/` is empty — because
`UX-565` deliberately pointed the guard at 32.5's table instead
(`UX-651`). The bump itself is correct: a type change under a live id
is a break, and `UX-641` moved the id. Where it landed is item 4.

**3. Is any figure invalidated?** `dev_close_task.py --figures` over
the window's 16,973-line diff reports **5 figures removed, none still
written in `docs/backlog/scenarios`** — still the whole of that tool's
answer, `_FIGURE` being comma-grouped numbers over a thousand. By hand,
every figure the documents present as current holds: **56**
`analyze/v6` top-level properties (unchanged across the bump), **22**
modules in `bga/viewer/`, **19** hints in styleguide §1a against 19
table rows, 32 `bga --help` commands, and `tools/dev_touching.py
--spread` re-derives the guide's own *"11-126 of 471 test files, median
17"* verbatim. One is close: `rules.md`'s *"~40 KB"* reads against a
**45,054**-byte guide, up 1,941 from review 15's 43,113 and 1,755 the
window before that. It is green because `UX-607` widened the band to
`GUIDE_KB_STEP = 10`; `_band()` returns `(35840, 46081)`, so the
headroom is **1,026 bytes** and the current growth rate spends it next
window. One is invalidated, in this document: *"Feature audits happen
here on a cadence — twenty-eight rounds of them"* was written by
`UX-241` on 2026-08-23 and the tree is at round 88, with 46 round
documents under `docs/audits/`. Dated here rather than re-typed.

**4. What shipped since the last review that no document names?**
`bga --help` gained no command: 13 subcommands and 19 aliases, 32, and
the context map matches both directions. The environment inventory is
green. Three keys have no home, and they are the payload `analyze/v6`
exists to publish. `parallelism.levels` went from an array of integers
to one record per level, keyed `['level', 'width', 'elements']`, and no
document names one of them as a key of that row: `git grep -c
'`level`' -- docs/guides/ docs/design/ docs/spec/ README.md` returns
nothing, `width` reaches the code-font scan only inside the finding id
`graph-width`, and `elements` only as `analyze`'s own top-level key of
that name. `UX-636` closed the key register to zero last window
and `docs/guides/cli.md` now states *"every key of every printable
contract is named in a document"* — and the consumer surface reads
**199 keys before this bump and 199 after**, because
`_consumer_surface()` takes each schema's top-level properties plus a
row directly under a *top-level* array, and `parallelism.levels` is one
level further in (`UX-655`). All six of review 15's filings closed in
this window and are verified here: `🟢 Done Open` is gone and the
guard's cases are derived from the tree (`UX-627`), a key entering
`required` under a live id is a bump (`UX-629`), the five contract keys
are named (`UX-628`, `UX-636`),
`rate.py` is on its own map row (`UX-631`), the touching figure is
derived (`UX-632`), and the environment `bga` reads is a table in
`cli.md` that a guard scans every tracked file under `bga/` and
`tools/` against (`UX-630`, `UX-635`).

**5. Does each document's own "last updated" claim match reality?**
One document carries a currency claim, and its guard has stopped being
able to read it. `_claimed()` returns `2026-09-04 (after UX-629)`;
`_last_commit()` returns `2026-09-04`; `stale()` is therefore `False`.
Measured against that one day: **26 commits touched
`docs/design/architecture.md`, 9 of them substantive** after
`only_the_count_moved`, and **three land after `9beda27`**, the commit
the entry credits — one of them `UX-641`, which rewrote the contract
table's headline id, added a superseded row and moved *"The last nine"*
to *"The last ten"*. The comparison's unit is a day; this repository
lands three rounds in one (`UX-652`). Review 14 narrowed this guard's
window, review 15 said its command no longer answers its question, and
this is the resolution underneath both.

**The finding that matters most:** review 15's was that a guard ages
like the prose it replaced, because its enumeration is fixed. This
window says the same thing about the other half of a guard, and it is
the harder half: **a population is a shape, and a shape ages without
anyone typing anything.** Nobody enumerated `analyze/v5` out of the
spec's Part 32 block — it was never there, because the block is a
hand-written copy of a registry that grew (`UX-651`). Nobody excluded
`parallelism.levels` from the key population — it landed one nesting
level below where the population reaches, and the count did not move
(`UX-655`). Nobody set the currency guard's resolution to a day — a
date was the obvious type when five days was the drift, and the drift
is now three rounds (`UX-652`). Three green guards, three real gaps,
and not one of them has a list in it that somebody forgot to extend.
The counter-example is again inside the window: `UX-631` found 21 of 26
package files answered by another row's substring and made the rule
per-row — the population changed shape, not length. That is what the
three above need.

*Committed with `BGA_SKIP_SELECTOR=1`.* The six filings carry no index
row — the orchestrating session derives `README.md`'s rows and counts
for the whole round, and this review was told to leave them — so
`test_docs_links_and_commands.py::test_every_task_file_has_a_row_in_the_table`
is red on this commit by construction and green once the index is
derived. `make test` is otherwise **6964 passed, 125 skipped, 20
failed**: that clause, `UX-656`'s, and 18 in the `bst` family the disk
explains.

## Review 17 — 2026-09-05, at 671 closed rows

Run because the cadence guard reddened the round's own CI at 26 closed
rows against a bound of 25 — round 96's four closes are what crossed
it. The method was the `review` skill's: find the sentences no guard
reads, then run one command against each.

**1. Does the code still do what it says?** Spot-checked on the two
surfaces this round touched. `--adopt` retires exactly the entries the
map's own row names (`UX-662`'s acceptance, re-run); the drift gate
carries an entry-less file as `recorded` and returns 0
(`dev_tier_drift.py:811,1047`). No drift found.

**2. Does every published contract have a home?** `contracts.ids()` is
25, of which 15 are live; `release-guide.md:23` says *fifteen live
contracts* and is **derived** by
`test_the_process_documents_derive_their_figures.py`. Sound — and the
check is recorded here because the review's first reading of it, against
`len(ids())`, looked like a finding and was not. Verifying the
denominator is what stopped a false filing.

**3. Is any figure invalidated?** Two were, one was not.

| figure | says | measured now |
|---|---|---|
| `fixing-guide.md:69,84` | `11-126 of 479 test files, median 17` | identical — `dev_touching.py --spread` |
| `CLAUDE.md` pipeline | `73 % of its tokens when measured` | 46.9 % over 136 rebuilds — `UX-714` |
| `architecture.md:1465` | *all fifteen viewer modules* | 22 on disk — `UX-715` |

**4. What shipped since the last review that no document names?** The
`review` skill itself, which is reachable from neither `CLAUDE.md` nor
the checklist a stopped session is sent to — `UX-713`. Eight of nine
skills are named; the missing one is the only one a guard *forces* a
round to run.

**5. Does each document's own "last updated" claim match reality?** The
architecture document's derived counts moved with this review's own
filings (712 → 715 scenario files) under
`dev_close_task.py --check --write`, which is the derivation working.
No dated claim found stale.

**Not findings, checked and dismissed.** 65 backticked paths that
resolve nowhere are upstream BuildStream modules (`_stream.py`,
`_context.py`) and example output filenames (`store.json`,
`bundle.json`), not repository references. The architecture's CLI table
names 22 commands against `cli.py`'s 13 `add_parser` calls, because nine
ship as their own entry points rather than subparsers.

## Review 18 — 2026-09-06, at 698 closed rows

Run because the cadence guard reddened on round 99's own closes — 27
scenarios since review 17 against a bound of 25, and no ordering of
those two closes is green first, since closing is the thing that fires
it. Four document groups read in parallel (architecture, guides,
process documents, skills and design docs); every finding re-run by
the session with its own command before filing, which is what the
`agent-runs.md` row count below cost.

**1. Does the code still do what it says?** One place it does not, and
it is a *third* copy of a fact `UX-131` guarded twice. The architecture
carries 75 `| UX-N | … | marker |` history rows; the guard that holds
status against the task files reads `docs/backlog/scenarios/README.md`
and `closed.md` and nothing else:

```console
$ # architecture.md's history rows against the task files' Status: line
architecture.md status rows: 75 | with a task file: 75
   ('UX-60', '🟡 Partial', '🟢')
disagreements: 1
```

The marker cell here is `marker + words` (`🟡 Partial`), not the bare
marker the backlog's cells carry — a clause written for those returns
nothing here, which is how the table stayed unread. `UX-736`.

**2. Does every published contract have a home?** `contracts.ids()` is
25, of which 15 are live and 9 printable;
`test_the_documents_keep_up_with_the_contracts.py` passes 24 clauses in
0.28 s. Sound, and unchanged since review 17 — no contract landed in
rounds 98 or 99.

**3. Is any figure invalidated?** Four, in four documents, none read by
any guard.

| figure | says | measured now |
|---|---|---|
| `styleguide.md:83` | *Twenty hints* | 20 — true, and the only half of the sentence nothing holds |
| `agent-runs.md:41` | *the twenty-four rows* | **26** — this review first said 25, from `awk '/^\| /{n++} END{print n-2}'`: the pattern needs `\| ` and never matched the `\|---\|` separator, which the `-2` subtracted regardless. `UX-734`'s track re-derived it and the sentence now reads *twenty-six* |
| `docs/README.md:173` | *Parts 0-40* | 45 — last is `# Part 44 — Final Semantic Contract` |
| `ci-comment.md:277` | **82 KiB** | 488 KiB for `export` on `macro_micro/run` — a different population, which is the finding |

The first three are `UX-734`, and the styleguide's is the sharpest of
them: the table beside that word is held equal to `bga/schemas.py` in
both directions, so the guard that keeps the table right is exactly
what will walk the numeral out of true. The `I1`-`I13` half of
`docs/README.md:173` is correct — one stale number beside one true one,
the pair `UX-569` found for the same reason.

`ci-comment.md`'s is `UX-735` and a different defect: the capture it
names ("a real 46 s capture with both planes") is not in the tree, so
no reader and no guard can reproduce it. Six guards cite that document;
none reads that sentence.

**4. What shipped since the last review that no document names?**
Nothing that should be named is unnamed. `tools/dev_audit_reports.py`
(`UX-727`) is in `fixing-guide.md`'s map; the two new guard modules
(`UX-721`, `UX-729`) are not named by any document, which is the norm
for a test file and not a finding.

The count itself needed care: `grep -r` over `docs/` and `.claude/`
reported this module named by 25 documents, of which 24 were copies
inside `.claude/worktrees/<agent>/` — `UX-577`'s trap, live again.
`git grep` is the answer, and the reason the repository's own guards
already use it.

**5. Does each document's own "last updated" claim match reality?** No
document outside `docs/backlog/` and `docs/audits/` carries one: the
architecture's derived counts are the mechanism instead, and
`dev_close_task.py --check --write` moved them with this review's own
three filings. No dated claim found stale.

## Review 19 — 2026-09-07, at 724 closed rows

Four readers on `sonnet`, one document group each, plus the session on
what shipped. **The shape moved one step on.** Reviews 14-18 all found
*a sentence no guard reads*. Three of this round's four findings are
worse: a sentence **inside** a guarded document and **outside** its
guard's population — the guard cites the file, runs, and passes.

**1. Does the code still do what it says?** No, in one documented
workflow. `CLAUDE.md` sends a session to the `derive` skill before it
moves viewer code; that skill's own example raises `TypeError: '<' not
supported between instances of 'str' and 'NoneType'` at
`dev_js_deps.py:373`, because an unplaced declaration referencing a
placed one puts `None` in the sort key — the normal state of the
*partial* grouping the skill is for. The guard written for that path
pairs a fixture in which no unplaced declaration references a placed
one, so the failure it exists to catch cannot occur in it (`UX-747`).
The example's symbols are stale too: `UX-337` moved them out of
`app.js` into `views.js`/`format.js`/`structured.js`.

**2. Does every published contract have a home?** Yes.
`contracts.ids()` is 25 and `docs/README.md`'s three derived sentences
about that population are exact. The fourth, *"Twenty-five ids"*, is
correct today and read by nothing — one sentence short of the class
`UX-549` built. Noted in `UX-748`'s Out of Scope as that class's own
extension rather than a filing.

**3. Is any figure invalidated?** Three, each inside a guard's file and
outside its reach. `architecture.md:1066` says `analyze/v6` is *"still
at 60 top-level properties"*; it is **61** since `UX-740` added
`duration_resolution`, and the verification-log guard compares credited
*commits*, never re-deriving the figure. `directions.md:1424` calls
`UX-675`..`UX-684` open; four of those ten are 🟢, and the status guard
reads a range's two literal endpoints, so a half-landed range is
invisible — Direction 19 had drifted identically and was corrected by
hand this round, by hand because nothing could say so.
`real-project.md:1110` says *"3 element(s)"* over two rows with every
`(NN.N% of the build)` suffix stripped, which `bga/findings.py:637-643`
cannot emit; the freshness guard reads only fences opening `$ bga `, and
that one opens with prose. All three are `UX-748`.

`README.md:14`'s *"eight `captures/*` branches"* is **12** —
`git ls-remote --heads origin 'captures/*' | wc -l` — and its guard
tests the narrow-clone *mechanism* against a synthetic two-branch repo,
never the live count (`UX-749`).

**4. What shipped since the last review that no document names?** Two
workflows. Every tool added since the round-102 gate is in the guide's
§6 map, but `.github/workflows/mutation.yml` and `quality.yml` are named
by no live document — and §6, the section headed *"don't re-derive
this"*, names none of the four workflows that exist.
`test_the_context_map_is_the_tree.py` walks exactly what
`MAPPED_SUFFIXES` lists, so a directory absent from that table is absent
from the map and from the check that the map is complete, in one motion.
Third instance of the shape: `UX-239` filed the map, `UX-573` widened
the walk when `hook.c` and `spine.c` were on neither (`UX-746`).

**5. Does each document's own "last updated" claim match reality?**
Yes where one exists. `decompose`'s *"8 bounded, 35 judgement, 0
mechanical"* has moved — `dev_close_task.py --shape` gives 18 open, all
judgement — but it is a dated record of `UX-706`'s filing with a
derivable source, so it is dated, not deleted.

**Corrected in place, not filed.** `CLAUDE.md:29` cited
`dev_process_bands.py --runs` for "144k … 4 of 17", a split that command
does not print — it reports the file-derived shapes, 189k and 7 of 17.
The sentence was written two commits earlier in this same round, which
is how fast the defect this review is for appears. Sentence and guard
both now read what `--runs` prints.

**One gap in the sweep**, from the session's own brief: it sent group B
to `docs/style-guide.md`, which does not exist. Two files share pieces
of that name — `docs/design/styleguide.md`, which B reviewed, and
`docs/contributing/style-guide.md`, which only group C touched
incidentally. The second is unreviewed at this cadence point.

## Review 20 — 2026-09-07, at 750 closed rows

Run with three readers over disjoint documents plus one group the
session took itself. Five filings: `UX-777`, `UX-778`, `UX-779`,
`UX-780`, and one correction to a document this session wrote an hour
earlier.

**The shape.** Reviews 15-19 found sentences no guard reads. This one
found the next layer: **a record asserting an event, where the tree
that would show the event is right there and nobody joined them.**

- `UX-650` (round 88) measured the page-built sections at thirteen and
  says so in its own Outcome — *"The nine are thirteen"*. It fixed the
  code and the guard (`test_a_reader_role_demotes.py:353` asserts
  `>= 13`) and left `architecture.md:796` and `chapters.js:31` both
  saying nine. Two documents, one fix, no annotation.
- Round 107's document listed `UX-764` under *What closed*. Its file
  and its index row both read 🔴 Not Started, correctly — its own
  Outcome says half the Required Fix is a sibling row's.
  `test_the_table_status_matches_the_task_files` is green, because it
  compares the two markers **to each other**. The round document is a
  third statement of the same fact and is in no guard's population.
- `UX-780`: the §6 map's `quality.yml` row names `UX-698/UX-699` for a
  file whose only job is `UX-699`'s eslint. `UX-698` is 🔴.
  `test_the_context_map_is_the_tree.py` passes: it reads paths, not
  descriptions.

Three instances, one sentence: **the mechanical half of each of these
is guarded and the meaning half is not**, and the meaning half is what
a later round reads.

### The five checks

| check | result |
|---|---|
| counts | `architecture.md`'s 775/75 derived and green; `docs/README.md`'s 25 ids exact; `README.md`'s 95-line report and 323-line budget exact; **nine → 13 (`UX-777`)**, **two → four (`UX-778`)** |
| versions | `analyze/v6`, `compare/v2`, `blast/v2` match `bga/schemas.py:74-76`; Python floor 3.9 matches `pyproject.toml` and CI's matrix |
| paths exist | `docs/README.md`'s round index against `ls docs/audits/round-*.md` — 63 both ways, no orphan, no dangling link |
| pasted output current | `examples/01`'s census reproduced verbatim; `dev_touching.py --spread` prints the guide's string; `dev_process_bands.py --runs 36` prints `CLAUDE.md`'s figures |
| a Part / invariant held | I4 still at `specification.md:2068`; §7a's seven guards all exist and 102 of their tests pass together |
| a document describes a workflow | `real-project-capture.yml`'s crons match; **`quality.yml`'s contents do not (`UX-780`)** |

### The git-depth sweep, answered

`UX-776` closed this round with an Out of Scope: which other tools
derive from git history, and is any depth-sensitive?

```console
$ grep -rn '"log"' tools/*.py | grep -v '\.\.'
tools/dev_round_register.py:68
tools/dev_round_register.py:112
```

Two unbounded walks, both in the file `UX-776` was filed against.
Every other tool is bounded (`log base..HEAD`, which errors loudly
past a shallow boundary) or HEAD-relative. So no further row — but
`UX-776` did not close both: line 68 is the one `check()` guards, and
line 112 (`_first_commit_date`) is reached by `document_date()`
directly, bypassing the refusal. It is live today, on rounds 102 and
104-106, which state no dateline and take that fallback. The in-flight
`UX-772` removes that function outright, which closes it by
construction; if `UX-772` does not land, the refusal needs extending.

### What was checked and found sound

`docs/contributing/style-guide.md` — the document review 19 recorded
as missed and overdue by a full cadence — is **not stale**: every
claim a guard can reach is derived and green. The six guards
`styleguide.md` names all exist and each asserts what its rule claims.
`test_the_verification_log_is_true.py` already handles the shallow
clone case explicitly, which is why `UX-776` is not a recurrence there.

### One gap in this sweep

`docs/design/styleguide.md`'s §7 ledger runs to ~30 rows and only the
six named plus §1a were checked. The §6 module map's ~103 per-row
descriptions were checked for the CI-workflow block only — `UX-780`
came out of that block, which is a reason to think the rest is worth a
pass. `UX-689` owns the map's structural half.

## Review 50 — 2026-12-12, at 1600 closed rows

Run by the lane A session when `test_the_review_has_a_cadence.py` read 26 > 25. Over the 26 closes since review 49's
marker (1574), read from `git diff 2228d775d..HEAD -- docs/backlog/scenarios/closed/` (141 commits, 56 files outside
backlog and tests, 3,511 insertions), scoped to what the jobserver gate touched: `jobserver-protocol.md`, `jobserver.md`,
`cli.md`, `real-project.md`, `tools-native_trace.md`, `examples/README.md`, the fixing-guide map, and `round-213.md`..`round-218.md`.
Spec Parts and `bga/schemas.py` did not move. Two sentences fixed; `UX-1902` gets one instance; one red guard listed, nothing filed.

```text
$ git diff 2228d775d..HEAD -- docs/backlog/scenarios/closed/ | grep -o '^+| UX-[0-9]*' | sort -u | wc -l
26
$ for u in <the 26>; do grep -l "^closed.*UX-$u\|^retired.*UX-$u" docs/audits/round-2*.md; done
UX-2053: none (round-213.md names it in its Price-fix bullet and Agents paragraph only)      # UX-1902; UX-2120 sits on round-216's closed block
$ grep -n 'jobserver-eval\|"jobserver-' tools/jobserver_preflight.py | head
jobserver-abs-make, -makeflags-reset, -gnumakeflags, -makeflags-append, and jobserver-fds   # no jobserver-eval
$ grep -n "eval" tests/unit/test_the_preflight_names_each_pilot_hazard_once.py | sed -n 6p
assert ids(run([element([command])])) == []  # UX-1856: jobserver-eval retired
$ python3 -c "import bga.contracts as c;print(len(c.ids()))"; python3 -m bga.cli analyze --schema | ... properties
29
66
$ python3 tools/dev_process_bands.py --runs 600 | grep "^bounded\|^judgement"
bounded        58           223k       39.9 m          22
judgement     184           240k       46.8 m          85      # CLAUDE.md:30 "184 of 572": exact
$ python3 -m bga.cli analyze tests/fixtures/golden/mixed_task_kinds | wc -l; wc -l < README.md; wc -c < docs/contributing/fixing-guide.md
110
339
71863                                                          # ~70 KB: 70.2 KiB, within
$ grep "^| 213 |" docs/audits/agent-runs.md | wc -l          # round-213.md: "48 rows"; the 14 role/model sums match
48
```

### The five checks

| check | result |
|---|---|
| code does what it says | **held**: the probe (`PROBE_MS` 1000, `FD_FLOOR` 900, `SUBPOOL_FD` 700, `CAP_MAX` 999999, `GATE_FRESH_MS` 750, `ANSWER_MS` 1000) and the `g`/`n` identity in `jsgate.c`/`token.c`; `attached` rows, `foreign_fifo` and `BGA_JSGATE_MAKE`/`_PROBE` in `broker.py`, `token.c`, `cli.md`; `jobserver.md`'s gate paragraph and its `gate cannot start` line; `real-project.md`'s wheel tags against `prebuilt.wheel_platform` and its pins against `owner_reading.py` and `ci.yml`. **Drift, fixed:** `cli.md:659` named `--eval` among the `--jobserver` doctor's hazards; `UX-1856` retired `jobserver-eval` (`bga_doctor.py`'s own text dropped it in the same window) - one sentence, `--eval` removed and the absolute-path clause given the doctor's `the gate may not reach`; **drift, listed (code, not a sentence):** `tools/jobserver_preflight.py:40` owns `jobserver-abs-make` by `UX-1856`, now closed, and `tests/unit/test_the_preflight_names_each_pilot_hazard_once.py::test_every_row_the_findings_name_is_still_open_in_the_readme` reads `['UX-1856'] closed` - red at `bf200709e` before this commit (`python3 -m pytest -q tests/unit/test_the_preflight_names_each_pilot_hazard_once.py -k still_open`); the fix is the owning row, a code change |
| contracts have a home | `ids()` 29, 66 top-level properties; `bga/schemas.py` and `bga/contracts.py` unchanged; the fifth `pool-escape` kind (`sandbox`) is a value in `bga/findings.py` and counted in `cli.md`'s row; `jobserver_gate` is a Plane 2 report key, in `jobserver.md`'s table beside `jobserver_escapes` |
| figures invalidated | `CLAUDE.md:30` exact (184 of 572); README 110 and 339 exact; fixing guide within `~70 KB`; round 213's 48 agent rows and their sums, and its eight `closed` ids, match `agent-runs.md` and `closed/` |
| shipped, no document names it | `BGA_JSGATE_MAKE`, `BGA_JSGATE_PROBE`, `BST_TRACE_JSGATE`, `BST_TRACE_JOBSERVER_POOL` each in a guide; `tools/owner_reading.py` in the fixing-guide map and `real-project.md`; `examples/20-forced-width` in `examples/README.md`, not in the fixing-guide map (which lists no example directory) |
| last-updated claims | `architecture.md:431` 2026-12-07 against `git log -1`; its `:451` entry (2026-12-06) says `jsgate.c` is *built and not yet loaded*, a dated record that `:98` now restates (*loaded from `UX-1856`*); `directions-history.md`, `audits/README.md` and `round-register.md` list 213..218; **`UX-2053` closed on no `closed` line (`UX-1902`)**, so round 213 reads *8 rows* where `closed/` holds nine of the round's ids; `directions-history.md:403` said `UX-1859` and `UX-1919` *held*, which `closed/` and `round-213.md` contradict - fixed to *closed* and *retired* |

### One gap in this sweep

Not read: `examples/20-forced-width/`'s `check_gate.py` and `census.py` against their README, `jobserver-protocol.md`'s
attach-relay and lifeline paragraphs beyond the constants above (`UX-1910`'s fd-count claims, `UX-2040`'s flush order),
`tools/native_trace/prebuilt.py`'s musl-symbol rule against `real-project.md`'s `__isoc23_strtol` example, and rounds 214..218's
bodies beyond their `closed` blocks. Not run: `make test` beyond the push gate.

## Review 49 — 2026-12-11, at 1574 closed rows

Run by the lane A session (round 212) when `test_the_review_has_a_cadence.py` read 29 > 25 at its push gate. Over the
29 closes since review 48's marker (1545), read from `git diff c388a190f..HEAD -- docs/backlog/scenarios/closed/`, and
the documents `git diff --stat c388a190f..HEAD -- . ':!docs/backlog' ':!tests'` lists (50 files, 2,438 insertions;
20 of them documents). Nothing filed; one instance added to `UX-1902`.

```text
$ git diff c388a190f..HEAD -- docs/backlog/scenarios/closed/ | grep -o '^+| UX-[0-9]*' | sort -u | wc -l
29
$ for u in <the 29>; do grep -l "^closed.*UX-$u" docs/audits/round-2*.md; done
UX-1954 UX-1977..1979 UX-1983..1986: a round body only     UX-1989..1992 UX-2005: no round document   # UX-1902
$ python3 -c "import bga.contracts as c;print(len(c.ids()))"; python3 -m bga.cli analyze --schema | ... properties
29
66
$ python3 tools/dev_process_bands.py --runs 600 | grep "^bounded\|^judgement"
bounded        58           223k       39.9 m          22
judgement     184           240k       46.8 m          85      # CLAUDE.md:30 "240k ... 223k (184 of 555": exact
$ python3 -m bga.cli analyze tests/fixtures/golden/mixed_task_kinds | wc -l; wc -l < README.md; wc -c < docs/contributing/fixing-guide.md
110
339
71773                                                          # ~70 KB: 70.1 KiB, within
$ git diff c388a190f..HEAD -- bga tools .claude | grep -o 'BGA_[A-Z_]*\|BST_TRACE_[A-Z_]*' (added) | grep -rl in docs
BST_TRACE_INVOCATION_LOG BST_TRACE_LOG BST_TRACE_RECC_METRICS: tools-native_trace.md
$ grep -rn "cores less" docs/guides docs/design examples/README.md
jobserver.md:26, examples/README.md:418 restated with UX-2006's floor in the lane's own commit
```

### The five checks

| check | result |
|---|---|
| code does what it says | **held**: `jobserver.md`'s safe cap and `examples/README.md`'s `autocap` against `safe_builder_cap` (restated by `UX-2006`'s own commit, not by this review); `cli.md`'s `builders-starve-chain` row against `_starved_steps` |
| contracts have a home | `ids()` 29, 66 top-level properties; `bga/schemas.py` and `bga/contracts.py` unchanged in the window; the new correlate step is a value of an existing `recommendations[].id`, counted in `cli.md` (16) |
| figures invalidated | `CLAUDE.md:30` exact; README 110 and 339 exact; fixing guide within its `~70 KB` |
| shipped, no document names it | the three `BST_TRACE_*` names in `tools-native_trace.md`; `tests/cdp_wire.mjs` in the guide's map |
| last-updated claims | `architecture.md:431` 2026-12-07 against `git log -1`; `directions-history.md` and `audits/README.md` list 208, 210, 211 and 212; **eight closes on no `closed` line and five in no round document (`UX-1902`)** |

### One gap in this sweep

Not read: `CHANGELOG.md`'s 294-line 0.7.0 row beyond its contract count, the recc lane's code (`recc_cost.py`,
`recc_arms.py`) against `jobserver.md`'s recc paragraph, `token.c`'s `waitid` fallback (`UX-1954`) against the protocol
document, and the round documents' bodies beyond their `closed` lines. Not run: `make test` beyond the push gate.

## Review 48 — 2026-12-07, at 1545 closed rows

Run by one reader over the 26 closes since review 47's marker (1519): round 197's `UX-1740`, `UX-1780`..`UX-1785`,
`UX-1787`, `UX-1788` (the hook's `_exit` and fork-child follow-ups, closed late); round 206's `UX-1799`, `UX-1853`,
`UX-1854`, `UX-1855`, `UX-1857`, `UX-1862`, `UX-1912` (the below-make gate); round 207's `UX-1904`..`UX-1908` (a systems
lane is designed first); round 209's `UX-1797`, `UX-1826`, `UX-1850`, `UX-1930` (the pilot readiness lane); and `UX-1662`,
which no round document names (the set is the closed ids at `c4994313` less those at review 47's commit `ff505180`, read
from `closed/*.md` at each; `dev_close_task.py --counts` reads 1545 closed, `test_the_review_has_a_cadence.py` read 26 > 25
and is red until this row lands). Scoped to the documents `git diff --stat ff505180..HEAD -- . ':!docs/backlog' ':!tests'`
lists (50 files, 3,174 insertions, 276 deletions; 25 of them documents): `CLAUDE.md`, the four agents, `cli.md`,
`jobserver.md`, `jobserver-protocol.md`, `architecture.md`, `tools-native_trace.md`, `codex-reviews.md`, `fixing-guide.md`,
`rules.md`, the new `graph-narrowing.md` and Direction 21, the round documents 197, 202, 203, 206, 207 and 209 and the
registers, and the code those name (`tools/jobserver_preflight.py`, `bga_doctor.py`, `bst_native_build_tracer.py`,
`tools/jobserver/client/token.c`, `jsgate.c`, `native_trace/hook.c`, `bwrap_shim.py`, `dev_track_model.py`,
`dev_breaker_due.py`). Three rows filed, `UX-1939`..`UX-1941`, nothing fixed.

**The shape** is review 31's: a later row's rule or default, and the sentence under an earlier row that it did not
restate. `UX-1906` moved the implementer's model to `dev_track_model.py` and `CLAUDE.md:30`, and the `decompose` skill and
the guide's item 5 keep `UX-1039`'s 150-line `opus` rule (`UX-1939`); `UX-1662` changed a flag's default and `cli.md`
keeps the old one (`UX-1940`). One is bookkeeping: `UX-1662` is in no round's `closed` block, and "from round 208" is the
rule's, the closer's and the guard's reading while the history says 209 after the lane was renumbered (`UX-1941`).
The five rows review 47 filed and `UX-1756` are unmoved and open; the new design-gate and the pilot lane's documents
otherwise hold, each run below.

```text
$ python3 <closed ids at ff505180 and at HEAD, from closed/*.md> | comm
1519 1545 | new: 26 | gone: 0
UX-1662 UX-1740 UX-1780 UX-1781 UX-1782 UX-1783 UX-1784 UX-1785 UX-1787 UX-1788 UX-1797 UX-1799 UX-1826 UX-1850 UX-1853 UX-1854 UX-1855 UX-1857 UX-1862 UX-1904 UX-1905 UX-1906 UX-1907 UX-1908 UX-1912 UX-1930
$ python3 -m pytest -q -p no:cacheprovider tests/unit/test_the_review_has_a_cadence.py | tail -2
E   assert 26 <= 25                                                     # red at c4994313, before this review's row
$ grep -n "^closed" docs/audits/round-197.md docs/audits/round-206.md docs/audits/round-207.md docs/audits/round-209.md | cut -c1-110; grep -ln "UX-1662" docs/audits/round-*.md docs/audits/directions-history.md
round-197.md:8:closed        UX-1613 UX-1620 UX-1740 UX-1747 UX-1780..UX-1785 UX-1787 UX-1788 (twelve rows)
round-206.md:13:closed        UX-1853 UX-1854 UX-1855 UX-1857 UX-1862 UX-1799 UX-1912 (seven rows ...)
round-207.md:8:closed        UX-1904 UX-1905 UX-1906 UX-1907 UX-1908 (five rows ...)
round-209.md:8:closed        UX-1797 UX-1826 UX-1850 UX-1930 (four rows, moved in closed/0013.md)
                                                                       # 25 of 26 on a closed line; UX-1662 on none (UX-1941)
$ grep -n "150 lines" .claude/skills/decompose/SKILL.md docs/contributing/fixing-guide.md | cut -c1-70; python3 tools/dev_track_model.py docs/backlog/scenarios/UX-1930-*.md | cut -c1-24
.claude/skills/decompose/SKILL.md:30:whose Decision writes over 150 lines of code, launches with `model:
docs/contributing/fixing-guide.md:32:5. One task, one commit — per **track**. A session is ...
sonnet high                                                            # Size: 250 in UX-1930's Decision; UX-1939
$ grep -n "defaults to .os.cpu_count" docs/guides/cli.md | cut -c1-40; python3 -m bga.cli capture run --help | grep -A2 -- "--jobserver-capacity N$" | tail -1
1365:- `bga capture run --jobserver-capacity N` (`UX-845`) ...            # the code's default is `usable_cpus()` (`pool_capacity`, tracer:4477); UX-1940
                        compares busy cores against (default: usable CPUs).
$ grep -n "^FIRST" tests/unit/test_a_run_row_carries_its_model_and_cost.py; grep -o "from round 20[0-9] every ledger row is priced" docs/audits/directions-history.md
17:FIRST = 208
from round 209 every ledger row is priced                              # round 208 has no document (round-209.md); UX-1941
$ python3 tools/dev_process_bands.py --runs 600 | grep "^bounded\|^judgement\|implementer run"
544 implementer run(s), by the shape `dev_close_task.py --shape` derives:
bounded        58           223k       39.9 m          22
judgement     180           240k       47.4 m          81                # CLAUDE.md:30 "240k ... 223k (180 of 544 runs": exact
$ python3 -c "import bga.contracts as c;print(len(c.ids()))"; python3 -m bga.cli analyze --schema | python3 -c "import json,sys;print(len(json.load(sys.stdin)['properties']))"
29
66                                                                     # architecture.md:431-448: exact
$ python3 -m bga.cli analyze tests/fixtures/golden/mixed_task_kinds | wc -l; wc -l < README.md; wc -c < docs/contributing/fixing-guide.md
110
339
71317                                                                  # README.md:34, 339 lines, ~70 KB (rules.md:3): 69.6 KiB, within
$ python3 -m bga.cli doctor --help | grep -c -- "--jobserver"; grep -n "no hazard in" tools/jobserver_preflight.py | cut -c1-90
4
417:    lead = f"{named} hazards named" if named else f"no hazard in {len(elements)} elements' command text"   # cli.md:651-656 as written
$ grep -n "SUBPOOL_FD\|--attach" tools/jobserver/client/token.c | head -3 | cut -c1-110
61:#define SUBPOOL_FD 700 /* UX-1797: the lowest fd a `fifo:/proc/self/fd/N` sub-pool takes, below jsgate's 900 */   # protocol :28 "fd >= 700"
20: * UX-1853: `relay --attach POOL --ctl FD [--done FD]` runs the same relay on a pool a make minted
$ git diff ... code.diff: every BST_TRACE_* and BGA_* name added (10) | grep -rl in docs/guides docs/design docs/contributing
10 of 10 named in a guide                                              # BGA_JSGATE_VAULT in cli.md; BST_TRACE_JOBSERVER_AUTH_REQUESTED and _POOL in tools-native_trace.md
$ python3 -m pytest -q -p no:cacheprovider <contracts, protocol row kinds, docs links and commands, counted figure, priced ledger, systems-lane guards>
467 passed in 76.74s
$ python3 tools/dev_sizes.py --check | tail -1
sizes ok: 192 file(s) measured, none above the cell tests/quality_reference.json records
```

### The five checks

| check | result |
|---|---|
| code does what it says | **held**: `jobserver-protocol.md`'s `attach` relay flags (`--attach`, `--ctl`, `--done`) and the sub-pool's fd floor of 700 against `token.c:20,61,845-894`; the `UX-1855` pool variable against `bwrap_shim.py`'s `--setenv` and the `unset` line; `UX-1862`'s `auto` to `fifo` for make 4.4 against the shim's `_AUTO_FIFO_POLICIES` branch; `tools-native_trace.md`'s `_exit` and `_Exit` window write against `hook.c:1227-1234`; `architecture.md:440`'s *built and not yet loaded* for `jsgate.so` (`compile_jsgate` is defined at `bst_native_build_tracer.py:262` and nothing calls it or names `jsgate.so` in a preload; `UX-1856` is open); `cli.md:651-656`'s preflight against `jobserver_preflight.py`'s ids and summary line. **Does not match: `cli.md:1365` against `pool_capacity` (`UX-1940`)** |
| contracts have a home | `ids()` 29, 66 top-level properties, no change to `bga/schemas.py` or `bga/contracts.py` in the window (`git diff --stat ff505180..HEAD -- bga/schemas.py bga/contracts.py` is empty); `jobserver-protocol.md` **Version:** 5 to 6 for the `attach` relay (a new action, `:13-17`'s rule); the documents-keep-up and row-kind guards 467 passed with the five others. `UX-1900`'s refusal is still unnamed (open) |
| figures invalidated | `CLAUDE.md:30` 240k, 223k and 180 of 544 exact; README 110 and 339 exact; `architecture.md` 66 and 29 exact; fixing guide 71,317 B against `~70 KB`, 69.6 KiB, within; **the 150-line `opus` rule in `decompose` §5 and `fixing-guide.md:32` against `UX-1906` (`UX-1939`)**; `UX-1901`'s 25 elements still pasted (open) |
| shipped, no document names it | `bga doctor --jobserver` in `cli.md`, `jobserver.md`, `architecture.md` and `--help`; `jsgate.c` in `architecture.md`, the guide's map and `cli.md`'s `BGA_JSGATE_VAULT`; `tests/minted_fault.py` in the map; `tools/dev_track_model.py` in the map and `CLAUDE.md`; `bga/progress.py`'s `raw_log_signals` is an internal counter no sentence contradicts; `docs/design/graph-narrowing/*` named in `graph-narrowing.md`; `UX-1662`'s default is in `--help` and not `cli.md` (`UX-1940`) |
| last-updated claims | `architecture.md:431` and `:440` *Updated 2026-12-06* against `git log -1` 2026-12-06, and both carry 66 and 29, exact; `jobserver-protocol.md` carries a version; `directions-history.md`'s rows for 203, 206, 207 and 209 name every `closed` line's ids, round 197's names two of the twelve (`UX-1756`'s row, now longer) and `UX-1662` is on none (`UX-1941`); `audits/README.md` lists 203, 206, 207 and 209 and `round-register.md` the same four |

### One gap in this sweep

Not read: `bga/viewer/`, `docs/spec/`, `graph-narrowing.md`'s measurements (a dated record over the freedesktop-sdk
history, no graph of it in the tree: not re-derived), the 477-line `hook.c` change beyond `_exit`, `_Exit` and the fork
child's window, `jsgate.c`'s 509 lines beyond its one variable, `token.c`'s 221 lines beyond the `attach` relay and the
fd floor, `_common.sh`'s `jobserver-style` probe against make's help, and the round documents' bodies beyond their `closed`
and `filed` lines. Not run: `make test` (only the guards named above and `dev_sizes.py --check`), `bga doctor --jobserver` on
a real project (no `bst` project to run it on in the worktree), and the 26 task files' pasted blocks, which are dated
records. No agent-runs row was appended for this review: the ledger's rule (`UX-1908`) wants a priced row for a round
from 208 on and the reader had no meter figures to price it with; the closer or the session adds it. `tests/ci_reference.json`
was copied into the worktree (an ignored file) so `dev_close_task.py --check` could run. `bga-bench/CLAUDE.md` is another
tree and was not compared.

## Review 47 — 2026-12-06, at 1519 closed rows

Run by one reader over the 31 closes since review 46's marker (1488): round 198's `UX-1630`, `UX-1666`, `UX-1668` (the
buffered split lane); round 199's `UX-1407`, `UX-1498`, `UX-1500`, `UX-1684` (the guards lane); round 201's `UX-1376`,
`UX-1496`, `UX-1681`, `UX-1688`, `UX-1771` (analysis and capture); round 202's twelve, the pool lane: `UX-1494`, `UX-1590`,
`UX-1591`, `UX-1649`, `UX-1663`, `UX-1665`, `UX-1700`, `UX-1701`, `UX-1721`, `UX-1722`, `UX-1723` and `UX-1730` (a duplicate
of `UX-1650`); round 204's `UX-1658` and `UX-1863` (DTLTO); round 205's `UX-1539`, `UX-1540`, `UX-1644`, `UX-1647` (the
harness); and `UX-1885`, which no round document names (the set is the closed ids at `15d1861b` less those at review 46's
commit `0cb93d01`; `dev_close_task.py --counts` reads 1519 closed, `test_the_review_has_a_cadence.py` read 31 > 25 and is red
until this row lands). Scoped to the documents `git diff --stat 0cb93d01..HEAD -- . ':!docs/backlog' ':!tests'` lists (35
files, 1,262 insertions, 318 deletions; 17 of them documents): `CLAUDE.md`, `cli.md`, `real-project.md`,
`jobserver-protocol.md`, `capture-workflow.md`, `codex-reviews.md`, `fixing-guide.md`, the round documents 198 to 205 and
the three registers, and the code those name (`bga/cli.py`, `tools/bst_rebuild_set.py`, `tools/bga_snapshot.py`,
`tools/bst_native_build_tracer.py`, `tools/jobserver/broker.py`, `audit.py`, `ledger.py`, `controller.py`, `_io.py`,
`shutdown.py`, `tools/jobserver/client/token.c`, `.claude/hooks/codex_before_merge.py`,
`.github/workflows/real-project-capture.yml`). Four rows filed, `UX-1900`..`UX-1903`, nothing fixed.

**The shape** is review 46's again: a code row that changed a published surface or a rule, and the sentence or figure
under an earlier row that it did not restate. `UX-1376` added a JSON refusal that no contract names (`UX-1900`);
`UX-1688` changed the rebuild closure and left the 25-element block that was measured under the old one (`UX-1901`);
`UX-1663` added a third end for `unclaimed` tokens that the protocol's `claimed` row does not give (`UX-1903`). One is
bookkeeping: two closes in no round's `closed` block (`UX-1902`). The rest of the window's document edits hold, each run
below: the SIGTERM exit 143, the Codex hook's reading of a `gh` merge, the CPU
samples' artifact and the tarball that leaves them out, the rebuild set's help text, the protocol's `fifo` field.

```text
$ python3 tools/dev_close_task.py --counts | head -1                          # at 15d1861b, before this review's rows
1596 scenarios: **77 open**, 1519 closed.
$ python3 -c "...closed_ids()" at 15d1861b and in a worktree at 0cb93d01 | sort; comm -23 / comm -13; wc -l
1519 1488 | comm -23: 31 ids | comm -13: 0 ids
UX-1376 UX-1407 UX-1494 UX-1496 UX-1498 UX-1500 UX-1539 UX-1540 UX-1590 UX-1591 UX-1630 UX-1644 UX-1647 UX-1649 UX-1658 UX-1663 UX-1665 UX-1666 UX-1668 UX-1681 UX-1684 UX-1688 UX-1700 UX-1701 UX-1721 UX-1722 UX-1723 UX-1730 UX-1771 UX-1863 UX-1885
$ python3 -m pytest -q -p no:cacheprovider tests/unit/test_the_review_has_a_cadence.py | grep -m1 "scenarios have closed"
E   AssertionError: 31 scenarios have closed since review 46 (2026-12-05), against a bound of 25. Run a review: ...
$ python3 -m bga.cli correlate tests/fixtures/golden/mixed_task_kinds --format json 2>/dev/null | python3 -c "import json,sys;d=json.load(sys.stdin);print(sorted(d), d['refused'], 'schema' in d)"
['reason', 'refused'] no_plane2_report False                                   # exit 2; bga/cli.py:2178 (UX-1376)
$ grep -c "no_plane2_report" docs/guides/json-contracts.md docs/guides/cli.md README.md
docs/guides/json-contracts.md:0 | docs/guides/cli.md:0 | README.md:0          # UX-1900: no id in bga.contracts.ids() either
$ python3 tools/dev_process_bands.py --runs 600 | grep "^bounded\|^judgement\|implementer run"
bounded        58           223k       39.9 m          22
judgement     172           244k       47.4 m          73
532 implementer run(s), by the shape `dev_close_task.py --shape` derives:     # CLAUDE.md:30 "244k ... 223k (172 of 526 runs": the medians exact, 526 is not; guarded, red at the merge (below)
$ python3 -I - (the module at 0cb93d01 and the tree's, on lib -runtime-> app -build-> top, cut at lib)
old ['lib.bst']
new ['lib.bst', 'top.bst']                                                      # UX-1688; capture-workflow.md:136-137 pastes "| wc -l" -> 25 and no graph is in the tree to re-run it on (UX-1901)
$ grep -n "^closed" docs/audits/round-204.md; grep -l "UX-1885" docs/audits/round-*.md
8:closed        UX-1658                                                         # UX-1863 is in :43's prose only; UX-1885 names no file (UX-1902)
$ sed -n 291,303p tools/jobserver/broker.py | grep -n "unclaimed"
13:        self._move(element, "unclaimed", "drain_back", given_back)             # jobserver-protocol.md:150 gives a claim and an expiry (UX-1903)
$ python3 tools/dev_close_task.py --check | grep "FAIL\|problem(s) over"       # at 15d1861b; the same command at b05a49b2 reads "0 problem(s)"
  FAIL  no closed row is left in the open index - 8 problem(s)
8 problem(s) over 10 propert(y/ies), 1587 backlog row(s)                       # UX-1644 1647 1649 1658 1663 1665 1700 1701: the catch-up merge's union kept their open rows; not filed
$ nine PreToolUse payloads piped to .claude/hooks/codex-before-merge.sh (a scratch script; `echo $?` of each)
0 git status | 2 merge, no PR | 2 merge, a branch | 0 echo of a merge | 2 sh -c of a merge | 0 x=gh; $x merge | 0 git commit -m | 0 BGA_CODEX_BLOCKED set | 2 merge of #5, no Codex review   # codex-reviews.md:36-46 as written; the variable is its stated gap
$ python3 -m pytest -q tests/unit/test_rebuild_set.py tests/unit/test_correlate.py
47 passed in 1.85s                                                              # the closure and the refusal, as their rows say
$ python3 -m bga.cli capture report --help | grep -c -- "--cpu-samples"; python3 -m tools.bst_native_build_tracer run --help | grep -c -- "--cpu-samples"
2                                                                               # report lists it; `run` suppresses it (bst_native_build_tracer.py:11513, cli.md:1350 names it)
$ tar -czf c.tgz --exclude=./element-cpu-samples.jsonl -C capture . && tar -tzf c.tgz    # real-project-capture.yml:715, two files in the directory
./
./build.log
$ python3 -c "import bga.contracts as c;print(len(c.ids()))"; python3 -m bga.cli analyze --schema | python3 -c "import json,sys;print(len(json.load(sys.stdin)['properties']))"
29
66                                                                              # architecture.md:439-440: exact
$ python3 -m bga.cli analyze tests/fixtures/golden/mixed_task_kinds | wc -l; wc -l < README.md; wc -c < docs/contributing/fixing-guide.md
110
339
70604                                                                           # README.md:34 "110 lines", 339 lines, ~70 KB (rules.md:3): exact
```

### The five checks

| check | result |
|---|---|
| code does what it says | **held**: `real-project.md:91`'s exit 143 as `bst_native_build_tracer.py:348-358` (`INTERRUPT_EXIT_STATUSES`, `last_interrupt_status`) and `bga_snapshot.py:989`'s read of it; `codex-reviews.md:36-46`'s hook against six payloads (above); `capture-workflow.md:322-351`'s artifact (`retention-days: 14`, `fdsdk-capture` uploaded before the cut at `real-project-capture.yml:642`) and the tarball's exclusion; `bst_rebuild_set.py`'s docstring, `HELP` and `cli.md:1512` against `rebuild_set`'s walk; `jobserver-protocol.md`'s `acquire` `fifo` field as `token.c`'s `g_fifo` (a field added to a row does not bump the version, `:13-17`), the `closed` row's three owners as `broker.py`'s `_owner` and `_fifo_owner`, and `UX-1723`'s `unknown` cause as `controller.py`'s `_unaudited`; `fixing-guide.md:624`'s `checkpoint_walk.py` as a `sys.monitoring` reader. **Does not match: the `claimed` row against `broker.py:303` (`UX-1903`); the 25-element block against `UX-1688`'s rule (`UX-1901`)** |
| contracts have a home | `ids()` 29 and `git diff --stat 0cb93d01..HEAD -- bga/schemas.py bga/contracts.py bga/findings.py` empty, so no id moved; 66 top-level properties; `test_the_exit_table_derives_from_the_codes.py` and `test_the_documents_keep_up_with_the_contracts.py` 33 passed (143 is prose inside the 130 row, `bga/exceptions.py:44` names one interrupt code); **`bga correlate --format json`'s refusal is a bare `{"refused", "reason"}` with no stamp and no sentence (`UX-1900`)**; `UX-1771`'s `argv_words` and `UX-1658`'s `end_source` are record fields in `bst_native_build_tracer.py` and in no guide (`grep -rln` over `docs/guides`, `docs/design`, `bga/` is empty) |
| figures invalidated | `CLAUDE.md:30` 244k and 223k exact, **526 against 532, which `test_a_run_is_priced.py`'s `test_the_advisory_names_what_the_rows_measured` reads: red at the merge, green at `b05a49b2` where 526 was exact (not filed)**; README 110 lines of analyze and 339 lines, exact; `architecture.md:439-440` 66 and 29, exact; fixing guide 70,604 B against `~70 KB`, within; `jobserver-protocol.md` **Version:** 5, unmoved (a `fifo` field, no row kind added); **`capture-workflow.md:137` 25, `:145` and `real-project-capture.yml:43` against a rule changed since (`UX-1901`)** |
| shipped, no document names it | `UX-1681`'s `--cpu-samples` is in `cli.md:1350` and `:1370` and in `capture-workflow.md`; `UX-1658`'s `src=reap` END from `bga-token` (`token.c`'s `trace_reap`) is named in no guide and `tools-native_trace.md` describes START and END as the hook's, `UX-1771`'s `argv_words` and `UX-1658`'s `end_source` likewise: unfiled, no sentence contradicts them; `UX-1500`'s 48.9% browser ledger is in `tests/shape_ledger.json` and the task file only; `tests/fixtures/dtlto_link/` (`UX-1658`'s committed capture) is named in no document (`grep -rn dtlto_link docs/contributing docs/guides docs/design CLAUDE.md` is empty) |
| last-updated claims | `architecture.md:431` *Updated 2026-12-05 (after `UX-1751`)* against `git log -1` 2026-12-05: matches, and its 66 and 29 are exact; `jobserver-protocol.md` carries a version, not a date; `directions-history.md`'s rows for rounds 198, 199, 201, 202, 204 and 205 name every `closed` line's ids but `UX-1863` and `UX-1885` (`UX-1902`); `round-register.md` and `audits/README.md` list 198, 199, 201, 202, 204, 205, and round 203 has no document (`round-205.md:4` says so) |

### One gap in this sweep

Not read: `bga/viewer/` (no document in the diff names it), `docs/spec/`, `tools/jobserver/client/wrappers/_common.sh`'s
252-line rewrite (the buffered split, `UX-1630`, `UX-1666`, `UX-1668`: no guide describes its words, so there was no
sentence to read it against, and it was not run), `broker.py`'s 176 lines beyond the three mechanisms the protocol names,
and the round documents' bodies beyond their `closed` and `filed` lines. Not run: `make test` (only the three guards the
task names, the rebuild-set and correlate files, the exit-table and contracts guards, and `dev_sizes.py --check`, which
reads "190 file(s) measured, none above the cell"); the 31 task files' pasted blocks are dated records and were not
re-run. The cut set's 25 could not be re-derived: no `graph.json` of the fdsdk project is in the tree. The hook probes ran
on payloads, not through a live `gh`; the Codex status call on the one numbered PR read GitHub and answered "no Codex
review". `dev_close_task.py --check` was red at the commit this review ran against, on eight closed rows the catch-up merge
left in the open index, and `test_every_scenario_has_exactly_one_row_across_the_two_files` and
`test_open_rows_are_in_the_readme_and_closed_rows_are_not` read those eight and a doubled `UX-1653` row (`README.md:49-50`,
once in each parent), and `test_a_run_is_priced.py`'s `test_the_advisory_names_what_the_rows_measured` reads `CLAUDE.md:30`'s
"172 of 526 runs" against the 532 the merged ledger holds (round 202's six implementer rows); `b05a49b2` alone reads zero
problems and passes all three. That is the merge's: it was left as found, and this review's four rows are in none of it. `tests/ci_reference.json` was copied into the worktree (an ignored file) so the check
and the figure guards could run. `bga-bench/CLAUDE.md` is another tree and was not compared.

## Review 46 — 2026-12-05, at 1488 closed rows

Run by one reader over the 27 closes since review 45's marker (1461): round 200's `UX-1442`, `UX-1443`, `UX-1497`,
`UX-1499`, `UX-1592`, `UX-1593`, `UX-1659`, `UX-1660`, `UX-1661`, `UX-1751`, `UX-1752` (this branch, the docs lane);
round 192's `UX-1571`..`UX-1580` (the outsider walk); round 197's `UX-1613`, `UX-1620`, `UX-1747` (hook fork identity);
and `UX-1667`, `UX-1689`, `UX-1746`, which no round document names (the set is the closed ids now less review 45's;
`dev_close_task.py --counts` reads 1488 closed, `test_the_review_has_a_cadence.py` reads 27 > 25 and is red until this
row lands). Scoped to the documents `git diff --stat 2e7bff831..HEAD -- . ':!docs/backlog' ':!tests'` lists (51 files,
1,782 insertions, 197 deletions): `CLAUDE.md`, `README.md`, `cli.md`, `json-contracts.md`, `ci-comment.md`, `real-project.md`,
`jobserver.md`, `jobserver-protocol.md`, `architecture.md`, `tools-native_trace.md`, `rules.md`, `fixing-guide.md`,
`codex-reviews.md`, the examples' READMEs, and the code those name (`bga/compare.py`, `bga/findings.py`, `bga/correlate.py`,
`bga/schemas.py`, `bga/element_scaling.py`, `bga/exposure.py`, `tools/native_trace/hook.c`, `tools/jobserver/_io.py`,
`tools/jobserver/fdlimit.py`, `tools/bst_native_build_tracer.py`). Four rows filed, `UX-1753`..`UX-1756`, nothing fixed.

**The shape** is review 31's again, from the other side: a code row that changed a published surface (`UX-1571`, `UX-1578`,
`UX-1579`) and a guide sentence under an earlier row that the row did not restate. The round-200 docs lane read its own nine
rows against their code and every one holds (the tail chapter, the interrupt notice, the `--jobserver 0` messages, the
reader's restart rule, `fdlimit.py`'s refusal); the three defects are all in documents the *outsider walk* round moved or
left, and one is a guard that cannot see what it claims to enforce.

```text
$ python3 - <<'PY'   # cli.md:781 "the set is test-enforced against this table"
import sys,re; sys.path.insert(0,'tests/unit'); import test_docs_links_and_commands as t
src=open('bga/findings.py').read(); alln=set(re.findall(r"_finding\(\s*'([a-z0-9-]+)'",src)); doc=open('docs/guides/cli.md').read()
print(len(t._declared_finding_ids()), len(alln), [i for i in sorted(alln) if f"`{i}`" not in doc])
PY
8 43 ['junction-cache-gap', 'pruning-edge', 'upstream-exposure']   # the guard's FINDINGS_ID_RE (test_docs_links_and_commands.py:139) matches one-line `'id', SEVERITY`; findings.py calls `_finding(\n 'id',`
$ bga analyze tests/fixtures/golden/mixed_task_kinds --format json | python3 -c "import json,sys;print([f['id'] for f in json.load(sys.stdin)['findings'] if f['id']=='upstream-exposure'])"
['upstream-exposure']                                                     # findings.py:2244 (UX-1578); cli.md's table at :783-:818 has no row
$ python3 xhost2.py   # two hand-built runs, hosts differ, every element x0.5 but e0 14s: total 24.00s -> 24.00s
Verdict: REGRESSED                                                         # compare.py:1488 _host_adjusted_kind (UX-1579); cli.md:1279 "a >=1% change in total build duration, relative to the baseline, is the significance threshold"
  the hosts differ; total x1.000, median element x0.500 - 12.00s slower than the median predicts
  Not a verdict, for reference only: total duration +0.00s, +0.0%, 24.00s -> 24.00s
$ bga compare base cand --fail-on-regression --allow-cross-host; echo $?
0                                                                          # the page says REGRESSED, the gate reads the raw total (compare.py:1946-1952); no guide says the two can differ
$ grep -c "predicts\|median element ratio\|host_adjusted" docs/guides/cli.md docs/guides/ci-comment.md docs/guides/json-contracts.md README.md
0 in each                                                                  # only the "no change beyond host speed" arm is written; the improved/regressed reversal is not
$ sed -n 869p docs/guides/json-contracts.md | grep -o "rate - the duration-weighted 75th percentile of its windows with a core idle"
rate - the duration-weighted 75th percentile of its windows with a core idle   # schemas.py:1490: "over the sampled time no other element was building in, whatever the host idle"; plane2.py:5599 STARVED_REFERENCE_KIND = "sibling_free" (UX-1571)
$ grep -c "sibling_free\|reference" docs/guides/json-contracts.md          # the new `starved.reference` field
0
$ python3 tools/dev_process_bands.py --runs 600 | grep "^bounded\|^judgement\|^524"
bounded 57 224k · judgement 171 244k · 524 implementer run(s)             # CLAUDE.md:30 "244k ... 224k (171 of 524 runs; --runs 600)": exact
$ bga analyze --schema | python3 -c "import json,sys;print(len(json.load(sys.stdin)['properties']))"; python3 -c "import bga.contracts as c;print(len(c.ids()))"
66
29                                                                         # architecture.md:439-440 "66 top-level properties", "29 emitted ids": exact
$ bga analyze tests/fixtures/golden/mixed_task_kinds | wc -l
110                                                                        # README.md:34 "110 lines": exact
$ grep -c "UX-1747" docs/audits/directions-history.md; grep -n "^closed" docs/audits/round-197.md
0
8:closed        UX-1613 UX-1620 UX-1747 (three rows)                       # directions-history's round-197 row names two; UX-1667, UX-1689, UX-1746 are in no round-*.md
```

### The five checks

| check | result |
|---|---|
| code does what it says | **held**: `tools-native_trace.md`'s tail chapter against `bst_native_build_tracer.py` (`PARALLEL_PARSE_MIN_BYTES` 64 MiB :3962, `PARALLEL_PARSE_MAX_WORKERS` 8 :3963, `PARALLEL_PARSE_MAX_SHARE` 2/3 :4294, `_shard_of_sandbox` crc32 :3983, sandbox-less records shard 0) and `bga/disclosure.py`'s `tail_*` vocabularies; `real-project.md`'s interrupt notice as `bst_native_build_tracer.py:11782` and `:564-566`; `cli.md`'s `--jobserver 0` messages (both run: exit 2 with the quoted text); `jobserver.md`'s fd refusal as `tools/jobserver/fdlimit.py:40-43`; the protocol's reader restart as `tools/jobserver/_io.py:348,397,409`; `codex-reviews.md`'s receipt as `dev_codex_status.py:32`; the hook's fourth opens occasion (`hook.c` `own_window`) as `tools-native_trace.md:14`; `host-saturated`'s 90%, half the wall, 8/16/32 cores as `element_scaling.py:13-17`. **Does not match: `cli.md:1279` and the guides' verdict lists against `compare.py:599-620` (cross-host reversal, `UX-1754`); `json-contracts.md:869`'s `starved` definition against `schemas.py:1490` (`UX-1755`)** |
| contracts have a home | `ids()` 29, `git diff 2e7bff831..HEAD -- bga/contracts.py` empty, so no id moved; `bga analyze --schema` 66 properties; `json-contracts.md`'s 658 keys passes `test_the_documents_keep_up_with_the_contracts.py` (34 passed); `upstream_building_count` and `no change beyond host speed` are in the guide; **`cli.md`'s findings table lacks `upstream-exposure` (`UX-1578`), `pruning-edge` and `junction-cache-gap`, and the guard that says it enforces the table sees 8 of 43 ids (one filing)**; `starved.reference` and `serial_wall_under_jobs_one_s` and `compile_cost_by_subtree` are in `schemas.py`/`disclosure.py` and in no guide |
| figures invalidated | `CLAUDE.md:30` 244k/224k at 171 of 524, exact (`--runs 600`); `README.md` 110 lines, exact; `architecture.md:439-440` 66 and 29, exact; `json-contracts.md` 658 keys, guarded; fixing guide 70,491 B against `~70 KB` (rules.md:3, fixing-guide:8; within, dated); `styleguide.md:773` words 14,400 follows `test_the_page_has_a_volume_budget.py:390` (the rows above it are dated to round 73); `cli.md:827` correlate `(15)` and `(1)` unchanged by a count I could derive (the 21-row table holds the other six ids, pre-existing); `correlate.py:1373`'s docstring still quotes "1902 MB resident" where the line it quotes prints `MiB` (`correlate.py:1303`; `real-project.md:888` was re-spelled), left as a docstring |
| shipped, no document names it | `UX-1573`'s `compile_cost_by_subtree` (plane2 report; `json-contracts.md` lists its sibling blocks `binary_cost`, `configure_phase`) and `UX-1577`'s `serial_wall_under_jobs_one_s` / `jobs_one_us` are in no guide, no sentence contradicts them: unfiled; `UX-1620`'s rule (a fork child that exits writes no END) and `UX-1747`'s vfork test are in no guide, and `json-contracts.md:509`'s `fork_only_exits`/`unmatched_ends` row ("exits for a process that only ever forked") was not re-read against a post-`UX-1620` capture: unfiled, not reproduced; `UX-1574`'s `read_edges` (`schemas.py`, a `pruning-edge` evidence key) is named by no guide; `UX-1575`'s mesh title now counts built elements, and only dated pasted blocks quote the old text (`README.md:175`, `real-project.md:612`, a 2026-08-17 capture) |
| last-updated claims | `architecture.md:431` *Updated 2026-12-05 (after `UX-1751`)* against `git log -1` 2026-12-05: matches, and its 66 and 29 are exact; its first sentence says "the `bga capture` row names `source_subtree.py`" where the table row at `:55` links the tail chapter and the *map bullet* at `:98` names the module, and `:98` lost the comma before `tools/native_trace/source_subtree.py` (unfiled, Low); `jobserver-protocol.md` **Version:** 5, unmoved by the window's `UX-1661` text (no format change); `directions-history.md`'s round-197 row omits `UX-1747`, which `round-197.md:8` closes (filing 4) |

### One gap in this sweep

Not read: `bga/viewer/` (no document in the diff names it; `UX-1685`, filed, covers the viewer's missing marker for
`host_speed`), `docs/spec/`, the round documents' bodies beyond their `closed`/`filed` lines, `tools/native_trace/hook.c`
beyond the diff's added lines (no `make`/hook build was run, so `UX-1613`'s WIPEONFORK page and `UX-1747`'s kcmp fallback
were read, not executed), `tools/dev_codex_status.py` beyond `:32`. Not run: `make test` (only the three guards named
above and `test_the_review_has_a_cadence.py`, which is red at 27 > 25 for the reason this entry fixes); the 27 task files'
pasted blocks are dated records and were not re-run. The cross-host reproduction is two hand-built run directories from
`tests/unit/test_a_cross_host_verdict_reads_against_the_median_ratio.py`'s helpers, not a real capture pair; the gate
exit 0 is with `--allow-cross-host` (without it the cross-host gate refuses, exit 6, which is documented). `UX-1667`,
`UX-1689`, `UX-1746` are in no round document, so I could not name their round; `UX-1689`'s Outcome and `UX-1746`'s
`codex-reviews.md` sentence were read. `bga-bench/CLAUDE.md` is another tree and was not compared.

## Review 45 — 2026-12-05, at 1461 closed rows

Run by one reader over the 27 closes since review 44's marker (1434): round 185's
`UX-1533`, `UX-1534`, `UX-1544`, `UX-1547`, `UX-1552`; round 193's `UX-1648`, `UX-1650`,
`UX-1655`, `UX-1656`, `UX-1657`; round 194's `UX-1631`, `UX-1632`, `UX-1635`; round
195's `UX-1581`..`UX-1586`, `UX-1720`; round 196's `UX-1600`, `UX-1643`, `UX-1664`; the
DTLTO lane's `UX-1651`, `UX-1652`, `UX-1654` (no round document); the steward's `UX-1670`
(the set is the closed ids now less the ids at `b9ada9008`, review 44's commit; the
brief named 18 of them, and round 185's five, the DTLTO lane's three and `UX-1670` are
the other nine), scoped to the documents
`git diff --stat b9ada9008..HEAD -- . ':!docs/backlog' ':!tests'` lists (38 files, 2,285
insertions): `CLAUDE.md`, `fixing-guide.md`, `cli.md`, `jobserver.md`,
`jobserver-protocol.md`, `tools-native_trace.md`, the audits' README and history, and the
code those name (`tools/jobserver/`, `tools/native_trace/pool_escapes.py`,
`tools/bst_native_build_tracer.py`). Five rows filed, nothing fixed.

**The shape** is review 31's: a later row's change that the sentence under an earlier
row does not restate, five times. Every one is in `jobserver-protocol.md` or the one
`cli.md` bullet that copies it; the rounds moved the protocol page themselves (its
**Version:** is 5, its DTLTO row, `start`, `seq`, `of`, `erased` and the `.acquires` file
are all there), and the five sentences left are clauses under rows the rounds changed in
code and in a neighbouring clause only.

```text
$ sed -n 146p docs/design/jobserver-protocol.md | grep -c dead_holder
0                                             # audit.py:365 _closed_empty, called at controller.py:415 and broker.py:374 (UX-1724)
$ sed -n 150p docs/design/jobserver-protocol.md | grep -o "unclaimed after one more[^|]*"
unclaimed after one more decisions read with none live, they are a gone holder's `leaked`   # broker.py:498 `if self._decisions_at.restarts: return` (UX-1725)
$ sed -n 305,312p docs/design/jobserver-protocol.md | grep -c '^| '
8                                             # cli.md:1354 lists three; `erased`, `forgotten` named in no guide (UX-1726)
$ sed -n 277,279p docs/design/jobserver-protocol.md | grep -c outstanding
1                                             # the controller's clause; broker.py:642-655 adds `not over` to the broker's (UX-1727)
$ python3 -c "from tools.native_trace.pool_escapes import jobs_word as j; print(repr(j(['MAKEFLAGS=-j8'])))"
'8'                                           # protocol:233 "a make whose argv carries -jN" (UX-1728)
$ python3 tools/dev_process_bands.py --runs 600 | grep "^bounded\|^judgement"
bounded 57 224k · judgement 171 244k          # CLAUDE.md:30 "244k ... 224k (171 of 518 runs; --runs 600)": exact, UX-1495's third sentence closed by the round
```

### The five checks

| check | result |
|---|---|
| code does what it says | the protocol's DTLTO row as `token.c`'s `dtlto_main` (`--slots` 1, `--cap` the CPUs, exit 2 on a malformed file or no compiler, `unavailable` rows, one `acquire` and `release` a token); `jobserver.md`'s DTLTO section and `cli.md`'s `--jobserver-lto` as `bga_dtlto` and `bst_native_build_tracer.py:11352` (`pin` the default, no `--help` line); `BGA_TOKEN_START` as `token.c:173-178`; the holder key `(pid, inv, pidns, start)` as `ledger._holder_key`; **the `closed` row's writer and cause (`UX-1724`), the `claimed` expiry (`UX-1725`), the broker's `balanced` (`UX-1727`) and the escape paragraph's width read (`UX-1728`) are the protocol sentences that no longer match the code** |
| contracts have a home | `ids()` 29; `git diff b9ada9008..HEAD -- bga/schemas.py` is empty, so no id and no hint moved; the new `final` field `erased`, the `dtlto` tool rows and the `<ledger>.acquires` file are in the protocol page; `CONSERVATION_KEYS` publishes `unknown` and the guide's list of its values is partial (`UX-1726`); `UX-1593`'s `jobserver_holds` and `jobserver_rows_rejected` are still named by no guide |
| figures invalidated | `CLAUDE.md:30` 244k and 224k at 171 of 518 (`--runs 600`), exact, `UX-1495`'s third sentence; fixing guide 69,001 B against its `~70 KB` (dated, left); README 339 lines; `architecture.md:441` **28 emitted ids** against `ids()` 29, left with `UX-1495`; the 14 `tools/jobserver/*.py` of the map |
| shipped, no document names it | `UX-1651`..`UX-1652` are in the protocol, `jobserver.md` and `cli.md`; `tests/dtlto_arms.py` is in the fixing guide's map; `UX-1635`'s ARG_MAX fallback (ninja reads `MAKEFLAGS` as given, stderr says so), `UX-1654`'s DTLTO attribution (`bga-token` an orchestration binary, `ld.lld-N` work) and `UX-1581`'s `hidepid` rule (a `/proc` mount that hides a process vouches for no namespace) are in no guide and were left unfiled as behaviours of the code with no sentence to contradict; `wrapper-contract.md` still names no `dtlto`, `relay` or `as` mode (`UX-1595`) |
| last-updated claims | `architecture.md:431` *Updated 2026-11-28* against `git log -1` 2026-12-03, unchanged (`UX-1495`); `jobserver-protocol.md` **Version:** 5, which `UX-1534` and `UX-1651` moved; `UX-1560`'s `unavailable` meaning, which review 44 left undecided, was not decided in the window either |

### One gap in this sweep

`round-196.md`'s `closed` line names `UX-1643` and `UX-1600`; `UX-1664` closed after it was
written and is in no round document, and `UX-1651`, `UX-1652`, `UX-1654` and `UX-1670` have
none; the ledger carries them and the record was left as dated. `token.c`'s 547 changed
lines and `_common.sh`'s 341 were read against the protocol page's DTLTO, relay and key
sentences and against the closes' Outcomes, not run; `UX-1581`'s `hidepid` rule and
`UX-1582`'s `/proc` scan costs were not re-measured; `dtlto` against lld 22 needs a
pinned toolchain and was not run. `UX-1659`..`UX-1661`'s cited lines were re-read
and are unmoved (`cli.md:821` is `:822` now, `UX-1534`'s `BGA_TOKEN_START` row above it). The 27 task
files' pasted blocks are dated records and were not re-run. The whole window is one subsystem; the
viewer, the schemas and the CLI's other chapters moved by no close and were not read.

## Review 44 — 2026-12-04, at 1434 closed rows

Run by one reader over the 27 closes since review 43's marker (1407): round 187's
`UX-1536`, `UX-1541`, `UX-1545`, `UX-1546`, `UX-1553`, `UX-1555`, `UX-1641`, `UX-1642`,
`UX-1645`, `UX-1646`; round 188's `UX-1525`, `UX-1550`, `UX-1557`, `UX-1564`; round
189's `UX-1538`, `UX-1549`, `UX-1556`, `UX-1561`, `UX-1565`, `UX-1566`; round 190's
`UX-1551`, `UX-1559`, `UX-1560`, `UX-1562`, `UX-1563`; round 191's `UX-1510`,
`UX-1640` (the set is the closed ids now less the ids at `7cc21980e`, review 43's
commit), scoped to the documents `git diff --stat 7cc21980e..672ba45dc -- . ':!docs/backlog'
':!tests'` lists (33 files, 2,410 insertions): `CLAUDE.md`, `fixing-guide.md`, `cli.md`,
`jobserver.md`, `real-project.md`, `jobserver-protocol.md`, `ci.yml`, `setup.py`, and the
code those name (`bga/findings.py`, `tools/jobserver/`, `tools/native_trace/`,
`tools/bst_untraced_cause.py`). Three rows filed, nothing fixed. Lane 374 (audit and
refunds) is not in this tree and was not read.

**The shape** is review 31's: a later row's change that the sentence under an earlier
row does not restate, three times. The window is quieter than review 43's: the
protocol page was moved by the rounds themselves (its escape, `unknown` and `final`
rows carry `UX-1536`, `UX-1549`, `UX-1556`, `UX-1560`, `UX-1565`, `UX-1566`,
`UX-1642`), and the three sentences left are in the three documents the rounds did
not touch.

```text
$ sed -n 821p docs/guides/cli.md | grep -c "samu\|driver\|longest\|no jobserver client"
0                                             # bga/findings.py _escape_kind: make, driver, other, unread (UX-1659)
$ grep -n "once at exit" docs/design/areas/tools-native_trace.md | cut -c1-60
14:4. **Opened file paths** (`UX-46`, opt-in vi  # hook.c:988 write_opens_before_exec, called at :1019 and :1025 (UX-1660)
$ grep -n -i "truncat\|rotat" docs/design/jobserver-protocol.md | cut -c1-40
290:| the ledger was truncated or replaced      # :167 "from where the last read stopped"; _io.py:286 _Cursor restarts at 0 (UX-1661)
$ python3 tools/dev_process_bands.py --runs 232 | grep "^bounded\|^judgement"
bounded 56 224k · judgement 165 244k          # CLAUDE.md:30 "240k ... bounded's 223k (165 of 511)": UX-1495's third sentence again
```

### The five checks

| check | result |
|---|---|
| code does what it says | `jobserver-protocol.md`'s escape paragraph as `pool_escapes.py:34-40` (`_MAKES`, `_NO_CLIENT`, `_DRIVERS`, the two reasons) and `SLACK = 1.0` have it; `jobserver.md:173-177` and the protocol's `unavailable` and `R,W` rows as `_common.sh:960-990` and `token.c`'s `relay_uncapped`; `real-project.md:438-444` as `tools/bst_untraced_cause.py`; `cli.md:145` and `real-project.md:277-288` as `prebuilt.py`'s `wheel_platform`, `libc_fields` and `host_libc`; **`cli.md:821` names one of the finding's three kinds (`UX-1659`); `tools-native_trace.md:14` says one flush (`UX-1660`); the protocol's shim-files paragraph has no reset rule (`UX-1661`)** |
| contracts have a home | `ids()` 29; `git diff 7cc21980e..672ba45dc -- bga/schemas.py` is empty, so no id and no hint moved; the new `final` fields `restarted` and `forgotten` and the `file: ledger` row are in the protocol page; `longest_job_us` and the `reason` strings are in the protocol and in no schema (`jobserver_escapes` is in none, as at review 43); `UX-1593`'s `jobserver_holds` and `jobserver_rows_rejected` are still named by no guide |
| figures invalidated | `CLAUDE.md:30` 240k and 223k against 244k and 224k at the same 165 (`UX-1495`'s third sentence, exact at review 43); fixing guide 68,894 B against its `~70 KB` (dated, left); README 339 lines; `architecture.md:441` **28 emitted ids** against `ids()` 29, left with `UX-1495`; `jobserver-protocol.md`'s "first four causes" still the first four rows of its table |
| shipped, no document names it | `UX-1525`'s musllinux tag, `UX-1538`'s cause line and `UX-1560`'s uncapped fallback are in a guide; `tools/bst_untraced_cause.py` and `tests/pool_escapes_frozen.py` are in the fixing guide's map, as are `jobserver_harness.py` and `jobserver_longrun.py` (the harness's line is one sentence over 519 changed lines, left); `ci.yml`'s musl steps sit in `prebuilt-portable`, still in no document (as review 43 left it); **the finding's two new kinds (`UX-1659`), the exec flush (`UX-1660`), the shim files' reset (`UX-1661`)** |
| last-updated claims | `architecture.md:431` *Updated 2026-11-28* against `git log -1` 2026-12-03, unchanged since review 43 (`UX-1495`); `jobserver-protocol.md` **Version:** 4, held to its form by `test_the_protocol_names_every_row_kind.py`; the window added no row kind, action or auth style, but `UX-1560` changed what an `unavailable` row means for a relay's make (auth kept, `-jN` dropped), which the page's own rule may count as a bump and which was not decided |

### One gap in this sweep

Whether `UX-1560`'s change to the `unavailable` row's meaning bumps the protocol's
**Version:** was not established; the page's rule reads "changes meaning" and the
row's fields did not move. `jobserver_harness.py`'s 519 changed lines were read by
their task rows' Outcomes, not run. `ci.yml`'s two musl steps need Docker and
Alpine 3.20 and were read, not run, and `cli.md`'s `BGA_COMPAT_DIR` figures were
not re-run. The 27 task files' pasted blocks are dated records and were not
re-run. Round documents 187-191 were read for their closed-id lists against the
closed ledger (27 of 27), not for their prose; lane 374 is outside the tree.

## Review 43 — 2026-12-04, at 1407 closed rows

Run by one reader over `closed.md` 1381 to 1407 (26 closes: `UX-1511`, `UX-1518`,
`UX-1521` of round 182; `UX-1514`, `UX-1515`, `UX-1526`..`UX-1528`, `UX-1531`,
`UX-1532` of round 183; `UX-1512`, `UX-1513`, `UX-1516`, `UX-1522`..`UX-1524`,
`UX-1529`, `UX-1530`, `UX-1542`, `UX-1543` of round 184; `UX-1517`, `UX-1519`,
`UX-1554`; `UX-1535`, `UX-1537`, `UX-1558` of round 186), scoped to the documents
`git diff --stat 2bcbaed95..HEAD -- . ':!docs/backlog' ':!tests'` lists (92 files,
7,688 insertions): `CLAUDE.md`, `CHANGELOG.md`, `architecture.md`, `fixing-guide.md`,
`cli.md`, `jobserver.md`, `json-contracts.md`, `wrapper-contract.md`,
`tools-native_trace.md`, `real-project.md`, `examples/README.md`, the new
`jobserver-protocol.md`, and the code those name (`tools/jobserver/` and its
`client/`, `bga/cli.py`, `bga/findings.py`, `bga/plane2.py`, `ci.yml`). Four rows
filed, nothing fixed.

**The shape** is review 31's: a later row's change that the sentence under an
earlier row does not restate, three times (`UX-1592`, `UX-1594`, `UX-1595`), and
once as keys a round published that no guide was moved to (`UX-1593`). The window
is smaller than review 42's in one respect: its rows rewrote their own sentences
(`wrapper-contract.md`'s token-return trap, `CLAUDE.md:30`'s figures, the
`BST_TRACE_*` and `BGA_*` rows), so `UX-1495` is now two sentences, not four.

```text
$ sed -n 273p tools/native_trace/bwrap_shim.py; sed -n 44p docs/design/areas/tools-native_trace.md
from ..jobserver.shim_policy import (          # "only caller" (UX-1594)
only caller. `report_block()` is the one function that crosses back:
$ grep -nw "dd\|timeout" tools/jobserver/client/wrappers/_common.sh
(no output)                                   # examples/README.md:436 "The wrapper's own `dd`, `timeout`" (UX-1592)
$ git grep -n "jobserver_holds\|jobserver_waits\|\"decisions\"" -- bga | wc -l
0                                             # three plane2.json keys no module reads (UX-1593)
$ grep -c "bga_run_make\|relay\|bga-token as" docs/guides/wrapper-contract.md
0                                             # tools/jobserver/client/wrappers/make (UX-1595)
$ python3 tools/dev_process_bands.py --runs 232 | grep "^bounded\|^judgement"
bounded 53 223k · judgement 156 239k          # CLAUDE.md:30 "239k ... bounded's 223k (156 of 495)": exact
```

### The five checks

| check | result |
|---|---|
| code does what it says | `jobserver-protocol.md`'s 14 controller causes, 0.25 s, 1 s, 0.1 s, 5 s, 512 bytes and 8,192-byte `argv` as `controller.py`, `broker.py`, `bwrap_shim.py:1366`, `token.c:55` and `hook.c:777` have them; `bga jobserver doctor` exits 1 on no auth and on a missing FIFO as `cli.md:1461` says; `wrapper-contract.md`'s helper section as `_common.sh:590-687` and `token.c:749` (signals, `BGA_TOKEN_GRANT`, the `unavailable` row); `BGA_MAKE_DEPTH`'s 17th refusal as `_common.sh:782`; **`tools-native_trace.md:44` and `architecture.md:98` call the tracer the package's only caller (`UX-1594`); `examples/README.md:436` and `stage_applets.sh:2` stage two applets the wrapper no longer runs (`UX-1592`); the contract has no `make` entry (`UX-1595`)** |
| contracts have a home | `ids()` 29, `printable()` 10, `superseded()` 12, `names()` 11, `unprintable()` 19; `git diff 2bcbaed95..HEAD -- bga/schemas.py` is two description strings, `plane2/v4` the only id moved; `bga analyze --schema` 66 properties as `architecture.md:440` says; consumer surface 657 as `json-contracts.md:184` says; `json-contracts.md:14` Twenty-nine, `:48` nineteen and twelve; `CHANGELOG.md`'s Unreleased row names `plane2/v4` and `bga jobserver`; **the five `jobserver*` keys of `plane2/v4` that `UX-1514`..`UX-1542` added have no guide, four of them no reader (`UX-1593`)** |
| figures invalidated | `CLAUDE.md:30` 239k, 223k, 156 of 495 as the command prints (`UX-1495`'s third sentence is closed); fixing guide 68,687 B against its `~70 KB` (dated, left); `bga --version` 0.6.3 against `CHANGELOG.md`'s newest tagged row; README 339 lines; the CI matrix four Pythons as `CLAUDE.md:16` says; **`examples/README.md:3` "Six real BuildStream projects" over 18 (`UX-1592`)**; `architecture.md:441` **28 emitted ids** against `ids()` 29, left with `UX-1495` |
| shipped, no document names it | every `BST_TRACE_*` and `BGA_*` name added in the window appears in a guide (22 names: `git diff 2bcbaed95..HEAD` added lines through `grep -oE`, then `git grep -l`); `bga jobserver`, `--jobserver-subpool`, `pool-escape` and `BGA_HOOK=prebuilt`'s manylinux tag are in `cli.md`, `plane2/v4` in `json-contracts.md` and the spec; `ci.yml`'s `prebuilt-portable` job is in no document and in `test_a_docs_only_diff_runs_its_guards.py`'s job list; **`bga-token as` and the `make` wrapper's entry point (`UX-1595`), the `jobserver*` keys (`UX-1593`)** |
| last-updated claims | `architecture.md:431` *Updated 2026-11-28* against `git log -1` 2026-12-03 (`UX-1495`'s fourth sentence, now also `plane2/v4`, `bga jobserver` and the package split unrestated); `jobserver-protocol.md` **Version:** 4 held to its form by `test_the_protocol_names_every_row_kind.py:191`; `cli.md`, `wrapper-contract.md`, `tools-native_trace.md` and `fixing-guide.md` last changed 2026-12-03, inside the window and covered above |

### One gap in this sweep

`jobserver-protocol.md` was read whole, but its field lists were spot-checked
(the `final` row's fields, the 14 causes, the six `unknown` strings, four timings)
rather than every row's, and whether **Version:** 4 was bumped by every change that
the page's own rule says bumps it was not established. `cli.md`'s `BGA_COMPAT_DIR`
row (2.8 GB, 44.8 s, eight closures) was not re-run: this machine has 1.9 GB staged.
`examples/10-jobserver/check_pool_escapes.py` and the `ci.yml` steps for `10` and
`18` need `bst` and a real bwrap and were read, not run. The 26 task files' and round
documents 182-186's pasted blocks are dated records and were not re-run;
`bga snapshot` takes none of `--jobserver-pool`, `--jobserver-capacity` or
`--jobserver-subpool`, which is a flag gap and not a sentence, so it was left.

## Review 42 — 2026-12-01, at 1381 closed rows

Run by one reader over `closed.md` 1352 to 1381 (29 closes: `UX-1432`, `UX-1436`,
`UX-1439`..`UX-1441` of round 178; `UX-1451`, `UX-1456` of round 179;
`UX-1457`..`UX-1466` of round 180; `UX-1480`..`UX-1485`, `UX-1486`, `UX-1487` of
round 181; `UX-1490`..`UX-1493` of #363 and #364), scoped to the documents
`git diff --stat 315cccada..HEAD -- . ':!docs/backlog' ':!tests'` lists
(37 files, 2,198 insertions): `CLAUDE.md`, `rules.md`, `fixing-guide.md`,
`codex-reviews.md`, `cli.md`, `wrapper-contract.md`, `in-step-parallelism.md`,
`tools-native_trace.md`, the `architect`, `verifier` and `breaker` briefs, and
the code those name (`tools/jobserver/`, `_common.sh`, the Codex hook). Five rows
filed, nothing fixed.

**The shape** is review 31's: a later row's change that the sentence under an
earlier row does not restate, four times in one filing (`UX-1495`), and then
twice as a *behaviour* no reader of the status or the page was moved to.

```text
$ grep -n "trap bga_release EXIT\|dd if=/dev/fd/9" tools/native_trace/wrappers/_common.sh
266: trap bga_release EXIT          272, 273, 277: the reads     # wrapper-contract.md:91 "immediately after acquiring"
$ grep -n "^from \.\.\|^from tools\|^from bga" tools/jobserver/*.py
(no output)                                                   # tools-native_trace.md:49 "stdlib and bwrap_shim.py only"
$ python3 tools/dev_process_bands.py --runs 232 | grep "^bounded\|^judgement"
bounded 53 223k · judgement 146 240k                          # CLAUDE.md:30 "242k ... bounded's 228k (146 of 455)"
$ grep -n "== 130" tools/*.py bga/*.py
tools/bga_snapshot.py:987                                     # UX-1486: a SIGTERM'd capture exits 143
```

### The five checks

| check | result |
|---|---|
| code does what it says | `wrapper-contract.md`'s token-return trap is the old order (`UX-1495`); `tools-native_trace.md:49` names an import `UX-1466` removed (`UX-1495`); the Codex gate refuses `gh api -X PUT .../pulls/361/merge`, takes `BGA_CODEX_BLOCKED`, and passes `gh pr merge 361 --squash` with exit 0 (`UX-1498`); `bga snapshot`'s interrupt branch reads 130 only (`UX-1496`); `resolve_jobserver_ceiling` and `_jobserver_value` agree with `UX-1465`; `BST_TRACE_WRAPPER_CAP`, `BGA_WRAPPER_ACQUIRE_MS` and the `threads` row name `lld-link` as `wrappers/` ships it |
| contracts have a home | `ids()` 28, `printable()` 10, `superseded()` 11, `names()` 11, none moved (`git diff 315cccada..HEAD -- bga/schemas.py` empty); `bga analyze --schema` 66 properties as `architecture.md:437` says; consumer surface 657 as `json-contracts.md:183` says; `jobserver_pool.conservation`, `leaks_by_cause`, `token_seconds` and their five numbers are in `cli.md:1348` |
| figures invalidated | **`CLAUDE.md:30`'s 242k and 228k read 240k and 223k** (`UX-1495`); fixing guide 66,728 B against its `~70 KB` (a dated approximation, left); `bga --version` 0.6.3 against `CHANGELOG.md`'s newest row; 23 viewer modules; `README.md` 339 lines; 1381 closed in `--counts` |
| shipped, no document names it | env vars added in the window (`BGA_CODEX_BLOCKED`, `BGA_COMPAT_DIR`, `BGA_WRAPPER_FORK`, `BST_TRACE_ELEMENT`, `BST_TRACE_INVOCATION`, `BST_TRACE_JOBSERVER_AUDITED`) each appear in a guide; **`UX-1464`'s raise and refusal, `UX-1465`'s refusal (`UX-1499`), `UX-1486`'s 143 (`UX-1496`) and the three process rules `UX-1491`..`UX-1493` (`UX-1497`) appear in none** |
| last-updated claims | `architecture.md:428` *Updated 2026-11-28* against `git log -1` 2026-12-01 (`UX-1495`); `cli.md`, `wrapper-contract.md` and `tools-native_trace.md` last changed 2026-12-01, inside the window and covered by the rows above |

### One gap in this sweep

`docs/guides/jobserver.md` (166 lines, last changed 2026-10-31) was read for
its auth-style tables only; the 29 task files' and round documents 179-181's
pasted blocks are dated records and were not re-run; `bga/disclosure.py`'s
`_BINARIES` lists neither `lld-link` nor `mold` and pseudonymises both as
`b-`, so it was read and left.

## Review 38 — 2026-10-11, at 1292 closed rows

Run by one reader over rounds 171-173 (`closed.md` 1264 to 1292: 28
closes, `UX-1332`..`UX-1334`, `UX-1315`, `UX-1336`, `UX-1337`,
`UX-1282`..`UX-1284`, `UX-1310`, `UX-1314`, `UX-1338`..`UX-1341`,
`UX-1344`..`UX-1348`, `UX-1343`, `UX-1350`, `UX-1351`, `UX-1309`,
`UX-1342`, `UX-1353`, `UX-1349`, `UX-1040`), scoped to the documents
`git diff --stat e46be11e8~1..HEAD -- docs README.md` lists outside the
task files and the audits: `README.md`, `release-guide.md`,
`anonymized-bundle.md`, `styleguide.md`, `ci-comment.md`, `cli.md`,
`graph-owner.md`, `jobserver.md`, `json-contracts.md`, `real-project.md`,
`viewer.md` and `wrapper-contract.md`, plus `CLAUDE.md` and the skills it
names. One row filed, nothing fixed.

**The shape** is review 31's: a later row's change that the sentences
written under an earlier row do not restate. `UX-1348` cut the push
matrix from four Pythons to three and left the number in five places:

```text
$ sed -n 105p .github/workflows/ci.yml
        python-version: ${{ fromJSON(github.event_name == 'pull_request' && '["3.12"]' || '["3.12","3.13","3.14"]') }}
$ git grep -n "all four (\|runs all four" -- CLAUDE.md .claude docs/contributing
CLAUDE.md:16; .claude/skills/decompose/SKILL.md:172; .claude/skills/verify/SKILL.md:62;
docs/contributing/fixing-guide.md:144, :673
```

### The five checks

| check | result |
|---|---|
| code does what it says | `release-guide.md`'s `bga release-notes --from <marker> [--to <marker>]` is what `bga release-notes --help` prints (`UX-1341`); `bga --help` lists `variant-cost` once; `requires-python >=3.12` and the matrix agree; **five sentences say *all four* against a matrix of three (`UX-1355`)** |
| contracts have a home | `ids()` 28, `printable()` 10, `superseded()` 11, `names()` 11 as review 37 recorded; `bga --version` 0.6.0 as `pyproject.toml:7` (`UX-1344`) |
| figures invalidated | `_consumer_surface()` 640 (`test_the_documents_keep_up_with_the_contracts.py:325`), `json-contracts.md:183` *640 keys*; 23 viewer modules (`ls bga/viewer/*.js`); `CLAUDE.md`'s *141 of 425 runs*, 241k against 230k reproduces at `dev_process_bands.py --runs 232` (judgement 141, 241k; bounded 230k) |
| shipped, no document names it | the round's behaviour changes (`UX-1315`, `1336`, `1337`, `1347` in `wrapper-contract.md`, `jobserver.md`; `UX-1310`, `1314` in `graph-owner.md`, `cli.md`) are each named in a guide changed by the window; `UX-1338`, `1345`, `1346`, `1350` are test or guard changes with no user surface |
| last-updated claims | `git log -1 --date=short -- docs/guides/cli.md` 2026-10-07, after the window's last `cli.md` row; `architecture.md:1146`'s *fifteen viewer modules* is an `UX-294`-dated record |

### One gap in this sweep

`ruff`'s `target-version = "py39"` (`pyproject.toml:191`) against
`requires-python >=3.12` was read and left: `UX-1348` dates it as
deferred with a measured count, and the rewrite is its own row's. The 28
task files' pasted readings are dated records, not re-run.

## Review 37 — 2026-10-03, at 1264 closed rows

Run by one reader over round 170 (`closed.md` 1234 to 1264: 30 closes,
`UX-1296`..`UX-1331`), scoped to the documents
`git diff --stat 44afd957 HEAD -- docs README.md` lists: `cli.md`,
`json-contracts.md`, the README, `docs/README.md`, the fixing guide's §6,
`architecture.md`, `graph-owner.md` and `real-project.md`. Three rows
filed, nothing fixed.

**The shape** is a rename or addition that landed in some documents and
not the contract prose beside them:

```text
$ git grep -n "bga junction-cost" -- docs/guides/json-contracts.md bga/schemas.py
docs/guides/json-contracts.md:23, :717, :722; bga/schemas.py:7041
$ git grep -n "different_work" -- bga/compare.py bga/schemas.py docs/guides/json-contracts.md
bga/compare.py:91        # no hit in the schema description at schemas.py:6948
```

### The five checks

| check | result |
|---|---|
| code does what it says | `cli.md`'s blast junction reading, `--no-cost` project read and `different work` verdict match `blast.py` and `compare.py`; `variant-cost` is listed and `junction-cost` an unlisted alias (`bga/cli.py:2718`); **`schemas.py:6948` omits the fifth verdict (`UX-1333`)** |
| contracts have a home | `ids()` 28, `printable()` 10, `superseded()` 11, `names()` 11; `analyze/v7` 66 properties as `architecture.md` says; `by_junction`, `read_from`, `project_targets`, `did_you_mean` are in `json-contracts.md`; **`:23,717,722` and `schemas.py:7041` name the old emitter (`UX-1332`)** |
| figures invalidated | `_consumer_surface()` 639, `json-contracts.md:183` *639 keys*; `docs/README.md`'s `variant-cost` rows; §6's `junction_rollup.py` row resolves |
| shipped, no document names it | **`UX-1322`, `1325`, `1328`, `1329`, `1331` are in no guide (`UX-1334`)**; `UX-1320`, `1321`, `1323`, `1324`, `1326`, `1327`, `1330` are |
| last-updated claims | `architecture.md`'s *Updated 2026-10-03 (after `UX-1327`)* and `cli.md` last touched 2026-10-03 agree; `real-project.md:267`'s `pip install -e ".[bst]"` is the contributor mode the README names |

### One gap in this sweep

`cli.md` outside the round's hunks was not re-read (`UX-1290` splits it),
and the twelve task files' own pasted readings are dated records, not re-run.

## Review 36 — 2026-10-02, at 1234 closed rows

Run by one reader over rounds 165, 166 and 167 (`closed.md` 1202 to 1234:
32 closes), scoped to the documents round 167 created or changed
(`git diff --stat origin/main...HEAD -- docs README.md CHANGELOG.md examples`):
`pilot.md`, `json-contracts.md`, `docs/README.md`, `audits/README.md`,
`directions-history.md`, `directions.md`, `cli.md`'s bundle, doctor and
compare hunks, `ci-comment.md`, `continuous-build-improvement.md` and the
README. The same-day docs audit's rows (`UX-1289`..`UX-1295`) were not
re-filed. Four rows filed, nothing fixed.

**The shape** is a new page whose sentences describe the code's
neighbour rather than the code. `pilot.md`'s threshold is `cli.md`'s
*three runs* with the kit's own baseline left out of the count:

```text
$ pytest scratch/test_band_threshold.py -s      (the pilot guard's fixture, 2..4 kept, candidate 30% slower)
prior=2 kept_total=3 tsv=...review default rule 4
prior=3 kept_total=4 tsv=...review default rule 4
prior=4 kept_total=5 tsv=...review default band 4
```

### The five checks

| check | result |
|---|---|
| code does what it says | **`pilot.md:63-65,133` three kept runs → four (`UX-1296`)**; **`:132` exit 6 *no comment* → a 2,263-character comment on a cross-host candidate (`UX-1296`)**; **`:135-143`'s readings are kept by no workflow step on a pull request (`UX-1297`)**; `COMPARED_FIELDS` is CPU model, count and memory as `ci-comment.md` says; doctor's `c-compiler` is `compile_hook`'s; `--anonymize` refuses `--no-plane2` (`bga/cli.py:1999`) |
| contracts have a home | `ids()` 28, `printable()` 10, `superseded()` 11, `reads()` 3 — `json-contracts.md`'s *twenty-eight*, *last eighteen*, *eleven*, *other ten* reproduce; **the band's skipped-for-host count and `--bundles` source are in the comment and no `compare/v2` key (`UX-1298`)** |
| figures invalidated | `pilot.md`'s overhead rows are `real-project.md:355-358`; its jobserver rows `jobserver.md:14-54`; *33%* is `UX-899`'s; README 339 lines as its own comment says; `docs/README.md`'s ten terms and *Parts 0-44*, *`I1`-`I13`*; **`in-step-parallelism.md:268`'s `directions.md:1822` is now `:2255` (`UX-1299`)** |
| shipped, no document names it | `UX-1285`..`UX-1288` and `UX-1295` are in `cli.md`, `ci-comment.md` or `pilot.md`; CHANGELOG's Unreleased carries the contract delta only, by design (`UX-1078`) |
| last-updated claims | every scoped file last touched 2026-10-02; the dated ones (`directions.md:3`, `directions-history.md:7,362`, `continuous-build-improvement.md:3,12`) are records; **`architecture-review.md:5` and `audits/README.md:13` name a round table and an order that moved (`UX-1299`)** |

### One gap in this sweep

`continuous-build-improvement.md` section 4 (*25 versioned documents with
`--schema` behind each*) and §6 (*no percentage anywhere in the tree*)
were read as records of its 2026-09-20 dateline, though its status line
now reads *as of 2026-10-02*; `UX-895` has since measured +7.1% to +9.3%.
`cli.md` outside the three hunks was not re-read; `UX-1290` splits it.

## Review 35 — 2026-10-02, at 1202 closed rows

Run by one reader over round 161, round 163 (`closed.md` 1169 to 1202: 33
closes) and the 67 files
`git diff --name-only bb4defa4..HEAD -- docs/ README.md CLAUDE.md examples/README.md .claude/skills`
lists, 47 of them under `docs/backlog/scenarios/`. One bookkeeping line filed
as `r163` in `bookkeeping.md`, no task file, nothing fixed.

**The shape** is review 34's: guards landed without a section to be found from.

```text
$ for f in $(git diff bb4defa4..HEAD --diff-filter=A --name-only -- tests/unit | grep -v pycache); do echo "$(grep -c $(basename $f) docs/design/styleguide.md) $f"; done | awk '{print $1}' | sort | uniq -c
     12 0
      1 1
      1 2                          # of 14 added; none of the 12 cites a § in its own file
```

Filed as one `r163` `coverage` line; `r155`, `r158` and `r160` are its open predecessors.

### The five checks

| check | result |
|---|---|
| code does what it says | `PAGE_BUDGET_B = 165_000` at `tools/bga_view.py:782`, `cli.md:2268` and the three guards' comments name `UX-1233`; `bga/consistency.py` is in the fixing guide §6 map (`:227`); `cli.md:1106` names `total_duration_delta_share` (`UX-1257`) and `:1458` `agent_sizing` |
| contracts have a home | `ids()` 28, `printable()` 10, `superseded()` 11, `names()` 11 - `analyze/v7` is published and `analyze/v6` reads *read, never written* at `architecture.md:414` and `docs/README.md:84`; `schemas.schema('analyze/v7')` gives 65 properties, as `architecture.md:514` says |
| figures invalidated | `_consumer_surface()` 611, `cli.md:1157` *611 keys*; 24 hint rows in the styleguide, `format.js` *of the 24*; 23 viewer modules; `CLAUDE.md` *117 of 353*, `dev_process_bands.py --runs 232` gives 117, 318k, 249k of 353 |
| shipped, no document names it | `by_binary` rows, `agent_sizing`, `findings[].step` and the compare share are in `architecture.md`, `cli.md` and task files `UX-1247`, `UX-1254`, `UX-1257`; the exception is the guards, above |
| last-updated claims | `docs/README.md:354` and `round-register.md:151` carry round 163; `directions.md:2116` carries row 163; 1202 closed, 14 open in `dev_close_task.py --counts` |

### One gap in this sweep

The task files' own pasted measurements (`UX-1219`..`UX-1257`) are dated
records and were not re-run.

## Review 34 — 2026-10-01, at 1169 closed rows

Run by one reader over round 160 and `UX-1240`, `UX-1241` (`closed.md` 1142 to
1169: 27 closes) and the 57 files
`git diff --name-only 41ad53a6..HEAD -- docs/ README.md CLAUDE.md examples/README.md .claude/skills`
lists, 44 of them under `docs/backlog/scenarios/`. One bookkeeping line filed
as `r160` in `bookkeeping.md`, no task file, nothing fixed.

**The shape** is review 33's: guards landed without a section to be found from.

```text
$ for f in $(git diff 41ad53a6..HEAD --diff-filter=A --name-only -- tests/unit); do echo "$(grep -c $(basename $f) docs/design/styleguide.md) $f"; done | grep -c '^0'
7                                  # of 8 added; none of the 7 cites a § in its own file
```

Filed as one `r160` `coverage` line; `r155` and `r158` are its open predecessors.

### The five checks

| check | result |
|---|---|
| code does what it says | `PAGE_BUDGET_B = 160_000` at `tools/bga_view.py:782`; `cli.md`'s `task_durations_us` row names `UX-1194`; `what-the-viewer-answers.md:21` reads *57 top-level sections*, held by `test_a_counted_figure_is_derived.py` |
| contracts have a home | `ids()` 27, `printable()` 10, `superseded()` 10, `names()` 11 - unchanged from review 33; `bga analyze --schema` gives 64 properties, as the new `architecture.md` entry says |
| figures invalidated | `_consumer_surface()` 607, `cli.md:1150` *607 keys*; 24 `bga:` hints, `format.js` *of the 24*; 23 viewer modules; `CLAUDE.md` *117 of 330*, `dev_process_bands.py --runs 232` gives 117, 318k, 249k of 330 |
| shipped, no document names it | the Plane 2 report and the hook's path dedup are in task files `UX-1240`, `UX-1241`; the exception is the guards, above |
| last-updated claims | `docs/README.md:351` and `round-register.md:149` carry round 160; `directions.md:2114` carries row 160; 1169 closed, 18 open in `dev_close_task.py --counts` |

### One gap in this sweep

The task files' own pasted measurements (`UX-1240`, `UX-1241`) are dated
records and were not re-run.

## Review 33 — 2026-10-01, at 1142 closed rows

Run by one reader over rounds 156-158 (`closed.md` 1109 to 1142: 33 closes,
`UX-1161`..`UX-1193`) and the 58 files
`git diff --stat 3e6feb45..HEAD -- docs/ README.md CLAUDE.md examples/README.md .claude/skills`
lists, `styleguide.md` (120 lines changed) and the task files carrying most. One
bookkeeping line filed as `r158` in `bookkeeping.md`, no task file, nothing fixed.

**The shape** is review 32's: rules landed with their guards and without the
section that would lead a reader to them.

```text
$ for f in <the 23 test files the window added>; do grep -c $f docs/design/styleguide.md; done
                                   # 14 read 0, and none of the 14 cites a § in its own file
```

Filed as one `r158` `coverage` line in `bookkeeping.md`.

### The five checks

| check | result |
|---|---|
| code does what it says | `PAGE_BUDGET_B = 160_000` at `tools/bga_view.py:782`; `README.md`'s pasted block moved `-` to an em dash and `bga/report/_shared.py:116` prints the em dash; every `test_*.py` and `bga/`/`tools/`/`docs/` path the added sentences name exists |
| contracts have a home | `ids()` 27, `printable()` 10, `superseded()` 10, `names()` 11 - unchanged from review 32; `cli.md`'s `elements.fan_in` row names `dependents`, `dependent_count` |
| figures invalidated | `_consumer_surface()` 606, `cli.md:1150` *606 keys*; 24 `bga:` hints emitted, 24 styleguide rows, `format.js` *21 of the 24*; §3e's 38,226 px and 43,158 + 1,129 px sit under the guard's 38,400 and 44,629, 1,020 controls at the table's 1,020; `CLAUDE.md` *115 of 302*, `dev_process_bands.py --runs 232` gives 115, 318k, 249k; 23 viewer modules |
| shipped, no document names it | the pager, keyed-by tables, the element view and the compact rail each have a styleguide section; the exception is the guards, above |
| last-updated claims | `docs/README.md` and `round-register.md` carry 156-158; `directions.md` carries three rows, 156 to 158; 1142 closed, 16 open in `dev_close_task.py --counts` |

### One gap in this sweep

Round 158's *18 of 18 guards red on undo* is a dated record and was not
re-run; `rendered-strings.json` (317 lines changed) is read by its guard only.

## Review 32 — 2026-09-30, at 1109 closed rows

Run by one reader over rounds 153-155 (`closed.md` 1079 to 1109: 30 closes,
`UX-1136`..`UX-1160`) and the 42 files
`git diff --stat 36cfcc7a~1..HEAD -- docs/ README.md CLAUDE.md examples/README.md .claude/skills`
lists, `styleguide.md` (103 lines) carrying most. Two bookkeeping lines filed as
`r155` in `bookkeeping.md`, no task file, nothing fixed.

**The shape** is a rule that landed with its guard and without the section that
would lead a reader to it.

```text
$ for f in <the 19 test files the window added>; do grep -c $f docs/design/styleguide.md; done
                                   # 11 read 0: no § in the file, no row in §7 (styleguide.md:2300 on)
$ grep -c "Peak tasks at once" bga/viewer/format.js bga/schemas.py
0 / 2                              # §6e.2.1 "read off TERMS"; the ninth row's word is UX-1151's schema title
```

Filed, as `r155` lines in `bookkeeping.md`: the first `coverage`, the second `doc-drift`.

### The five checks

| check | result |
|---|---|
| code does what it says | `bga/shown.py` exists and `analyzer.py`, `correlate.py` and `findings.py` import it as `qty`, as `fixing-guide.md:269` says; §6e.2.1's eight `TERMS` words are in `format.js`; the `bga:lead` row's reader is `LEAD` at `format.js:65` |
| contracts have a home | `ids()` 27, `printable()` 10, `superseded()` 10, `names()` 11 - unchanged from review 31; `bga:lead` is the one new hint and has its row (`styleguide.md:178`) |
| figures invalidated | 22 hints: 22 table rows, `format.js` *the 19 ... of the 22*, and `UX-1143` moved the count; `_consumer_surface()` 604, `cli.md:1150` *604 keys*; §3e's headroom figures reconcile with the guard's bounds (37,847 + 353 = 38,200; 13,113 + 87 = 13,200; 8,433 + 67 = 8,500; 10,704 + 696 = 11,400); `CLAUDE.md` *102 of 274*, 318k, 249k, `dev_process_bands.py --runs 232` gives 102, 318k, 249k; 23 viewer modules |
| shipped, no document names it | `bga/shown.py`, `bga:lead`, `READER_LABELS`, the keyed-concept table, the compact class and the print rule each have a styleguide line; the exception is the guards, above; `architecture.md` names neither `shown.py` nor `units.py` and no guard reads either, left as it was before the window |
| last-updated claims | `styleguide.md`, `fixing-guide.md`, `directions.md` last touched 2026-09-30, the date of round 155; `round-register.md` carries 153-155; 1109 closed, 11 open in `dev_close_task.py --counts`; `git log -1` on `architecture.md` is 2026-09-29 and no contract or command changed after it |

### One gap in this sweep

Round 155's pasted budgets (149,745 of 150,000 B, `xl_both` 886 of 900 controls)
are dated records at `8b7e3d3b` and were not re-measured; `UX-1167` is open on
them.

## Review 31 — 2026-09-29, at 1079 closed rows

Run by one reader over rounds 151-152 (`closed.md` 1039 to 1079: 40 closes) and the documents
`git diff --stat b8072cd7..HEAD -- docs/ README.md CLAUDE.md examples/README.md .claude/skills`
lists - 44 files, 1,175 insertions. Three bookkeeping lines filed as `r152`
in `bookkeeping.md`, no task file, nothing fixed.

**The shape** is a row's deviation that lives in its Outcome and reaches no
document that states the policy it deviated from.

```text
$ grep -n "verbatim" docs/backlog/scenarios/UX-1066-raw-logs-travel-tokenized.md
63:**Deviation.** Timestamps in the three logs (`ts=`, `wall=`, the wrapper
                                   # anonymized-bundle.md:62 class H "shifted to epoch 0, every delta exact"; :250 "Shift timestamps to epoch 0 | yes"
$ grep -n "Tokenized raw logs" docs/design/anonymized-bundle.md
233:8. Tokenized raw logs, only when a real diagnosis needs them.
                                   # UX-1066 closed in round 152; :60 already says "tokenized line by line"
$ grep -n "make test-touching" .claude/skills/decompose/SKILL.md .claude/skills/verify/SKILL.md
decompose/SKILL.md:167 / :41       # verify/SKILL.md:24 and implementer.md:194: a linked worktree's hook refuses it (UX-1041)
```

Filed, as `r152` lines in `bookkeeping.md`, all `doc-drift`.

### The five checks

| check | result |
|---|---|
| code does what it says | `bga junction-cost` is in `bga --help` and refuses a single run with the sentence `cli.md:1686` and `architecture.md:49` describe; `bga/junction_cost.py` and `tools/dev_red_ledger.py` are in the fixing guide's §6 map; `examples/14-16` exist and `check_shape_property.py` has `two-giants`, `wide-chain`, `memory-giant`, each wired in `ci.yml` |
| contracts have a home | `ids()` 27, `printable()` 10, `superseded()` 10, `names()` 11; `docs/README.md` *Twenty-seven ids*, *last seventeen*, *other ten* (10 commands), release-guide *seventeen live*, `architecture.md` *Seven rows*, spec *seven above* and *all eleven schemas* reproduce; `junction-cost/v1` has a row in the spec, `architecture.md`, `docs/README.md` and `cli.md` |
| figures invalidated | `analyze/v6` 63 properties; `_consumer_surface()` 602; `CLAUDE.md` *83 of 251*, 318k, 249k; round 152's *34-178 of 715 test files* and *1086 scenarios, 7 open, 1079 closed* (`dev_close_task.py --counts`); `anonymized-bundle.md:21`'s *13 rows* is gone |
| shipped, no document names it | `--bundles`/`--load DIR` (`UX-900`), `junction-cost`, `--key-fingerprint`, the quiet grade's weight rule (`styleguide.md:1287`) and `MAXJOBS` promise row each have a line; the three above are the exceptions |
| last-updated claims | `architecture.md`'s newest entry reads 2026-09-29 after `UX-1133`, `git log -1` the same day; the 21 ids round 152 lists as closed are 🟢 in both markers |

### One gap in this sweep

The three *Kept, not current* blocks in `cli.md` (`UX-900`) are dated
records with their commands beside them and were not re-run; the round
document's pasted blocks were not re-run either.

## Review 30 — 2026-09-29, at 1039 closed rows

Run by one reader over rounds 147-150 (`closed.md` 1009 to 1038: rounds
147's four, 148's three, 149's eight, 150's fourteen) and the documents
`git diff --stat 156d7436..HEAD -- docs ':!docs/backlog'` lists - 19
files, 1,061 insertions. Rounds 145 and 146 closed before review 29
and were its subject. Five bookkeeping lines filed, no task file,
nothing fixed. Review 29 has a row and no section; this is the next
section after review 28's.

**The shape** is review 22's: a guard green because it reads a proxy
for what the sentence names.

```text
$ python3 -c "import bga.contracts as c; print(len(c.ids()), len(c.printable()))"
26 10                              # printable() is schemas.names(); tail/v1 has a schema and no --schema
$ python3 -c "from bga.cli import _SCHEMA_BY_COMMAND as C,_SCHEMA_BY_FLAG as F; p=set(C.values()); [p.update(n for _,n in v) for v in F.values()]; print(len(p))"
9                                  # README.md:97 "The other ten each have a command"; :91 "the last seventeen"
$ python3 tools/dev_process_bands.py --runs 400 | grep -E "integrator|^mechanical"
integrator    sonnet         3         84154k            -
mechanical    100           261k       44.3 m          43
                                   # 24 rows, rounds 145-148, carry 88216 not 88k; rescaled, mechanical is 193k
$ grep -n "verifier" docs/audits/round-148.md
37:A verifier ran on `1a498516` and found one leak: a single-dash flag
48:| implementer | sonnet | ... | no separate verifier; the session probed the leaks itself |
                                   # directions.md:2101 "no separate verifier ran", and no UX-1105
$ python3 -c "from bga import bundle; print(len(bundle._layout_relative()))"
15                                 # anonymized-bundle.md:21 "13 rows under one snapshot"
$ python3 tools/dev_process_bands.py --runs; echo $?
dev_process_bands.py: error: argument --runs: expected one argument
2                                  # CLAUDE.md:30's command; --runs 200 gives judgement 83 of 227, bounded 249k
```

Filed, as `r149` lines in `bookkeeping.md`: the first two `coverage`,
the verifier clause `coverage`, the last two `doc-drift`.

### The five checks

| check | result |
|---|---|
| code does what it says | `bga/fingerprint.py` is the §6 row `UX-1073` added; `tail/v1` rows in `cli.md`, `architecture.md` and spec Part 32 (lines 1521-1794, inside 1515-1962) describe `phases` and `complete`, the keys the schema has; `agent_worktree_limits.py` (`UX-1041`) is named where its readers are, `implementer.md` and `verifier.md` |
| contracts have a home | `ids()` 26, `superseded()` 10, `reads()` 3, `names()` 10; release-guide's *sixteen live*, spec's *all ten schemas* and README's *Twenty-six ids* reproduce; `_consumer_surface()` 584 as `cli.md` says; README's *other ten* does not (above) |
| figures invalidated | `analyze/v6` 63 properties, as both new `architecture.md` entries say; 23 `bga/viewer/*.js`; `CLAUDE.md`'s shape figure moved in one round (above) |
| shipped, no document names it | none beyond the above: `BGA_BASELINE_RUN_DIR` (`UX-1083`), `bga_tail_us`/`build_wall_us`, `fingerprint` and `tail.json`'s bundle row each have their line |
| last-updated claims | `architecture.md`'s newest entry reads 2026-09-28, `git log -1` 2026-09-28; the 29 ids rounds 147-150 list as closed are 🟢 in the task file and in `closed.md` |

### One gap in this sweep

The round documents' pasted suite and timing blocks, and the two
2026-09-28 perf audits, are records with their commands beside them
and were not re-run.

## Review 28 — 2026-09-27, at 982 closed rows

Run by one reader over round 142, the UI batch: rows `UX-921` and
`UX-1015`-`UX-1036` (23 closed; `closed.md` 945 to 982 is 37, the
other 14 being rounds 141's and the tail of 140's rows), and the
documents `git diff --stat babba3e5..HEAD -- docs` lists -
`styleguide.md`, `fixing-guide.md` §6, `architecture.md`'s viewer
table, `cli.md`, `directions.md`, `round-142.md`, `agent-runs.md`,
`bookkeeping.md`. Five plain mismatches fixed in place, two
bookkeeping lines filed, no task file.

**The shape** is review 20's: a record no guard reads, beside the tree
that shows it.

```text
$ git merge-base --is-ancestor 41ded5ef HEAD || echo unreachable
unreachable                        # round-142.md:74, agent-runs.md:429; the landed commit is 12afba7a
$ grep -n "Seven verifiers" docs/audits/round-142.md
72:Seven verifiers read the nine tracks after the close, in one shared
                                   # directions.md's round-142 row: "no verifier ran"
$ grep -c '= "bga:' bga/viewer/format.js
18                                 # architecture.md's format.js row: "the nine `bga:` hint keys" (UX-654 fixed the docstring, not this copy)
$ git log --diff-filter=A --format='%h %s' -- bga/viewer/pairs.js
4f84b16e UX-1028: split the pair list out of structured.js at the ceiling
                                   # fixing-guide.md §6: "split from structured.js (UX-268)"
$ ls tests/unit/test_a_fold_bounds_its_interactive_descendants.py
                                   # styleguide.md's rule index, §3j: "binding; guard not filed"; its own §7 names the guard
```

Fixed: the two hashes to `12afba7a`; the round-142 row's verifier
clause from `round-142.md`; the `format.js` row points at the
docstring `UX-654` guards instead of carrying a count; `pairs.js`
credits `UX-268` for the content and `UX-1028` for the split in both
maps; §3j reads `binding`. Filed: two `coverage` lines - nothing reads
a round document's hashes against `HEAD`'s ancestry, and nothing reads
a round-table row against its round document.

### The five checks

| check | result |
|---|---|
| counts | `bga.contracts.ids()` 25, `superseded()` 10, `reads()` 3, `printable()` 9, `unprintable()` 16 - unchanged; `_consumer_surface()` 580, matching `cli.md`'s bold figure; `ls bga/viewer/*.js` 23, matching styleguide.md's pasted `git ls-files` block; 21 `bga:` rows in §1a against *Twenty-one hints*; `dev_close_task.py --counts` 999 / 17 open / 982, and `dev_touching.py --spread` 33-171 of 640, both as `round-142.md` states |
| versions | no contract id moved in the window (`git diff babba3e5..HEAD -- bga/schemas.py` adds no `/v`); `bga:grows` is a hint, not a version |
| paths exist | `bga/schema_hints.py`, `bga/viewer/pairs.js`, `tools/dev_rendered_strings.py` (the §6 additions); every guard §7's §3j/§3k/§6c/§6e rows name; `ALL_ROWS_CEILING` in `structured.js`/`tables.js`, `REVEAL_STEP` in `structured.js`, `JSON_DOOR_CHAR_CAP` in `rawjson.js`, `setOpen` in `chapters.js` - each where §3k's table and §6c's row put it; the r142 bookkeeping line's `for label in` resolves at `dev_rendered_strings.py:133` |
| pasted output current | §3e's `7,600` and `13,200` are `LANDED_HEIGHT_PX` and the 50-element words cell in `test_the_page_has_a_volume_budget.py`; `7,600 - 7,471 = 129` of headroom as stated; `98ab850` (§6e.2) is reachable |
| a Part or invariant held | the 23 rows round 142 closes are 🟢 in `closed.md`; `UX-1037`/`UX-1038` are open and filed, not closed |

### One gap in this sweep

`architecture.md`'s dated verification-log entries say *22 modules*
ten times against 23 on disk; each is a record with its command beside
it, so left. The `structured.js` row still lists *presets*, whose
table moved to `pairs.js`; the preset step itself (`applyPreset`) is
still wired through `interrogable`, so not called drift here.

## Review 27 — 2026-09-23, at 945 closed rows

Run by one reader over what landed since review 26: rows `UX-945` to
`UX-1000`, the tail of round 138 plus rounds 139-140, and the
documents they moved - `docs/contributing/fixing-guide.md` §6/§7a,
`docs/contributing/rules.md`, `CLAUDE.md`, `.claude/agents/*.md`, the
`retro`/`verify`/`decompose` skills, `docs/README.md`,
`docs/backlog/bookkeeping.md`, `ci.yml`'s comments and
`docs/guides/cli.md`. Review 26's own narrative already covers
`UX-890`-`UX-944` (round 138's earlier tracks, described there before
`closed.md`'s 914-row snapshot carried them). `UX-1000` is in scope for
the documents it moved; its own status marker is still 🔴, so it is
not one of the 15 `UX-945`+ rows closed here - the cadence's 31-row
distance is `closed.md`'s literal delta (914 to 945) and includes the
16 round-138 rows review 26 already read. One filing, as a
bookkeeping line, no task file.

**The shape** is review 17's: a sentence no guard reads, this time
inside a brand-new skill rather than a stale one.
`test_the_skills_point_at_the_guides.py` only asserts that a skill's
body names the filename of the guide that owns its rule
(`OWNERS[name].rsplit("/", 1)[-1] in _body(name)`); it never reads the
section number or the quoted phrase that follows. `retro/SKILL.md`,
new this round, opens by quoting "a drift you notice is a line" as
`docs/contributing/fixing-guide.md`'s rule at §2 - the phrase is
`rules.md`'s new row ("A drift you notice is a line, anything else a
row"), and the rule it paraphrases is fixing-guide's §2.5, not §2:

```text
$ sed -n '5,8p' .claude/skills/retro/SKILL.md
`docs/contributing/fixing-guide.md`'s rule (§2, "a drift you notice is
a line") produces a steady trickle of one-line bookkeeping findings
$ grep -n "a drift you notice is a line" docs/contributing/fixing-guide.md docs/contributing/rules.md
docs/contributing/rules.md:16:| A drift you notice is a line, anything else a row | `test_a_bookkeeping_finding_is_one_line.py` |
$ grep -n "^## 2" docs/contributing/fixing-guide.md
docs/contributing/fixing-guide.md:34:## 2. Working a task
docs/contributing/fixing-guide.md:44:## 2.5. A bookkeeping finding is a line, not a row
```

Filed as a bookkeeping line, not a task file: it is a one-line prose
fix with no design decision behind it, the exact shape `UX-998`
reserved the ledger for.

### The five checks

| check | result |
|---|---|
| counts | `bga.contracts.ids()` 25, `superseded()` 10, `reads()` 3, `printable()` 9, `unprintable()` 16 - unchanged since review 26; `_consumer_surface()` 563, matching `cli.md:1085` and stated once (`UX-977`'s fix holds); `ls bga/viewer/*.js` 22; `closed.md` 914 to 945 |
| versions | `BST_VERSION` 2.8.1, `BST_PLUGINS_VERSION` 2.8.0 in `ci.yml`, matching `tests/bst_claims.json`'s registered claims (`test_a_behaviour_claim_names_the_bst_it_was_read_on.py` green, 6 passed) |
| paths exist | every module the round's §6 additions name resolves: `tools/{dev_bookkeeping,dev_area_pages,dev_retro,dev_records,dev_docs_only,dev_docs_lane,dev_bst_examples_spread,_close_task_checks}.py`, `tests/{bst_claims,bst_examples_clock}.json`, `.claude/agents/architect.md`, `.claude/skills/retro/SKILL.md` |
| pasted output current | `ci.yml`'s stager comment - `clock: 26 runs of main, median 816s, 620-964s, max/min 1.55` - reproduces verbatim from `python3 tools/dev_bst_examples_spread.py` reading the committed `tests/bst_examples_clock.json`; `CLAUDE.md`'s `73 of 160 runs` / `318k` / `228k` reproduces from `python3 tools/dev_process_bands.py --runs 999`; `docs/README.md`'s `records`-branch link for `docs/audits/mutation.md` resolves on `origin/records` (`git ls-tree -r origin/records --name-only \| grep mutation.md`) |
| a workflow or config | `Makefile`'s `push-check` target runs exactly the four checks `CLAUDE.md`/`rules.md` name (`records lint`, `dev_touching.py --base <merge-base>`, `dev_sizes.py --check`, `dev_close_task.py --check`) and writes `.gate-covered` only after all four exit 0; `ci.yml`'s matrix is `["3.12"]` on `pull_request` and all four pushed versions otherwise, matching `CLAUDE.md`/`verify`/`decompose`'s "newest Python alone on the pull request" sentence; `ci.yml:834-837` runs `dev_area_pages.py --out … --link-base …` then `dev_records.py publish --pages`, matching the §6 row's description |
| a Part or invariant held | the 15 rows `UX-945`-`UX-999` are 🟢 in `closed.md`; `UX-1000` is not (`**Status:** 🔴 Not Started`), consistent with it not counting toward the 31; `test_the_context_map_is_the_tree.py::TestTheMapNamesTheTree::test_every_open_label_names_a_row_that_is_still_open` is currently red on `UX-997`/`998`/`999` marked `(open)` in §6 while their own Status lines read Done - known and being fixed in this round's own close, so not filed here |

### One gap in this sweep

`docs/design/directions.md`'s round table has no row yet for rounds
138 or 139 (`docs/audits/round-138.md` and `-139.md` both exist and
`docs/README.md` links them); round 135's and 136's rows were written
retroactively the same way, and `directions.md` is not one of the
documents this round's diff moved, so it is left for the round that
closes 138-140 rather than filed here.

## Review 26 — 2026-09-23, at 914 closed rows

Run by one reader over what landed since review 25: rows `UX-890` to
`UX-944` closed in rounds 133-137, and the documents they moved -
`examples/README.md`'s toolchain section, the `11` and `12` example
READMEs, `cli.md`'s new sections, `ci-comment.md`, the fixing guide's
§6 and §7a, `ci.yml`'s comments and `architecture.md`. Five filings.

**The shape** is a check that moved while its description stayed. Three
rows changed what a gate or a stager does and left the prose that
described the old one. `UX-910` replaced a wall ordering with a width
check. `UX-925` replaced a host toolchain with a pin. `UX-744` renamed
a guard class. Each row's own guard reads the file it changed
(`ci.yml`, the stager, the test file), and none reads the document
beside it. The two figure findings are review 19's shape, a sentence
inside a guarded document and outside its guard's population:

```text
$ grep -n "562 above\|563 keys" docs/guides/cli.md
1085:its own nine buckets are not. The surface is **563 keys** today, and
1099:  walked, against the 562 above. `--schema` stays the complete list,
$ python3 -m tools.nix_closure --plan --root <gcc> --root <binutils> --root <cmake> ... | tail -1
#  35 paths  438654496 bytes unpacked
```

### The five checks

| check | result |
|---|---|
| counts | `bga.contracts.ids()` 25, `superseded()` 10, `reads()` 3, `printable()` 9, `unprintable()` 16 - unchanged since review 25; `analyze/v6` 62 properties, `compare/v2` 21; `ls bga/viewer/*.js` 22; `_consumer_surface()` 563, which `cli.md:1085` states and `:1099` does not (`UX-977`); `dev_touching.py --spread` prints `31-163 of 582 test files`, as §3 says; `closed.md` 889 to 914 |
| versions | `BST_VERSION` 2.8.1 and `BST_PLUGINS_VERSION` 2.8.0 in `ci.yml`, and 2.8.1 in `real-project-capture.yml` (`UX-939`); the pins `sysroot_manifest` declares were not re-staged here, so the README's table is not re-run |
| paths exist | all nine modules added since review 25 (`bga/{artifact_weight,buildclass,cache_capacity}.py`, `tools/{dev_adopt_check,nix_closure,nix_store_fetch,nix_toolchain,sysroot_manifest,toolchain_params}.py`) are on the §6 map; seven `file.py::Name` citations in the reference documents were resolved and one dangles, §7a step 5's (`UX-979`) |
| pasted output current | the README's closure count re-walked from `nix_toolchain.roots()` - 35, not 37 (`UX-976`); the spec's line 1690 and Part 32's 1515-1958 in §3.12 reproduce; `ci-comment.md`'s **33%** is `real-project.md:874`'s record |
| a workflow or config | the stager copies `env sh uname sort cat` and an empty `TOOLCHAIN_BINARIES`, and `ci.yml:1104` and `:1240` still say it copies from the runner's `build-essential`/`cmake` (`UX-975`); `ci.yml`'s `bst-examples` step runs `check_jobserver_width.py`, and `examples/11-serial-giant/README.md:118-122` and `:143-144` still describe `auto < off` (`UX-978`) |
| a Part or invariant held | the 27 rows in scope are 🟢 in `closed.md`; `compare/v2`'s two new keys (`build_class_comparison`, `baseline_band_sources`) are in `bga:always_written` and not `required`, as `architecture.md`'s row says |

### One gap in this sweep

The sysroot was not staged, so the README's two pasted tables
(`sysroot_manifest --check`, `toolchain_params --check`) were checked
against the task files that produced them, not re-run. The `514 distinct
keys` beside `UX-977`'s figure was not re-derived. `architecture.md`'s
`bga compare` row names neither `--blend` nor `--band-from-class`, and
review 11 let a one-line-per-command table off for the same gap, so it
is not filed.

## Review 25 — 2026-09-20, at 889 closed rows

Run by one reader over what landed since review 24: rows `UX-863` to
`UX-894` and rounds 130-132, with round 132 (`UX-891`..`UX-894`) still
uncommitted in the working tree and read there. One filing.

**The shape** is review 23's and review 24's, one level further up the
schema. `UX-838` found `additionalProperties`-shaped rows outside
`_row_keys`; `UX-866` found `run_instance` outside it because the
schema types it as a bare `object`, and bought that case back with
`_hint_keys`. Round 132 added five keys under `floors` — a top-level
object of scalars — and the documentation guard could not see them
either. Each review has widened the population by exactly the shape
that just escaped it, which is what keeps producing the next shape;
`UX-909` asks for the boundary to be stated instead.

The count check is the reason this is worth a row rather than a note:

```text
$ python3 -c "import bga.schemas as s; print(len(s.schema('analyze/v6')['properties']))"
62
```

62 at review 24 and 62 now, with five consumer-facing keys added in
between. A review that checks top-level counts sees a quiet round.

### The five checks

| check | result |
|---|---|
| counts | `bga.contracts.ids()` 25, `superseded()` 10, `reads()` 3, `printable()` 9, `unprintable()` 16 — unchanged since review 24; `analyze/v6` 62 properties, `correlate/v2` 16; `ls bga/viewer/*.js` 22 unchanged; `cli.md`'s **309 keys** reproduces from `_consumer_surface()`; `closed.md` 862 to 889 |
| versions | `ANALYZE = "analyze/v6"` and the `SUPERSEDED` tuple unchanged since review 24; `bga --version` prints `bga 0.4.1`; round 132 added five `floors` keys, a `capture-layout/v1` file was considered and declined (`UX-893`'s Outcome), so no contract moved |
| paths exist | round 132's four new guard files all exist under the names their task files give; the §6 tree's `bga/floors/` row named four modules against five on disk — **the context map reads `git ls-files`, so it would have gone red the moment `cpu.py` was staged: closed in-round** |
| pasted output current | `cli.md`'s `macro_micro` capacity block reproduces byte for byte; the new `LB_cpu` line pasted into `cli.md` reproduces from `bga analyze tests/fixtures/macro_micro/run` |
| a Part or invariant held | `UX-863`..`UX-894` are 🟢 in the task file and in `closed.md`; Part 16's floors stay slot-denominated — `LB_cpu` is published beside `LB` and enters no certified term, which `test_the_cpu_floor_divides_by_cores.py` holds |
| a document describes a workflow | the Makefile's `test: lint` ordering and the `test-touching` selector match what `CLAUDE.md` and §7a say they do |

### One gap in this sweep

`docs/design/areas/*.md` were read only for the surfaces round 132
touched; `bga.md` names `floors.occupancy_share` and no other floors
key, and whether that page should carry a floors inventory at all was
not decided — it is outside `UX-909`, which is about the guard.

## Review 24 — 2026-09-15, at 862 closed rows

Run by one reader over the document group rounds 119 and 120 moved:
`docs/guides/cli.md`'s jobserver paragraphs, capacity block (both
instances) and `bga:columns` key-count sentence; `examples/11-serial-
giant/README.md`, `examples/10-jobserver/README.md` and
`examples/README.md`'s `## 11` section; Direction 20's section in
`docs/design/directions.md`. One finding in two facets, plus one stale
label outside the group and one guard gap a verifier named this round.
Three filings.

**The shape** is review 23's, unchanged: a sentence no guard reads, and
this time the guard's own population is the reason - the coverage
walk finds "0 undocumented keys" for the printable contracts because
`run_instance` is a bare `object` in the published schema, so a key
added under it (`seed`, `UX-858`) is structurally outside what the
guard can see, the shape `additionalProperties`-shaped rows gave
`UX-838` two reviews ago, one level up the schema.

### The five checks

| check | result |
|---|---|
| counts | `bga.contracts.ids()` 25, `superseded()` 10, `reads()` 3, `printable()` 9, `unprintable()` 16 - unchanged since review 23; `analyze/v6` 62 properties (61 at review 23, `UX-860` and `UX-861` additive); `ls bga/viewer/*.js` 22 unchanged; `cli.md`'s **295 keys** reproduces from `_consumer_surface()`; `closed.md` 834 to 862 |
| versions | not re-walked - no version-bearing sentence in the four groups changed since review 23 |
| paths exist | both example READMEs present and cross-linked from `examples/README.md`'s `## 10` and `## 11` sections; the two CI step names `test_the_examples_build.py` expects are in `ci.yml` |
| pasted output current | `cli.md`'s macro_micro capacity block reproduces byte for byte (`bga analyze tests/fixtures/macro_micro/run --plane2 ...`); the findings table's 31 ids equal `FINDING_READERS`; both example READMEs' capture blocks are dated records, not re-run |
| a flag or option | `--jobserver-seed N` exists in `bga capture run --help` and the tracer's, matters to the mode, and is named in no `cli.md` flag list - the finding |
| a Part or invariant held | `UX-841` to `UX-852` and `UX-857` to `UX-859` all 🟢 in `closed.md`; Direction 20's Status line reproduces against the tree figure for figure |

### One gap in this sweep

The findings table's own claim to be "test-enforced against this
table" was checked for content (31 of 31 ids match) but not for the
claimed mechanism - the search for a guard naming both `cli.md` and a
findings-id set was a name-match sweep over `tests/unit`, not a read
of every file.

## Review 23 — 2026-09-13, at 834 closed rows

Run by one reader over rounds 114-116 and the documents they touched:
the three round records, their `directions.md` and `round-register.md`
rows; `architecture.md`'s two newest Verification Log entries and its
"Which file owns what" table; `styleguide.md`'s four new sections
(§2f, §3i, §4g, §5b) and its §7 ledger; `cli.md`'s rows for the keys
this round published; `CLAUDE.md`'s advisory sentence; `CHANGELOG.md`'s
0.4.1 entry; `fixing-guide.md` §6 and §7a; the README's figures. Three
filings.

**The shape** is review 22's one turn further, twice, and review 20's
once more. `UX-838` and `UX-840` are each a guard whose assertion
passes on text that is not the claim under test — a key's presence
*anywhere* in a schema walk that never visits `additionalProperties`,
and a number's presence *anywhere* in a styleguide section that
includes the very delta-narrative sentence explaining why the table
should have changed. Both guards are green because the sentence that
would falsify the drifted one sits right beside it, read by the same
clause, satisfying it instead of catching it. `UX-839` is the older
and plainer shape: a figure with no guard whatsoever, named as a gap
by two consecutive reviews and never filed until this one measured it.

### The five checks

| check | result |
|---|---|
| counts | `bga.contracts.ids()` 25, `superseded()` 10, `reads()` 3, `printable()` 9, `unprintable()` 16, `analyze/v6` 61 properties, `ls bga/viewer/*.js` 22 — unchanged since review 22; `_consumer_surface()` 269 keys (263 at review 22, moved by `UX-830`'s own Outcome, `cli.md:937` states 269 and `test_the_guide_states_the_reach_it_actually_has` holds it); `closed.md` 808 → 834 (`sum(1 for l in open(...) if l.startswith("\| UX-"))`, the cadence guard's own method) |
| versions | not re-walked — no version-bearing sentence in the nine groups changed since review 22 |
| paths exist | `docs/audits/walk-seed-3.md`; all five `docs/design/areas/*.md` files match `docs/README.md`'s five rows; §7a's `--move`/`--note-file`/`--check`/`--write` all present in `dev_close_task.py --help`; `dev_track_cost.py --append` and `dev_touching.py --spread --write` both present |
| pasted output current | `architecture.md`'s newest entry states `434 passed`, reads **435** at HEAD (`python3 -m pytest $(grep -ln "architecture.md" tests/unit/*.py) -q`) — dated at its own commit, the same excused count-only drift review 22 found on the entry before it; recorded, not filed. `CLAUDE.md`'s `302k … 259k (60 of 104 runs, four …)` reproduces exactly from `dev_process_bands.py --runs 104`. CHANGELOG's `263` key-table figure was accurate at the release commit (`git archive 8f238642` + the same walk → 263); a dated record, not a finding |
| a Part / invariant held | `UX-817`..`UX-837` (21 ids) all 🟢 in `closed.md`; `dev_round_register.py --check` clean over rounds 114-116's rows |
| a document describes a workflow | `fixing-guide.md` §6's context map guard (`test_the_context_map_is_the_tree.py`) green, 33 assertions; §7a's seven steps each name a guard that exists and passes; `docs/design/architecture.md`'s "Which file owns what" table (`test_the_viewer_modules_have_a_home.py`) green against `ls bga/viewer/*.js` |

### One gap in this sweep

Styleguide's dated pixel and node-count readings (§3i's `128.5 px`,
§4g's `37 of 47`/`47 of 47` section-key counts) were taken as the
dated records the review method treats them as, not re-driven through
a real browser this sweep — a design-review, not this review, is what
re-measures those. `UX-838`'s fix is scoped to the one instance found
(`fan_in`); whether a second `additionalProperties`-shaped row carries
the same silent gap across the other eight printable schemas was not
walked, and is named `UX-838`'s own Out of Scope rather than assumed
clean.

## Review 22 — 2026-09-12, at 808 closed rows

Run by one reader over the five groups rounds 111 to 113 touched: the
four area pages and `architecture.md`'s pointers and newest log entry,
the three round records and their directions rows, `CLAUDE.md` and the
READMEs, `cli.md`'s guarded surfaces, and §6 and §7a of the fixing
guide. Two filings.

**The shape** is review 20's, one turn further: a record a guard *does*
read, with the guard's population narrower or self-cancelling than the
sentence it holds. `round-111.md`'s *What closed* derives sixteen by a
bullet walk that counts `UX-695` twice — the trailing "Direction 19
marked landed once `UX-695` closed" bullet has no em dash, so the whole
line is read — and never sees `UX-806`, closed in that round but listed
under *In progress*; `test_the_round_history_names_every_audit.py`
reads `16 == 16` because the over-count and the omission cancel
(`UX-813`). The §6 map's `dev_commit_bodies.py` row names `UX-696` and
not the App-author skip `UX-811` shipped this round (`UX-814`) — the
older shape, a mechanism the map did not follow.

### The five checks

| check | result |
|---|---|
| counts | `bga.contracts.ids()` 25, `superseded()` 10, `reads()` 3, `printable()` 9, `unprintable()` 16, `analyze/v6` 61 properties, `ls bga/viewer/*.js` 22 — every figure the newest log entry and the area pages carry; `cli.md`'s **263 keys** from `_consumer_surface()`; README's twelve capture branches from `git ls-remote`; `closed.md` 780 → 808 |
| versions | not re-walked — no version-bearing sentence in the five groups changed |
| paths exist | the four area pages; §7a's flags against `dev_close_task.py --help`; `docs/README.md`'s design index against `ls docs/design/areas` |
| pasted output current | `CLAUDE.md`'s `284k … 252k (54 of 86 runs, two …)` from `dev_process_bands.py --runs`; `--jobserver N` in `run --help` and in `cli.md` with `BST_TRACE_JOBSERVER`; the newest log entry's `437 passed` reads **436** at HEAD — dated at its own commit, and the staleness clause excuses the count-only edits that followed; recorded, not filed |
| a Part / invariant held | all 23 ids in rounds 111-113's *What closed* are 🟢 in `closed.md` |
| a document describes a workflow | `Makefile`'s `lock` target carries `--upgrade` (round 112) and no guide describes `make lock`; **§6's `dev_commit_bodies.py` row is behind `UX-811` (`UX-814`)** |

### One gap in this sweep

`cli.md` was read at its guarded surfaces only; the directions rows for
their counts only; the README's `50 MiB against 5.3 MiB` figure, flagged
by review 21, is still undated. The main checkout changed branches under
the reader twice (the shelf's pushes), and two transient readings were
re-taken before they were trusted.

## Review 21 — 2026-09-08, at 780 closed rows

Run by one reader over the five groups rounds 109 and 110 touched:
the contributing guides, `README.md` and `CLAUDE.md`, the guides,
round 109's document, and the directions table. Two filings.

**The shape** is review 20's, one level up: the round's own records.
`directions.md:1893` says round 109 closed fourteen and filed ten;
`round-109.md`'s *What closed* names 14 ids and says of one, `UX-789`,
that it is filed and open, and `Found by: round 109` finds 11 filings.
`test_the_round_history_names_every_audit.py` reads the row's link and
never its prose. The §6 map's `dev_baseline.py` row describes the
finding baseline `UX-694` built and not the pyright mode `UX-697`
added to the same file in round 109 — the `UX-780` defect, one row
over, found by the pass review 20 said the rest of the map was worth.

### The five checks

| check | result |
|---|---|
| counts | `CLAUDE.md`'s `39 of 58 runs` reproduces from `dev_process_bands.py --runs 58`; README's twelve capture branches match `git ls-remote`; **fourteen → 13, ten → 11 (`UX-798`)** |
| versions | not re-walked this review; review 20's readings stand |
| paths exist | §7a's six guards all exist under the names the guide gives |
| pasted output current | `dev_touching.py --size` prints `~50 KB`, the string both guides carry (`UX-774`); the guide's `18.2s`/`20.8s`/`184.0s`/`159.0s` are dated records |
| a Part / invariant held | round 109's 13 closed ids are 🟢 in the task file and in `closed.md` — the round-107 defect did not recur |
| a document describes a workflow | **the `dev_baseline.py` map row names one of its two modes (`UX-799`)** |

### One gap in this sweep

`docs/guides/*.md` were sampled for round 109/110 surface words only
(`cli.md` opened, four not); the README's `50 MiB against 5.3 MiB`
clone figure was not re-measured and carries no date.
