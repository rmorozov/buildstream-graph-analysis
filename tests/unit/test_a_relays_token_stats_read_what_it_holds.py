"""UX-1553: a relay writes one 1-token row per parent token; its per-element token stats sum the rows it holds
open, as the width series does - a `-j4` relay holding 3 reads `tokens_held_max` 3 and `tokens_series_open` 3."""

import pytest

from tools.jobserver.ledger import summarize_jobserver_tokens_by_element


def _row(event, t, tool="make-relay", pid=7, tokens=1):
    row = {"event": event, "tool": tool, "pid": pid, "inv": "i", "pidns": "p", "tokens": tokens, "t": t}
    row["element"] = "w.bst"
    return row if tool != "make-relay" else {**row, "subpool": "15:9", "width": 4}


def _record(rows):
    return summarize_jobserver_tokens_by_element(rows, {})[0]["w.bst"]


@pytest.mark.parametrize("late", [False, True], ids=["streamed", "rebuilt"])
def test_a_relay_holding_three_reads_three(late):
    rows = [_row("acquire", 10.0 + n) for n in range(3)]
    if late:  # written behind 40 later rows: the element's series is rebuilt by `_width_series`
        rows = [_row("acquire", 300.0 + n, tool="ninja", pid=100 + n) for n in range(40)] + rows
    record = _record(rows)
    assert record["tokens_held_max"] == 3, record
    assert record["tokens_series_open"] == 3 + 40 * late, record


def test_a_relay_that_gave_back_reads_its_peak_once():
    rows = [_row("acquire", 10.0 + n) for n in range(3)] + [_row("release", 20.0 + n) for n in range(3)]
    rows += [_row("acquire", 30.0), _row("release", 31.0)]
    record = _record(rows)
    assert (record["tokens_held_max"], record["tokens_held_p50"]) == (3, 2.0), record
    assert "tokens_series_open" in record and record["tokens_series_open"] == 0, record


def test_a_wrapper_still_reads_one_hold_per_acquire():
    rows = [_row("acquire", 1.0, tool="ninja", tokens=2), _row("release", 2.0, tool="ninja", tokens=2)]
    rows += [_row("acquire", 3.0, tool="ninja", tokens=4)]
    record = _record(rows)
    assert (record["tokens_held_max"], record["tokens_held_p50"], record["tokens_series_open"]) == (4, 3.0, 1), record


@pytest.mark.parametrize("late", [False, True], ids=["streamed", "rebuilt"])
@pytest.mark.parametrize("order", [[10, 12, 11, 13], [12, 10, 11, 13]], ids=["acq-rel-acq-rel", "release-first"])
def test_a_relays_hold_is_summed_in_t_order_not_file_order(order, late):
    """Rows written out of `t` order: acquires at 10 and 11, releases at 12 and 13, hold 2 at once, as the series says."""
    event = {10: "acquire", 11: "acquire", 12: "release", 13: "release"}
    rows = [_row(event[t], float(t)) for t in order]
    if late:  # behind 40 later rows: the element's series is rebuilt by `_width_series`
        rows = [_row("acquire", 300.0 + n, tool="ninja", pid=100 + n) for n in range(40)] + rows
    record = _record(rows)
    peak = max(width for t, width in record["tokens_held_series"] if t < 100_000_000)
    assert (record["tokens_held_max"], peak) == (2, 2), record
