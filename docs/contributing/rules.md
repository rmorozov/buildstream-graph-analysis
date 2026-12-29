# The rules card

Every rule this repository holds a session to, one line each, with the guard that catches it and the [fixing guide](fixing-guide.md) section that argues it. **Read the guide's paragraph for the rule you are about to break, not the whole guide** — it is ~80 KB because every rule carries the incident that produced it, and the incidents are why the rules are trusted (`UX-505`). One exception: `CLAUDE.md`'s Register table's fourth row, the code-comment cap, is a convention rather than a guarded rule here — a comment's length is not its register (`UX-764`).

## Working a task — §2

| rule | guard |
|---|---|
| A judgement row goes to the `architect` first, and at most 40% of a round's rows are process bookkeeping; a process row that cuts a measured cost is exempt (`UX-993`, `UX-994`) | `test_the_agent_configuration_holds.py` — that the architect cannot edit; the share is judgement |
| Read the task file fully, then only the line ranges it cites | — |
| Replace the placeholder; a removed comment is not an implementation | — |
| Stay inside the declared scope; a bug you notice becomes a row; a Low is taken after its area's open Highs, or `--over-high <why>` (`UX-2414`) | `test_an_areas_open_highs_are_taken_before_its_lows.py`; `test_open_lows_are_parked_out_of_the_overview.py` |
| Touching the page? Run the styleguide's seven questions | `test_the_page_conforms_to_its_sections.py` |
| A finding title opens with its number, in 100 characters (styleguide §4g item 9) | `test_a_finding_title_leads_with_its_number.py` |
| Never delete, weaken or skip a test to make a change pass | `.claude/hooks/keep-the-guards-able-to-fail.sh` |
| A drift you notice is a line, anything else a row | `test_a_bookkeeping_finding_is_one_line.py` |

## Definition of Done — §3

| rule | guard |
|---|---|
| 🟢 only after *you* ran the Acceptance Test, output pasted | — judgement: nothing can see who ran it |
| A merged `implementer` row is read by a `verifier` first; a hold isn't lifted until answered or declined in the task file | `test_a_merged_track_names_its_verifier.py` |
| The `verifier` attacks before it conforms: one line per fault class per state the diff takes and gives back, a blank class a finding; an `opus` track in systems code is read at `opus` (`UX-1493`) | `test_the_verifier_attacks_before_it_conforms.py` |
| Systems code (`tools/jobserver/`, `tools/native_trace/`, the tracer) gets a `breaker` after the integrator when `dev_breaker_due.py` says due, and again on each commit answering a review finding (`UX-1491`); a breaker's Low is one line under `## Breaker Lows` until its group repeats (`UX-2414`, `UX-3751`) | `test_systems_code_gets_a_breaker.py`, `test_a_breaker_low_is_one_line_until_seen_twice.py` |
| A row that shares state names its `Invariant:`, and its Guard extends a seeded walk with injected faults (`UX-1492`) | `test_a_row_that_shares_state_names_its_invariant.py` |
| A systems lane is designed before it is built: a Decision with `Proof:`, then the breaker's `## Attacks` (`UX-1904`); two passes with a new High in the lane's code send it back to the architect (`UX-1905`); the implementer's model is read from the Decision (`UX-1906`); a review fix names the invariant it restores (`UX-1907`); from round 208 every run, the lane's session included, is a priced ledger row (`UX-1908`) | `test_a_systems_lane_is_designed_before_it_is_built.py`, `test_a_run_row_carries_its_model_and_cost.py` — counting the passes is judgement |
| Some claims have no local instrument — open the PR first (§7); marked ready, the round PR gets one Codex review and each finding is answered like a hold ([procedure](codex-reviews.md)) | `test_the_codex_review_is_read_from_github.py` — `tools/dev_codex_status.py` reads it (`UX-1369`) and asks for it; `.claude/hooks/codex-before-merge.sh` holds a session's merge until it passes (`UX-1490`) |
| A history figure from a shallow clone is worth nothing — ask `--is-shallow-repository` first | `test_a_guard_that_reads_history_declares_its_depth.py` |
| `make test-touching` while you work; the tier when it is wider | `test_the_loop_stays_fast.py` — the selector, not that you ran it |
| `make push-check` before a push, CI on the pull request before a merge - the primary Python alone (`UX-995`). A tier is a selector | `.claude/hooks/gate-covers-push.sh` — covers the commit you push, not the branch you ran it on (`UX-762`); `make push-check` writes its marker only on green (`UX-948`) |
| One status line; the open table is derived and a lane writes only its own round's files (`UX-2413`) | `test_docs_links_and_commands.py`, `test_two_rounds_close_without_a_shared_line.py` |
| A task file carries one `**Guard:**` line under its header: its test file(s), or `none — <reason>` (`UX-1092`) | `test_every_task_declares_its_guard.py` |
| A number or mechanism you moved: annotate the file asserting it | `tools/dev_close_task.py --figures`, held by `test_the_loop_stays_fast.py` |
| A renamed or removed published key bumps its schema version | `test_output_schemas.py` |
| A key entering `required` under a live id bumps it too | `test_a_required_set_grew_under_an_unchanged_id.py` |
| Roles served, or how well? `docs/design/roles.md` in the same commit | — judgement: "how well" is not mechanical |
| A guard that asserts an order reads the order, never restates it | `test_the_order_the_page_has.py` — one worked example, not every order guard |
| Architecture or spec made wrong? Same commit | `test_the_documents_keep_up_with_the_contracts.py` |
| Documentation you are not writing now: file the row first | `test_documentation_debt_has_a_door.py` |
| Acceptance test still failing? 🟡 with what is blocking, and stop | — |
| An Acceptance Test names where its reading is taken, or files unpayable with a reason (from `UX-938`) | `tools/dev_close_task.py --check`'s `reading_problems()`, held by `test_a_clause_names_where_its_reading_is_taken.py` |

