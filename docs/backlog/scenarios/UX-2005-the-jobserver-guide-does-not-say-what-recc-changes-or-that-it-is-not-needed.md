# UX-2005: the jobserver guide does not say what recc changes, or that it is not needed

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** Ruslan, "how will jobserver auto behave when recc is not available? are these things mentioned in docs?" (2026-12-07) | **Serves:** R4 | **Topic:** docs | **Area:** unassigned | **Shape:** mechanical | **Reading:** container

**Guard:** none — a guide section; `make lint` reads it

## Motivation

`grep -n -i recc docs/guides/jobserver.md` printed nothing on `85b2e036`. The recc facts are spread over `cli.md`'s
`recc-compiled-elsewhere` row and `--recc-metrics` flag, `real-project.md`'s remote-execution paragraph and the
`tools-native_trace` area page; none says the jobserver works without recc, or which recc paths hold a token.

## Required Fix

A section in `jobserver.md`: no recc is the plain case; a hit, a local and a remote recc compile each against the token;
the remote pool as `recc-compiled-elsewhere`; `--recc-metrics` off by default.

## Out of Scope

recc's own rows and the remote pool's pricing.

## Acceptance Test

`jobserver.md` names recc, `recc-compiled-elsewhere` and `--recc-metrics`; `make lint` clean.

## Outcome (2026-12-07)

**Gap measured.** `grep -c -i recc docs/guides/jobserver.md` -> `0` on `85b2e036`.

**Close measured.** `## With recc, and without it` in `jobserver.md`, before "Where the pool's own numbers are": the
plain case, a four-row table (none, hit, local, remote) against the token, `recc-compiled-elsewhere` (`UX-1813`) and
`--recc-metrics` (`UX-1808`, default `off`). `grep -c -i recc docs/guides/jobserver.md` -> `10`.

Mutation: none - a guide section; no guard is written for it.
