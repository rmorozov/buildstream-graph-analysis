"""`UX-1514`: the report's `jobserver_holds` reads each tool's and element's hold seconds off acquire/release pairs."""

import json

from tools.jobserver import report_block, summarize_jobserver_holds


def _row(event, pid, t, *, inv="i", pidns="n1", tool="make", element="e1", tokens=2):
    return {
        "event": event,
        "tool": tool,
        "pid": pid,
        "tokens": tokens,
        "t": t,
        "inv": inv,
        "pidns": pidns,
        "element": element,
    }


_CAPTURE = {
    "jobserver": 4,
    "jobserver_seed": 3,
    "jobserver_auth": "fd",
    "jobserver_pool_mode": "dynamic",
    "capacity": 4,
    "jobserver_ledger_path": None,
    "jobserver_status_path": None,
    "plan_path": None,
    "broker_status_path": None,
    "element_kinds_present": True,
    "jobserver_decisions_path": None,
    "jobserver_wrappers": None,
    "pid_to_element": {},
    "tool_pids": {},
    "element_ends": {},
    "psi_withdraw_counter": lambda _path: 0,
}


def _pair(pid, start, end, **kw):
    return [_row("acquire", pid, start, **kw), _row("release", pid, end, **kw)]


def _three_holds():
    # pid 7 in two namespaces, overlapping, the second released first; pid 9 untimed (`date` failed, t 0).
    return [
        _row("acquire", 7, 100.0, pidns="n1", element="e1"),
        _row("acquire", 7, 101.0, pidns="n2", element="e2"),
        _row("release", 7, 102.0, pidns="n2", element="e2"),
        _row("release", 7, 105.0, pidns="n1", element="e1"),
        *_pair(9, 0, 0, pidns="n3", element="e3"),
    ]


def test_three_known_holds_read_back_their_percentiles_and_peak():
    holds = summarize_jobserver_holds(_three_holds())
    make = holds["by_tool"]["make"]
    assert (make["holds"], make["p50_s"], make["p95_s"], make["max_s"], make["peak_holders"]) == (2, 3.0, 5.0, 5.0, 2)
    assert (make["untimed"], make["audited"]) == (1, 0)
    assert {name: (hold["max_s"], hold["peak_holders"]) for name, hold in holds["by_element"].items()} == {
        "e1": (5.0, 1),
        "e2": (1.0, 1),
        "e3": (None, 0),
    }
    assert holds["by_element"]["e3"]["untimed"] == 1


def test_p95_is_nearest_rank_and_not_the_max():
    rows = [row for n in range(1, 21) for row in _pair(n, n * 100.0, n * 100.0 + n)]
    hold = summarize_jobserver_holds(rows)["by_tool"]["make"]
    assert (hold["p50_s"], hold["p95_s"], hold["max_s"], hold["peak_holders"]) == (10.5, 19.0, 20.0, 1)


def test_a_reused_pid_keeps_both_holds():
    rows = [
        _row("acquire", 7, 100.0),
        _row("acquire", 7, 101.0),
        _row("release", 7, 102.0),
        _row("release", 7, 103.0),
    ]
    hold = summarize_jobserver_holds(rows)["by_tool"]["make"]  # UX-1583: each release closes the newest
    assert (hold["holds"], hold["p50_s"], hold["max_s"], hold["peak_holders"]) == (2, 2.0, 3.0, 2)


def test_an_audit_closed_hold_is_counted_apart_and_a_zero_token_acquire_is_no_hold():
    rows = [
        _row("acquire", 7, 100.0),
        _row("leaked", 7, 160.0),
        _row("acquire", 8, 100.0, tokens=0),
        _row("release", 8, 101.0, tokens=0),
        _row("acquire", 9, 100.0),
        {"event": "leaked", "pid": None, "tokens": 1, "t": 170.0, "element": "e1"},
    ]
    hold = summarize_jobserver_holds(rows)["by_tool"]["make"]
    assert (hold["holds"], hold["audited"], hold["p50_s"], hold["max_s"]) == (0, 1, None, None)


