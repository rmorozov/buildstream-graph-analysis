# UX-1592: `examples/README.md` counts six projects and names two applets the wrapper no longer runs, and its `10-jobserver` section knows four elements of seven

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** architecture review 43, 2026-12-04 | **Serves:** a reader running the examples, and the next session that stages a sandbox for a wrapper | **Topic:** docs | **Area:** unassigned | **Shape:** bounded | **Reading:** container

**Guard:** none — open, no guard named yet

## Motivation

Checklist items 1 and 3, three sentences in one file, two of them moved by rows
in this window (`UX-1512`, `UX-1542`) and one never true since `07`:

```text
$ ls -d examples/[0-9]*/ | wc -l
18
$ sed -n 3p examples/README.md
Six real BuildStream projects, each targeting a different corner case
$ ls examples/10-jobserver/elements
all.bst  escape-argv.bst  escape-makefile.bst  escapes.bst  mod-a.bst  mod-b.bst  mod-c.bst  mod-d.bst  toolchain.bst
$ sed -n 331,339p examples/README.md | grep -c "escape"
0
$ grep -nw "dd\|timeout" tools/jobserver/client/wrappers/_common.sh
(no output)
$ sed -n 436,437p examples/README.md
live one, a final row that balances. The wrapper's own `dd`, `timeout`,
`readlink` and `date` are staged by `18-jobserver-leak/stage_applets.sh`,
```

`UX-1512` moved the acquire and the release out of shell into `bga-token`, so
`_common.sh` runs `readlink` (`:28`, `:65`, `:682`) and `date` (`:85`, `:87`) and
neither `dd` nor `timeout`; `examples/18-jobserver-leak/stage_applets.sh:2` and its
loop at `:11` still stage all four. `UX-1542` added `escapes.bst`, `escape-argv.bst`,
`escape-makefile.bst` and `check_pool_escapes.py` to `10-jobserver` and a CI step that
captures them; `examples/README.md`'s section and the project's own `README.md:7` ("four
independent elements") name none of them.

## Decomposition

surfaces: `examples/README.md` (line 3, the `## 10-jobserver` section, the `## 18` paragraph); `examples/10-jobserver/README.md`; `examples/18-jobserver-leak/stage_applets.sh`
guards: the count from `ls`; the applet list from a grep of the wrapper directory
gap: none
track: bounded

## Required Fix

Line 3 states no number, or one derived from `ls -d examples/[0-9]*/`. The `10-jobserver`
sections say the project carries a second target, `escapes.bst`, and what
`check_pool_escapes.py` reads. The `18` paragraph and `stage_applets.sh` name the applets
the wrapper runs (`grep -ow` over `tools/jobserver/client/wrappers/`), and the script
stops staging the two it does not.

## Out of Scope

Rewriting the examples' other sections; staging `dd` for anything else (`stage_runtimes.sh`
is the shell's).

## Acceptance Test

A guard reads the applet names in `stage_applets.sh` and the paragraph against the external
commands `_common.sh` calls, and the README's project count (if it keeps one) against
`ls`; a command added to the wrapper and not staged, or the reverse, reddens it. Mutation:
add `dd` back to the wrapper's one `case` (red).

## Outcome
