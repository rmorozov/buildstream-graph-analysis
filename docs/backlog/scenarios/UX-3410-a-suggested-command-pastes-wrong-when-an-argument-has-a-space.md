# UX-3410: a suggested command pastes wrong when an argument has a space

**Priority:** Medium | **Status:** 🟢 Done | **Found by:** round 284 (`docs/audits/round-284.md`, "left"), re-measured on main 5baf534a9 | **Serves:** R1, R2 | **Topic:** viewer | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_copied_command_reads_back_as_its_argv.py`

## Motivation

The terminal quotes a suggested command (`shlex.join`, `bga/report/text.py:381`). The page and one helper join it on spaces.
For the argv `["bga", "analyze", "/tmp/my runs/run"]`, `commandLine` (`bga/viewer/controls.js:151`) and
`findings._step` (`bga/findings.py:448`) both give `bga analyze /tmp/my runs/run`, which a shell reads as two paths.
The page's button says "Copy this command to the clipboard, ready to run". `decision.js:525` and `views.js:645` join the same way.

## Decomposition

surfaces: `commandLine` in `bga/viewer/controls.js`, `decision.js`, `views.js`; `_step` in `bga/findings.py`
inputs: a run path with a space; an element name with a quote; an argv that needs no quoting
journey: R1 copies the page's next command into a shell
gap: one argv, two spellings, and the copied one is wrong

## Required Fix

Every place that shows or copies an argv spells it so that a POSIX shell reads back the same argv. An argv that needs no quoting
is spelled as today.

## Decision

One Python spelling, `shown.command_line`, and one on the page, `shellLine`; both quote as `shlex.quote` does and leave `<target>` bare.
`whatif`'s examples, the bundle hints, `blast`'s hints, the page's what-if commands and the "Plane 2 not attached" sentence composed
theirs by hand and now use it too. `bga view` renames a run inside a command (`UX-2854`), so it reads the words as a shell does.

## Out of Scope

Windows shells. The `<target>` placeholder, which stays unquoted.

## Acceptance Test

For an argv with a space, a quote and a `$`, the page's copied text and the finding's `command` both read back through
`shlex.split` as that argv; joining on spaces again reddens it.

## Outcome

**The gap and the close** (`macro_micro` copied to `.../my runs/run`, `bga analyze -f json`, the first finding's `command`):

```text
main   bga blast core.bst .../my runs/run
now    bga blast core.bst '.../my runs/run'
```

300 seeded words over what a shell reads specially give one text on the page, in the clipboard and from Python, and
`shlex.split` returns each argv.

```text
$ python3 -m pytest -q tests/unit/test_a_copied_command_reads_back_as_its_argv.py
11 passed
```

**Mutations**

| mutation | red |
|---|---|
| `commandLine` joined on spaces | 2 failed |
| `decision.js`'s published step / its `bga blast` line | 1 failed each |
| `whatIfCommand` / the dropped-edge command | 1 failed each |
| `findings._step` joined on spaces | 3 failed |
| `whatif`'s examples / the "not attached" sentence | 1 failed each |
| `<target>` quoted | 1 failed |
| the page's rename splits on spaces | 1 failed |
| the rename does not know an older, unquoted analysis | 4 failed |

**Verifier: HOLD, answered.** An analysis stored before this change names its run unquoted. With a quote in that path (`o'brien`)
the rename no longer found it, and an exported page kept 8 commands with its author's path where main kept 0. The rename now falls
back to the words as stored.

**Residual:** the bundle hints and `blast --no-cost`'s hint are quoted and have no guard of their own.