## Committing — §4, §4a

| rule | guard |
|---|---|
| One task, one commit | — judgement: a commit's scope is not readable from it |
| **Never `git add -A` or `git add .`** — stage paths by name | `.claude/hooks/no-bulk-add.sh` |
| Read the full staged list before every commit | — |
| `make check-clean` before committing | `make check-clean` |
| Scratch files live outside the repo; quote version specifiers and check `git status` after any `>` | `make check-clean` sees the stray file |
| A new document or task file says "the owner" or "a large project": no personal names, no chat quotes, no workplace details; older text changes when it is edited anyway; a pull request body carries no Claude session or project link | — judgement: a workplace detail has no spelling to match |

## Hard rules — §5

| rule | guard |
|---|---|
| Never mark 🟢 without a pasted, passing command | — judgement: a pasted block cannot be re-run |
| Never leave a no-op placeholder and call it implemented | — |
| Never widen scope | — |
| Never invent data the spec says must be `UNKNOWN` or absent | `test_a_retired_state_is_declared.py` |
| Never touch `docs/spec/specification.md` outside Part 32's registry | `test_the_spec_outside_part_32_is_read_only.py` |
| **Never let an instrument read a proxy for the thing it names** | `test_the_agent_configuration_holds.py` — the `measure` skill states the three questions; asking them is judgement |
| Exact integer arithmetic for anything invariant-related | — |

## Which kind of session is this? — §6a

| stream | starts from | done when |
|---|---|---|
| **design** | a question about where the tool should go | it names who it serves and what it declines |
| **audit** | a landed range, or external feedback | every claim is a pasted measurement |
| **feature** | a 🔴 row whose Depends on is clear | §3, in full |
| **fix** | a defect, from CI or a report | the case that reproduced it is a committed guard |
| **documentation** | a wrong doc, or a §3.11 filing | the guard exists, or its absence is stated |
| **refactor** | a measured cost — size, duplication, a budget | the measurement moved and no behaviour did |
| **review** | the diff since the last architecture-review row | every item answered with a measurement or a filing |
| **release** | a contract that moved | the derivation guard is green |

A stream's output is another stream's input; a session doing two is two sessions. §3 does not vary by stream.
