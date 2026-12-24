# UX-3410: a suggested command pastes wrong when an argument has a space

**Priority:** Medium | **Status:** 🔴 Not Started | **Found by:** round 284 (`docs/audits/round-284.md`, "left"), re-measured on main 5baf534a9 | **Serves:** R1, R2 | **Topic:** viewer | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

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

## Out of Scope

Windows shells. The `<target>` placeholder, which stays unquoted.

## Acceptance Test

For an argv with a space, a quote and a `$`, the page's copied text and the finding's `command` both read back through
`shlex.split` as that argv; joining on spaces again reddens it.
