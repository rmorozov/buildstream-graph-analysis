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
