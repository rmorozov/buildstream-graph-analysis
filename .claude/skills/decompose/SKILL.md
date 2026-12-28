---
name: decompose
description: Turn a filing, or a round of filings, into a work order before any code is written - the surfaces each item touches, the input classes its guards must cover, which items can run in parallel, and which share one gate. Use before implementing any UX-* item wider than one module, and use when planning a round of several items.
---

# decompose

A task file says *what* and *why*. This says how it splits: into
surfaces, into input classes, into tracks. Fifteen lines, derived by
the commands below, pasted under a `## Decomposition` heading in the
task file (one item) or the round document (a batch). The rule it
serves is [fixing guide](../../../docs/contributing/fixing-guide.md) §2
(stay inside scope) and §3 (every claim measured); this is the step that finds the scope before it is crossed.

## 0. Shape — which model runs it, derived

```bash
python3 tools/dev_close_task.py --shape UX-NNN        # one id; no id: every open row
python3 tools/dev_close_task.py --shape --write       # put the word in the header
python3 tools/dev_close_task.py --open UX-a UX-b      # exit 1: a Low outranked by its area's open High (UX-2414)
```

Three readings of the file's own text, never typed (`UX-706`): the
Required Fix names a file; the Acceptance Test names a guard and a
mutation; either names a contract or process surface. **mechanical**
(all three the right way) and **bounded** (a file, no named guard) are
tracks for the `implementer` on `sonnet`; **judgement** (no file, or a
contract or process surface) goes to the `architect` first (`UX-993`):
its `## Decision` names the file, the guard and the mutation, so the
re-derived shape is bounded. A track the architect shaped from judgement, or
whose Decision writes over 150 lines of code, launches with `model:
opus` (`UX-1039`). Unshaped, it is the session's own work. Measured on
the open backlog the day it landed: 8 bounded, 35 judgement, 0
mechanical — a filing that wants to be a track names its surface in
the Required Fix and its guard in the Acceptance Test.

## 1. Surfaces — what the change will touch, derived

```bash
git diff --name-only | python3 tools/dev_impact.py -   # the impact set (UX-687)
git diff --stat                               # after a five-minute sketch of the change
make test-touching ARGS=--why                 # which guards name those modules
python3 tools/dev_js_deps.py --graph bga/viewer   # only for a viewer change
bga analyze --schema | head -40               # only when a published key moves
```

Write one row per surface: `module | contract (key added / renamed) |
document it makes wrong (§3.10) | guard family that reads it`. A
renamed key is a version bump (§3.7); a document row with no fix in
this item is a `§3.11` filing, decided now rather than found at commit.

## 2. Partition — the input classes the guards must cover

This is test analysis, not test writing: name the classes first, then
one guard per class, then the boundary between classes. The dimensions
this repository's defects have actually fallen on:

