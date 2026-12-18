"""UX-1722: a wrapper audit's `leaked` row with a `shortfall` leaves the unpaid rest open in both readers.
`ledger._Pairing` closed the whole hold and never read `shortfall`; `audit._HolderTail` re-opens the rest
(`UX-1457`), so the two named different open holds. f2 is the round-195 repro, f2b the order case.
"""

import json

from tools.jobserver import audit as audit_mod
from tools.jobserver import ledger as ledger_mod

KEY = {"pid": 5, "inv": "300", "pidns": "pid:[9]"}


def _append(ledger, rows, tail=None):
    for row in rows:
        with ledger.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(row) + "\n")
        if tail is not None:
            tail.refresh()


def _pairing_open(ledger):
    """`_paired_holds`' open holds as `(acquire ordinal, tokens)`, in its order - its key counts from 0."""
    *_, end = ledger_mod._paired_holds(ledger_mod.LedgerRows(str(ledger)), None)
    return [(hold[2] + 1, hold[3]) for hold in end[4]]


def test_a_shortfall_leaves_one_two_token_hold_open_in_every_reader(tmp_path):
    """f2: acquire 3, then `leaked` 1 with `shortfall` 2: the tail (incremental and fresh) and the pairing each
    name one open hold, acquire 1 with 2 tokens."""
    ledger = tmp_path / "ledger.jsonl"
    rows = [
        KEY | {"event": "acquire", "tool": "make", "tokens": 3, "element": "a.bst", "t": 1.0},
        KEY | {"event": "leaked", "tool": "make", "tokens": 1, "seq": 1, "of": "a.bst", "shortfall": 2, "t": 2.0},
    ]
    tail = audit_mod._HolderTail(str(ledger))
    _append(ledger, rows, tail)
    fresh = audit_mod._HolderTail(str(ledger))
    fresh.refresh()
    held = (5, "300", "pid:[9]")
    assert tail.outstanding == {held: ("make", 2, "a.bst")}
    assert fresh.outstanding == {held: ("make", 2, "a.bst")}
    assert {(seq, tokens) for seq, tokens, *_ in tail.holds[held]} == {(1, 2)}
    assert _pairing_open(ledger) == [(1, 2)]
    summary = ledger_mod.summarize_jobserver_holds(rows)["by_tool"]["make"]
    assert (summary["audited"], summary["open"]) == (0, 1)  # the rest is open, not also audited


def test_two_holds_then_a_later_acquire_keep_one_open_order_in_both_readers(tmp_path):
    """f2b: acquires 1 and 2, `leaked` 1 with `shortfall` 2 at `seq` 2, then acquire 1: the open holds, in order,
    are acquire 2 with 2 tokens, then acquire 3 with 1, in the tail and in the pairing."""
    ledger = tmp_path / "ledger.jsonl"
    rows = [
        KEY | {"event": "acquire", "tool": "make", "tokens": 1, "element": "a.bst", "t": 1.0},
        KEY | {"event": "acquire", "tool": "make", "tokens": 2, "element": "a.bst", "t": 1.5},
        KEY | {"event": "leaked", "tool": "make", "tokens": 1, "seq": 2, "of": "a.bst", "shortfall": 2, "t": 2.0},
        KEY | {"event": "acquire", "tool": "make", "tokens": 1, "element": "a.bst", "t": 2.5},
    ]
    _append(ledger, rows)
    tail = audit_mod._HolderTail(str(ledger))
    tail.refresh()
    held = (5, "300", "pid:[9]")
    assert [(seq, tokens) for seq, tokens, *_ in tail.holds[held]] == [(2, 2), (3, 1)]
    assert _pairing_open(ledger) == [(2, 2), (3, 1)]


def _open_in_both(ledger, rows):
    """The tail's open holds and `_paired_holds`' end as sorted `(acquire ordinal, tokens)`: each reader's answer."""
    _append(ledger, rows)
    tail = audit_mod._HolderTail(str(ledger))
    tail.refresh()
    held = (5, "300", "pid:[9]")
    return sorted((seq, tokens) for seq, tokens, *_ in tail.holds.get(held, [])), sorted(_pairing_open(ledger))


