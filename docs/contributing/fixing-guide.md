# Fixing Guide — Read This First, Every Session

This is the mandatory entry point for any agent (human or LLM) picking up a task on this repository. It exists because a prior fixing session, working with limited context, marked several tasks "🟢 Fixed" that were not actually fixed — including `classify_scheduler_wait()` in `bga/attribution/blame_chain.py`, which still unconditionally `return False` after being marked complete. This guide's rules exist to prevent that failure mode from repeating - the discipline below applies to any backlog in this repo, not just the one it was originally written for.

**Start at [`rules.md`](rules.md)** — every rule below as one line with
its guard, an order of magnitude smaller than this file (`UX-505`). Come
here for the paragraph behind the rule you are about to break: this file
is ~80 KB because each one carries the incident that produced it, and
that is why it is trusted, not padding.

**If you have limited context budget: read the card, then only the one task file you selected. Do not read `docs/spec/specification.md` end-to-end. Do not read the whole codebase. Every task file tells you exactly which line ranges to open.**

> **Two backlogs exist.** `docs/backlog/progress-tracker.md` / `docs/backlog/tasks/` is the original spec-compliance backlog - **closed**, every row 🟢 Done, kept as a historical record. `docs/backlog/scenarios/` is the active backlog (usability, optimization-workflow, and other non-spec-compliance work) - **start there** for anything new. The rest of this guide applies to either.

**Three procedures here are also skills** (`UX-240`), for a session
that would otherwise re-derive them: `.claude/skills/verify` (§3 as a
sequence you can run), `.claude/skills/falsify` (the mutation
discipline, with the failure modes that have cost this repository
something), and `.claude/skills/measure` (the golden snapshot, the
scale run, the export split, re-timing the tiers). They are entry
points, not second copies — where a skill and this guide disagree, this
guide is right and the skill is a bug.

---

## 1. How to pick a task

1. **First decide which stream you are in** (`§6a`). Only *feature* and *fix* start from a backlog row; *design* and *audit* produce rows and have none to pick, and *documentation* and *refactor* may start from either. If your instruction was "audit the last range" or "where should this go", steps 2-4 do not apply to you — `§6a` says what does.
2. Run `python3 tools/dev_close_task.py --index` for the open rows (derived from the task files, `UX-2413`; or `docs/backlog/progress-tracker.md` if you're specifically re-verifying the closed spec-compliance backlog). Both are compact tables, not documents to read cover-to-cover.
3. Find the highest-priority row with status 🔴 (Not Started) or 🟡 (In Progress) whose **Depends on** column is empty or all 🟢.
4. Open **only** that task's file. Each task file is self-contained: it tells you the exact spec/background to read, the exact source lines to open, what to change, what NOT to touch, and how to prove you're done.
5. One task, one commit — per **track**. A session is a batch of tracks (`decompose` skill §5): mechanical and bounded shapes run as `implementer` tracks on `sonnet` in worktrees (on `opus` when architect-shaped from judgement or over 150 lines of code, `UX-1039`), a judgement shape is the session's own, and the session opens a second judgement task only when the first is committed and verified. The context budget that matters is the orchestrator's live context at each rebuild, not the number of tracks.

## 2. Working a task

1. Read the task file fully. It has five sections: Spec Reference, Current Broken Behavior, Required Fix, Out of Scope, Acceptance Test.
2. Read *only* the cited spec line range, e.g. `sed -n '586,649p' docs/spec/specification.md` — not the whole file.
3. Read *only* the cited source file/line range before editing.
4. Implement the minimal fix described. If the task references a `# Simplified`, `# Would need...`, `# TODO`, `pass`, or hardcoded `return False`/`return True`/`None` placeholder, that placeholder must be replaced with real logic — not left in place with a comment removed.
5. Stay inside the task's declared scope. If you notice an unrelated bug while working, **do not fix it inline** — add a new row to the tracker you're working from (status 🔴, brief note, no task file needed yet) and leave it for a future session. Scope creep is what causes low-context sessions to run out of budget before finishing the one thing they started.
6. **Touching the web report? Run the conformance checklist before you commit** (`UX-305`, [`docs/design/styleguide.md`](../design/styleguide.md) §7). Three questions, and each has a rule behind it: **is the shape in the §1 table?** (a shape it does not cover is a design task — it lands in the guide with its control, then in the code); **is the sentence written?** (a drawing owes its reader one sentence and its `n`); **is the budget kept?** (one emphasized element per block, one accent, status tone never on text and never alone). A section that cannot answer all three either changes or amends the guide — and the guards in `test_the_mapping_is_law.py`, `test_the_palette_is_validated.py`, `test_the_shape_before_the_rows.py` and `test_emphasis_is_a_budget.py` will say which. Round 44 added four more questions and `UX-320` made each one a walk over the whole page: **is every drawing graded, at a box from the scale?** (§2a — `test_a_drawing_is_graded.py`); **is every control's explanation with the control, and the header identity only?** (§2b — `test_apparatus_in_its_place.py`); **does every fold say how deep it goes, and does nothing scroll inside a scrollbox?** (§3a — `test_the_fold_says_how_deep_it_goes.py`); **is every section's content two interactions from its rail entry?** (§3b — `test_the_chain_folds_and_clicks_are_counted.py`). `test_the_page_conforms_to_its_sections.py` runs all four over the booted page, which is what catches a surface none of the four items enumerated.
6. Never delete, weaken, or skip an existing test to make your change pass. If an existing test's expectation was actually wrong per spec, fixing the test is in-scope only if the task file says so explicitly.

## 2.5. A bookkeeping finding is a line, not a row

A stale figure, a doc naming a retired flag - a drift you *notice*, not
one you were sent to fix - is one line in `docs/backlog/bookkeeping.md`
(`UX-998`): `tools/dev_bookkeeping.py --add PATH WHAT COMMAND --class
CLASS --round N`. It is not a task file, and it is not fixed inline -
that is still scope creep, the same rule §2 states for a bug. Once a
round the `architect` runs `--sweep` and bundles what fits the `UX-994`
cap into one batch track; a line unswept for three sweeps is promoted
to a row or dropped with a reason, both through `--mark`.

## 3. Definition of Done — mandatory verification

**A task may only be marked 🟢 Fixed & Verified if you have personally run its Acceptance Test in this session and it passed.** Self-assessment ("this looks correct now") is not sufficient — that is exactly how the scheduler-wait regression above happened.

**A track's own run is necessary and not sufficient.** An `implementer` track is read by a `verifier` before it merges (`UX-761`) — the same self-assessment failure mode above, one remove: a track's Acceptance Test passing in its own worktree is still one agent grading its own work. Its finding is not advisory: the row does not merge until the track has answered it, or the session records in the task file why the finding is declined. `docs/audits/agent-runs.md` is where this is checked — a merged `implementer` row names its task, a `verifier` row in the same round names it back, and `test_a_merged_track_names_its_verifier.py` reads the pairing (`rules.md` §3).

**A row is not the unit a defect lives in.** Rounds 179 and 180 ran 10 verifier runs, sonnet and blind Haiku, and held only guards; the owner's review of #359 and #362 then reproduced 23 behaviour defects in four passes (7+4 and 7+5; `UX-1491`'s Motivation counts them by class: races at a boundary 5, injected I/O faults 4, colliding identities 4, capacity edges 3, a test proving the wrong thing 3, scale 2, a mode not run 1, a double report 1). Thirteen of them were windows of one invariant, vault + proxies + held = pool, that each row's scenario guard had tested one window at a time (`UX-1492`). Three rules answer it: a `breaker` attacks the merged systems code from its invariants with the task files closed, when `tools/dev_breaker_due.py --base <sha>` says due (`UX-1491`); a row that shares state names its `Invariant:` and its Guard injects faults into a seeded walk (`UX-1492`); and the verifier writes one line per fault class before its gates, at the writer's model in systems code (`UX-1493`). Pass 2 on both PRs found defects in the commits answering pass 1, which is why the breaker runs again on each answer.

**Some acceptance tests cannot run here.** A claim about behaviour
across machines — more than one runner, a loaded runner, CI's own clock —
has no local instrument, and `make test` in this container cannot falsify
it. CI runs on `pull_request` and pushes to `main` only, so for that kind
of work open the PR (draft is fine) before starting rather than after.
The `verify` skill's section 7 has the sequence and its limits.

**This environment hands you a shallow clone** (`UX-637`). Ask
`git rev-parse --is-shallow-repository` before measuring anything from
history; `git fetch --unshallow` is the fix, and **a history figure taken
before that is worth nothing**. Round 86 read 562 commits, 1202 after, and
`merge-base --is-ancestor v0.2.0 origin/main` flipped from exit 1 to 0 —
costing a filed row, a user decision and four CI runs. CI sets
`fetch-depth: 0` and was right every time. A guard that reads history
declines rather than concluding
(`test_a_guard_that_reads_history_declares_its_depth.py`).

For every task, before marking it done:

1. Run the exact command(s) given in the task's **Acceptance Test** section.
2. Paste the actual command and actual output into the task file's **Verification Log** section (append, don't overwrite prior entries).
3. **While you work, run the tests that touch what you changed** (`UX-336`): `make test-touching` maps the working diff to the test files that name it - run `python3 tools/dev_touching.py --spread` for the spread over every module the map names, not the seconds one machine spent on one of them (`UX-632`); the figure is never committed (`UX-996`) and moves whenever the set of (test file, module named) pairs changes - a new test file, a new import, a renamed module, a deleted file - not only the first of those (`UX-756`: round 103 moved it with two imports and no new file, and a committed row reddened stale). Wider than one module, run the tier (`UX-238`). Every target runs `-n auto`. **The suite's wall clock is a property of the machine, not of the suite** (`UX-551`), so budget a round against the spread and not a figure:

