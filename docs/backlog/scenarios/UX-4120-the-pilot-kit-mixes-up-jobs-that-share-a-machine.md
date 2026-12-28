# UX-4120: the pilot kit mixes up jobs that share a machine

**Priority:** High | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the pilot readiness reading of 2026-12-28, running the kit on real builds as two jobs of one agent | **Serves:** R4 | **Topic:** capture | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_the_pilot_kit_is_safe_on_a_shared_machine.py`

## Motivation

`examples/ci/bga-pilot.sh` keeps its working files in one fixed folder, `$TMPDIR/bga-pilot`, and names a build by its second. Real BuildStream 2.8.2 builds on `main` at `acd1462e9`, two jobs with a checkout each:

```text
two reviews overlap                 the one that took 3.7 s is told 12.7 s, +247.7%: the other's numbers
two start in the same second        one exits 1 with nothing built: "another capture that is running writes ..."
eleven builds                       eleven snapshots left in the temporary directory
SIGTERM to the kit alone            the kit is gone, the build goes on
setup on a kept machine, twice      asked for 0d14e8ad7, then acd1462e9; has 0d14e8ad7 both times: pip finds "0.9.0" there already
```

The last was found while this row was worked.

## Decomposition

surfaces: `examples/ci/bga-pilot.sh`, `examples/ci/bga-pilot.yml`, `docs/guides/pilot.md`, `CHANGELOG.md`
inputs: a container for each job; one machine for several; a machine that is kept; a kept directory shared by machines; `bst` and a script; a signal to the kit and one to its group
track: judgement

## Required Fix

Each job has its own folder, install and build name, and removes what it made. Where the recording cannot begin the build runs without it. A cancelled job takes its build along.

## Out of Scope

A SIGKILL. What BuildStream leaves in the temporary directory. A store on a network disk without locks.

## Acceptance Test

The five cells above on real builds, and the build of a job whose recording is refused. Mutation: the fixed folder; the bare second; no fallback; no signal passed on.

## Decision

```text
A job is      its project directory, by path and inode: two jobs have two checkouts, and containers that share a /tmp may each call theirs /workspace.
              PILOT_JOB names it where two jobs build in one directory; without it the second builds plain and says so.
Rejected      the CI's own job ids: a pipeline may run the three steps as three jobs, which works today
The install   an environment in the job's folder. A shared one keeps an older commit, and an install there replaces files under a running capture.
Began?        a `bst` says so in the wrapped log, a script in a file of its own; only where neither does the build runs again, so never twice
Its code      the same two say how the build ended, so a record that bga lost does not fail the step
A signal      bga gets it as it came. A plain `bst` gets SIGINT, for SIGTERM leaves its cache daemon running; a script around it gets SIGTERM first, or it
              would go on to its next step. Its processes are found by a mark in their environment.
A bundle      is written beside its place and renamed; the oldest are deleted under a lock that a comparison holds too
```

## Outcome (round 343, 2026-12-28)

**The close**, the acceptance command, BuildStream 2.8.2, 4 cores, one agent with two jobs:

```text
$ BST_BIN=/tmp/pk/bin docs/audits/data/round-343/shared_machine.sh /tmp/r1 acd1462e9d51902e87bc00c8d60256b8c16d80e4
one build each, for a baseline
two reviews overlap
  b: build of 6 s, exit 0
  b: wall-clock 1.7s → 6.6s (+4.9s, +287.0%)
  a: build of 1 s, exit 0
  a: wall-clock 1.7s → 1.7s (+0.1s, +3.1%)
two start in one second
  b: build of 2 s, exit 0
  a: build of 2 s, exit 0
  b: wall-clock 2.7s → 2.6s (-0.1s, -3.3%)
  a: wall-clock 6.6s → 2.7s (-3.9s, -58.7%)
the recording cannot begin
  exit 0, unready
cancelled, captured: exit 143, left running: 0
cancelled, plain: exit 143, left running: 0
bundles: 20261228T142246Z 20261228T142250Z 20261228T142256Z 20261228T142257Z 20261228T142311Z 20261228T142311Z-01 
left in the temporary directory: 62M, 0 snapshots
```

**Against `main`'s kit**, the same cells through probe scripts; `bga` was put on `PATH` for it:

```text
                                  main at acd1462e9                                        this branch
two reviews overlap               the 1 s build is told 1.6s -> 6.6s, +302.3%              each its own: -9.0% and +319.2%
two in one second                 one exits 1 and builds nothing, one bundle               both exit 0, two bundles
SIGTERM to the kit, captured      kit gone in 2 ms; build, bga and casd run on             exit 143 in 1.2 to 1.6 s, nothing left
SIGTERM to the kit, plain         build and casd run on                                    exit 143 in 1.4 s, nothing left
a kept machine, a newer commit    the older one stays                                      the newer one is installed
a script that exits 7 or 0        not run                                                  7 and 0, also where bga exits 2 for "no bst build"
a build that fails                not run                                                  built once, exit 255
```

A plain `bst` ends on SIGTERM in 10 ms and leaves its cache daemon; on SIGINT in 100 ms and takes it along. So the kit sends it SIGINT.

**Mutations** on `test_the_pilot_kit_is_safe_on_a_shared_machine.py` (39 pass unmutated), 30 of 31 red:

```text
one folder for every job              red   no build where bga refused             red   deletion does not wait             red
two builds may claim one name         red   a failed build runs again              red   no lock under a comparison         red
a kept name is free again             red   bga's exit code is the step's          red   half a bundle can be read          red
report leaves the snapshot            red   a script says nothing itself           red   the claim stays                    red
capture leaves the earlier result     red   a script's mark comes late             red   the step's shell gets the cancel   red
no sweep / one in use / a young one   red   no signal reaches bga / a plain build  red   a cancelled build is kept          red
the machine's own bga counts / runs   red   a bst gets SIGTERM                     red   a link / somebody's folder is used red
setup wipes a folder in use           red   a script gets SIGINT                   red   no lock for the class              red
a build inherits the locks            red   `trap -` before a plain build is gone  GREEN
```

The green one changes nothing on bash 5.2, which does not ignore SIGINT in `( ) &`; POSIX lets a shell do so, and the line stays. Two passed at first and got a test: the link, and a script killed before it said how it ended.

**A user will see:** the working folder, the place of `bga` and the exit code of a build whose record was lost change (`CHANGELOG.md`). Three commands, the kept tree and the columns of its two files do not.

**Limits.** Two jobs that build in one directory one after the other, without `PILOT_JOB`, can still meet, where the second builds before the first reports. A `bst` log cut by a full disk leaves bga's exit code.
A Ctrl-C that CI sends to the whole group reaches a script's shell directly, which then goes on to its next step: the kit cannot take that back. The old `$TMPDIR/bga-pilot` is deleted by hand.

**Deviation:** the install, which the row did not name at first, is part of it: a kept machine never got a newer commit of one version.
