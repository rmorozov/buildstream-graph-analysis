# UX-4467: the elements built in the last minutes of a stopped build are named by their folder

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** `UX-4460`'s build of 383 freedesktop-sdk elements, stopped at its time, 2026-12-30 | **Serves:** R1, R2 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_stopped_builds_sandboxes_keep_their_names.py`

**Raises:** `tools/bst_native_build_tracer.py` - one name for what is no element, and why

## Motivation

One Ctrl-C at the end cost the names of all that ran beside the elements it cut:

```text
above-libxml2 of round 360, by_element of plane2.json     processes   cpu_us
buildstream-build   (the shared build root's name)        15475       357 s
skopeo              (a source folder's name)               1680       153 s
stopped: spirv-llvm-translator (begun 457 s before the end), udisks, wget2, wpa-supplicant
finished with SUCCESS in those 457 s and in no row: steam-devices, tpm2-pkcs11, upower, usbutils, weston, skopeo's build
```

An element cut by the stop has a FAILURE line, so an end, and a log without its last line. So it is not `settled`, and `correlate_invocations` calls each sandbox that ran inside its span ambiguous, even where the sandbox's commands are in one element's log only. `with_open` (`UX-3427`) settles such a log where the element has no end line, and here it has one.

## Decomposition

surfaces: `ElementLogs.with_open` and `correlate_invocations` in `tools/bst_native_build_tracer.py`
inputs: SIGINT, SIGTERM, a kill; a log cut inside a block; a log lost to a full disk
track: judgement: which logs without a last line still hold all the blocks that were run

## Decision

```text
Route:     BuildStream ends the log of a job that did not succeed with the text of the error, under the element's key and name:
           `FAILURE [key] x.bst: buildbox-run failed with returncode 130`. That line is the last one as `: Build` is, and no block of commands
           comes after it, so such a log is whole and settles its element
           a sandbox that nothing names and whose tag has no `.bst` in it is `unknown`: the tag is the folder of the shared build root or of a source
Rejected:  a log called whole because its element has a FAILURE in the build's log: after a full disk the file may still lack a block
           the folder's name kept and marked: every reader of `by_element` would have to know the mark
Files:     tools/bst_native_build_tracer.py
Size:      about 20 lines, 70 of tests
Guard:     the new file: two elements cut, two that failed, one whose log has no last line, a sandbox that nothing names
Mutation:  the line not read as an end; the end of a step read as one; the folder kept
Class:     product
Invariant: a sandbox is never handed to an element that did not run it; an element whose log may lack a block is not settled
Proof:     the last line: `Job._child_action` in 2.8.2 writes it after the element's assemble has returned or raised, so each block is before it. The
           step's own FAILURE has no key, and `kill -9` leaves no such line
```

## Attacks

A breaker's pass over the built change, 2026-12-30, with 4467's and 4440's invariants. No High.

- **Held** - 10,657 random captures over one shared root: no sandbox went to an element that did not run it, and no element settled with a block missing
- Low, changed before the pass: an element told by the trace itself lost its name where the log had none; a recc counter of a pid used twice summed under `unknown`

## Required Fix

After one Ctrl-C an element that finished keeps its processes. A sandbox that nothing names is not shown as if a folder were an element.

## Out of Scope

A sandbox whose own log is lost. Declined: nothing says whose it was, because the log is the only witness.

## Acceptance Test

A stopped build over a shared build root: each finished element is in `by_element`, and no folder is. Mutation: the cut element unsettled again.

## Outcome (round 366, 2026-12-30) — 🟢 Done

**Premise:** held, and wider: an element that failed loses its processes like one that was cut. Real builds on BuildStream 2.8.2 over one shared build root, made by `docs/audits/data/round-366/stop_a_build.py TREE OUT HOW`:

```text
processes by element, sandboxes that no commands named      before                        after
int             one SIGINT                                  buildstream-build 31, 6 left  each by its commands, no folder
fail-int        a real failure, then SIGINT                 buildstream-build 34, 7 left  the same
term, kill, fail-terminate                                  -                             the same
```

### Mutations verified red and reverted (5)

| # | mutation | reddened |
|---|---|---|
| A1 | the FAILURE line that ends a log not read | both elements that did not succeed lose their sandbox |
| A2 | the end of a step read as the end of the job | a log cut in the middle is called whole |
| A3 | the folder kept as a name | 2 |
| A4 | a row that a sandbox wrote itself renames it | 1 |
| A5 | a recc counter of a pid used twice summed under `unknown` | 3 |

### Deviation from the Required Fix

None. One limit is kept: a sandbox whose rows have no clock of the hook, with a `.bst` in one row's tag, still shows its folder. `kill` can leave a `buildbox-casd` running; the script's reader has to end it.