def test_a_rest_keeps_its_acquires_place_for_a_newest_first_release(tmp_path):
    """Case 1: acquire b 3, acquire a 2, `leaked` of a at `seq` 2 with 0 tokens and shortfall 2, then a release of
    1 token: it closes a's rest, the newest, so b's 3 tokens stay open in both readers."""
    rows = [
        KEY | {"event": "acquire", "tool": "make", "tokens": 3, "element": "b.bst", "t": 1.0},
        KEY | {"event": "acquire", "tool": "make", "tokens": 2, "element": "a.bst", "t": 2.0},
        KEY | {"event": "leaked", "tool": "make", "tokens": 0, "seq": 2, "of": "a.bst", "shortfall": 2, "t": 3.0},
        KEY | {"event": "release", "tool": "make", "tokens": 1, "t": 4.0},
    ]
    assert _open_in_both(tmp_path / "ledger.jsonl", rows) == ([(1, 3)], [(1, 3)])


def test_a_rest_at_the_first_acquire_stays_first_for_a_newest_first_release(tmp_path):
    """Case 2: acquire a 2, acquire b 1, `leaked` of a at `seq` 1 with 0 tokens and shortfall 2, then a release of
    1 token: it closes b, the newest, so a's rest (2 tokens) stays open in both readers."""
    rows = [
        KEY | {"event": "acquire", "tool": "make", "tokens": 2, "element": "a.bst", "t": 1.0},
        KEY | {"event": "acquire", "tool": "make", "tokens": 1, "element": "b.bst", "t": 2.0},
        KEY | {"event": "leaked", "tool": "make", "tokens": 0, "seq": 1, "of": "a.bst", "shortfall": 2, "t": 3.0},
        KEY | {"event": "release", "tool": "make", "tokens": 1, "t": 4.0},
    ]
    assert _open_in_both(tmp_path / "ledger.jsonl", rows) == ([(1, 2)], [(1, 2)])


def test_a_shortfall_row_without_a_seq_pairs_as_the_tail_and_main_do(tmp_path):
    """Fixture I: two 1-token holds, then `leaked` of a with 0 tokens and shortfall 1 and no `seq`. The tail reads
    every hold of `of` as through it and re-opens the newest: one 1-token hold, audited 1 (main's answer too)."""
    ledger = tmp_path / "ledger.jsonl"
    rows = [
        KEY | {"event": "acquire", "tool": "make", "tokens": 1, "element": "a.bst", "t": 1.0},
        KEY | {"event": "acquire", "tool": "make", "tokens": 1, "element": "a.bst", "t": 2.0},
        KEY | {"event": "leaked", "tool": "make", "tokens": 0, "of": "a.bst", "shortfall": 1, "t": 3.0},
    ]
    assert _open_in_both(ledger, rows) == ([(2, 1)], [(2, 1)])
    summary = ledger_mod.summarize_jobserver_holds(rows)["by_tool"]["make"]
    assert (summary["audited"], summary["open"]) == (1, 1)


def test_three_holds_keep_the_rest_in_its_acquires_order(tmp_path):
    """Fixture E: three 1-token holds, then `leaked` of a at `seq` 2 with 1 token and shortfall 1: the rest is
    acquire 2, and the open holds are acquire 2 then acquire 3 in the tail and in the pairing alike."""
    ledger = tmp_path / "ledger.jsonl"
    rows = [KEY | {"event": "acquire", "tool": "make", "tokens": 1, "element": "a.bst", "t": 1.0 + n} for n in range(3)]
    rows.append(
        KEY | {"event": "leaked", "tool": "make", "tokens": 1, "seq": 2, "of": "a.bst", "shortfall": 1, "t": 5.0}
    )
    _append(ledger, rows)
    tail = audit_mod._HolderTail(str(ledger))
    tail.refresh()
    held = (5, "300", "pid:[9]")
    assert [(seq, tokens) for seq, tokens, *_ in tail.holds[held]] == [(2, 1), (3, 1)]
    assert _pairing_open(ledger) == [(2, 1), (3, 1)]
