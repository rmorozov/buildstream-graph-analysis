# UX-2504: `graviton_arms.sh` fails obscurely on a host without `/usr/bin/time`

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the merge of round 240's first pull request, on a container without the `time` package: nine tests red with `no such file: seen` | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_the_giants_time_is_its_compile.py`

## Motivation

The script times each build with `/usr/bin/time`. Without it every arm fails before `bga` starts, and nothing names the cause.

## Decomposition

surfaces: `examples/11-serial-giant/graviton_arms.sh`, its two test files
guards: the script stops with exit 2 and names the package before it builds

## Required Fix

Check for it once, before the first build, and stop with the package's name.

## Out of Scope

Timing a build without it.

## Acceptance Test

`test_a_host_without_time_is_told_so`: exit 2, `apt install time` on stderr, no arm built. Mutation: the check removed reddens it.

## Outcome (round 240, 2026-12-22)

The script checks before it builds, and both test files that drive it show its message on exit 2.

```text
$ python3 -m pytest -q -p no:xdist -o addopts= tests/unit/test_the_giants_time_is_its_compile.py -k without_time
1 passed, 15 deselected in 0.36s
```

Mutation, the check removed, the same command:

```text
E       AssertionError: (1, '')
E       assert (1 == 2)
1 failed, 15 deselected in 7.40s
```

Found by Codex on the pull request: the first version of this row and of `UX-2503` described these runs without pasting them.
