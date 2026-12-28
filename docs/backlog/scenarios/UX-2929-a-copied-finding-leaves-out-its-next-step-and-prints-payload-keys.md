# UX-2929: a copied finding leaves out its next step and prints payload keys

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the `bga view` design review, round 266, 2026-12-23 (`/mnt/project-files/view-ui-review/round-266/`) | **Serves:** R1, R4 | **Topic:** analysis | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_the_advice_follows_the_diagnosis.py`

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

## Outcome (round 267, 2026-12-23)

`$N` is the round 266 review's 300-element run at 4 builders x 4 jobs on 4 cores, 330 s; before is `8eaa1ca87`, after is this commit.

```text
$ bga analyze $N --format json | jq -r '.findings[0].copy_text'
before  category resource_wait_us / category_us 4.8 min / share 87.2%, no Next
after   Category Waiting on resources / Time waiting 4.8 min / Share 87.2%
          Next: do NOT raise capacity ... / bga correlate @20261223T100500Z
```

`schemas.evidence_label` names a key as the page's `title()` does, and a guard holds the two equal over every declared key.

`python -m pytest -q tests/unit/test_the_advice_follows_the_diagnosis.py` prints `15 passed`; under each mutation:

| mutation | first red |
|---|---|
| no step in the text | `test_a_copied_finding_holds_the_cards_step_and_no_key` |
| the raw key as the label | `test_a_copied_finding_holds_the_cards_step_and_no_key` |
| one Python label renamed | `test_a_copied_key_is_named_as_the_card_names_it` |
