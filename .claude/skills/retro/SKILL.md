---
name: retro
description: The weekly retro - reads a window's bookkeeping ledger, run ledger and CI history, groups repeated findings by the command that shows them, and proposes the top classes as optimization rows for the architect. Use when a week has passed since the last retro, never mid-round.
---

# retro

`docs/contributing/rules.md`'s row ("A drift you notice is a line,
anything else a row") and `docs/contributing/fixing-guide.md`'s own
rule (§2.5, "A bookkeeping finding is a line, not a row") produce a
steady trickle of one-line bookkeeping findings (`UX-998`). Left
alone, the same class of finding recurs indefinitely; this is the
step that turns a repeated class into a proposal to remove it, rather
than reading it again next week.

## Run it

```bash
python3 tools/dev_retro.py
python3 tools/dev_retro.py --since 2026-09-01
```

Reads only what was **added** since the window started - the
bookkeeping ledger, `docs/audits/agent-runs.md`'s friction cell, and
the `Class:`/`Guard:` fields of every task file that closed in the
window - and prints classes by count, the unclassed share, and
bookkeeping lines per ISO week: the one metric this is judged on,
which should fall. `--since` defaults to the newest
`docs/audits/retro-*.md` date, so a week nobody ran it is not silently
absorbed into the next window.

## Read what waits

```bash
python3 tools/dev_lows.py
python3 tools/dev_lows.py --group <part> <effect>
```

One screen: breakers' Low lines, open ledger lines and Low rows, grouped by
part of the tool and effect on the user, largest first (`UX-3751`). Read this,
not the round documents. A group seen twice, or whose findings share a cause,
is proposed as one row that carries it (`**Lows:** `part` · effect` in its
header): Medium at least, High where an ordinary build can meet it and it
stops, hangs or gives a wrong answer. A line ends as fixed or as dropped with
a reason (`--end KEY --as "..." --round N`), never by age.

## Price the guards

```bash
python3 tools/dev_guard_prices.py --n 10
```

N = 10 rounds lives here. Joins `tests/ci_reference.json` seconds to the
`**Guard:**` map and each file's last catch (`--catches <json>`; none is
recorded yet, so a named file reads "unrecorded" and is never proposed for
the scheduled lane: no evidence is not quiet).
Propose in the report: "scheduled lane" for a quiet file, "needs owner"
for an unnamed one, and confirm an `inferred r149` owner before it
justifies a move. The retro proposes; the architect shapes; nothing moves
without a row, and nothing is deleted.

## Add what the tool cannot read

If `gh` answers, add the failed run count for the window it did not
already have a bookkeeping line for:

```bash
gh run list --branch main --status failure --limit 20
```

A run already filed as a bookkeeping line or a run ledger row is not
counted twice - it is the same finding the tool already read.

## Write the report and open the PR

Write `docs/audits/retro-<date>.md`: the class-count table `dev_retro.py`
printed, the command that produced it, and up to three proposals for
the top classes, each marked `optimization` (`UX-994`'s cap does not
apply to them). Add its `docs/audits/README.md` table row -
`test_every_named_audit_document_has_a_readme_table_row` reddens
without one. Then:

```bash
git add docs/audits/retro-<date>.md docs/audits/README.md
git commit -m "retro: <date>"
gh pr create --title "retro: <date>" --body "the table and the command"
```

**It proposes; it does not build.** Implementing a proposal is a
row of its own, worked the normal way - the `retro` skill's job ends
at the PR, the same boundary `UX-999`'s Out of Scope draws.

**Every proposal gets a yes or a no.** The next round's close puts each
open proposal on the owner's one decisions card; a proposal left
unanswered across two retros is dropped, and the report says so
(`UX-1372`).

## What this is not

Not a task filer: an unattended id would race a live session's own
filing. Not a second keyword sweep: eight hand-picked themes left 276
of 350 friction rows unclassed, which is why the class key is a
command token read off the text rather than a guessed theme. See
`docs/contributing/fixing-guide.md` for the process rules this
automates the bookkeeping of.
