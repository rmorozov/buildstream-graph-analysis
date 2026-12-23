# UX-2929: a copied finding leaves out its next step and prints payload keys

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the `bga view` design review, round 266, 2026-12-23 (`/mnt/project-files/view-ui-review/round-266/`) | **Serves:** R1, R4 | **Topic:** analysis | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

"Copy finding" on N's first finding puts this on the clipboard: the title, `category resource_wait_us`, `category_us 4.8
min`, `share 87.2%`, the run id and the capture time. The card's Next sentence and command are missing. The keys are the
producer's words (§4g). A copied finding is what reaches an issue or a chat.

F, L, D: freedesktop-sdk captures 50603910266, 47211049173, 46757126385; S: `bga gen-synthetic --store --seed 1 --layers 40
--width 60 --workload binaries`; N: the 300-element project, 4 builders x 4 jobs on 4 cores. Page code: PR 470 at `8eaa1ca87`.

## Decomposition

surfaces: `copy_text` in `bga/findings.py`
inputs: a finding with a command, with a sentence only, with neither
journey: hand a finding to its element's owner
gap: the step arrived after the copy text (`UX-1249`, `UX-1256`) and never joined it

## Required Fix

The copied text holds what the card shows: title, detail, Next with its command, and the evidence under its reader
names.

## Out of Scope

A Markdown or issue-tracker format.

## Acceptance Test

For each finding with a step the copied text holds the step and its command, and no line holds an underscore key;
dropping the step reddens it.
