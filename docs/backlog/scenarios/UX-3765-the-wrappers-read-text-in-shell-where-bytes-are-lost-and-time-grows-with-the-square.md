# UX-3765: the wrappers read text in shell, where bytes are lost and time grows with the square

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 325, joining Lows of one cause by the owner's rule of 2026-12-26 (`UX-3751`) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Lows:** `make-client` · slow

**Guard:** none — open, no guard named yet

## Motivation

`_common.sh` escapes JSON and splits command lines with shell pattern matches. dash and bash make that quadratic, and bash loses bytes under some locales. The inputs below are contrived; no real build was seen to meet them. `UX-2042` deletes the value reader that `UX-1840` is about.

The lines that wait with it: `dev_lows.py --group make-client slow`.

## Joined

Closed into this row in round 325; each file keeps its case and its reading.

- [`UX-1712`](UX-1712-bash-5-2-reads-past-an-invalid-utf-8-string-in-a-wrappers-pattern-match.md) bash 5.2 reads past an invalid UTF-8 string in a wrapper's pattern match. *Seen again: bash pattern match reads past invalid UTF-8; no byte locale.*
- [`UX-1713`](UX-1713-dash-reads-a-response-file-of-tens-of-thousands-of-words-in-quadratic-time.md) dash reads a response file of tens of thousands of words in quadratic time. *Seen again: dash keeps one shell variable per response-file word.*
- [`UX-1714`](UX-1714-bga-json-is-quadratic-in-the-count-of-tabs-newlines-and-five-other-controls.md) bga_json is quadratic in the count of tabs, newlines and five other controls. *Seen again: bga_json copies the rest once per tab or control byte.*
- [`UX-1840`](UX-1840-a-wrappers-strip-of-leading-blanks-before-a-makeflags-name-is-quadratic-in-dash.md) a wrapper's strip of leading blanks before a MAKEFLAGS name is quadratic in dash. *Seen again: quoted-literal prefix strip is quadratic in dash (value reader, bga_make_mf).*
- [`UX-1842`](UX-1842-bga-json-in-bash-drops-a-001-or-177-under-a-callers-ifs-or-a-later-locale.md) bga_json in bash drops a \001 or \177 under a caller's IFS or a later locale. *Seen again: bash loses bytes under a caller's IFS or later locale.*

## Decomposition

surfaces: `bga_json`, `bga_rsp` in `tools/jobserver/client/wrappers/_common.sh`; `token.c`, which could do both
inputs: each joined row's case and each line of the group
track: judgement: one cause, so one design first; a case that turns out to have another cause leaves the row

## Required Fix

The escaping and the splitting leave the shell for `bga-token`, or keep the shell and read bytes in linear time.

## Out of Scope

A case that only a contrived program meets: it ends as dropped with that reason (`dev_lows.py --end`).

## Acceptance Test

`bga_json` and `bga_rsp` on the joined rows' inputs: four times the length costs under 8 times the CPU, and dash, bash and every locale write the same bytes. Mutation: the shell's own loop restored.
