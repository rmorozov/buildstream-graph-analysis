# Codex reviews in the agent workflow

Codex reviews the **round PR** once, after the `integrator` merged the
tracks and the `walker` read the page, as an independent reviewer from
another vendor. It does not replace the push gate, CI, the Claude
`verifier`s that read each track, or the owner's approval (`UX-1369`).

## When

1. **At ready, asked.** In the step that marks the round PR ready, the
   session runs `python3 tools/dev_codex_status.py <pr> --ask`, which
   posts `@codex review` unless a request already follows the head
   commit, and sets itself a check 20 minutes out. Codex never reviewed
   on ready by itself here: #339 waited 36 minutes and #340 31; asked,
   #340 answered in 14 s, and no PR from #341 to #362 was asked (`UX-1490`).
2. **Again only when code moves.** A commit after the reviewed sha that
   touches code (not `docs/`, not a derived register, not a catch-up or
   adopt) asks for one more review. `python3 tools/dev_codex_status.py <pr>`
   says which.
3. **No security review.** Codex's security review never started for the
   owner (#338), so it is not requested (`UX-1388`); the code review's
   Security pass reads [the threat model](../design/threat-model.md).
4. **Not at all** on dependabot PRs, and on retro or memo PRs with no code.

## Findings

Each Codex finding is answered like a `verifier` hold: fixed with a
regression guard, or declined with evidence, in the owning task file,
and a reply in the finding's thread links that answer. A fix in systems
code names, in its commit body, the invariant it restores (`Restores:
vault + proxies + held = pool`) and what that costs elsewhere, and the
`breaker` reads it against that invariant (`UX-1907`): round 202's three
drain fixes each answered their finding and booked a give-back as surplus. The `closer`
pastes `dev_codex_status.py`'s output into the round document. Exit 0 is
the hand-off to the owner; exit 1 names each open finding or unreviewed
code change.

## The merge waits

`.claude/hooks/codex-before-merge.sh` refuses a session's merge call
(`pulls/<n>/merge` or `ccr/auto_merge` with PUT, or `gh pr merge <n>`) while
`dev_codex_status.py <n>` exits non-zero. Dependabot PRs and PRs with
no code pass, since the tool wants no review of them. A `gh pr merge`
naming a branch or no PR is refused until it names the number. The hook
fails closed: `gh ... pr merge` anywhere in a command counts, and so does
one in a quoted word where a shell or `eval` runs, unless the command
only prints or records its words (`echo`, `printf`, `grep`, `git commit`) and
no shell, `eval` or `xargs` runs beside it. A
variable or an alias holding `gh`, the GraphQL mutation, the GitHub UI,
the merge queue and a bot are not seen.

## When the service does not answer

A review that never starts is recorded as blocked in the round document
and the PR proceeds on CI and the verifiers; a missing external review
does not freeze the queue: `BGA_CODEX_BLOCKED=<the round document>`
in the merge command lets that one merge through. On #338 the summary comment's `codex-review-state:v1` marker still read
`running` after the code review was submitted, so completion is read
from the bot's review, its +1 reaction or its `codex-review-receipt:v1`
comment's reviewed commit (`UX-1746`), never from the marker.

## Grounding

Codex starts at [AGENTS.md](../../AGENTS.md), then [REVIEW.md](../../REVIEW.md),
whose Security pass reads [the threat model](../design/threat-model.md).
The PR names its task files, which carry the Required Fix and Acceptance
Test a reviewer checks the code against. Invocation:
[code review rules](https://developers.openai.com/blog/custom-code-review-rules-for-codex).
