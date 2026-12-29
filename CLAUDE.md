# bga — BuildStream build efficiency analyzer

Two planes joined on element uid: **Plane 1** is the BuildStream
scheduler log, **Plane 2** an `LD_PRELOAD` hook plus an optional ptrace
spine. `bga analyze` reads them; `bga view` draws the page.

[`docs/contributing/rules.md`](docs/contributing/rules.md) is the rule —
every one on a page, with its guard. Read it before working a task; this
file is the day-one summary, and
[`fixing-guide.md`](docs/contributing/fixing-guide.md) the argument.

## Commands

| | |
|---|---|
| `make test` | the whole suite but the root-only lab cells (`-m "not lab_root"`; CI runs them as root in their own step, and the lab's cgroup cells skip here without a delegated cgroup2, `UX-2275`); CI's matrix runs it: **CI gates the merge** — the primary Python alone on the pull request, over four runners (`UX-2690`; beside it, the diff's own test files on the floor Python under load, `UX-2410`), all four on push to main — and nothing merges red (`UX-995`). Wall clock moves >2x with the machine — the guide carries the readings |
| `make push-check` | **the gate before a push** (`UX-948`): `lint`, the touching selector against the merge-base inside a five-minute budget (`UX-2692`; it names what it leaves to CI), `dev_sizes.py --check`, `dev_close_task.py --check`; writes the push hook's marker only when all four pass |
| `make test-touching` | just the files naming the modules your diff touched — a spread over the tree, not a duration; the guide carries it |
| `make test-small` \| `-medium` \| `-large` \| `-fast` | tiers, from measured duration in `tests/tiers.py` |
| `make test-tiers` | the suite plus a tier-drift parse, in one run |
| `make lint` | ruff, PyMarkdown and, over the shipped shell, shellcheck (`UX-3747`); all must be clean |
| `make check-clean` | fails if an ignored path is tracked |
| `dev_close_task.py UX-NNN --move --note-file <path>` then `--counts` | the row move and both markers, then the derived counts printed, never committed (UX-996); `--note-file` keeps the note off the command line (UX-768) |

`PYTEST_XDIST= make test-small` turns parallelism off (for `-x` or `pdb`).

## The pipeline

`orient` → `architect` shapes each row, at most 40% of a round's rows bookkeeping (`UX-993`, `UX-994`) → `decompose` (the **shape**, derived by `dev_close_task.py --shape`) → tracks → `verifier` → `integrator` merges, a `breaker` attacks systems code from its invariants when `dev_breaker_due.py` says so and again after each review fix (`UX-1491`), `guard-auditor` reads each new test against its Acceptance Test, `walker` on a viewer round → `closer` (row moves, derived counts, ledger rows, round document — fixing guide §7a) → `make push-check`, push; CI on the pull request gates the merge, on the primary Python alone (`UX-995`); marked ready, the round PR asks Codex once (`dev_codex_status.py --ask`; a session's merge waits for it, `UX-1490`), its findings answered like verifier holds ([procedure](docs/contributing/codex-reviews.md), `UX-1369`).
A systems lane is designed before it is built: one Decision with `Proof:`, then the `breaker` attacks it into `## Attacks` (`dev_breaker_due.py --design`, `UX-1904`), and two passes with a new High in the lane's code send it back to the architect (`UX-1905`). Mechanical and bounded shapes are `implementer` tracks in worktrees on the model `dev_track_model.py` reads from the Decision — `sonnet` at `high`, `opus` at `medium` for the hook, spine, token client and signal or teardown code, `haiku` at 20 lines or fewer, never `opus` at `low` (`UX-1906`); a judgement shape the `architect` has not shaped is the session's own — the *judgement*, not the work: those rows ran for a 241k median against bounded's 223k (192 of 628 runs; `dev_process_bands.py --runs 600`). Outside systems lanes the architect is pulled, never a gate.
`researcher` and `verifier` read on `sonnet`, a model apart from the writers they check (on `opus` for an opus track in systems code, attacking before it conforms, `UX-1493`), with a blind Haiku `verifier` at `high` beside each sonnet one and the `closer` on Haiku at `medium` (`UX-1040`), and every agent names its `effort` (`UX-1039`); the session judges, briefs and merges, and reads reports, never diffs or logs (a red log goes to the `triager`, which returns a table) — its cost is the live
context at each rebuild — the `decompose` skill carries the measured share, with its window; a result over a screen goes to the scratchpad (`UX-711`). `measure`, `falsify`, `verify`
(which calls `self-review` last) run inside a track; `derive` before moving viewer code; `walk` and `design-review` audit the page and `review` the documents and a surface diff with no page; `retro` runs weekly, grouping bookkeeping into proposals; every run, the session's own included, is a costed row in the round's fragment under `docs/audits/runs/` (`UX-1908`; `agent-runs.md` froze at round 236, `UX-2413`).

## Conventions

- **Every claim is a pasted measurement**, with the command and fixture
  that produced it. "roughly 5% noise" is not a number; this repository
  has already been wrong that way.
- **One task, one commit.** The task file carries Motivation, Required
  Fix, Out of Scope, Acceptance Test and Outcome — it is the whole
  record, and a later round reads it instead of the code.
- **A new guard is not done until a mutation reddens it.** See the
  `falsify` skill.
- Task status lives in the `**Status:**` line; `--index` derives the open
  table, `--move` writes the closed row (`UX-2413`); counts are derived.
- `docs/spec/specification.md` is ground truth — read line ranges,
  never the whole file, and edit only inside Part 32 (§3.12).

## Register

Terse. The *why* is one sentence; the history lives in the task file
and `git log`, never in a comment or docstring. Numbers, not narrative.
`tests/unit/test_the_register_is_terse.py` holds the first two rows.

| | |
|---|---|
| module docstring | ≤ 25 lines — the dev tools under `tools/` and the hooks; older ones only shrink — `tests/unit/test_the_register_is_terse.py` |
| Outcome section | ≤ 80 lines from `UX-497` on: the gap measured, the close measured, the mutation table, the deviation — `tests/unit/test_the_register_is_terse.py` |
| code comment | one line of why; rejected alternatives and rationale go in the task file — convention, unguarded: a comment's length is not its register (`UX-764`) |
| commit body | ≤ 8 lines; the task file is the record — `tests/unit/test_a_commit_body_is_eight_lines.py` |

## Architecture

```text
bga/            analysis, report, schemas · bga/viewer/  the page's modules
tools/          capture, the LD_PRELOAD hook, the spine, dev helpers
tests/unit/     one file per item, named for its claim
docs/backlog/scenarios/   one file per task; closed/ closed rows; open = --index (derived)
Fixing guide §6 is the full map. Don't re-derive it.
```

## Things Claude gets wrong

- **Runs a tier and pushes.** A tier is a *selector*: `make push-check` gates the push, CI on the pull request the merge; skipping the gate shipped a slack budget in round 66.
- **Builds an instrument that reads a proxy** for the thing it names —
  four shapes, fixing guide §5; the three questions are in `measure`.
- **Writes a guard whose setup another gate already excludes**, so it
  passes whatever the gate under test does. Mutate it; do not read it.
- **Writes the round's story into the docstring.** The register above.
