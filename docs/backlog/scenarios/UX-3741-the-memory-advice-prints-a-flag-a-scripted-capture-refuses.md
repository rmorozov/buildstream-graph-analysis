# UX-3741: the memory advice prints a flag that a capture of a script refuses

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 290's breaker, one line in its document; the triage of proposals never filed, 2026-12-26 (Ruslan's choice; round 324) | **Serves:** R1, R5 | **Topic:** analysis | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_capture_says_what_memory_a_slot_needs.py`

## Motivation

`_slot_memory_finding` (`bga/findings.py`) always advises `Pass --bst-patch jobserver --jobserver N --jobserver-slot-memory G to bga capture run.` Where the command
after `--` is a script and not `bst`, `bst_patch_refusal` refuses that flag and nothing is captured (`415f9cee5`, the function called with `./w.sh`):

```text
bga: --bst-patch: needs `bst` itself after --, not a wrapper command (/tmp/w.sh is a shell script (#!/bin/sh)); name the venv's bin/bst after --; nothing was captured
```

The reader who follows the advice on a scripted build gets an error. The two functions were read and called; no real build was run.

## Decomposition

surfaces: `bga/findings.py` `_slot_memory_finding`; what the run context records of the captured command
inputs: a capture of `bst`; of a script; an older capture that does not say
track: judgement: other flags for a script, or the condition in the sentence

## Required Fix

The advice fits the command the capture ran: flags that command accepts, or the sentence says that they need `bst` itself after `--`.

## Out of Scope

Making `--bst-patch` work under a script: the patch needs to start `bst` itself.

## Acceptance Test

On a capture of a script the finding prints no flag that `bst_patch_refusal` refuses; on a capture of `bst` it prints today's.

## Outcome (round 333, 2026-12-26) — 🟢 Done

**Premise:** held. The step printed `--bst-patch jobserver` with no condition, and `bst_patch_refusal` refuses it where a script follows `--`.

```text
before   Pass --bst-patch jobserver --jobserver 24 --jobserver-slot-memory 3.5 to bga capture run.
after    Pass --bst-patch jobserver --jobserver 24 --jobserver-slot-memory 3.5 to bga capture run, with `bst` itself after `--`: it refuses them before a script.
```

Mutation verified red and reverted (1): the old sentence, 2 failed.

### Deviation from the Required Fix

The second of its two ways, one sentence for every capture. No artifact records whether the captured command was a script, and a new field for one sentence would leave
older captures with the wrong advice. So the Acceptance Test's first clause does not hold as written: a capture of a script still prints the flags, with the sentence that says when
they are refused, and a capture of `bst` prints that sentence too.