```text
round 46   3m15s                                     4 cores
round 74   5m28s   5,635 passed,  81 skipped, 328s   4 cores
round 80   8m52s   6,181 passed,  29 skipped, 533s   4 cores
round 81   3m45s   6,256 passed,  29 skipped, 226s   4 cores, quiet
  and round 80's own tree (`ca825c3`) re-measured in round 81:
           3m32s   6,097 passed, 124 skipped, 212s   worktree
```

Round 80's 8m52s is **not reproducible on the tree that produced it**: the same commit reads 3m32s on a quiet machine. The suite grew by 621 tests between rounds 74 and 81 and got *faster* in wall clock. So a single dated sample dates the afternoon, not the suite — measure it yourself when the number matters, and record the load average beside it. The small tier is 20s:

   | target | measured at `-n auto` | what is in it |
   |---|---|---|
   | `make test-touching` | `dev_touching.py --spread` | the test files that name what your diff touched |
   | `make test-small` | **20s** | pure Python over in-memory fixtures — the default tier |
   | `make test-medium` | ~2m50s | spawns a process or a node harness |
   | `make test-large` | ~2m05s | scale fixtures, real process trees |
   | `make test-fast` | ~3m10s | small + medium: everything needing no real `bst` |
   | `pytest -m bst` | — | the enormous tier; needs a real `bst`/`bwrap` build |

   Re-measured 2026-09-03 (`UX-584`) on the same 4-core container, with
   `uptime` beside each run because wall clock here moves more than 2x
   with load: `time make test-small` read 20.8s (3,698 passed, 36
   skipped) at 1-minute load **0.13**; medium read 2m53s at load
   **1.05** and large 2m06s at load **6.02**, both with other
   worktrees running, so those two are the machine's number and not
   the tier's. `PYTEST_XDIST=` turns the parallelism off for a run
   that needs one process.

   `Makefile:30-32` carries `UX-238`'s dated reading (2026-08-23: small
   18.2s, medium 184.0s, large 159.0s) — up to 35% apart on `large`,
   neither wrong, both machine-dependent (`UX-765`). Cite this
   paragraph's, the newer of the two.

   Tiers come from measured per-file duration (`tests/tiers.py`), not from taste; a file that no list names is placed by CI's record once it takes 5 s (`UX-4641`). Use them for the edit-run loop and for re-running one guard after a mutation — **not** as a substitute for the next step.

4. Also run the full existing suite to confirm you didn't regress anything else. **`UX-500` asked whether this could become one run per *batch* and the answer is no**, measured over two rounds rather than argued: run `dev_touching.select` over each responsible commit's own diff and ask whether the guard that caught the defect is in the set the cheap gate would have chosen. Round 75 (Regime A, 7 items): **2 of 5**. Round 80 (Regime B, 24 items, six parallel tracks): **4 of 9** — it did not fall when the batch got three times larger. The four have a shape: the selector maps a diff to the guards that *name* what it touched, and three of them read a **consequence** — a new contract landing in every committed fixture, a reworded sentence another file greps for, a file's own duration crossing a tier floor. No grep over a diff can find those. Figures in [`docs/audits/round-80.md`](../audits/round-80.md) and [`round-75.md`](../audits/round-75.md); the batch gate stays *in addition*, not instead:

   ```text
   pip install pytest   # if not already installed in this session - confirmed installable via pip
   PYTHONPATH=. python3 -m pytest tests/ -v
   ```

   `tests/test_e2e.py` is also directly runnable without pytest (`PYTHONPATH=. python3 tests/test_e2e.py`) if you want the fastest possible sanity check, but prefer the full `pytest tests/ -v` run before marking anything 🟢 — it now also covers `tests/test_cli.py` and `tests/test_synthetic_multi_subproject.py` (a larger multi-subproject fixture; see `docs/backlog/tasks/P3-10-synthetic-multi-subproject-large-test.md`), both of which the single e2e script does not run. Tests marked `xfail` (a handful, each pointing at the specific task file that will fix them) are expected — only genuinely new failures are regressions.
5. Only then: update the status cell in the tracker (`docs/backlog/progress-tracker.md`) to 🟢, or for a scenario run `dev_close_task.py --move`, which flips the task file's status line and writes the closed row. **Both, in the same commit.** For the closed spec-compliance tracker these were two hand-maintained copies of one fact and they have drifted in three separate rounds — round 11 found a row 🟢 over a 🔴 file, round 12 found row wording drift, round 13 found *five* rows 🔴 over files that were 🟢 with full verification logs, because the closing commit of a range never touched the table. `tests/unit/test_docs_links_and_commands.py::test_the_table_status_matches_the_task_files` now compares the two markers and fails naming the item, so this one is caught rather than trusted (`UX-131`).
6. **If your fix changes a number, a mechanism or an explanation an earlier task file presents as current, annotate that file in the same commit.** Not a rewrite — the old figure stays, with one line naming what changed it and when, the way `UX-118` annotated `UX-106`'s superseded explanation: *"a wrong explanation that was believed for a while is worth being able to recognise again"*. `UX-123`'s exec-chain collapse moved `examples/06` from 822 processes to 813 and left three earlier files describing a parser that no longer exists; a later task then quoted 822 fresh, because the convention lived only where one author remembered it. `git grep <old figure> docs/backlog/scenarios` before you commit. This one is judgment-shaped and cannot be a hard test — it is a checklist item because of that (`UX-132`). **It covers mechanisms, not only figures** (`UX-144`), and the precedent `UX-132` itself cites is a mechanism: `UX-118` annotated `UX-106`'s superseded *explanation*. The scope was written as "a number" and the very next range showed why that is too narrow — `UX-130` deleted `UX-118`'s entire seen-set (`g_seen`/`first_stop_for`/`forget_pid`) and `UX-128`'s `initial` restart site, leaving both files describing code that no longer exists, including the worked example the convention was built on. `git grep` the removed identifier as well as the old figure.
   `docs/design/architecture.md`'s **Verification Log is the same shape and takes the opposite rule: it is append-only below its newest entry** (`UX-653`, held by `tests/unit/test_the_verification_log_is_true.py`). An entry names the contract id that was live the day it was written, so a grep-and-replace of a bumped id — right everywhere else in the document — reaches the one block whose whole purpose is to say what an earlier session checked: four `analyze` bumps carried the 2026-08-25 entry from `analyze/v2` to `v6`, one sweep at a time, before architecture review 16 restored it. When `tests/unit/test_no_document_serves_a_retired_contract.py` (`UX-353`) reddens on an old entry, **the green meant is the marker word** — say in that entry that the id is *superseded* — not the sweep. Both reach green; only one keeps the record, and the sweep is the cheaper reflex — which is why it won four times running and why the rule is written down here rather than remembered. The newest entry is exempt, because every round that re-grounds the document rewrites it: freezing that one would forbid the log's only working mechanism. Nothing about this applies to the contract tables above the log, where a bumped id is *supposed* to be swept forward, and the guard reads the log's entries only.

7. **If your fix renames or removes a key in a published JSON output, bump that output's schema version.** `analyze/v7`, `compare/v2` and `blast/v2` (`bga/schemas.py`, spec Part 32.5) are what a consumer pins; `test_the_process_documents_derive_their_figures.py` reads the three ids off `schemas.py` so this sentence cannot age. The first bump was `UX-288`, which took the report to `analyze/v2` by removing three fields that republished element membership. Adding a *permitted* key is not a breaking change and does not bump — the schemas set `additionalProperties: true` for exactly that reason — but a key entering **`required`** under a live id **is** (`UX-629`): a document a consumer already wrote stops validating, which is a break by the only reading a consumer has. A key the emitter writes on every document therefore lands permitted-and-always-written — declared in the schema's own `bga:always_written` so `--schema` states the choice, and guaranteed against the real payload by a guard rather than by `required`. A rename is a break too, and the round-19 range shipped one (`runs_outside_band` → `edges_outside_band`) with nothing to signal it, which is what `UX-190` was filed against. `tests/unit/test_output_schemas.py` catches a removal; `ANALYZE_FULL_KEYS` catches a rename of an `analyze` key the schema cannot mark required.

8. **Does this change which roles are served, or how well? Then `docs/design/roles.md`'s table changes in the same commit.** The gap analysis round 27 wrote — four roles served thoroughly, four barely — only stays true if the tracing is routine (`UX-231`). A new direction carries a `Serves:` line at birth; a new filing carries one in its header.

9. **A guard that asserts an order must read the order the page has, not restate it.** `UX-235` found two that did not: the harness built the expected sequence as a literal over three separately invoked renderers, so `root.prepend(decision)` mutated to `append` left it green — measured, 26 passed before and 26 after. Worse, the one harness that boots the real exported page implemented `prepend` as `append`, so *no* order guard written against it could have meant anything. The pattern, for the next "X above Y" claim: boot the page, walk the root's children, compare indices — never write the expected sequence down. `tests/unit/test_the_order_the_page_has.py` is the worked example. The same rule generalises: **a guard that names one file will not see the second one.** Round 21's seam-6 guard banned a module-scope `importorskip` in `test_output_schemas.py` by name, and a file added four rounds later walked straight past it with twenty-one guards behind one import.

