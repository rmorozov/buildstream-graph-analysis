# UX-2230: a jobserver capture's plane2.json is refused by the export policy

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** implementer on UX-2223, breaker attack 2, 2026-12-18 | **Serves:** R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_jobserver_capture_exports_anonymized.py`, `tests/unit/test_every_exported_value_path_declares_what_it_discloses.py`

## Motivation

`plane2/v3` (which `plane2/v4` reuses) names no `jobserver*` key, so every capture run with a jobserver has a
`plane2.json` that `disclosure.gaps` refuses and `bga bundle` raises on. Measured, `report_block` over a ledger of
one acquire and one release, plus `jobserver_seed_bound`, `project_max_jobs`, `bst_patch`, `bst_patch_version`:
`gaps("plane2.json", "plane2/v3", [report])` returns 20 gaps, one per top-level key: the 16 `report_block` keys
(`jobserver`, `jobserver_seed`, `jobserver_auth`, `jobserver_pool`, `jobserver_admission_pool`, `jobserver_decisions`,
`jobserver_holds`, `jobserver_waits`, `jobserver_shares`, `jobserver_tokens_by_element`, ...) and the four beside them.
Most are nested maps and series, so this is the policy of a whole block, not three scalars.

`bga/disclosure.py` sets `POLICIES["plane2/v4"] = POLICIES["plane2/v3"]`, the same object: a fix to one changes both.

## Decomposition

surfaces: `bga/disclosure.py`'s `plane2/v4` policy
input classes: a jobserver report from `report_block` over a real ledger, with and without `--bst-patch`
journey: `capture` -> `bundle`
guards: `gaps` over that report is `[]`; the bundle of a jobserver capture is written

## Required Fix

`plane2/v4`'s policy names every key `report_block` and the tracer write, each with a class, and the bundle of a
jobserver capture is written, not refused.

## Out of Scope

`run-context/v9`, whose `jobserver.*` and `jobserver.bst_patch*` paths `UX-2223` names.

## Acceptance Test

`gaps("plane2.json", "plane2/v4", [report])` over a real jobserver report is `[]`, and `bga bundle` of a jobserver
capture writes (container).

## Decision

The refusal was right for three kinds of value, so naming the block is not enough to clear it:

- **Dropped (F)**: the ledger's nonces and start, the broker's plan, `bst_global_options`, the ids of unknown holders, and a
  decision's rule text. They are free text or tie the export to the owner's host, and no analysis reads them.
- **Pseudonym (A)**: every element, directory tag, build root and candidate. A command line is rebuilt by 6.2's grammar.
- **By value (B)**: an auth word, a tool, a version and a width are kept only when they are the jobserver's own words;
  anything else becomes a `b-` pseudonym.

A series is a list of `[instant, count]` pairs, so the policy language learned `[0]` and `[1]`: the instant is shifted, the
count kept, and a pair of another length is a gap. A held series' instant of 0 means "not read" and stays 0.

Proof: `test_a_jobserver_capture_exports_anonymized.py` over a report from `report_block`, and four real jobserver captures.

## Outcome (round 253, 2026-12-22)

`plane2/v3` and `plane2/v4` share one `_JOBSERVER` block. The vocabulary guard reads the producers' own word lists, so a
word added to one and not to the policy reddens; a word written outside those lists exports as a pseudonym. Four real jobserver captures export (table in `UX-2592`), and a grep of the
decoded bundles finds no project, element or path name.

| mutation | reddens |
|---|---|
| a decision's `element` left out of the names | policy guard |
| `build_root` kept as a measurement | jobserver export |
| a foreign auth kept verbatim | jobserver export |
| the nonce kept | jobserver export |
| an escape's command not rebuilt | jobserver export |
| the pool series not shifted | jobserver export |
| an unread 0 taken as the clock's origin | jobserver export |
| a vocabulary word gone | policy guard |
