# UX-1728: `jobserver-protocol.md` says an escape is a make whose argv carries `-jN`, its last `-j` read as the wrapper reads it, and `UX-1632` reads a command-line `MAKEFLAGS=` or `+=` width too

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** architecture review 45, 2026-12-05 | **Serves:** a reader of a `pool-escape` row for a make whose width came in as `MAKEFLAGS=-j8` on its command line | **Topic:** docs | **Area:** unassigned | **Shape:** judgement | **Reading:** container

**Guard:** none — read again on `e9256cf33` and gone; no code changed here

## Motivation

A later row's change that the sentence under an earlier row does not restate. `UX-1632` taught the wrapper's scan
and `pool_escapes.jobs_word` (its port) to read a width a command-line `MAKEFLAGS` assignment carries when no option has
one; the escape paragraph says `-jN` in argv and names the clustered and `-C` cases only.

```text
$ sed -n 233,234p docs/design/jobserver-protocol.md | cut -c1-130
a foreign pool, or a make whose argv carries `-jN` (N > 1) or a bare `-j` (its children get no auth)
beside the root's auth, its last `-j` read as the `make` wrapper reads it (clustered `-kj4`, `-C -j8` a directory), or
$ grep -n "_ASSIGNED" tools/native_trace/pool_escapes.py | head -2
130:_ASSIGNED = re.compile(r"[ \t]*MAKEFLAGS[ \t]*(:::=|::=|:=|\+=|=)[ \t]*(.*)", re.S)
145:        hit = _ASSIGNED.fullmatch(word)
$ grep -c "MAKEFLAGS=\|command-line MAKEFLAGS\|command line" docs/design/jobserver-protocol.md
0
$ python3 -c "from tools.native_trace.pool_escapes import jobs_word as j; print(repr(j(['MAKEFLAGS=-j8'])), repr(j(['all'])))"
'8' ''
```

`make MAKEFLAGS=-j8` has no `-j` in its argv and is an escape by the code; the sentence reads as if it were not. `UX-1710`
and `UX-1711` (open) are about widths the wrapper cannot read, not this one.

## Decomposition

surfaces: `docs/design/jobserver-protocol.md:233-234`; `docs/guides/jobserver.md:178` is right as written (a Makefile's)
guards: none
gap: none — `jobs_word`'s docstring answers it; the page is the gap
track: judgement

## Required Fix

The sentence adds that, with no `-j` in an option, a command-line `MAKEFLAGS` assignment's width is read (`=`, `:=`, `::=`,
`:::=`, `+=`; not `?=` or `!=`), as the wrapper reads it, derived from `jobs_word`'s docstring.

## Out of Scope

`UX-1710`'s and `UX-1711`'s unreadable widths; `GNUMAKEFLAGS`.

## Acceptance Test

A guard reads `_ASSIGNED`'s operators and requires the paragraph to name each it reads and the two it does not.

## Outcome (round 325, 2026-12-26) — 🟢 Done

No longer happens on main. No code changed in this round, so no mutation.

Read again on `e9256cf33` (gone): ran pool_escapes.jobs_word; UX-1859 J5 made the classifier options-only, so the page's 'argv carries -jN' is right.

```text
jobs_word(['MAKEFLAGS=-j8']) -> ''
docstring: Options only: no assignment's text is read here (UX-1859, J5)
classifier: pool_escapes.py:243  found = jobs_word(program_argv(cmd, framing)[1:])
```

Control: the file at the row's filing commit 2e7bff831: jobs_word(['MAKEFLAGS=-j8']) -> '8'
