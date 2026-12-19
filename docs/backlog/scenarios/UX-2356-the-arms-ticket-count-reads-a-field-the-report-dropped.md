# UX-2356: the arms' ticket count reads a field the report dropped

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** lane Q's container reading for `UX-2221` (round 231, 2026-12-19) | **Serves:** R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

`graviton_arms.sh`'s `shares()` prints `tickets %d` as the count of `jobserver_ledger` rows with `"from": "ticket"`.
`plane2/v4` dropped the raw `jobserver_ledger` (`UX-1524`), so the count is 0 whatever the controller booked:

```text
bga capture run --jobserver auto --jobserver-capacity 1 --bst-patch jobserver . cap1.json -- bst --builders 32 build all.bst
python3 -c "json.load(open('cap1.json')).get('jobserver_ledger')"  ->  None
```

The `tickets 0` that run 50519651313 printed for `patched32` is therefore unmeasured, not a zero.

## Decomposition

surfaces: `tools/jobserver/ledger.py`, `tools/bst_native_build_tracer.py`, `examples/11-serial-giant/graviton_arms.sh`
guards: a ledger with one `from: ticket` row reports 1 through the capture's report and the arms line
gap: the arms read a key the report no longer carries
track: bounded: publish `tickets_booked` in `jobserver_pool` beside `leaks`, read it in `shares()`

## Required Fix

Publish the controller's booked-ticket count in the report and read it there.

## Out of Scope

Whether real bst ever spends a ticket on a CPU cause (under the patch a CPU withdraw needs pool + 1 > capacity).

## Acceptance Test

A capture whose ledger holds one ticket row prints `tickets 1` on the arms line; with the key removed it reds.
