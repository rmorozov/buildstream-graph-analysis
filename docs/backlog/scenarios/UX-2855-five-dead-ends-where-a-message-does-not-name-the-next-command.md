# UX-2855: five messages stop the reader without a command that works

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the outsider walk's round 5, 2026-12-23 (`/mnt/project-files/outsider-walk-2026-12-23/`) | **Serves:** R1 | **Topic:** analysis | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_five_messages_end_in_a_command_that_works.py`

## Motivation

1. `bga whatif RUN` with nothing selected refuses and does not name `--element` or `--drop-edge`.

2. `bga analyze --plane2 REPORT` ends with "Next: bga correlate E/run", which then says the run has no Plane 2 report.

3. `bga doctor` fails on "No package metadata was found for buildstream-plugins" and its remedy is not `pip install
buildstream-plugins`.

4. `bga blast` without a cost prints the whole `bst` log as its error.

5. The pruning question asks the target stack `all.bst` whether it needs `m131.bst`, a member it exists to list.

## Decomposition

surfaces: the five messages' sites in `bga/cli.py`, `bga/findings.py` and the doctor
inputs: each case above
journey: the first hour with the tool
gap: each costs a newcomer a search the tool could have saved

## Required Fix

Each message ends in a command that works from where the reader is. The stack is left out of the question.

## Out of Scope

Rewording other messages.

## Acceptance Test

One case per item runs the printed command and it exits 0, or the wrong question is absent; restoring each old message
reddens its case.

## Outcome (round 264, 2026-12-23)

1. `bga whatif RUN` with nothing selected prints one `--element` and one `--drop-edge` command on the run's own
longest path element. 2. A report `--plane2` named that is not beside the run is passed to the next `bga correlate`,
and the run is no longer said to lack it. 3. The doctor names the package its interpreter lacks. 4. A failed `bst show`
gives its reason, not its progress lines, and the command to try. 5. A `stack` is no candidate for a pruning edge.

```text
$ python3 -m bga.cli whatif /root/walk5/E/run
  Name an element made instant: bga whatif /root/walk5/E/run --element components/_private/cmake-stage1.bst
  Or a dependency dropped: bga whatif /root/walk5/E/run --drop-edge components/_private/cmake-stage1.bst components/_private/buildsystem-cmake.bst
$ python3 -m bga.cli analyze /root/walk5/E/run --plane2 /root/walk5/E/native-report.json | grep correlate
    bga correlate /root/walk5/E/run /root/walk5/E/native-report.json
$ python3 -m bga.cli doctor .
           -> pip install not-installed-anywhere
$ python3 -m bga.cli blast z.bst --no-cost
Error: no snapshot here, and `bst show` could not read the project:
  m286.bst [line 1 column 0]: No element plugin registered for kind 'autotools'
To read the graph from one element instead: bga blast z.bst --no-cost --target z.bst
```

The last two ran BuildStream 2 on a copy of run N's project that declares a package nobody has. Run N's report asked
`all.bst` whether it needs `m131.bst`; it now asks nothing.

`python3 -m pytest -q -n0 tests/unit/test_five_messages_end_in_a_command_that_works.py` prints `6 passed`, with the
printed `whatif` and `correlate` commands run to exit 0. Each mutation restores one old message:

| mutation | output |
|---|---|
| the refusal names no command | 1 failed, 5 passed |
| `correlate` loses the passed report | 1 failed, 5 passed |
| the doctor's generic remedy | 1 failed, 5 passed |
| the whole `bst` log | 1 failed, 5 passed |
| the stack is asked | 1 failed, 5 passed |