10. **Does this change what `docs/design/architecture.md` or the spec says is true? Then they change in the same commit.** The user's observation, and it is measurable: when `UX-233` was filed, `architecture.md` still described three analysis planes and stopped at round 20 — before the entire viewer axis (the server, the schema-driven page, the export) and before the contract wave that followed it — and five of the eight published schemas were named in no document at all. Documentation that has fallen a whole axis behind is what makes a big refactor expensive to price, which is exactly the cost the observation names. The mechanical half is guarded: `tests/unit/test_the_documents_keep_up_with_the_contracts.py` asserts every schema id the code emits appears in the spec's Part 32.5 and in the architecture inventory, and that neither names one nothing emits. The judgment half — a *mechanism* the document describes and your change moved — is a checklist item for the same reason item 6 is.

11. **Does this change need documentation you are not writing now? File it before the commit lands.** There were two escape valves for work a session cannot do — a bug you notice becomes a tracker row (`§2.5`), and a doc your change made *wrong* is fixed in the same commit (item 10) — and no door at all for the third and commonest shape: *this needs a proper explanation, and writing it well is half a session's work.* That thought had nowhere to go, so it became a comment, or nothing. Round 28 produced three instances and all three survived only because someone happened to say so out loud: `capacity_recommendation` and `memory_envelope` reach no consumer, and `bga/whatif.py`'s convention was documented only in its own docstring. The rule is the same shape as `§2.5` and costs the same: a task file under `docs/backlog/scenarios/` — id, one line, 🔴, topic `docs`; its header is its row (`UX-2413`) — in the commit that creates the debt. Its sections can come later; naming the gap is the minimum. If you decide the gap is not worth documenting, say that in the Outcome instead — a stated decline is a decision, and silence is not. `tests/unit/test_documentation_debt_has_a_door.py` holds the mechanical half: a filing that defers documentation must name where it went (`UX-237`).
12. **`docs/spec/specification.md` is ground truth, and Part 32 is the one Part a round may edit.** `UX-556` is what settled the boundary, because a round hit it and read it two ways. The spec's contract registry said "The last four are **written but not printable**" of a set that is six (`unprintable()` less `superseded()`) and that four rows follow; `UX-549` fixed the architecture's copy of the same sentence and filed the spec's, reading the rule as forbidding the edit. It does not: the sentence is at line 1712 and Part 32 spans 1515-1991, so it was inside the permitted region the whole time (the range is derived by `test_the_spec_outside_part_32_is_read_only.py`, which also digests everything outside it). **The Part, not the table** — a rule that lets you correct a registry row but not the sentence counting the rows is not a boundary, it is an accident of where someone drew the line. Everything outside Part 32 stays read-only for a round; a factual error there is filed, not fixed. And the second half, which is what stops this recurring: **a counted figure in Part 32 is derived by a guard, never restated in prose.** Both copies of this error were prose nothing checked. `tests/unit/test_a_counted_figure_is_derived.py::TestTheSpecCountsItsOwnTable` reads the count and the position off the table's own rows.

13. If the acceptance test does **not** pass after your change, leave status at 🟡 (In Progress) with a note on what's blocking, and stop — do not mark it 🟢 "mostly working."
14. **The push gate covers the commit you push, not the branch you ran it on** (`UX-762`). Round 104 ran the gate at `67cc0d1` and then pushed `4879bcc`, a round-document commit that followed it and that CI reddened on — the gate had covered a commit that was never the one that shipped. `make test`'s own recipe now writes `.gate-covered` (gitignored) with `HEAD`'s sha, only when pytest exits 0, and `.claude/hooks/gate-covers-push.sh` reads it on `git push`, refusing a `HEAD` the marker does not name and printing both shas. `UX-885`: `lint` is a prerequisite of `test`, so a lint-red tree (ruff, or the markdown/baseline checks) never reaches the write either — round 125 pushed a blob a local `make test` passed and CI's pinned PyMarkdown reddened, skipping the whole matrix, because the gate ran `make test` without lint. `UX-948` (Ruslan, round 138): `make push-check` — `lint`, the touching selector against the merge-base, `dev_sizes.py --check` and `dev_close_task.py --check` — writes the same marker, last and only on green, and is the push gate; CI on the pull request is the gate before merge - the primary Python alone; push to main still runs all four (`UX-995`) - and nothing merges red. One local `make test` measured 17.5 min alone and 22-26 min beside other tracks on 4 cores. An amend or a further commit after the gate correctly reds — that is the point, not a bug. `BGA_SKIP_PUSH_GATE=UX-NNN` is the named escape for a push that legitimately precedes the gate (a WIP branch, a fix you want CI to see) — a bare flag is refused, the bypass is printed loudly to stderr naming the reason and the sha, and **exporting it, rather than setting it for one command, disables the gate for every push in that shell until it is unset.** It does not fire on `--dry-run`, a branch or tag delete, or anything that is not `git commit`/`git push`, and it scans a whole compound command the way `no_bulk_add.is_bulk_add` does — `git status && git push` is still seen — sharing that guard's own gap that `git -C x push`, `VAR=1 git push` and `command git push` bypass both. It also only ever fires on a `git push` inside a Bash tool call in *this* session, so it is not total — the channel mix behind the 41 pushes that reached this branch across rounds 103-105 is not recoverable from committed material, but at least one used this covered channel, which is why CI on the pushed commit, not this hook, is the real backstop regardless (`UX-767`).

Status legend (same as the tracker):

| Status | Meaning |
|---|---|
| 🔴 Not Started | No work begun |
| 🟡 In Progress | Work underway, or claimed-done-but-unverified (treat as not-done until re-verified) |
| 🟢 Fixed & Verified | Acceptance test run in this session, passed, output pasted into Verification Log |
| ⚪ Blocked / Out of Scope | Needs a product decision or is deliberately deferred — see task file for why |

## 4. Committing

- One task = one commit. Commit message format: `fix(<task-id>): <short description>`, e.g. `fix(P1-02): implement real scheduler-wait detection`.
- Reference the task file path in the commit body if the message needs more than one line.
- Do not bundle multiple task IDs into one commit, even if they touch the same file — this makes it possible to revert or re-review one fix without losing another.
- The repository is public. A new document or task file says "the owner" or "a large project", and states a request in its own words: no personal names, chat quotes or workplace details. Older text is changed when it is edited for another reason, never in a sweep. A pull request body carries no link to a Claude session or project, and no "Requested by" line.

## 4a. Repository hygiene — mandatory before every commit

**A real incident:** a prior fixing session ran `pip install "networkx>=2.8"` in a shell that mangled the unquoted `>`, redirecting command output into a literal file named `=2.8`, then committed it — along with `bga.egg-info/` and every package's `__pycache__/*.pyc` — straight into the repo, even though `.gitignore` already listed all of those patterns. `.gitignore` only stops *new* untracked files from being added by `git add .`/`git add -A`; it does nothing once a file is already tracked, and it does nothing to stop `git add <specific-ignored-path>` or a broad `git commit -a` from re-adding something after the fact.

Rules to prevent a repeat:

