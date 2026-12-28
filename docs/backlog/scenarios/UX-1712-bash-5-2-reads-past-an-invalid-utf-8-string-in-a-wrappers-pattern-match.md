# UX-1712: bash 5.2 reads past an invalid UTF-8 string in a wrapper's pattern match

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** UX-1630's differential run, round 198 | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — joined into UX-3765; the guard is that row's

## Motivation

Under bash 5.2.21 in a UTF-8 locale, `${x%%pattern*}` on a string holding an invalid UTF-8 byte returns heap bytes
that are not in the string; in the C locale it returns the right prefix. The wrappers (`_common.sh`) run such
matches on the environment (`bga_json` on `BST_TRACE_ELEMENT`) and on @file lines, so the ledger row or a token can
carry memory that is not the input.

```text
bash -c 'x=$1; y=${x%%\\*}; printf %s "$y"' z $'\xc3\\\r', five runs each
LC_ALL=C.UTF-8   b'\x91\x8fuW\x05'  b'\t\xe5\xc4c\x05'  ... five different    LC_ALL=C   b'\xc3' five times
```

## Decomposition

surfaces: every `${x%%...}` and `${x#...}` in `tools/jobserver/client/wrappers/_common.sh` under bash
guards: none yet
gap: no test feeds a wrapper invalid UTF-8 under a UTF-8 locale
track: judgement — the wrapper's own scans under `LC_ALL=C`, restored before it execs the tool

## Required Fix

A wrapper's scans read bytes, whatever the locale, and the tool it execs keeps the locale it was given.

## Out of Scope

dash, which reads bytes.

## Acceptance Test

`bga_json` and `bga_rsp` on `\xc3\\\r` under bash with `LC_ALL=C.UTF-8`, ten runs: one output, the C locale's.
Mutation: the `LC_ALL=C` dropped (red).

## Note (round 203, 2026-12-06) - reopened

Closed on PR #392 by the wrapper rewrite and reopened with it: the steward's breaker pass 4 on `03327d6b` found two
High regressions in that rewrite (an unread `MAKEFLAGS+=` keeps its literal -j; a dropped literal -j adds make's
first-word `-` before expansion), so `_common.sh` went back to main `b05a49b2` and the rewrite moved to `UX-1851`.
This row's Outcome as measured is in `git show 03327d6b:docs/backlog/scenarios/UX-1712-bash-5-2-reads-past-an-invalid-utf-8-string-in-a-wrappers-pattern-match.md`. The classifier half stayed
(`jobs_word`, `tests/unit/test_the_classifier_reads_the_width_make_uses.py`).

## Outcome (round 325, 2026-12-26) — 🟢 Done

Joined into [`UX-3765`](UX-3765-the-wrappers-read-text-in-shell-where-bytes-are-lost-and-time-grows-with-the-square.md), which carries the common cause (`UX-3751`). No code changed, so no mutation.

Read again on `e9256cf33` (stands): bga_json on bytes c3 5c 0d, bash, LC_ALL=C.UTF-8, ten runs; same under LC_ALL=C for comparison.

```text
C.UTF-8: ten runs, ten different outputs (b'X\xc9Mq\xafU', b'?p\xfd*\xddU', ...)
C: b'\xc3\\\\?' x10
```
