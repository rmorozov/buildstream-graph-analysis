# UX-2217: the patch lane has a guide section and a protocol actor

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** UX-2213, UX-2214 | **Found by:** Ruslan, 2026-12-15 (the BuildStream integration analysis) | **Serves:** R5 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** test_the_protocol_names_every_row_kind.py

## Motivation

A switch nobody can find is not a feature, and `docs/design/jobserver-protocol.md` lists every actor that moves a
token: the patched scheduler and sandbox are new ones.

## Decomposition

surfaces: `docs/guides/jobserver.md`, `docs/guides/cli.md`, `docs/design/jobserver-protocol.md`
guards: `tests/unit/test_the_protocol_names_every_row_kind.py` over any row kind the patch writes
gap: no page says the switch exists or what it patches
track: documentation, after the code rows

## Required Fix

A guide section: when to use `--bst-patch jobserver`, which version it accepts, what it patches, how to tell it
ran. A protocol actor row per hook, and the rows it writes.

## Out of Scope

The upstream proposal (`UX-2219`).

## Acceptance Test

`make lint` and `tests/unit/test_the_protocol_names_every_row_kind.py` pass with the new rows; mutation: drop a row
kind from the table and the guard reds (container).

## Decision

```text
Route:     prose, after UX-2223 and UX-2220: the guide's "how to tell it ran" reads run-context `jobserver.bst_patch`
           and the capture-context line, replacing the UX-2223 caveat, gains one "when to use" sentence and rewrites
           the UX-2220 caveat to what it shipped; cli.md's --bst-patch bullet names the key; the protocol's
           patched-scheduler row (dead bst), PoolController row and invariant paragraph ("two exceptions, both
           deferred") take UX-2220's refund rule, plus an actor and a row-kind row for whatever UX-2220 adds
Rejected:  a sandbox actor row - the patch hooks BuildQueue alone, no sandbox writes a row or moves a token; a guide
           guard - the keys are UX-2223's guard's; the scheduler's kinds are already in the protocol guard's WRITERS
Files:     docs/guides/jobserver.md, docs/guides/cli.md, docs/design/jobserver-protocol.md
Size:      ~30 lines of prose, no code
Guard:     test_the_protocol_names_every_row_kind.py - every kind and action UX-2220 adds is a protocol row; if
           UX-2220 writes a row from the tracer, that file joins WRITERS (UX-2220's track, not this one)
Mutation:  delete UX-2220's new row kind from the table (if it adds none, the `release` row) -> red
Class:     product
Invariant: none; Proof: none - prose; the invariant paragraph it rewrites is UX-2220's
Split:     last, one track: after UX-2199 (jobserver.md), UX-2223 (key names), UX-2220 (the refund rule)
```

## Outcome

Gap measured: the guide's caveat said "nothing in the report marks a run as patched (`UX-2223`)"; `docs/guides/cli.md`'s
`--bst-patch` bullet named no key; the guide had no "when to use" sentence. The protocol page was already complete
after `UX-2220`: version 8, the patched-scheduler, keeper and `PoolController` rows, the invariant paragraph (no
"two exceptions" left: `grep -n "two exceptions" docs/design/jobserver-protocol.md` prints nothing), every row kind
in the table (the keeper writes no row).

Close measured: `docs/guides/jobserver.md` gains a "when to use" paragraph and a `Ran` row (run-context
`jobserver.bst_patch`, `jobserver.bst_patch_version`, capture-context's `bst_patch:` line), loses the `UX-2223` caveat;
`docs/guides/cli.md`'s bullet names both keys. The protocol page is untouched.

```text
$ python3 -m pytest -n 2 -q tests/unit/test_the_protocol_names_every_row_kind.py \
    tests/unit/test_docs_links_and_commands.py tests/unit/test_every_bga_flag_is_named_in_the_cli_reference.py
137 passed in 32.26s
```

| Mutation | Reddened | Count |
|---|---|---|
| delete the `release` row from `docs/design/jobserver-protocol.md` | `test_every_written_row_kind_is_in_the_protocol_and_the_reverse`: `assert (not ['release'])` | 1 failed, 20 passed |
