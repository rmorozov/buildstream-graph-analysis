# UX-2189: one Junctions section states every restriction a junction brings

**Priority:** High | **Status:** 🔴 Not Started | **Depends on:** UX-2186, UX-2187, UX-2188 | **Found by:** junction docs audit (2026-12-15), field report | **Serves:** R1, R2, R4 | **Topic:** docs | **Area:** tools | **Shape:** bounded | **Reading:** container

**Guard:** `tests/unit/test_the_junctions_section_holds.py`

## Motivation

The junction rules live in ten task files and four guide lines, and two of those lines are wrong:
`real-project.md` says a junctioned element's sources are counted unreadable (false since UX-182
for a local checkout: the stand-in's `sources.json` reads all 13 with `unreadable: {}`), and
`jobserver.md` says an annotation works on a junctioned element (false while another project
ships its name, UX-2187). No page says which name to type where, or what a remote junction cannot do.

## Required Fix

One `## Working with junctions` section in `real-project.md`: the spelling rule, then a table of
command, the name it takes, and what a local and a remote junction each get. Linked from
`docs/README.md` and the `extract`, `blast` and jobserver entries. Both stale lines corrected.

## Out of Scope

Building anything the remote-junction column says is not done.

## Acceptance Test

The guard reads the section's table: every command it names is a `bga` subcommand, every row
names both junction kinds, and the stale sentence is gone (container).
