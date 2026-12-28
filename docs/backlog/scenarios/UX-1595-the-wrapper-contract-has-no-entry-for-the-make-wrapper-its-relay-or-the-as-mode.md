# UX-1595: the wrapper contract names one entry point, and the shipped `make` wrapper, its relay and `bga-token as` are in it nowhere

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** UX-1495 | **Found by:** architecture review 43, 2026-12-04 | **Serves:** an operator writing a `--wrapper-dir` in `replace` mode | **Topic:** docs | **Area:** unassigned | **Shape:** judgement | **Reading:** container

**Guard:** none — joined into UX-3778; the guard is that row's

## Motivation

Checklist item 4. `docs/guides/wrapper-contract.md` is "what a script in that directory must do to
behave the way the shipped ones do", and `UX-1543` shipped a wrapper the page does not mention:

```text
$ ls tools/jobserver/client/wrappers
_common.sh  ctest  flto  ld.gold  ld.lld  lld  lld-link  make  mold  ninja
$ cat tools/jobserver/client/wrappers/make | tail -1
bga_run_make "$@"
$ grep -c "bga_run_make\|relay\|bga-token as" docs/guides/wrapper-contract.md
0
$ grep -n 'strcmp(argv\[1\]' tools/jobserver/client/token.c | cut -c1-70
762:    if (argc >= 2 && strcmp(argv[1], "relay") == 0)
764:    if (argc >= 2 && strcmp(argv[1], "as") == 0)
766:    if (argc == 2 && strcmp(argv[1], "check") == 0)
```

The page's `<flag_style>` table has `dashj`, `threads`, `flto`, `isolate` and one entry point,
`bga_run_wrapped`; the `make` wrapper enters `bga_run_make` and execs `bga-token relay`, and `isolate`
(`ctest`) execs `bga-token as` (`_common.sh:765`). Under `--wrapper-dir-mode replace` the page says "no
shipped shims", and a directory with no `make` leaves a recipe's own `-jN` outside the pool, which
`jobserver.md:172` calls `--jobserver-subpool off`: "a pool of its own beside ours". The helper's third mode
`check` is the doctor's (`cli.md:1459`), `relay` is in `cli.md:179` and `jobserver.md:161-178`, `run` in this page; `as` is named in no document.

## Decomposition

surfaces: `docs/guides/wrapper-contract.md`
guards: the helper's subcommand list from `token.c`; the entry points from `_common.sh`
gap: none
track: bounded

## Required Fix

The contract names each shipped wrapper's entry point (`bga_run_wrapped`, `bga_run_flto`,
`bga_run_make`), the `make` wrapper's relay contract in the page's own style (what an operator's
`make` must do to keep a `-jN` inside the pool), and what `replace` mode loses by leaving it out.
`bga-token`'s four modes each get one line.

## Out of Scope

A `--check-wrapper-dir` (the page files it as a possible follow-up); changing the relay.

## Acceptance Test

A guard reads the `bga_run_*` functions in `_common.sh` and the `strcmp(argv[1]` modes in `token.c`
against the page; an entry point or mode added to one and not the other reddens it. Mutation: add a
`bga_run_` function (red).

## Outcome (round 325, 2026-12-26) — 🟢 Done

Joined into [`UX-3778`](UX-3778-four-shipped-answers-and-switches-are-in-no-guide.md), which carries the common cause (`UX-3751`). No code changed, so no mutation.

Read again on `e9256cf33` (stands-read): grep of docs/guides/wrapper-contract.md against _common.sh and token.c.

```text
grep bga_run_make / bga-token as in wrapper-contract.md: none (only prose 'its wrapper relays it', :73)
_common.sh: 981:bga_run_wrapped() 1598:bga_run_make()
token.c: argv[1] modes now relay, as, check, gate, dtlto, lend, run
```
