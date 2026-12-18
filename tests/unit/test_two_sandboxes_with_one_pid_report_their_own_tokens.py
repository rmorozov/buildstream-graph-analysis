"""UX-1451 review: the per-element token table joined wrapper rows on the
bare pid, so two sandboxes whose holders were both pid 5 of their own
namespace reported as one element, and one's release closed the other's
interval. Rows as the wrapper writes them; the pid map names B, as the
trace's latest pid 5 would.
"""

from tools.jobserver.ledger import summarize_jobserver_tokens_by_element


def _row(event, inv, element, tokens, t, pidns=None):
    row = {"event": event, "tool": "ld.lld", "pid": 5, "tokens": tokens, "t": t, "inv": inv}
    return row | {"pidns": pidns or f"pid:[{inv}]"} | ({"element": element} if element else {})


def test_each_sandbox_reports_its_own_holder():
    rows = [
        _row("acquire", "100", "a.bst", 2, 1.0),
        _row("acquire", "200", "b.bst", 3, 2.0),
        _row("release", "100", "a.bst", 2, 3.0),
        _row("release", "200", "b.bst", 3, 4.0),
    ]
    by_element, unmapped = summarize_jobserver_tokens_by_element(rows, {5: "b.bst"})
    assert unmapped == 0
    assert by_element["a.bst"]["tokens_held_max"] == 2
    assert by_element["a.bst"]["tokens_held_series"] == [[1_000_000, 2], [3_000_000, 0]]
    assert by_element["b.bst"]["tokens_held_max"] == 3
    assert by_element["b.bst"]["tokens_held_series"] == [[2_000_000, 3], [4_000_000, 0]]


def test_one_release_closes_only_its_own_holder():
    rows = [
        _row("acquire", "100", "a.bst", 2, 1.0),
        _row("acquire", "200", "a.bst", 3, 2.0),
        _row("release", "100", "a.bst", 2, 3.0),
        _row("release", "200", "a.bst", 3, 4.0),
    ]
    by_element, _ = summarize_jobserver_tokens_by_element(rows, {})
    assert by_element["a.bst"]["tokens_held_series"] == [[1_000_000, 2], [2_000_000, 5], [3_000_000, 3], [4_000_000, 0]]
    assert by_element["a.bst"]["tokens_series_open"] == 0


def test_a_sandboxed_row_naming_no_element_is_unmapped_not_the_maps():
    rows = [_row("acquire", "100", "", 2, 1.0)]
    assert summarize_jobserver_tokens_by_element(rows, {5: "b.bst"}) == ({}, 1)


def test_a_host_row_still_joins_on_the_pid_map():
    rows = [{"event": "acquire", "tool": "ld.lld", "pid": 5, "tokens": 2, "t": 1.0}]
    by_element, unmapped = summarize_jobserver_tokens_by_element(rows, {5: "b.bst"})
    assert (unmapped, by_element["b.bst"]["tokens_held_max"]) == (0, 2)
