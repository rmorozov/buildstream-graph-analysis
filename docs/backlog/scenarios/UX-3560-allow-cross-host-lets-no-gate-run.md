# UX-3560: `--allow-cross-host` opens the gates on two hosts, and then none of them runs

**Priority:** Medium | **Status:** 🔴 Not Started | **Found by:** round 306 while guarding `UX-3424`, 2026-12-24 | **Serves:** R3 | **Topic:** cli | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

`ci-comment.md` tells a farm of uniform runners to opt in once with `--allow-cross-host`. The flag passes the refusal (exit 6), but the
pair is low-confidence for the same reason (`cross_host`, `_compare_results` in `bga/compare.py`), so every gate fails open. The
comment beside it says FAIL:

```text
$ bga compare base cand --fail-on-regression --allow-cross-host   # +5.0%, twelve elements, two CPU models
Warning: --fail-on-regression not applied - the two runs were measured on different hosts, ... (failing open, exit 0)
$ bga compare base cand --fail-on-regression --allow-cross-host --format ci-comment
| Wall-clock regression | FAIL | +4.50s (+5.0%) — outside the fixed 1% rule; the gate reads the total alone unless --discount-shift is passed |
```

## Decomposition

surfaces: `_compare_exit_code` in `bga/cli.py`, `low_confidence_reasons` in `bga/compare.py`, `bga/report/ci_comment.py`, `docs/guides/ci-comment.md`
inputs: two hosts with and without the flag; low confidence for another reason too; `--fail-on-low-confidence`; `--blend` for `build_class`
journey: R3 gates a farm whose runners differ in name only
gap: the flag that accepts the hosts does not accept what follows from them

## Required Fix

With `--allow-cross-host`, `cross_host` alone does not make the gates fail open, and the comment's row and the exit code agree. Read
`--blend` and `build_class` for the same fault. It changes exit codes, so it is the owner's call.

## Out of Scope

What the gate reads across hosts (`UX-3424`).

## Acceptance Test

Two hosts, +5%, the flag passed: exit 4 and a FAIL row; without the flag exit 6; dropping the exemption reddens it.
