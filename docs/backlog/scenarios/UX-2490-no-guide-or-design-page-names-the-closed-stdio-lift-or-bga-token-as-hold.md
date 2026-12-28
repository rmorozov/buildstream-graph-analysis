# UX-2490: no guide or design page names the closed-stdio lift or `bga-token as --hold`

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** architecture review 54, 2026-12-20 | **Serves:** an operator reading a make's pool on a build whose recipes run with stdout or stderr closed | **Topic:** docs | **Area:** tools/jobserver | **Shape:** judgement | **Reading:** container

**Guard:** none — joined into UX-3778; the guard is that row's

## Motivation

Round 233 (lane S) closed `UX-2063` and `UX-2290`..`UX-2296` by moving the pool off a closed stdio at make's own
`open()`, `pipe()` and `dup()` in `jsgate.c`, and by `stdio_hold` in `token.c` for an ungated make, reached as
`bga-token as NAME --hold`. The lane moved no document:

```text
$ git grep -c -i "stdio_hold\|--hold\|closed stdio\|UX-2063" -- docs/guides docs/design; echo rc=$?
rc=1
$ grep -n "Lift (UX-2063)\|stdio_hold\|--hold" tools/jobserver/client/jsgate.c tools/jobserver/client/token.c | wc -l
5
```

`jobserver.md`'s "A sub-make's own `-jN`" section and `jobserver-protocol.md`'s relay row describe the gate and
the `as` hand-off and say nothing of fds 0-2; `token.c`'s usage line prints `as NAME [--hold]`, which no page has.

## Decomposition

surfaces: `docs/guides/jobserver.md` (the sub-make section), `docs/design/jobserver-protocol.md` (the relay row)
guards: none; `test_docs_links_and_commands.py` reads the commands either names
gap: shipped behaviour with no sentence; the source is `jsgate.c`'s header and `token.c:903-905`, `:1311-1312`
track: judgement

## Required Fix

One sentence in each: a gated make that holds a closed stdio gets its pool above fd 2 at its own open, pipe or dup
(4.2-4.3 with fds 1+2 closed get fd 2 on `/dev/null`); an ungated make runs through `as --hold`, which fills all but
one closed stdio from `/dev/null` first. Cite `UX-2063`.

## Out of Scope

`UX-2390`..`UX-2392`, the cells lane S filed open; the wrapper contract's entry points (`UX-1595`).

## Acceptance Test

`git grep -c "UX-2063" -- docs/guides/jobserver.md docs/design/jobserver-protocol.md` reads 1 in each, and
`test_docs_links_and_commands.py` is green.

## Outcome (round 325, 2026-12-26) — 🟢 Done

Joined into [`UX-3778`](UX-3778-four-shipped-answers-and-switches-are-in-no-guide.md), which carries the common cause (`UX-3751`). No code changed, so no mutation.
