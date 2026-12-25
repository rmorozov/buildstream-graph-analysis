# UX-3703: a command asked for `--format json` that cannot answer leaves stdout empty

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the question test of 2026-12-25 (round 318) | **Serves:** a script or an agent that reads `--format json` | **Topic:** contracts | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** tests/unit/test_a_refusal_says_what_to_do.py

## Motivation

```text
$ bga analyze /nope --format json 2>/dev/null; echo "rc $?"
rc 1
```

The reason is a sentence on stderr. The one JSON refusal there is, `correlate`'s on a run without Plane 2, has no `schema` and is in no guide
(`UX-1900`, `UX-1792`).

## Decomposition

surfaces: `bga/refusal.py` (new), `bga/cli.py`, `bga/schemas.py`; the contract in `json-contracts.md`, `cli.md`, the specification's 32.5 and `architecture.md`
gap: each command writes its own sentence to stderr, and none a document
track: bounded

## Required Fix

With `--format json`, a non-zero exit with nothing on stdout prints one `refusal/v1` document: a code, stderr's reason, the exit code. One place does it
for every command, `tools/` included. Exit codes and stderr stay. `correlate`'s refusal is stamped with it.

## Out of Scope

Commands that print a document and exit non-zero; `-o`; a wrapped build's stdout (after `--`).

## Acceptance Test

Eight kinds of failure give a valid document whose reason is on stderr; a document is never followed by a second one; a closed reader or a full disk keeps the exit code. Skipping usage errors, or the tools, reddens it.

## Outcome (round 318, 2026-12-25)

**Premise:** held, for every command and for the tools behind `bga`.

```text
$ bga analyze /nope --format json 2>/dev/null
{ "schema": "refusal/v1", "refused": "general_error", "reason": "...", "exit_code": 1 }
```

`bga/refusal.py` wraps `cli.main`: with JSON asked for on stdout, a non-zero exit that printed nothing prints one document. Exit codes were compared
with the tree before the change, a closed reader and a full disk included.

**Mutations** (`test_a_refusal_says_what_to_do.py` and the contract guards): eleven on the first version, 1 to 8 failed each; seven after the
verifier: `doctor`'s verdict on a closed pipe 1, a taken descriptor 1, a full disk 2 and 1, a usage error's code 1, the "Plane 2:" line 1,
shortened flags 3, `-oFILE` 1.

**Deviation:** `bga view` read any JSON on a capture's stdout as its report, so a refusal reached the page as an empty one; `_capture` raises on it now. A
usage error is `general_error` whichever code it leaves with, because the tools exit 2 where the commands exit 1. A signal prints no document.
`refusal/v1` is outside the page's census of units (`CODES_ONLY`): its one number is a code. The selector's max goes 297 to 298 for the new guard.

**Codex and CI on PR 550**: with Python's default buffering, a refusal to a reader that had left exited 0. The container sets `PYTHONUNBUFFERED=1`, so
the check had passed here. The failed write is remembered now, and the cells run both ways, usage errors included (4 failed with the old code).

**Codex on PR 550, the joined head**: under JSON the watch kept a capture's signal-aware layer (`tools/stdio_sink.py`) out. `bga snapshot --list --format json`
with 600 snapshots, its stdout and stderr one pipe that nobody reads, hung on Ctrl-C; as text it exits 130 after 2.3 s. The layer now goes under the watch.

**The breaker on that fix** found the refusal after an interrupt written once the signals were given back: a second signal ended in a traceback, one Ctrl-C at
a full terminal hung, and one during a build waited 60.5 s. The guide says a signal gets no document, and now none is printed. It also found exit 120 for 2
on one full disk under both streams, and a document after the output of a build spelled without `--`. Its scripts give the text form's codes now.

