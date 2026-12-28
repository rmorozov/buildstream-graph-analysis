# UX-3560: `--allow-cross-host` opens the gates on two hosts, and then none of them runs

**Priority:** Medium | **Status:** 🟢 Done | **Found by:** round 306 while guarding `UX-3424`, 2026-12-24 | **Serves:** R3 | **Topic:** cli | **Area:** bga | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_the_flag_that_accepts_two_hosts_lets_the_gates_run.py`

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

## Decision

Files: bga/shift.py, bga/compare.py, bga/cli.py, bga/report/ci_comment.py, docs/guides/cli.md, docs/guides/ci-comment.md, tests/unit/test_the_flag_that_accepts_two_hosts_lets_the_gates_run.py
Guard: `tests/unit/test_the_flag_that_accepts_two_hosts_lets_the_gates_run.py`
Mutation: the exemption dropped; the comment's row not asking; two hosts read by the median alone

- One predicate, `gate_stop`, says why no gate reads a pair; the exit code and the comment both ask it, so they cannot part.
- `--allow-cross-host` accepts `cross_host` and `--blend` accepts `build_class`, for `--fail-on-low-confidence` too. Any other reason still counts.
- **Two hosts are read against the unchanged elements first**, the median only where those are too few. Without it the flag would fail
  every build on a slower runner, which `UX-3424` ended on one host.

## Out of Scope

Normalising two hosts by anything but their unchanged elements.

## Acceptance Test

Two hosts, +5%, the flag passed: exit 4 and a FAIL row; without the flag exit 6; dropping the exemption reddens it.

## Outcome (round 309, 2026-12-25)

Twelve elements, +5.0%, two CPU models, `bga compare base cand --fail-on-regression` and its comment's row:

```text
                              698d477bb            now
no flag                       exit 6, FAIL         exit 6, refused
--allow-cross-host            exit 0, FAIL         exit 4, FAIL
the same, six unchanged       exit 0, FAIL         exit 0, pass (the host is 5% slower)
```

`python3 -m pytest -q tests/unit/test_the_flag_that_accepts_two_hosts_lets_the_gates_run.py`: 15 passed.

| mutation | failed |
|---|---|
| the host exemption dropped / the class one / any one reason accepts all | 6 / 2 / 1 |
| two hosts never refused | 2 |
| the comment not asking / failing open said as FAIL / closed as not applied | 3 / 1 / 1 |
| a gate nobody asked for rewritten / the banner's three cases | 1 / 1 |
| two hosts read by the median / all keys the same not read / that project gated | 3 / 2 / 1 |

**Wider than the row:** two hosts are now read against their unchanged elements before the median, in the verdict too. Else the flag would fail every build
on a slower runner, which `UX-3424` ended on one host. With fewer than five unchanged elements it still does, as on one host.

`UX-1403`'s two sentences about the gate now use a second reason: two hosts that the flag accepts are no reason any more.
