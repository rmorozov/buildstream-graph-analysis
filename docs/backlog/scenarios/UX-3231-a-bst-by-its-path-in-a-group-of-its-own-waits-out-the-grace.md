# UX-3231: a `bst` by its path in a group of its own waits out the grace

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** UX-3232 | **Found by:** round 285, 2026-12-24, pre-existing | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Medium:** `tools/bst_run_wrapped.py` · signal

**Guard:** none — open; the Acceptance Test names it

## Motivation

`bga capture run -- s.sh`, where `s.sh` runs `timeout 600 /path/bst build` or `set -m; /path/bst build &`: `bst` leads or joins a group
that the script's SIGINT does not reach, and no shim records it. One Ctrl-C waits 12.2 s of a 12 s grace, 300 s by default, and the SIGTERM
after it costs the summary (real BuildStream, main `3958633f6`).

Round 285 told such a `bst` itself: 0.3 s, with the summary. It was taken out again, for two reasons:

- On a terminal the SIGINT is a question, and unanswered it leaves the jobs stopped for ever (`UX-3232`), where main ends them.
- A script that forwards its Ctrl-C (`trap 'kill -INT $p' INT`) gave its `bst` two.

## Decomposition

surfaces: `_Stop.look`, `_Stop.tell` in `tools/bst_run_wrapped.py`
input classes: `timeout`, `set -m`; a terminal and none; a script that forwards the signal, at once and late; a reader in the same group
gap: a stop knows whom the group's signal reaches, not whom the script tells itself

## Required Fix

A `bst` by its path in another group of the script's session hears one SIGINT, from the script or from bga, off a terminal at least.

## Out of Scope

A `bst` in the script's own group (`UX-2963`); a step that is no `bst`.

## Acceptance Test

Both scripts off a terminal, one SIGINT: exit within 5 s, one SIGINT at `bst`, its summary in the log. The forwarding script: one SIGINT.
On a terminal: nothing in state T. A mutation that tells it without the terminal's check reddens the last (container).
