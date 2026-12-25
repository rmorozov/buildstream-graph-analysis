# UX-3703: a command asked for `--format json` that cannot answer leaves stdout empty

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the question test of 2026-12-25 (round 318) | **Serves:** a script or an agent that reads `--format json` | **Topic:** contracts | **Area:** bga | **Shape:** judgement | **Reading:** container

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