def test_two_tools_and_a_pid_map_for_a_row_without_an_element():
    rows = [
        *_pair(7, 10.0, 12.0, tool="ninja", element="e1"),
        *_pair(8, 20.0, 21.0, tool="make", element=None, inv="", pidns=""),
    ]
    holds = summarize_jobserver_holds(rows, {8: "e2"})
    assert {tool: hold["max_s"] for tool, hold in holds["by_tool"].items()} == {"ninja": 2.0, "make": 1.0}
    assert holds["by_element"]["e2"]["max_s"] == 1.0


def test_the_report_block_carries_the_holds(tmp_path):
    ledger = tmp_path / "jobserver_ledger.jsonl"
    ledger.write_text("".join(json.dumps(row) + "\n" for row in _three_holds()))
    capture = {**_CAPTURE, "jobserver_ledger_path": str(ledger)}
    assert report_block(capture)["jobserver_holds"] == summarize_jobserver_holds(_three_holds())
    assert report_block({**capture, "jobserver_ledger_path": None}).get("jobserver_holds") is None


def test_rows_out_of_file_order_pair_in_t_order():
    rows = [_row("release", 7, 105.0), _row("acquire", 7, 100.0)]
    holds = summarize_jobserver_holds(rows)
    assert (holds["by_tool"]["make"]["holds"], holds["by_tool"]["make"]["max_s"], holds["unpaired"]) == (1, 5.0, 0)


def test_a_clock_step_is_counted_unpaired_and_open_not_dropped():
    holds = summarize_jobserver_holds([_row("acquire", 7, 5.0), _row("release", 7, 3.0)])
    make = holds["by_tool"]["make"]
    assert (holds["unpaired"], make["holds"], make["open"], make["max_s"]) == (1, 0, 1, None)


def test_the_longest_holds_are_reported_as_lower_bounds():
    rows = [
        *_pair(1, 100.0, 102.0),
        _row("acquire", 7, 100.0),
        _row("leaked", 7, 160.0),
        _row("acquire", 8, 105.0, element="e2"),
        *_pair(9, 110.0, 120.0),
    ]
    holds = summarize_jobserver_holds(rows)
    make = holds["by_tool"]["make"]
    assert (make["holds"], make["max_s"], make["p95_s"]) == (2, 10.0, 10.0)
    assert (make["audited"], make["audited_lower_bound_s"]) == (1, 60.0)
    assert (make["open"], make["open_lower_bound_s"]) == (1, 55.0)
    assert holds["by_element"]["e2"]["open_lower_bound_s"] == 55.0
    assert holds["by_element"]["e1"]["open"] == 0 and holds["by_element"]["e1"]["open_lower_bound_s"] is None


def test_a_malformed_row_is_counted_and_never_raises_from_the_report(tmp_path):
    bad = [
        _row("acquire", 20, "abc"),
        _row("acquire", 21, float("nan")),
        _row("release", 22, float("inf")),
        _row("acquire", [1], 5.0),
        _row("acquire", 23, 5.0, tool=["make"]),
        _row("release", 24, 5.0, element={"x": 1}),
    ]
    rows = [*_pair(7, 100.0, 103.0), *bad]
    holds = summarize_jobserver_holds([*rows, "not a row"])
    assert (holds["malformed"], holds["by_tool"]["make"]["holds"], holds["by_tool"]["make"]["max_s"]) == (7, 1, 3.0)
    ledger = tmp_path / "jobserver_ledger.jsonl"
    ledger.write_text("".join(json.dumps(row) + "\n" for row in rows))
    block = report_block({**_CAPTURE, "jobserver_ledger_path": str(ledger)})
    assert block["jobserver_holds"]["malformed"] == 6
    assert block["jobserver_holds"]["by_tool"]["make"]["max_s"] == 3.0
