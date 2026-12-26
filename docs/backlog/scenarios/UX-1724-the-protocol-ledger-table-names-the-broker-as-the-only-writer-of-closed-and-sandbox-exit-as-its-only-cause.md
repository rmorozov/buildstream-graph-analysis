# UX-1724: `jobserver-protocol.md`'s `closed` row names the `Broker` as its writer and `sandbox_exit` as its only cause, and `UX-1657` writes `dead_holder` from the controller's audit too; its `release` row names the wrapper client alone

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** architecture review 45, 2026-12-05 | **Serves:** a reader of the ledger deciding who closes a holder, and with which cause | **Topic:** docs | **Area:** unassigned | **Shape:** judgement | **Reading:** container

**Guard:** none — joined into UX-3764; the guard is that row's

## Motivation

A later row's change that the sentence under an earlier row does not restate. `UX-1657` closes a dead
holder that owes no token with a zero-token `closed` row, written by `PoolController.audit_leaks` as well as by the
`Broker`; the page's `closed` row says `Broker` and `cause` (`sandbox_exit`). Its `release` row says `wrapper client`
while the relay (`UX-1543`) and the DTLTO distributor (`UX-1651`) write one each, as the actors table at `:31-32` says.

```text
$ sed -n 146p docs/design/jobserver-protocol.md | cut -c1-110
| `closed` | `Broker` | `broker.py` | `element`, `tool`, `pid`, `tokens`, `cause` (`sandbox_exit`), `t`, `inv`, `pidns`, ...
$ grep -c dead_holder docs/design/jobserver-protocol.md
0
$ grep -n dead_holder tools/jobserver/audit.py; grep -n "_closed_empty(" tools/jobserver/controller.py tools/jobserver/broker.py
365:        {"event": "closed", "tool": tool, "pid": key[0], "tokens": 0, "cause": "dead_holder"}
tools/jobserver/controller.py:415:                _append_row(self.ledger_path, _closed_empty(holders, key, tool, own) | {"t": time.time()})
tools/jobserver/broker.py:374:                self._log(_closed_empty(holders, key, tool, own) | {"element": element, "t": time.time()})
$ grep -n 'ledger_row("release"' tools/jobserver/client/token.c
501:    if (ledger_row("release", 1) != 0 && r->audited) {       # the relay's
1383:    if (acquired == 1 && ledger_row("release", held) != 0 ...  # the wrapper client's
```

A reader filtering `closed` rows for `cause` reads one value where the ledger carries two, and a `closed` row with no
`element` (the controller's) is not one the page says exists.

## Decomposition

surfaces: `docs/design/jobserver-protocol.md:135`, `:146`
guards: none
gap: none — `_closed_empty` (`tools/jobserver/audit.py:360`) and its two callers answer it; the page is the gap
track: judgement

## Required Fix

The `closed` row's writer column reads `Broker`, leak audit; its `cause` names `sandbox_exit` and `dead_holder` (a
zero-token close, no refund, `element` only from the broker); the `release` row's writer column adds the relay and the
DTLTO distributor. Derived from `_closed_empty`'s two callers and `token.c`'s `ledger_row("release", ...)` sites.

## Out of Scope

The `leaked` row's field list, which already names both auditors; the page's **Version:** (no kind or action moved).

## Acceptance Test

A guard reads the `cause` literals every `"event": "closed"` row in `tools/jobserver/` carries and requires the `closed` row to name each.

## Outcome (round 325, 2026-12-26) — 🟢 Done

Joined into [`UX-3764`](UX-3764-design-pages-and-round-history-say-what-is-no-longer-so.md), which carries the common cause (`UX-3751`). No code changed, so no mutation.

Read again on `e9256cf33` (stands-read): grep of jobserver-protocol.md rows and audit.py.

```text
| `closed` | `Broker` | ... `cause` (`sandbox_exit`; `foreign_fifo` ...)     (dead_holder: 0 hits in the page)
audit.py:432  {"event": "closed", ..., "cause": "dead_holder"}   callers broker.py:629, controller.py:753
| `release` | wrapper client, patched scheduler |   (relay and DTLTO distributor not listed)
```