1. **Never run `git add -A` or `git add .`.** Stage specific files by name/path so you can see exactly what's going in.
2. **Before every commit, run `git status` and read the full list of staged files.** If anything looks like a build artifact, cache file, log, or a filename you don't recognize authoring, stop and investigate before committing — don't assume it's fine.
3. **Run `make check-clean` before committing.** It fails loudly if any tracked file matches a `.gitignore` pattern (this is exactly the check that would have caught the `=2.8`/`egg-info`/`__pycache__` incident). If it fails on a *pre-existing* tracked artifact you didn't add, still fix it — `git rm -r --cached <path>` and commit that removal — rather than leaving it for the next session.
4. **Watch shell redirection when running install/build commands.** `pip install "networkx>=2.8"` (quoted) is safe; `pip install networkx>=2.8` (unquoted) is a shell redirect waiting to happen in some shells/contexts. Quote version specifiers, and check `git status` immediately after running any command with `>` or `>>` in it.
5. **Temporary/scratch files belong outside the repo**, or at minimum in a path already covered by `.gitignore` (e.g. don't invent new throwaway fixture files under the repo root — put reusable fixtures under `tests/fixtures/`, per `docs/backlog/tasks/P3-01-topology-fixture-library.md`, and anything truly throwaway outside the repo entirely).
6. If you're ever unsure whether something should be committed, leave it uncommitted and note it in the task's Verification Log rather than guessing.

## 5. Hard rules (do not violate these)

- **Never mark a task 🟢 without a pasted, passing verification command.**
- **Never leave a no-op placeholder** (`pass` in a loop that should compute, `return False`/`True`/`None` standing in for real logic, an empty dict/list where a computation is expected) and call it "implemented." If you can't finish the real logic in your context budget, leave it 🟡 with an honest note on what's missing — don't disguise it as done.
- **Never widen scope.** Fix only what the task file describes. Log anything else you notice as a new tracker row instead.
- **Never invent data the spec says must be `UNKNOWN`/`unavailable`/absent.** E.g. Part 8 requires an unidentifiable resource holder to be reported as `blocking_tasks = UNKNOWN, ambiguous = true` — never fabricate a plausible-looking holder.
- **Never touch `docs/spec/specification.md`.** It's the ground truth; if you think it's wrong, flag it in the tracker's notes for a human to decide, don't edit it.
- **Never let an instrument read a proxy for the thing it names.** This is the defect this repository repeats most: a sweep in round 68 found about thirty sightings across about twenty-six items, in four shapes. Before writing a guard, ask what quantity it actually reads, whether that is the quantity its name claims, and whether at the magnitudes it will see it can tell the two answers apart. The four shapes, one worked example each: a **text scan that cannot tell code from data** (`UX-403` — a regex matched `find_chrome()` inside a string literal; tokenise instead of lengthening the pattern); a **ratio at the noise floor** (`UX-420` — thirty-one files reported on an unchanged suite, one of them a 20 ms file reading ×18; require an absolute magnitude too); a **comparison across machines** (`UX-418` — per-file timings from another runner cannot be compared in any form, not absolute, not scaled, not ranked); and the **wrong artifact or population** (`UX-359` — every browser guard measured a page 14% shorter than the one users get). The `measure` skill carries the same three questions at the point they get asked.
- **Prefer exact integer arithmetic** for anything invariant-related (durations, timestamps) per spec Part 3.1 — floats only at the final report-formatting boundary.

## 6. Where things live (context map — don't re-derive this)

Regenerated by `UX-239`; a guard
(`tests/unit/test_the_context_map_is_the_tree.py`) fails if a module
appears here that does not exist, or exists and does not appear — over
`git ls-files`, recursively under `tools/` (Python, C, shell), into
`bga/viewer/` (`UX-573`), into each `bga/` package (`UX-631`) and into
`.github/workflows/` (`UX-746`), because a non-recursive walk left the
LD_PRELOAD hook and the ptrace spine off the map and the guard green, a
package standing in for its own files gave every module inside it a
home for free — 21 of the 26 were on no row — and the workflow
directory was missing from the walk's own table entirely, so its four
files were invisible to both the map and the guard that checks it. A
module is named by its filename **on its directory's row**: the rule
was a substring of the whole map, which `bga/report/rate.py` satisfied
through the `rate` inside `generated`. The previous version described a
tree from the repository's first week — it said `tests/test_e2e.py
only existing test file` when `tests/unit/` alone held 218 — which is
worse than no map, because it was confidently wrong exactly where
confidence had been requested.

**The pipeline** — one run in, one analysis out:

```text
bga/ingest/            loader.py, models.py - JSON loading and dataclasses
bga/normalize/         timestamps.py - quantization and ordering validation
bga/occupancy/         sweep.py - sweep-line occupancy, task horizon
bga/graph/             edg.py, fan_in.py, waits.py (which edges a partly cached build waited on, UX-4468) - EDG: depth · reachability · dominators · critical path; what an element pulls in, ranked (UX-681)
bga/attribution/       blame_chain.py - blame chain, dependency gate, resource/scheduler wait
bga/replay/            scheduler.py, core_wait.py - deterministic replay and the capacity sweep; an element's time with the cores to itself (UX-1405)
bga/utilisation/       detection.py, envelope.py, over_time.py - CPU buckets and oversubscription; cores busy against the caps (UX-676); what ran when (UX-4481)
bga/diagnostics/       analyzer.py - wall-clock share · blast radius · criticality · leaf analysis
bga/structural/        analyzer.py, batching.py, consolidation.py, models.py, serialization_points.py - networkx-based cold/structural analysis
bga/floors/            capacity.py, cold.py, cpu.py, observed.py, serialization.py - the certified floors
bga/validation/        determinism.py, invariants.py, provenance.py - the hard and soft gates
bga/analyzer.py        orchestrator - wires every stage together, BuildEfficiencyAnalyzer
```

**What it concludes, and what it publishes:**

```text
bga/findings.py        every conclusion the report draws, as data with stable ids
bga/recc_findings.py   what the `recc` blocks say: compiles that left the sandbox, what the cache was worth (UX-3272)
bga/replayed_failure.py the sentence a failure bst replayed from its cache leads with (UX-2226)
bga/provenance.py      why each claim is made: evidence refs, rule, trace query (UX-229)
bga/consistency.py     whether the published verdicts agree, pairwise; names a disagreement, picks no winner
bga/schemas.py         every published contract + view-hints; `--schema` prints from here
bga/schema_hints.py    the `bga:*` view-hint vocabulary and its checker; re-exported by schemas.py
bga/contracts.py       the derived inventory of every contract, printable or not (UX-248)
bga/producer.py        which build wrote an artifact, and the contract set it had (UX-249)
bga/fingerprint.py     what one analysis was computed from; compare reuses it on equal
bga/report/            text.py, json.py, ci_comment.py - renderers · _shared.py the section names they share · rate.py converts build seconds into the reader's unit (UX-596) · ready_work.py whether more builders would take the ready work (UX-3725)
--format               text, json, json-brief, csv, ci-comment - what a run can be asked for
```

**The commands that are not `analyze`:**

```text
bga/compare.py         two runs, the noise band, the verdict, the culprits
bga/refusal.py         what a command asked for JSON prints when it cannot answer (UX-3703)
bga/next_steps.py      the `Next:` block the analysis commands end in, by command (UX-2900)
bga/shift.py           what of a changed total the machine did: same-key elements as the control group
bga/blast.py           what rebuilds if one resource changes
bga/blast_files.py     the same from the .bst files alone, with no run and no bst
bga/churn.py           each element's key-change rate, replayed from the git log
bga/coupling.py        the ties that carry a change too far, each priced by cutting it (`bga churn`)
bga/project_graph.py   the graph and key files, composed from the .bst files with no bst
bga/rebuild_cost.py    what each element's changes cost in a run's build times (`bga churn --run`)
bga/moves.py           the ranked list of graph changes: candidates by reading, the greedy pick, the cutoff ceiling
bga/other_builds.py    what the page asks for about other builds: the pair, the store, the year (UX-4662)
bga/move_replay.py     the churn window replayed over a graph with some of those changes made
bga/interface_churn.py how often a source repository's interface files change, and its version stamps
bga/correlate.py       the two planes joined on element uid
bga/sweep_curve.py     the builder sweep's range, its curve, a knee or the range's edge
bga/slot_memory.py     how many jobs fit in the host's memory, from a capture's job sizes (UX-3041)
bga/slot_saving.py     what an element is worth where builders set the wall: a replay at the run's own
bga/whatif.py          the projection for a chosen set of fixes (UX-230)
bga/edge_whatif.py     the --drop-edge replay: one dependency edge removed
bga/work_kinds.py      the --left replay: programs as kinds of work, and less of one (UX-4664)
bga/recipes.py         what the page of one recipe reads (UX-4664)
bga/split_whatif.py    the --split question: one element as interface and implementation, priced both ways
bga/element_scaling.py  a host-saturating element's wall projected onto bigger hosts, and its jobs' memory there
bga/exposure.py        the upstream-exposure ranking: own duration x upstream building elements
bga/junction_cost.py   N variant builds priced against one junctioned invocation
bga/cutoff.py          rebuilds that came out identical under a new key, priced
bga/reused.py          elements one run took from an action cache: set aside, the total read without that
bga/junction_rollup.py one run rolled up by junction prefix
bga/cache_trend.py     a series of runs, not a pair
bga/release_trend.py   what each declared release costs to build, and the elements that moved
bga/pilot_results.py   what the pilot kit's two files say: judged, failed, overhead, history enough to enforce
bga/cache_effectiveness.py  the cache's own numbers
bga/cache_capacity.py  what the cache was configured to hold (UX-896)
bga/artifact_weight.py what one element's artifact weighs, walked from the CAS (UX-907)
bga/store_aggregate.py the store as a distribution, per host class (UX-234)
bga/host_loss.py       the cores a host lost to its hypervisor or its disks (UX-3744)
bga/build_rate.py      the builds a day `.bga/config` declares, for agent-hours
bga/capacity_model.py  Allen-Cunneen M/G/c over that distribution, each
                       assumption recorded where the arithmetic uses it (UX-595)
bga/scratch.py         the directories a command deletes at its end, a signal's too
bga/run_store.py       .bga/runs, the @last/@prev aliases, prune
bga/here.py            what the newest capture cannot answer (`bga doctor`)
bga/needs.py           what each command needs: the one table the
                       help and cli.md print (UX-3311)
bga/bundle.py          a capture packed to carry, and what the far
                       side refuses to half-read (UX-520)
bga/disclosure.py      what each bundle member's value paths disclose,
                       class A-H per path
bga/jsonstream.py      a JSON member read record by record under its
                       disclosure trie, in bounded memory
bga/anonymize.py       keyed, shape-keeping pseudonyms and the local map
bga/cmake_names.py     the `CMAKE_*` variables CMake documents, the only
                       ones an export names (UX-2717)
bga/log_dates.py       a raw log's dates, shifted with the export (UX-2714)
bga/public_names.py    a declared public junction's name list, from
                       `git ls-tree` at its tag, never the working tree
bga/sources.py         the source inventory and resource identity
bga/plane2.py          what a Plane 2 report is, and which shape one is
bga/hostinfo.py        the host manifest; the cross-host refusal
bga/buildclass.py      the declared build type and variant; the
                       mixed-class refusal (UX-898, UX-903)
bga/counted.py         which past builds another may be judged by: the
                       band, baseline, page and trend ask it (UX-4000)
bga/by_element.py      a build judged by each element's own earlier
                       times, the machine's speed out (UX-4143)
bga/units.py           the payload's units, and the two input
                       boundaries that convert into them (UX-341)
bga/plural.py          a count and its noun, chosen by the count (UX-1038)
bga/shown.py           a duration, percent or count as the page prints it
bga/suspend.py         did this capture sleep
bga/cli.py             argparse CLI and dispatch
bga/tools_dispatch.py  the `tools/` aliases `bga` exposes as subcommands
bga/progress.py, help_format.py, logging_config.py, exceptions.py
```

**Every command `bga` answers to** (`UX-608`) — the subcommands, then
the `tools/` aliases `bga/tools_dispatch.py` exposes, and where each
one's work is done:

```text
analyze         bga/analyzer.py
blast           bga/blast.py
bundle          bga/bundle.py
churn           bga/churn.py
cache-trend     bga/cache_trend.py
compare         bga/compare.py
correlate       bga/correlate.py
cutoff          bga/cutoff.py
diagnostics     bga/diagnostics/
floors          bga/floors/
graph           bga/graph/
interface-churn bga/interface_churn.py
reuse           tools/reuse/cli.py
jobserver       bga/cli.py         doctor: execs tools/jobserver/client/token.c's check
junction-cost   bga/junction_cost.py   the old name of variant-cost
moves           bga/moves.py
release-trend   bga/release_trend.py
pilot-results   bga/pilot_results.py
replay          bga/replay/
sweep           bga/replay/        the capacity sweep, not a slice of one analysis
utilisation     bga/utilisation/
variant-cost    bga/junction_cost.py
whatif          bga/whatif.py
baseline          tools/bst_baseline_set.py
cache-logs        tools/bst_cache_logs.py
capture           tools/bst_native_build_tracer.py
checkout-cost     tools/bst_checkout_cost.py
chrome-to-trace   tools/chrome_trace_to_bga_trace.py
cross-check       tools/bga_cross_check.py
doctor            tools/bga_doctor.py
extract           tools/bst_extract_run.py
gen-synthetic     tools/gen_synthetic_scale_run.py
graph-from-show   tools/bst_show_to_graph.py
log-to-chrome     tools/bst_log_to_chrome_trace.py
native-to-chrome  tools/native_trace_to_chrome_trace.py
rebuild-set       tools/bst_rebuild_set.py
release-notes     tools/bga_release_notes.py
run-context       tools/bst_run_context.py
snapshot          tools/bga_snapshot.py
timeline          tools/bga_timeline.py
view              tools/bga_view.py
wrap              tools/bst_run_wrapped.py
```

**The viewer** (`UX-193`..`UX-235`) — hand-written ES modules, no build
step, no framework:

```text
bga/viewer/app.js      boots the page, loads the documents, wires everything
bga/viewer/views.js    what several parts draw with
                       (derived: `dev_js_deps.py --graph`, never read off)
bga/viewer/nav.js      table of contents, jump box, command palette
bga/viewer/focus.js    focus and marks (UX-222/225/228)
bga/viewer/tables.js   sortable/filterable tables · viewstate.js  URL state
bga/viewer/questions.js  the Perfetto query library · trace_context.js  the handoff
bga/viewer/perfetto.js   the deep link · style.css, index.html
bga/viewer/chapters.js   the ordering authority: which chapter a section
                         is in, and in what order (UX-286/UX-301)
bga/viewer/shapes.js     the styleguide §1 dispatch table as code -
                         published shape + hint -> the one control (UX-302)
bga/viewer/rawjson.js    the per-section "view as JSON" toggle (UX-302)
bga/viewer/drawings.js   the sparkline and the density strips (UX-303)
bga/viewer/primitives.js the primitives under every chapter - what makes the
                         module graph acyclic at all (UX-337)
bga/viewer/format.js     the `bga:` hint keys, their readers and formatters,
                         and `el`, the one node constructor (UX-337)
bga/viewer/controls.js   a form control the browser can name: label, id, name,
                         so the Issues panel is readable (UX-334)
bga/viewer/element.js    the element object - one element, everything known
                         about it; split out of views.js (UX-337)
bga/viewer/outline.js    the parts of the page, their questions and sections, as data
bga/viewer/part_first.js, bga/viewer/part_time.js, bga/viewer/part_machine.js,
bga/viewer/part_elements.js, bga/viewer/part_compare.js, bga/viewer/part_trust.js, bga/viewer/recipe.js
                         one file for each part of the page
bga/viewer/many.html, bga/viewer/many_page.js
                         the page for all builds of a project (UX-4663)
bga/viewer/findings.js   its findings, and the verdict
bga/viewer/perfetto_questions.js  the query library drawn
bga/viewer/cells.js      what a column is, and a small value inside a cell
bga/viewer/rows.js       the shapes every part of the page is drawn in
bga/viewer/structured.js a value becomes a table, and the table becomes
                         interrogable: filters, sort, Top-N, folds (UX-337)
bga/viewer/pairs.js      a map as a pair list, and the element signals as one
                         table with presets (UX-268); split from structured.js (UX-1028)
bga/viewer/tablefocus.js table focus, and the depth a fold announces (UX-318)
bga/viewer/sections.js   the section walk - payload plus schema to DOM, split
                         from app.js, which boots and wires (UX-450)
bga/viewer/perfetto.html the page `bga view --perfetto` lands on: how to open
                         the trace, then what to ask it (UX-194/198/373)
bga/viewer/sql.html      a redirect into that page's second half (UX-373)
bga/viewer/perfetto_page.js  its module - it was an inline script the page's
                         own `default-src 'self'` refused (UX-266)
```

**Capture and the tools** — everything a build actually runs through:

```text
tools/bst_run_wrapped.py     the wrapper that records the real invocation
tools/bst_extract_run.py     wrapped log -> run-context/graph/trace
tools/bst_untraced_cause.py   the no-plane-2 diagnosis: did the shim run (UX-1538)
tools/bst_native_build_tracer.py  Plane 2: the LD_PRELOAD hook and the ptrace spine
tools/bst_show_beside.py     the jobserver's `bst show` beside bst, when its max-jobs is predictable - UX-2354 (open)
tools/capture_owner.py       one owner of SIGHUP, SIGINT and SIGTERM per process, entry to exit
tools/stop_looks.py          what a stop sees: a lost Ctrl-C, a terminal that is gone, a `bst` that does nothing
tools/stdio_sink.py          stdout and stderr that go quiet instead of raising
tools/capture_folder.py      the names a capture writes: its lock, and what an earlier one left there
tools/process_tree.py        which processes are the capture's, and their end
tools/sandbox_daemons.py     the CPU of buildbox-casd and buildbox-fuse, outside every element (UX-2440)
tools/bst_cache_logs.py      Plane 3: BuildStream's own kept logs
tools/bga_snapshot.py        the local loop: capture, analyze, compare
tools/bga_doctor.py          can this machine capture at all
tools/cache_servers.py       does each configured cache or farm server answer
tools/cache_watch.py         beside a build with one: results it sent, and a wait on it with nothing compiling
tools/jobserver_preflight.py  `bga doctor --jobserver`: the project's command text and the host (UX-1930)
tools/bga_view.py            the viewer's server and `--export`
tools/bga_timeline.py        one trace, both planes
tools/bst_baseline_set.py    assembling a baseline set from published refs
tools/jobserver_arms.py      an off/auto Plane 2 pair read by width (UX-905)
tools/recc_arms.py          js / recc / both arms, cold and warm, read by width and hit rate - UX-1812
tools/host_preflight.py      what an experiment needs of the host, asked before it builds or wipes (UX-2551)
tools/owner_reading.py       the owner's 16-core legs, resumable, into one JSON (UX-2017)
tools/patched_arms.py        off / auto / patched arms by width, and slot seconds outside the sandbox (UX-2216)
tools/patched_cpu.py         host CPU by arm split into element and process, and its /proc sampler (UX-2370)
tools/hang_witness.py        what a quiet build waits on: processes, FIFOs,
                         the pool's unread tokens (UX-905)
tools/jobserver/__init__.py  the jobserver subtool's declared surface; only
                         the tracer imports it (UX-901)
tools/jobserver/_io.py       the FIFO, token reads and writes, ledger rows,
                         the plan/PSI readers the actors share
tools/jobserver/controller.py  `PoolController`, the pool size and its gate
tools/jobserver/broker.py    `Broker`, tokens to the least-slack proxy
tools/jobserver/slots.py     who held the pool's slots, who waited, what rested
                         (UX-3742)
tools/jobserver/audit.py     the wrapper-holder audit: the ledger tail, `/proc`
tools/jobserver/shutdown.py  `PoolShutdown`, the one stop order and fd close
tools/jobserver/bst_patch.py  `--bst-patch`'s launcher, run by bst's own python: 29
                         BuildStream sources hashed, a refusal naming the first
                         that moved, then installs bst_scheduler
tools/jobserver/bst_scheduler.py  inside bst: a builder past the first holds a
                         vault token, `TokenResources`
tools/jobserver/bst_farm.py  inside bst, with `--jobserver-farm` alone: elements
                         stay here, their trees go to the farm
tools/jobserver/lender.py    the loans of compiles on a farm: one token each,
                         owned by bga, paid back or forgiven
tools/jobserver/keeper.py  bst's child subreaper: `D` once bst's tree has left
tools/jobserver/client/      the jobserver client: `token.c` (`bga-token`) and
                         the token-holding wrappers it serves
tools/jobserver/lifecycle.py  `Pool`, the pool from its first open to its last close:
                         vault, workers, proxies, their fds
tools/jobserver/ledger.py    the ledger's rows, and `report_block()`
tools/jobserver/_jsonl.py    the one tolerant JSON-lines read they share
tools/jobserver/shim_policy.py  the bwrap shim's jobserver policy, spliced
                         into the written shim whole
tools/jobserver/fdlimit.py   the soft open-file limit raised to what the proxy
                         FIFOs or the lender need, or a refusal naming it
tools/jobserver/model_sensors.py  a modelled capture's sensors read from the meter's files,
                         under a live manifest only
tools/ci_apt.sh              CI's package install, each try bounded (UX-2759)
tools/ci_lab_cgroup.sh       CI's delegated cgroup2 subtree the lab's runs are born in
tools/reuse/__init__.py      `bga reuse`: an action cache asked before a sandbox command runs
tools/reuse/cli.py           puts the wrapper on PATH, runs the build, counts the answers
tools/reuse/log.py           what an element's build log says was answered, and what ran
tools/reuse/runner.py        that `buildbox-run`: the lookup, or the stock runner
tools/vcpu/__init__.py       the modelled virtual cores
tools/vcpu/accountant.py     the meter: N virtual cores by processor sharing, its
                         control socket and manifest
tools/vcpu/payload.c         the compile tools' stand-in: charge the meter, then run
                         the real tool
tools/vcpu/stage.py          stages the toolchain with the payload ahead of the helpers
tools/vcpu/topology.py       the seeded generator's topology and project
tools/vcpu/lab.py            the lab driver: each topology at each N and arm, every run
                         reaped, a lagging or saturated harness refused
tools/vcpu/checks.py         the lab's invariant checkers C1-C4 over a modelled
                         capture, C5 and C6 beside, each with its k-of-k bound
tools/vcpu/costs.py          the lab's per-tool cost table read from BSD process
                         accounting, and `AccountedLab` that turns it on under `--acct`
tools/vcpu/runcg.py          one cgroup v2 per lab run: the shim's join, cgroup.kill,
                         the stale sweep
tools/vcpu/readers.py        every core-count read and what a modelled capture does
tools/vcpu/wrap.py           the `.modelled.` wrapper a modelled capture's JSON carries
tools/vcpu/ident.py          one process identity (sandbox, pid, start) across the
                         hook, meter and ledger rows, and one meter lifetime
tools/vcpu/smoke.py          the lab's CI smoke: one small topology, a checker failure reds
tools/jobserver/memory.py    the gate that withholds a token for measured RSS
                         when no plan names a peak
tools/nix_store_fetch.py     the examples' pinned make, fetched and
                         unpacked without Nix (UX-915)
tools/nix_closure.py         a pin's whole closure, walked through the
                         narinfos and staged at its own store paths, so
                         the tree names nothing it does not carry (UX-927)
tools/compat_clients.py      the modern jobserver clients pinned as
                         closures, run through their own loader, for
                         the compatibility guards (UX-1480)
tools/nix_toolchain.py       the toolchain axis's own pins - gcc, binutils
                         and cmake as whole closures, and the prefixes
                         and loader derived from what is staged (UX-925)
tools/bazel_remote.py        example 19's cache server, pinned by sha256
tools/nix_buildbox.py        buildbox-casd/-run for aarch64, where the
                         BuildStream wheel bundles none (UX-1009)
tools/sysroot_manifest.py    what the examples' sysroot is - one row per
                         package, its axis (runtime or toolchain), whether
                         it is pinned or this host's, and the version its
                         staged copy reports (UX-914)
tools/toolchain_params.py    where that sysroot's own driver reaches - one
                         row per file class, asked rather than assumed,
                         and the PATH shim that carries the flags (UX-930)
tools/bst_show_to_graph.py, bst_rebuild_set.py, bst_checkout_cost.py,
tools/bga_release_notes.py  a release body, generated from the closed rows (UX-252)
tools/bga_cross_check.py, gen_synthetic_scale_run.py, chrome_trace_to_bga_trace.py,
tools/native_trace_to_chrome_trace.py, bst_log_to_chrome_trace.py,
tools/bst_run_context.py, _run_context_common.py
tools/dev_touching.py        the tests that name what your diff touched, plus the census
                             they can never name (UX-336, UX-522) - `UX-942`'s clause for a
                             record loaded through a tool retired with T2: no diff on main
                             can hold a record any more (UX-997)
tools/dev_docs_only.py, dev_docs_lane.py  whether a PR is docs only, and the doc
                             guards its one-Python CI lane runs (UX-956)
tools/dev_new_tests.py       a PR's added or changed test files, again on the floor Python beside CPU burners
tools/dev_push_tests.py      the tests push-check waits for, inside a budget of CI seconds - UX-2692
tools/dev_shard.py           which test files one of N CI runners runs, and their reports as one - UX-2690
tools/dev_lint_docs.py       the markdown list `lint-docs` scans, or only what a
                             diff changed, for push-check
tools/dev_touch_map.py       which test files executed which module, off CI's own
                             coverage run - the import chain a grep cannot see (UX-524)
tools/dev_impact.py          what a change reaches - contracts, findings, guides,
                             guards, open filings - and where it routes (UX-687, UX-701)
tools/dev_close_task.py, dev_shape_budget.py  closing a row and its shape budget (UX-336, UX-690) · _close_task_checks.py  its newer `--check` properties
tools/dev_bookkeeping.py     a bookkeeping finding's ledger: --add,
                             --sweep, --mark - one line each (UX-998)
tools/dev_lows.py            what waits, grouped by part and effect: breakers' Lows, ledger, ideas;
                             --group, --end KEY (UX-3751)
tools/dev_area_pages.py      an area page's Guard column and covered N/M count, printed
                             by `--areas` or written by `--out DIR --link-base URL` for
                             CI to publish (UX-1000)
tools/dev_refresh_analysis.py  the rule a committed analysis is written
                             under, and the command that rewrites one
                             from a fresh run (UX-486)
tools/dev_rendered_strings.py  every label the page renders, and whether it is
                             sentence case (UX-1020)
tools/dev_process_bands.py  what the process did to itself, from the committed Outcomes
tools/dev_round_register.py  which rounds happened, derived from the
                             committed union, never git log (UX-744, UX-782)
tools/dev_small_tier.py      whether the small tier still fits its daily run's bound - UX-2757
tools/dev_tier_drift.py      which files outgrew their tier, from the
                             suite's own junit report (UX-418)
tools/dev_bst_examples_spread.py  bst-examples' wall clock as a spread from the
                             jobs API, and its exact figures as notices (UX-941)
tools/dev_mutation.py        mutmut over the modules a diff touched, weekly -
                             survivors into a ledger under docs/audits/ (UX-703);
                             a mutant past its share of memory is ended (UX-4100)
tools/dev_mutation_baseline.py  the pytest plugin that leaves out the guards red
                             in its unmutated copy (UX-3380)
tools/dev_mutation_run.py    `mutmut` over a part of a large module's lines (UX-3381)
tools/dev_perf_ratchet.py    whether `bga analyze` and `bga view --export`
                             got slower or heavier on the largest fixture,
                             from CI's own two consecutive readings against
                             an absolute margin (UX-702)
tools/dev_sizes.py           the size of what has no finding identity -
                             longest function, file lines, duplicate blocks -
                             against the merge-base; a file that grew is red
                             unless the lane's task file names it on a
                             `**Raises:**` line (UX-712, UX-2470)
tools/dev_lock_check.py      `make lock-check`: the seeded compile against
                             requirements.lock, in a scratch directory of
                             its own run (UX-1384)
tools/dev_flake_census.py    which files the flake ledger says need a
                             filed task or a declared reason (UX-691)
tools/dev_adopt_check.py     the guards an adopt job runs on the record it
                             wrote, before it pushes (UX-934)
tools/dev_records.py         fetch/publish against refs/heads/records - CI's
                             adopt jobs publish there, never to main (UX-997)
tools/dev_red_ledger.py      which test files went red on a merged pull request,
                             appended to the red ledger dev_guard_prices reads;
                             `--unstable`: main's reds the same code did not
                             have, and their rows (UX-4181)
tools/dev_junit_tail.py      which tests failed, from a red job's junit, when
                             the log tail lands on the wrong slice (UX-554), and
                             the rows that name each red file (UX-3750)
tools/dev_commit_bodies.py   which of a branch's commits spend more than
                             eight body lines, footer excluded; a GitHub
                             App's skipped and counted (UX-696, UX-811)
tools/dev_js_deps.py         the viewer's module graph, derived: order, cycles, what would cross a cut (UX-340)
tools/dev_perfetto_queries.py  the canned questions, run on a real trace
                             with Perfetto's own reader (UX-432)
tools/dev_finding_coverage.py  which findings a committed capture really
                             produces, read off analyze (UX-460)
tools/dev_track_cost.py      where an implementer track's tokens went,
                             by phase, from the agent transcript (UX-525)
tools/dev_codex_status.py    what Codex reviewed on a PR, from the bot's
                             own review, never its marker (UX-1369);
                             --ask posts the request (UX-1490)
tools/dev_breaker_due.py     whether a diff's systems code or a named
                             Invariant: makes the breaker due (UX-1491);
                             --design, whether a systems row is designed (UX-1904)
tools/dev_track_model.py     an implementer track's model and effort, read
                             from its task file's Decision (UX-1906)
tools/dev_cloud_setup.sh     a project-thread session's agents, skills and
                             hooks, via .claude/hooks/dispatch_by_repo.py (UX-1371)
tools/dev_symbols.py         def, callers, importers, fan-in and dead names,
                             read off the AST, never the text (UX-700)
tools/dev_baseline.py       every current ruff and pyright finding
                             by identity in tests/quality_baseline.json;
                             a new one is red, the list only shrinks (UX-694/697)
tools/dev_env_check.py       the pre-gate env check: `import bga` resolves
                             under the main checkout, a worktree's too, and PATH's node is the
                             pinned major (UX-887/889)
tools/dev_trace_coverage.py  which captured field reaches the emitted
                             trace, and which Perfetto carriers it uses (UX-466)
tools/dev_guard_prices.py    each guard's CI seconds, owner and last catch;
                             proposes a scheduled lane or an owner
tools/dev_retro.py           a window's bookkeeping, grouped by the command
                             that shows it, for the weekly `retro` skill (UX-999)
tools/dev_page_census.py     the page's structure and control classes, one
                             boot, printed as JSON for a walk to read (UX-665)
tools/dev_scenario.py        a walk's scenario, drawn from a seed - the area
                             index, the decompose skill's input classes, a
                             role - and the scripted walk it prints (UX-685)
tools/dev_audit_reports.py  the walk/design-review report shapes and their
                             filed findings, one recogniser for both (UX-727)
tools/bga_gen_project.py     a BuildStream project `bst build` accepts,
                             from a topology spec (UX-465)
tools/dev_plane_capability.py  what Plane 2 and Plane 3 could record and
                             do not, both sides run rather than read (UX-470)
tools/dev_run.sh             one command from "I changed something" to a
                             rendered report, on a committed fixture
tools/native_trace/hook.c    Plane 2's LD_PRELOAD hook: a START line as the
                             linker loads it, an END line as the process exits
tools/native_trace/spine.c   the ptrace spine - what the hook cannot see,
                             because a static executable never loads it (UX-106)
tools/jobserver/client/token.c   `bga-token`, the static jobserver client a wrapper
                             execs: take, row, run, row, give back
tools/jobserver/client/jsgate.c  `jsgate.so`, the preload that feeds a pool a make
                             mints from the one it inherited (UX-1854)
tools/jobserver/client/trust.h   the trust rule both C files compile: pool_same,
                             pair_trusted (UX-2059)
tools/native_trace/trackevent.py  Perfetto's own TrackEvent format, written as
                             a stream by the stdlib (UX-298, Direction 15)
tools/native_trace/pool_escapes.py  the processes that left their sandbox's
                             jobserver pool, from the hook's `jsauth=` (UX-1542)
tools/native_trace/bwrap_shim.py  a `bwrap` shim ahead of the real one in
                             `$PATH`, so the hook reaches inside the sandbox
tools/native_trace/prebuilt.py  the hook and spine a `BGA_HOOK=prebuilt`
                             wheel ships, used while their stamp matches (UX-1373)
tools/native_trace/source_subtree.py  an element's compiler CPU keyed by the
                             source directory the compiler read (UX-1573)
tools/native_trace/recc_cost.py  what recc did per element: its process tree
                             and its statsd file, read per sandbox
tools/native_trace/recc_statsd.py  recc's own metric lines, summed
tools/native_trace/recc_worth.py  the network and CPU price of recc's cache,
                             and the hits its server sent (UX-3272)
tools/native_trace/bazel_clients.py  the bazel clients that build, whose
                             actions the hook cannot see
tools/native_trace/slot_memory.py  how many jobs ran at each memory size, for
                             how many fit together (UX-3041)
tools/jobserver/client/farm/recc  a compile through `bga-token lend`, on
                             PATH while a farm is in use
tools/jobserver/client/wrappers/_common.sh  the jobserver token-holding
                             wrappers' shared logic - `ld.lld`/`lld`/
                             `lld-link`/`ld.gold`/`mold`/`ninja` each source it
                             (UX-846)
tools/jobserver/client/wrappers/jobserver_pool.py  runs the command of ninja's
                             pool script on our pool
```

A citation is closed or marked (open).

**The CI workflows** — what each is for, and when it runs (`UX-746`):

```text
.github/workflows/ci.yml                    push/PR - the gate: suite
                                             (six shares on a PR, UX-4360),
                                             lint, one `gate` status, tier-drift parse, the
                                             ci-reference-candidate artefact
.github/workflows/quality.yml               PR+weekly - eslint, codeql,
                                             pip-audit, sizes (UX-698/699/787)
.github/workflows/mutation.yml              weekly + dispatch - mutmut over
                                             the touched modules and those the
                                             last run left (UX-703), over
                                             several runners, each inside its
                                             own budget (UX-3140)
.github/workflows/real-project-capture.yml  weekly + monthly + dispatch -
                                             the real freedesktop-sdk
                                             capture: Sun 03:00 UTC
                                             incremental, 1st 04:00 UTC
                                             cold (UX-96), no push
                                             trigger (UX-90);
                                             docs/design/capture-workflow.md
.github/workflows/dependabot-lock.yml       dependabot pip PR - commits
                                             the bump's lock (UX-1383)
.github/workflows/pilot-rehearsal.yml       push of round-352/run.txt -
                                             the pilot kit on real
                                             freedesktop-sdk changes
                                             (UX-4140, UX-4220)
.github/workflows/whole-project.yml         push of round-360/run.txt -
                                             freedesktop-sdk above its
                                             toolchain, built in runs of
                                             up to 6 h (UX-4460)
.github/workflows/builders-pair.yml         push of round-364/run.txt -
                                             one freedesktop-sdk change
                                             built several ways on one
                                             runner, pool on and off
                                             (UX-1405; UX-4520;
                                             UX-4524)
.github/workflows/codspeed-probe.yml        dispatch - CodSpeed's bare-metal
                                             Graviton runner: sudo, bwrap,
                                             bst on aarch64, compile width
                                             (UX-895, UX-905)
.github/workflows/timing.yml                daily + dispatch - the tier
                                             drift and analyzer clock
                                             verdicts off the PR path,
                                             two-run carry (UX-1121)
```

**Tests and docs:**

```text
tests/unit/                one file per item, named for its claim - the bulk of the suite
tests/tiers.py             which tier each file is in, from measurement (UX-238)
tests/conftest.py          the tier hook and the skip census (UX-235)
tests/ci_reference.json    one CI run's per-file seconds, so drift is CI against CI (UX-420);
                           refreshed from CI's ci-reference-candidate artifact, never from a
                           local --record - the `verify` skill's §3 has the four steps (UX-447).
                           A file it does not carry is adopted by the default branch's own run,
                           not failed on - `--adopt`, and no commit of yours (UX-503). Lives on
                           `refs/heads/records`, not main - `make`'s `records` target fetches it
                           (`tools/dev_records.py fetch`); the default branch's own run publishes
                           it, never `git push`es main (UX-997)
tests/touch_map.json       module -> the test files CI measured executing it; adopted by
                           the default branch's own run, never recorded locally (UX-524).
                           `refs/heads/records`, fetched the same way (UX-997)
tests/red_ledger.json      every test file that failed a push run of main, with the commit;
                           ignored, fetched by `dev_records.py fetch` (UX-1125)
tests/flake_ledger.json    every unconfirmed excursion and confirmed drift the tier-drift
                           gate reported, one row each; appended by the default branch's
                           own run - `--adopt-flake` - and read by dev_flake_census.py (UX-691).
                           `refs/heads/records`, fetched the same way (UX-997)
tests/quality_baseline.json  every finding the widened families report today, by
                           identity; reds a new one (UX-694, shape_ledger.json UX-690)
tests/bst_claims.json      each BuildStream behaviour claim in bga/, where it is written and
                           the version it was last read on; older than BST_VERSION warns (UX-940)
tests/bst_examples_clock.json  the jobs API's bst-examples spans `--fetch` read;
                           ci.yml's clock line is derived from it (UX-941)
tests/dom_shim.mjs         the one DOM every viewer guard runs on (UX-264)
tests/viewer_source.py     the module that declares a name, for a guard that reads source
tests/viewer.mjs           the viewer's exports as one namespace, so a guard names a symbol not a module (UX-337)
tests/cdp.mjs              headless Chrome over CDP, no dependencies (UX-257)
tests/cdp_wire.mjs         cdp.mjs's reply path and settle loop, driven by a fake target (UX-2010)
tests/browser.py           what drives it from a test; every geometric claim goes through here
tests/pages.py             the exported page every browser guard measures - the *snapshot* is copied, not the run (UX-359)
tests/trace_processor.py   the one gate for the optional Perfetto reader, and its skip reason (UX-321)
tests/jobserver_peak.py    the jobserver guards' meter: fake tools' widths summed over time, and the pinned clients (UX-1480)
tests/shim_stand_in.py     the bwrap shim over a stand-in bwrap: a real tool under its auth where the host has no bwrap (UX-3064)
tests/dtlto_arms.py       off / pin / dtlto read on one ThinLTO link beside burners; a reading, not a test
tests/dtlto_cache_arms.py persisted vs per-link ThinLTO cache on a DTLTO relink; a reading, not a test
tests/jobserver_harness.py the pool's real actors, one syscall site at a time, under seeded faults
tests/jobserver_longrun.py the pool's file readers over a million rows: bytes read per tick, the final row
tests/token_fault.py       `bga-token` under ptrace, one fault at one syscall site, and the suite's one build of it
tests/descriptors.py       what a test leaves open is let go, and a file that leaves too much is named (UX-3828, UX-4604)
tests/checkpoint_walk.py   a signal landed at each interpreter check point of a region, read with sys.monitoring
tests/capture_cells.py     whole captures over a fake bst that ignores signals, and the seeded signal storm
tests/linear.py            the size ratio on thread CPU, the least of twelve interleaved rounds - UX-2695
tests/minted_fault.py      a make that mints under `jsgate.so`, and its relay, under ptrace to quiescence (UX-1857)
tests/subpool_measure.py   UX-1543's readings rerunnable: the sub-make relay's repro, three arms, mutation matrix
tests/argv_measure.py      UX-1554's readings rerunnable: a relayed make's argv, `-j` spellings, the hook's stack, mutation matrix
tests/pool_escapes_frozen.py  the in-memory escape classifier at `6ff6dabb3`, frozen: the streaming reader's twin (UX-1565)
tests/jobserver_split_measure.py  the jobserver split's readings rerunnable: import vs socket boundary, walk traces, the written shim (UX-1519)
tests/wrapper_argv_shapes.py  each wrapped tool's argv grammar and a seeded generator of shapes over it (UX-1513)
tests/skip_reasons.py      every skip reason as *written*, parsed not grepped - the census reads what fired (UX-449)
tests/host_watch.py        a program under strace: what it wrote, ran or asked outside its own directory (UX-2550)
tests/installed_command_sweep.py  every documented command, run against an installed wheel (UX-325)
tests/degenerate_store.py  a real store with one row damaged, for both readers (UX-335)
tests/churn_project.py     a three-commit BuildStream project in its own git repository, for `bga churn`
tests/release_store.py     a store of releases with planted changes, for `bga release-trend`
tests/actions_api.py       GitHub's runs and reports in memory, for `dev_red_ledger.py` (UX-4101)
tests/test_e2e.py          the whole pipeline on a committed run · test_golden.py  byte-for-byte
tests/test_cli.py          argument parsing and exit codes, at the CLI boundary
tests/test_synthetic_multi_subproject.py  the multi-project ingestion path
tests/support/             shared helpers · tests/fixtures/  committed run dirs
docs/spec/specification.md v9 spec, ground truth - use line ranges, never read whole file
docs/design/architecture.md  all three planes plus the viewer axis and the contracts
docs/design/directions.md    where the tool is going, decided · roles.md  who it answers to
docs/design/graph-narrowing.md  what a key covers against what an output depends on: Direction 21's evidence
docs/design/early-cutoff.md  what stops a rebuild whose inputs came out identical: routes tried, order, cost
docs/design/recc-cache-and-farm.md  a shared recc cache, then a farm of single compiles: servers, figures, order
docs/design/release-cost.md  what a release costs to build and what moved: the mark, the builds compared, a sample
docs/backlog/scenarios/README.md   backlog prose; the open table is `dev_close_task.py --index`
docs/backlog/parked.md             ideas judged and not filed, each with when to look again
docs/backlog/low-ends/             how a breaker's Low line ended, a file for each round that ended any
docs/backlog/scenarios/closed/     every closed row, verbatim: chunks, then a file each; `closed_rows()`
docs/backlog/progress-tracker.md   closed spec-compliance backlog - archaeology only
CLAUDE.md                  the day-one page, loaded every session; this guide is the rule
```

## 6a. Which kind of session is this?

Eight streams run in this repository, and they do not start the same way.
`§1`'s "pick the highest-priority 🔴 row" is right for two of them and
wrong for the rest — an audit has no row until it has been done.

| stream | starts from | produces | done when |
|---|---|---|---|
| **design** | a question about where the tool should go | a short section in `docs/design/directions.md`, its argument in a page of its own (`UX-3340`) + filings | the argument names who it serves (`UX-231`) and what it declines |
| **audit** | a landed range, or external feedback | a round document in `docs/audits/` + filings | every claim it makes is a pasted measurement |
| **feature** | a 🔴 row whose Depends on is clear | code + guards + an Outcome section | §3, in full |
| **fix** | a defect, from CI or a report | the failing case first, then the fix | the case that reproduced it is a committed guard |
| **documentation** | a doc that is wrong, or a gap filed per `§3.11` | the correction, in the same register | the guard that would have caught it exists, or its absence is stated |
| **refactor** | a measured cost — size, duplication, a budget; unfiled, the candidate is the longest function in the tree, and a round with two or more tracks gives one to it (`UX-695`) | the change, plus before/after | the measurement moved, and no behaviour did |
| **review** | the diff since the last row in [`architecture-review.md`](../audits/architecture-review.md) | filings, and that document's next row | every checklist item is answered with a measurement or a filing (`UX-241`) |
| **release** | a contract that moved, and a review at or after the last release | a row in [`CHANGELOG.md`](../../CHANGELOG.md), a derived version, a tag | the derivation guard is green and the head names what a consumer must do (`UX-251`) |

Two rules cut across all eight:

- **A stream's output is another stream's input.** Design and audit
  produce filings and no code; feature and fix consume them. If a
  session finds itself doing both, it is two sessions.
- **The verification discipline (§3) does not vary by stream.** An
  audit's measurements are pasted like a feature's acceptance test;
  a refactor's before/after is a measurement like any other.

## 7. Quick fixture for manual CLI testing

If a task needs an end-to-end CLI check and no fixture exists yet under `tests/fixtures/`, you can build a minimal 3-task run dir like this (adjust as needed — do not commit throwaway fixtures to the repo root, put reusable ones under `tests/fixtures/`):

```python
import json, os
d = "/tmp/bga_test_run"
os.makedirs(d, exist_ok=True)
run_context = {"trace_epsilon_us": 50000, "wall_start_us": 0, "wall_end_us": 450000,
               "max_jobs": 1, "resource_capacities": {"PROCESS": 1}}
graph = {"elements": [{"uid": "a.bst", "cache_key": "k1", "requested_target": True},
                       {"uid": "b.bst", "cache_key": "k2", "requested_target": True},
                       {"uid": "c.bst", "cache_key": "k3", "requested_target": True}],
         "dependencies": [{"predecessor": "a.bst", "successor": "b.bst", "scope": "build"},
                           {"predecessor": "b.bst", "successor": "c.bst", "scope": "build"}]}
trace = {"spans": [{"task_key": "a.bst|BUILD|BUILD|0", "ts_us": 0, "dur_us": 150000,
                     "resources": ["PROCESS"], "primary_resource": "PROCESS"},
                    {"task_key": "b.bst|BUILD|BUILD|0", "ts_us": 150000, "dur_us": 150000,
                     "resources": ["PROCESS"], "primary_resource": "PROCESS"},
                    {"task_key": "c.bst|BUILD|BUILD|0", "ts_us": 300000, "dur_us": 150000,
                     "resources": ["PROCESS"], "primary_resource": "PROCESS"}], "phases": []}
json.dump(run_context, open(f"{d}/run-context.json", "w"))
json.dump(graph, open(f"{d}/graph.json", "w"))
json.dump(trace, open(f"{d}/trace.json", "w"))
```

Then: `python3 -m bga.cli analyze /tmp/bga_test_run`

A quick correctness sanity check with this fixture: the Attribution Breakdown should sum to the full 450000µs task horizon (I4, Σ attribution == H) - if it doesn't, something regressed in the attribution pipeline, and that's worth investigating before anything else.

## 7a. Closing a round

Round obligations are scattered; round 104 closed from memory and
missed two, both caught by CI (`UX-763`). In order:

1. Each row moves, both markers, one commit; no index line is edited, the open
   table is derived (`UX-2413`): `dev_close_task.py UX-NNN --move --note-file F` (`UX-768`) —
   `test_the_table_status_matches_the_task_files`.
2. The index counts, printed rather than committed (`UX-501`, `UX-996`):
   `dev_close_task.py --counts` —
   `test_the_index_counts_match_the_rows_they_index`.
3. A ledger row per subagent, with its friction line:
   `dev_track_cost.py --ledger T --round N --append` writes
   the round's fragment under `docs/audits/runs/`, one per round; `agent-runs.md`
   froze at round 236 (`UX-666`, `UX-2413`) —
   `test_a_run_is_priced.py::TestTheRowIsWritten`.
4. The touch-map spread, printed rather than committed (`UX-756`,
   `UX-996`): `dev_touching.py --spread` —
   `test_the_cost_row_is_derived_from_the_selector.py`.
5. The round document, its `## Agents` table from step 3's rows or
   stating none ran —
   `test_a_run_is_priced.py::TestEveryRegisteredRoundPricesItsAgents`.
6. Nothing to type: `docs/audits/directions-history.md`'s history table and the
   `docs/audits/README.md` round list froze at round 236, and
   the round register is derived (`dev_round_register.py`, gitignored, published to
   `records` by CI) from the round document's H1, so a lane writes only its own
   round's files (`UX-2413`) — `test_two_rounds_close_without_a_shared_line.py`.
7. The gate, last: `make push-check` on the commit about to push —
   `test_the_gate_covers_the_pushed_commit.py` (`UX-762`, `UX-948`).
   Steps 1-6 are commits too, so a gate before them is stale by ship
   time. CI on the pull request is the gate before merge, on the
   primary Python alone, the diff's own test files on the floor Python too
   (`UX-2410`); push to main still runs all four (`UX-995`).
   Nothing merges red.
8. Once a round: sweep `docs/backlog/bookkeeping.md` —
   `dev_bookkeeping.py --sweep` — and bundle what fits the cap into
   one batch track before the next round starts (`UX-998`).

**Self-reference (`UX-744`):** a history-derived figure cannot name
the commit that first states it. Step 2 counts rows, not commits
(`UX-501`).

Each step names the guard it already has, and replaces none. Steps 1-6 are the `closer` agent's recipe (`UX-1039`).
