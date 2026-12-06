# UX-1903: `jobserver-protocol.md`'s `claimed` row gives unclaimed tokens two ends (a claim, an expiry), and `UX-1663` adds a third: a later drain that reads them back within the proxy's room books them as `drain_back`

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** architecture review 47, 2026-12-06 | **Serves:** a reader of a broker ledger reconciling an `unclaimed` debt against its `refills` | **Topic:** docs | **Area:** unassigned | **Shape:** judgement | **Reading:** container

**Guard:** none — open; `test_the_pool_never_holds_more_than_its_ceiling.py` (`test_1663_*`) holds the mechanism, and no guard reads the protocol's `claimed` row

## Motivation

`UX-1663` (round 202) changed what a drain does with bytes past the `undrained` debt: within the proxy's room they retire
`unclaimed` too. The protocol page was edited for the same row's `closed` hold and left the `claimed` row, which `UX-1725`
(open) already reads against `UX-1656`'s expiry:

```text
$ sed -n 150p docs/design/jobserver-protocol.md | cut -c1-330
| `claimed` | `Broker` | `broker.py` | `element`, `tokens`, `t`: tokens a drain found missing from the proxy, lent again to a sandbox of the element whose row was read after it; unclaimed after one more decisions read with none live, they are a gone holder's `leaked` |
$ sed -n 291,303p tools/jobserver/broker.py | grep -n "unclaimed" | cut -c1-200
2:        """UX-1663: `got` bytes retire `undrained` first; past it, `unclaimed` only within the proxy's room - lent in,
12:        given_back = min(cap, self.debt.get(element, {}).get("unclaimed", 0))
13:        self._move(element, "unclaimed", "drain_back", given_back)
$ grep -n "drain_back" docs/design/jobserver-protocol.md
293:`wrapper_audit`, `drain_back`.
$ python3 -m pytest -q -p no:cacheprovider tests/unit/test_the_pool_never_holds_more_than_its_ceiling.py -k "1663_a_give_back"
3 passed, 206 deselected in 0.24s
```

The page lists `drain_back` as a `refills` cause and defines it nowhere; its `drain` and `repaid` rows (`:144`-`:145`)
describe a first refill and a later landing, not the give-back of tokens a client returned to a proxy after the drain
had parked them.

## Decomposition

surfaces: `docs/design/jobserver-protocol.md` (`claimed` row, the `refills` sentence at :292-293), `tools/jobserver/broker.py:291-306`
guards: none reads the row
gap: a third path out of `unclaimed` with a cause the page never defines
track: judgement — the sentence is written from `_book_drain`, and `UX-1725`'s fix touches the same row

## Required Fix

The `claimed` row (or a sentence under the `refills` list) says: unclaimed tokens end as a claim, an expiry, or a later
drain's read-back within the proxy's room, which books `drain_back`; bytes past the room are `surplus`. Written with
`UX-1725` so the row is edited once.

## Out of Scope

The expiry sentence itself (`UX-1725`); the broker's mechanism.

## Acceptance Test

`grep -n "drain_back" docs/design/jobserver-protocol.md` reaches a sentence that says when a drain books it and from
which debt.
