# UX-1939: `decompose` §5 and `fixing-guide.md:32` still launch an implementer on `opus` at 150 lines of code, the rule `UX-1906` replaced

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** architecture review 48, 2026-12-07 | **Serves:** a session choosing an implementer's model from the skill it was told to follow | **Topic:** docs | **Area:** unassigned | **Shape:** judgement | **Reading:** container

**Guard:** none — joined into UX-3764; the guard is that row's

## Motivation

`UX-1906` made the implementer's model a function of the Decision (`tools/dev_track_model.py`) and rewrote `CLAUDE.md:30`.
Two sentences under `UX-1039` were not moved with it.

```text
$ grep -n "150 lines" .claude/skills/decompose/SKILL.md docs/contributing/fixing-guide.md | cut -c1-120
.claude/skills/decompose/SKILL.md:30:whose Decision writes over 150 lines of code, launches with `model:
docs/contributing/fixing-guide.md:32:5. One task, one commit — per **track**. ... (on `opus` when architect-shaped from judgement or over 150 lines of code, `UX-1039`)
$ grep -n "^Size:" docs/backlog/scenarios/UX-1930-*.md; python3 tools/dev_track_model.py docs/backlog/scenarios/UX-1930-*.md | cut -c1-24
63:Size:      250
sonnet high
```

A 250-line Decision reads `opus` under both sentences and `sonnet high` from the tool `CLAUDE.md:30` names. `opus` is chosen only
for `hook.c`, `spine.c`, `token.c`, `shutdown.py` and `lifecycle.py` (`CONCURRENT`, `dev_track_model.py:20-26`), `haiku` at
`Size:` 20 or fewer.

## Decomposition

surfaces: `.claude/skills/decompose/SKILL.md` (§5, line 30), `docs/contributing/fixing-guide.md` (item 5, line 32)
guards: none
gap: a sentence under an earlier row that a later row's rule did not restate (review 31's shape)
track: judgement

## Required Fix

Both sentences point to `dev_track_model.py` and `CLAUDE.md:30`'s rule, with no line count of their own.

## Out of Scope

`.claude/agents/verifier.md:43` (an opus track's verifier) and the agents' own `model:` lines.

## Acceptance Test

`grep -rn "150 lines" .claude docs/contributing CLAUDE.md` is empty.

## Outcome (round 325, 2026-12-26) — 🟢 Done

Joined into [`UX-3764`](UX-3764-design-pages-and-round-history-say-what-is-no-longer-so.md), which carries the common cause (`UX-3751`). No code changed, so no mutation.

Read again on `e9256cf33` (stands-read): grep -rn '150 lines' .claude docs/contributing CLAUDE.md.

```text
.claude/skills/decompose/SKILL.md:31: whose Decision writes over 150 lines of code, launches with `model:
docs/contributing/fixing-guide.md:32: ... (on `opus` ... over 150 lines ...)
```
