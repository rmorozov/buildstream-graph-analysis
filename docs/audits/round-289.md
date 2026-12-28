# Round 289 - what each command needs, said once

Run on 2026-12-24 on `claude/project-thread-1nrkpn`, base main `b52d00810`. A field report said that the tools and the
switches do not show what can be done on a finished capture, without a build, or without a project. Ruslan chose the
first batch of the proposal: the help and the README grouped by what a reader has, a need on each command, and a
capture that opens with no project.

```text
closed        UX-3310 (a folder or a bundle opens with no project), UX-3311 (`bga --help` in groups),
              UX-3312 (`Needs:` and the `snapshot` switch groups), UX-3313 (the README and the guides);
              after the merge, UX-3314 (`bga timeline --help` names the file it writes)
filed         none beyond these four
left          the proposal's second batch, not chosen: `doctor` says what can run here, `blast --no-cost` with no `bst`,
              a demo store with a Plane 2 report
index         derived: `dev_close_task.py --index` and `--counts` (printed, not committed)
```

## What a reader sees

`bga analyze run.bga-bundle.tar.gz` works anywhere, as do the other commands that read a run. `bga --help` lists 36 commands
in six groups; each one's `--help` opens with `Needs: ...`. `bga timeline` takes a run folder and now also names its
output by the snapshot when the capture is a bundle. No default changed.

## Checks

The verifier held two rows. The unpacked copy's path was printed by refusals, a printed step said "Run it in .", a bundle
with a flipped byte read with exit 0, and the sharing guide's new step named files its own walk never makes. Those are
fixed. Recorded, not fixed: a SIGTERM or SIGHUP leaves the unpacked copy in the temporary directory (UX-3310's Outcome),
and a printed command does not quote a path that has a space, as on main.

## Agents

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| verifier | sonnet-5-6 | high | UX-3310..UX-3313 | HOLD on 2 rows, 10 findings: 8 fixed, 2 recorded | 236k | 45 | 22.6 m | $1.17 |
| session | opus-5-6 | unknown | UX-3310..UX-3313 | walked the docs and commands, proposed, built the first batch | 654k | 125 | 92.6 m | $11.10 |
