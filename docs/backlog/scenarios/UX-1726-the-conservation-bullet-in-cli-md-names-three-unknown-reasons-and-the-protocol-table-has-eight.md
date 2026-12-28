# UX-1726: `cli.md`'s `jobserver_pool.conservation` entry says a `null` verdict always names its `unknown` reason and lists three; the protocol's table has eight, and `UX-1642`'s and `UX-1643`'s are not among them

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** architecture review 45, 2026-12-05 | **Serves:** an operator reading a `balanced: null` in the report against the guide | **Topic:** docs | **Area:** unassigned | **Shape:** judgement | **Reading:** container

**Guard:** none — read again on `e9256cf33` and gone; no code changed here

## Motivation

A later row's change that the sentence under an earlier row does not restate. The list in `cli.md` reads as
the whole set; `UX-1642` (`restarted`, `forgotten`) and `UX-1643` (`erased`) each added a string, and `UX-1528`'s
unreadable ledger, `UX-1558`'s raised stop and the unread FIFO were never named in it. `CONSERVATION_KEYS` publishes `unknown`.

```text
$ grep -o "a `null` verdict in a row always names[^)]*)" docs/guides/cli.md
a `null` verdict in a row always names its `unknown` reason - no controller row to read the pool from, a broker's row owed but never written, or a pool thread that outlived its join at stop, the last with no counts)
$ sed -n 305,312p docs/design/jobserver-protocol.md | grep -c '^| '
8
$ grep -n '^_[A-Z_]* = "' tools/jobserver/_io.py tools/jobserver/shutdown.py tools/jobserver/broker.py tools/jobserver/controller.py | grep -c "uncounted\|outlived\|raised\|owns the audit\|no pool to read\|truncated or replaced\|lost acquire\|could not be read"
8
$ grep -rn "restarted\|forgotten\|lost acquire rows" docs/guides/ | wc -l
0
```

`balanced: null` with `unknown` "the ledger lost acquire rows its writers counted" has no entry in the guide.

## Decomposition

surfaces: `docs/guides/cli.md:1354`
guards: none
gap: none — `jobserver-protocol.md`'s `unknown` table is the source; the guide copies a partial list
track: judgement

## Required Fix

The bullet points at `jobserver-protocol.md`'s `unknown` table for the reasons and names the field it publishes
(`jobserver_pool.conservation.unknown`) instead of a list, or lists all eight; derived from the table, as `UX-511`
dated labels are, not typed again.

## Out of Scope

The protocol table itself, which is current; `UX-1723`'s controller-side change, which moves no string.

## Acceptance Test

A guard reads the `_io.py`, `shutdown.py`, `broker.py` and `controller.py` `unknown` strings and requires the guide to name each or cite the table.

## Outcome (round 325, 2026-12-26) — 🟢 Done

No longer happens on main. No code changed in this round, so no mutation.

Read again on `e9256cf33` (gone): grep of cli.md: the three-reason list is replaced by a link to the protocol's table (eb2dba72e, review 59).

```text
a `null` verdict in a row always names its `unknown` reason, one of the [protocol's table](../../design/jobserver-protocol.md#what-unknown-means)
```

Control: eb2dba72e^ prints '... names its `unknown` reason - no controller row ..., a broker's row owed but never written, or a pool thread that outlived its join'
