"""UX-1584: a relay row costs each ledger reader O(1) amortized, and a closing row the holds it closes, whatever the
holds open on its key - the same rows timed on CPU (UX-1670) over 16 and over 4096 open holds, of one element or
each of its own (review: the verifier's and breaker's E=2048 on one key)."""

import json
import time

import pytest

from tools.jobserver import audit, ledger

KEY = {"pid": 4242, "inv": "", "pidns": "pid:[4026531836]", "tool": "make", "subpool": "8:1234@4", "t": 1.0}
ROWS = 20000
BOUND = 3  # 0.9-1.3x read here; a row costing every open hold reads 20x and more


def _rows(shape, held, spread):
    """`held` one-token holds of a.bst's relay - or of `held` elements, `spread` - then `ROWS` rows: a.bst's own
    acquire/release, or b.bst's acquire and the audit row closing it."""
    opened = [
        {"event": "acquire", "tokens": 1, "element": f"e{i}.bst" if spread else "a.bst"} | KEY for i in range(held)
    ]
    rows = []
    for i in range(ROWS // 2):
        if shape == "relay":
            rows += [
                {"event": "acquire", "tokens": 1, "element": "a.bst"} | KEY,
                {"event": "release", "tokens": 1} | KEY,
            ]
        else:
            seq = held + i + 1  # the tail's `seq` of b.bst's acquire just written
            rows += [
                {"event": "acquire", "tokens": 1, "element": "b.bst"} | KEY,
                {"event": shape, "tokens": 1, "of": "b.bst", "seq": seq, "element": "b.bst"} | KEY,
            ]
    return opened, rows


def _tail(tmp_path, opened, rows):
    path = tmp_path / f"ledger-{len(opened)}.jsonl"
    path.write_text("".join(json.dumps(row) + "\n" for row in opened))
    tail = audit._HolderTail(str(path))
    tail.refresh()
    with path.open("a", encoding="utf-8") as handle:
        handle.write("".join(json.dumps(row) + "\n" for row in rows))
    start = time.process_time()
    held = tail.refresh()
    took = time.process_time() - start
    path.unlink()
    assert held is not None and [tokens for _tool, tokens, _element in held.values()] == [len(opened)]
    return took


def _pairing(_tmp_path, opened, rows):
    pairing = ledger._Pairing(None)
    for i, row in enumerate(opened):
        list(pairing.take(i, row))
    start = time.process_time()
    for i, row in enumerate(rows, len(opened)):
        list(pairing.take(i, row))
    took = time.process_time() - start
    assert sum(len(held) for owners in pairing.opens.values() for held in owners.values()) == len(opened)
    return took


@pytest.mark.parametrize("spread", [False, True], ids=["one-element", "an-element-each"])
@pytest.mark.parametrize("shape", ["relay", "closed", "leaked"])
@pytest.mark.parametrize("reader", [_tail, _pairing], ids=["holder-tail", "pairing"])
def test_a_rows_cost_is_the_same_over_16_or_4096_open_holds(tmp_path, reader, shape, spread):
    few, many = (min(reader(tmp_path, *_rows(shape, held, spread)) for _ in range(3)) for held in (16, 4096))
    assert many < BOUND * max(few, 0.01), f"{ROWS} {shape} rows: {few:.3f} s over 16 holds, {many:.3f} s over 4096"