| dimension | classes | boundary that bit |
|---|---|---|
| population | 0 · 1 · many (the capacity sweep's size) | `UX-388` (0), `UX-365` (1), `UX-367` (many) |
| contract version | legacy, read-only · current | `UX-384` |
| capture mode | cold · incremental | `UX-431` — several defects appear only warm |
| Plane 2 | absent · hook only · spine on | `UX-406` — every process twice with the spine |
| reader | DOM shim · real Chrome · the export | `UX-359` — the shim measured a page 14 % shorter |
| host | this machine · CI only (verify §7) | `UX-418` — no local instrument exists |

A class with no guard is written down as a gap and filed, not left as
a comment. A guard that covers two classes at once has not covered
either (falsify skill: one mutation, one claim).

## 3. Tracks — what can run in parallel

Two items are one track when their surface rows overlap; otherwise
they are parallel. Three files are shared by *every* item and are the
merge hotspots, so a track never touches them — the orchestrating
session does, once, at the end. The count is the block's own rows,
and `test_the_process_documents_derive_their_figures.py` reads it:

```text
docs/backlog/scenarios/closed.md    the closed row (its own closed/UX-NNNN.md)
tests/tiers.py                      a new file's tier
tests/ci_reference.json             a new file's CI seconds
```

Two of those four have stopped being merge hotspots. `UX-501`/`UX-996`:
the index's counts sentence and topic table are **derived** and never
committed - `dev_close_task --move` does not write them, and neither
does anything else. Where a reader needs them:

```bash
python tools/dev_close_task.py --counts
```

— never a hand-resolved count. `UX-503`: a new test file's row in
`tests/ci_reference.json` is adopted by the default branch's own run,
so no track writes it either. What is left to merge is the rows, and a
row conflict is "keep both".

A parallel track runs in its own worktree (the Agent tool's worktree
isolation, or `git worktree add`), commits on its own branch, and
reports the surfaces it actually touched against the ones it declared.
Next in the sequence: a `verifier` reads the track. The rule is `fixing-guide.md` §3, not this line (`UX-761`).

The worktrees are isolated; the **scratchpad is not** — it is keyed by
the project, one directory for every track at once. `UX-615`: round
84's track had its `mutate.py` overwritten by another track
mid-session. So the brief tells the track to write under
`$(basename "$PWD")` inside it, which is the one name no two tracks
share.

**The brief names the base, because the worktree does not start where
you are.** `UX-510`: round 75's three tracks were all created at
`8585e7d`, nine commits behind the orchestrator, and two of them were
told to read files that did not exist in their copy. Round 76's single
track reproduced it at a different distance — seven commits — so it is
the shape and not one round's accident. Put the sha in the brief and the
track checks it with `git log --oneline -1` before reading anything.

`UX-614`: three of round 84's *seven* tracks opened on the default
branch instead of the round's, and every file their briefs cited was
missing. So derive the sha at launch — `git rev-parse HEAD`, not one
remembered from the round document — and make the brief's **first**
instruction the check and its remedy rather than a request to report:

```text
Expected base: <sha> "<subject>". If `git log --oneline -1` disagrees,
`git merge --ff-only <sha>` and say so in your first sentence.
```

`UX-626`: round 85's brief named base `2a7d1b8`, which is not an object
in this repository at all — the merge it described is `2724972`. The id
was **written from memory rather than read**, and the paragraph above
already said to derive it. So the instruction is not repeated louder:
resolve the string you are about to paste, before the brief goes out.

```bash
git rev-parse --verify <the base you are about to write>^{commit}
```

Non-zero and the brief does not go out. `^{commit}` rather than
`cat-file -t`, which answers `tree` with exit 0 for an id that is a
valid object and not a base. Nothing in this repository runs at
brief-writing time — no hook fires on launching a track — so this
command is the whole pre-launch check, and the track's own
`git log --oneline -1` is the net one launch later.

`UX-623`: the brief may name the round's **branch** instead, and that
is the better half of the choice. A linked worktree has no `refs/` of
its own — `refs/heads` and `refs/remotes` are the shared checkout's —
so every branch you have resolves in the track's copy whether or not
it is pushed. Measured on `round-83-registry-decisions`, a branch with
no `origin/` counterpart, resolving from a worktree. Nothing is pushed
and no id is copied for the track's benefit.

**What the merge costs, measured once.** Round 75, three tracks over
nine commits: **three cherry-picks, one conflicted** — in
`tools/dev_close_task.py` and `tests/unit/test_the_loop_stays_fast.py`,
both edited inside those nine commits — resolved additively by keeping
both sides. That is 1.33 commits per task against 1.0 serial. It is not
the only reading on file and not the worst: round 76 recorded 1.43
(`docs/audits/round-76.md:135`) and round 80 **1.83** — 44 commits over
24 items, 1.46 excluding the 9 merges (`docs/audits/round-80.md:23`).
Read the widest of the three when pricing a batch.

## 4. The gate — what runs once for the batch

Per item, the inner loop: `python3 tools/dev_touching.py --base <sha> --list`, then pytest on it, then every new guard
mutated red (falsify skill). Per batch: one PR opened *first* (verify
§7 — a branch with no PR collects no CI), one merge, `make push-check`
here. CI on the pull request is the gate before merge (`UX-948`,
Ruslan's decision in round 138) — the primary Python alone; push to
main still runs all four (`UX-995`) — so no item or batch runs the
whole suite locally; nothing merges red.

## 5. The batch — what the orchestrator pays

Round 80: six tracks, 24 items, six suite runs, 1.83 commits per item.
The orchestrator's cost is not what it reads; it is the live context
**at each rebuild** — a wake after idle or a compaction re-enters the
whole context as fresh tokens. Measured on this session from round 46
on, at round 94 (2026-09-05): 11 rebuilds were 3.76M of 5.16M tokens
(73 %); every read, write and test together under a fifth. So the
orchestrator reads reports, never diffs or logs — the `verifier` reads
the diff, the track pastes its Outcome parts, the `triager` reads a red
log (`make push-check`, a CI job's tail, a pull request's CI event) and
returns its table (`UX-1352`) — and a tool result over a screen goes to
a file and is read by its head. A batch is as many
tracks as the merge can price (1.46-1.83 commits per item), not as
many as the context can hold.

While tracks run, the orchestrator edits nothing and commits nothing:
a declined permission interrupts the turn, and an interrupt kills every
track with it — three tracks at 16:01 on 2026-09-05, two minutes in.
Reads and reports only, until the last report is in.

Verifiers on one machine: at most **four** at once. Round 109 ran nine
retrospective verifiers on four cores — load 57 to 528, 275 Chrome
processes — and six of the nine could not finish a touching sweep;
the brief, not the machine, was the defect (`UX-793`), and the cap is
the reading until a smaller one is measured.

The Agent tool's worktree starts at the tip `origin/main` had when the
session began, not at the branch's head: five tracks launched at
`47cfe060` on 2026-09-08 opened at `0dc755f4`, eight commits behind,
and one stopped because the task file it was briefed on did not exist
there. The brief names the head commit and the track's first command
is `git merge --ff-only <head>`.

## What goes in the file

```text
## Decomposition
surfaces: bga/correlate.py (key added, no bump) · bga/viewer/structured.js · docs/guides/cli.md (§3.10)
guards:   test_the_join_is_a_view.py (population 0/1/many) · test_the_report_you_can_attach.py (many)
gap:      spine-on class has no guard — filed UX-NNN
track:    parallel with UX-MMM (disjoint surfaces); serial after UX-KKK (both touch structured.js)
gate:     batch PR #NNN
```

Five lines, every one derived above. Longer means the split has not
been found yet. Measured in round 94: no task file carried this block
(`grep -rl '^## Decomposition' docs/backlog/scenarios` → 0); the
shape line of §0 is what every filing carries, and the block is for a
track wider than one module.
