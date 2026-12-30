# UX-4441: a record that runs on into a cut command is lost and not counted

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** `UX-3748`'s generated logs, round 359, 2026-12-30; a residual of `UX-2632` | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Lows:** `tracer` · lost-data

**Guard:** none — open, no guard named yet

## Motivation

A START cut where a word of its `cmd=` may start (after a space, a quote or a backslash) reads together with the next record as one command. The second process is gone, the first has a wrong command, and `unreadable` is 0:

```text
START pid=2 .. cmd=cc START pid=8 .. cmd=y    one START, pid 2, "cc START pid=8 .. cmd=y"    unreadable 0
START pid=2 .. cmd=a\START pid=8 .. cmd=y     the same
```

`UX-2632` took this on (4 of 104 cut points of one record) and withholds the unused-dependency verdicts beside it. The report's own count of what it could not read says nothing.

Two of its cases can be told apart. The hook writes a backslash only as `\xNN`, so `\START` in a framed command is always a cut. A character cut in half before the head is dropped as the log is opened (`errors="ignore"`), so the space before it reads as the last character.

A third shape hides behind a quoted head: in `cc END pid=7 .. element=x.bEND pid=8 ..` the search takes `x.bEND` for the quoted head's element and does not see the second.

A fourth: two cuts of up to six bytes in a row that end the log (`O`, then `S`) match no record's start, so a block lost there is not said.

Medium by the group's rule, not by its own harm: `tracer` · lost-data is seen a second time here, and its line of round 327 (an element that left no record is not named) waits with this row.

## Decomposition

surfaces: `_spliced_at` and `_WORD_STARTS` in `tools/bst_native_build_tracer.py`, and its callers' counts
inputs: a cut after a space, a quote, a backslash, half a character; a command that does quote a record; framed and unframed
track: judgement: whether a line that may be two records is counted as unreadable, or as a doubt of its own

## Required Fix

No record is lost unsaid: a line that may hold a second record is split where that is certain, else the report counts it.

## Out of Scope

Making the hook's records self-delimiting.

## Acceptance Test

`_reads_as_argv` taken out of `tests/unit/test_the_trace_reader_holds_its_properties.py`, or left for the counted doubt alone. `test_a_command_that_names_a_record_is_that_command` still passes. Mutation: the count removed.
