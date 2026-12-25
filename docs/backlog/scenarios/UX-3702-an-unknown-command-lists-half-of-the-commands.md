# UX-3702: a mistyped command is answered with a list that leaves out `snapshot`, `view` and `doctor`

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the question test of 2026-12-25 (round 318) | **Serves:** anyone who mistypes a command, and an agent that reads the refusal as the list of what exists | **Topic:** docs | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** tests/unit/test_a_refusal_says_what_to_do.py

## Motivation

```text
$ bga snapsot
bga: error: argument COMMAND: invalid choice: 'snapsot' (choose from analyze, graph, floors, ...)      # 20 names
```

The twenty are argparse's own subparsers. The nineteen programs in `tools/`, `snapshot`, `view` and `doctor` among them, are dispatched before the
parser and are in no list.

## Decomposition

surfaces: `bga/cli.py`
gap: `_command_completer` knows both halves, the refusal one
track: bounded

## Required Fix

The refusal lists every command, offers the nearest name, and points to `bga --help`. The exit code stays 1.

## Out of Scope

Mistyped switches; a `bga help` command.

## Acceptance Test

The list equals `needs.NEEDS`; `snapsot`, `analyse` and `veiw` are answered with the right name. Leaving the `tools/` names out reddens it.

## Outcome (round 318, 2026-12-25)

**Premise:** held. Twenty names were listed, of thirty-nine.

```text
$ bga snapsot
bga: error: no command 'snapsot'. Did you mean `bga snapshot`?
Commands: analyze, baseline, blast, ...
`bga --help` says what each one answers and needs.
```

**Mutations** (`test_a_refusal_says_what_to_do.py`): the `tools/` names left out, 22 failed; no nearest name, 3; another exit code, 4.

**Deviation:** none.