**Its second pass** found three more: with stderr closed a good `analyze` exited 1 with nothing on stdout; a refusal with a full disk under stdout and no
reader of stderr exited 0; one on a pipe that nobody read waited, where main leaves at once. Now all pairs are measured against main `5ea9965a1`, text and JSON:
each stream open, closed, a full disk, a pipe nobody reads, a pipe without a reader, or both one file; buffered or not; seven commands (two that answer, three
that refuse, two stopped by Ctrl-C). In 376 of 406 cells the exit code and the wait are main's. In 24 JSON now leaves with
the command's own code where main hangs (6) or leaves with 0, 1 or 120 for the stream's fault (18), and in 4 with 2 for a full disk under stdout. In the last 2
stderr is a full disk and nobody reads stdout: main ends on stderr's error, JSON waits for the reader of its answer, as with a good stderr.

**Its third pass** found no High and five Medium in the hand-over the second one brought: a full socket hung, a slow reader got half a document after 2 s,
the document overtook what a caller had printed, went past a caller's own stream, and needed `fcntl`. That code is gone: the document is at most 4096
bytes, its reason cut, so a pipe or socket `poll` calls writable takes it at once, through Python's stream. The 406 cells read as above. A fourth pass
found six Lows: a Ctrl-C while it polls, and text a caller had not flushed, are fixed; what is left is in `docs/audits/round-318.md`, Breaker Lows.

**Codex on that fix**: `bga analyze --format json -- /nope` got no document, because every `--` was read as a build's. Only a command that runs a build is
left out now, and only the options before the `--` count.

**Python 3.14** printed no document at all: its argparse asks stdout's descriptor whether to colour, and a descriptor asked for counted as an answer. Pull
requests run 3.11 and 3.12, so CI had not said so; Codex's note on a 3.14 buffer led there. No command hands stdout's descriptor on, so that rule is gone. The
755 tests of the 11 files changed pass on 3.13 and 3.14 (14 failed on 3.14 before), and the 406 cells read the same on both.

| # | mutation | reddened |
|---|---|---|
| M1 | the layer stays out | `test_an_interrupt_ends_a_wait_for_a_reader_that_stopped`, 3 of 3 |
| M2 | `_quiet` does not look under the watch | the same, 1; `test_a_full_disk_is_named`, 2 |
| M3 | a document after a signal | `test_a_signal_gets_no_document`; M1's, 1 |
| M4 | the layer's watch keeps its own count | `test_a_capture_that_printed_its_answer_gets_no_second_document` |
| M5 | stderr's refused bytes kept | `test_one_full_disk_under_both_streams_leaves_the_code` |
| M6 | a build with no `--` not looked for; each clause of that, 4 | `test_a_build_spelled_without_a_dash_dash_keeps_its_stdout`, 5; 1 each |
| M7 | a closed stderr is not replaced; its error ends the refusal; a reader that left it not dropped, 3 | `TestEveryPairOfStreams`, 1 to 4 each |
| M8 | no look for room, or a 5 s one; 8192 bytes, or no ` ...`; written past the stream; no `poll` not caught, 6 | `test_it_waits_for_nobody_…`, `test_a_document_fits_one_write_of_a_pipe`, `test_where_poll_is_missing_it_is_written`, 1 to 19 each, or a hang |
| M9 | an interrupt during the document, or a stderr full for a moment, taken for a fault, 3 | the same, 1 each |
| M10 | a read of stored captures with a stray word taken for a build, 6 | M6's test, 1 to 5 each |
| M11 | every `--` a build's; the options after it counted; a bare `--`, or `-- prune`, misread, 4 | `test_when_stdout_is_a_json_document`, 1 to 4 each |
| M12 | no flush before the look for room; an interrupt during that look not caught, 2 | `test_what_a_caller_printed_before_it_takes_its_room`, `test_an_interrupt_during_the_document_…`, a hang each |
| M13 | a descriptor asked for counts as an answer | `test_a_look_at_the_descriptor_is_no_answer`; on 3.14 fourteen more |
