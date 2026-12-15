# UX-2217: the patch lane has a guide section and a protocol actor

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** UX-2213, UX-2214 | **Found by:** Ruslan, 2026-12-15 (the BuildStream integration analysis) | **Serves:** R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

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
