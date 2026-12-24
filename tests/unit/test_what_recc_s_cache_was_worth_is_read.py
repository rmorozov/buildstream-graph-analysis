"""UX-3272, UX-3273: failed lookups, recc's wait on its cache, the CPU saved, and which hits came from the server."""

import argparse
import json
from types import SimpleNamespace

import pytest

from bga.findings import _plane2_findings
from tools import bst_native_build_tracer as tracer
from tools.native_trace import recc_cost, recc_statsd, recc_worth

from .test_recc_hits_and_misses_are_read_per_element import EL, _hit, _invocation, _log, _miss, _statsd

DEPS = "recc.input_size_bytes:531|c\nrecc.compiler_deps:9|ms\n"
HIT = f"recc.query_action_cache:3|ms\nrecc.action_cache_hit:1|c\nrecc.download_blobs:2|ms\n{DEPS}"
MISS = (
    f"recc.query_action_cache:4|ms\nrecc.action_cache_miss:1|c\n{DEPS}recc.execute_local_with_action_result:104|ms\n"
    "recc.find_missing_blobs:5|ms\nrecc.upload_missing_local_build_output_blobs:6|ms\n"
)
FAILED = f"recc.query_action_cache:900|ms\n{DEPS}recc.execute_local_with_action_result:104|ms\n"
SERVER = {
    "addresses": ["http://cache:9092"],
    "new_results": 2,
    "gone_results": 0,
    "other_builds": 0,
    "host_rx_bytes": 4096,
    "host_tx_bytes": 0,
    "stall_ms": 0,
    "stalled_compiles": 0,
    "elsewhere": False,
}


def _report(tmp_path, text, procs, server=None):
    bind = _statsd(tmp_path, "7-99", text)
    if server is not None:
        (tmp_path / "bind" / recc_worth.SERVER_FILE).write_text(json.dumps(server))
    inv = _invocation(tmp_path, recc_metrics="file", recc_nonce="7-99")
    recc_cost.write_sidecar(bind, inv, tracer.regular_file)
    return tracer.load_and_summarize(_log(tmp_path, procs), invocation_log_path=inv)


def _worth(report):
    found = _plane2_findings(SimpleNamespace(plane2_report=report))
    return next((f for f in found if f["id"] == "recc-cache-worth"), None)


def test_a_lookup_that_failed_is_counted_and_the_wait_is_summed(tmp_path):
    report = _report(tmp_path, HIT * 2 + MISS + FAILED * 3, _miss(100, 1))
    assert report["recc"][EL]["network"] == {
        "lookups": 6, "lookup_failed": 3, "lookup_ms": 2710, "fetch_ms": 4, "upload_ms": 11, "uploads": 1
    }  # fmt: skip
    finding = _worth(report)
    assert finding["severity"] == "medium" and finding["title"].startswith("3 of 6 recc cache lookups failed")
    assert "2.7 s in lookups" in finding["detail"][0] and "knows no server" in finding["step"]["text"]


def test_failed_lookups_of_a_build_elsewhere_blame_no_server_that_was_not_asked(tmp_path):
    finding = _worth(_report(tmp_path, HIT + MISS + FAILED, _miss(100, 1), {**SERVER, "elsewhere": True}))
    assert "http" not in finding["title"] and "knows no server" in finding["step"]["text"]


def test_failed_lookups_name_the_server_they_were_sent_to(tmp_path):
    finding = _worth(_report(tmp_path, HIT + MISS + FAILED, _miss(100, 1), SERVER))
    assert finding["title"].endswith("no cache answered at http://cache:9092")
    assert "bga doctor" in finding["step"]["text"]


def test_a_cache_that_cost_more_than_it_saved_says_so(tmp_path):
    assert "more CPU than it saved" in _worth(_report(tmp_path, HIT + MISS, _hit(100, 1) + _miss(200, 3)))["title"]


def test_what_ran_on_a_farm_is_no_shared_hit(tmp_path):
    remote = (
        f"recc.query_action_cache:4|ms\nrecc.action_cache_miss:1|c\n{DEPS}recc.execute_remote_with_action_result:9|ms\n"
    )
    report = _report(tmp_path, HIT + remote, _hit(100, 1) + _miss(200, 3), SERVER)
    assert report["recc_server"]["shared_hits"] == 1


def test_a_report_from_before_priced_by_keeps_its_own_price():
    report = {"recc": {EL: {"metrics": {"hits": 1}, "avoided_cpu_us": 5}}}
    recc_worth.price_from(report, {EL: {"compile_cpu_us": 9, "compile_runs": 1}})
    assert report["recc"][EL]["avoided_cpu_us"] == 5


def test_with_nothing_failed_the_finding_is_information(tmp_path):
    finding = _worth(_report(tmp_path, HIT + MISS, _hit(100, 1) + _miss(200, 3)))
    assert finding["severity"] == "info" and "failed" not in finding["title"]


def test_the_saving_is_net_of_recc_and_its_dependency_runs(tmp_path):
    block = _report(tmp_path, HIT + MISS, _hit(100, 1) + _miss(200, 3))["recc"][EL]
    assert block["priced_by"] == "own" and block["avoided_cpu_us"] == 15000
    assert block["saved_cpu_us"] == 15000 - block["recc_cpu_us"] - block["deps_cpu_us"] < 0


def test_an_all_hit_element_is_unpriced_until_an_earlier_report_prices_it(tmp_path):
    report = _report(tmp_path, HIT, _hit(100, 1))
    block = report["recc"][EL]
    assert (block["avoided_cpu_us"], block["saved_cpu_us"], block["priced_by"]) == (None, None, None)
    finding = _worth(report)
    assert finding["evidence"]["unpriced"] == [EL] and finding["evidence"]["saved_cpu_us"] is None
    assert "--recc-price-from" in finding["step"]["text"]
    recc_worth.price_from(report, {EL: {"compile_cpu_us": 9_000_000, "compile_runs": 3}})
    assert (block["avoided_cpu_us"], block["priced_by"]) == (3_000_000, "earlier")
    assert _worth(report)["evidence"]["saved_cpu_us"] == block["saved_cpu_us"] > 0


def test_an_earlier_report_never_reprices_an_element_with_compiles_of_its_own(tmp_path):
    report = _report(tmp_path, HIT + MISS, _hit(100, 1) + _miss(200, 3))
    recc_worth.price_from(report, {EL: {"compile_cpu_us": 9_000_000, "compile_runs": 1}})
    assert report["recc"][EL]["priced_by"] == "own" and report["recc"][EL]["avoided_cpu_us"] == 15000


def test_the_report_command_prices_a_saved_report(tmp_path, capsys):
    now, was = tmp_path / "now.json", tmp_path / "was.json"
    now.write_text(json.dumps(_report(tmp_path, HIT, _hit(100, 1))))
    earlier = _report(tmp_path, MISS, _miss(100, 1))
    was.write_text(json.dumps(earlier))
    assert tracer.main(["report", str(now), "--json", "--recc-price-from", str(was)]) == 0
    assert json.loads(capsys.readouterr().out)["recc"][EL]["avoided_cpu_us"] == 15000
    was.write_text(json.dumps({}))
    with pytest.raises(SystemExit):
        tracer.main(["report", str(now), "--recc-price-from", str(was)])
    assert "no `recc` block" in capsys.readouterr().err


def test_an_older_sidecar_leaves_the_network_unread_never_zero(tmp_path):
    inv = _invocation(tmp_path, recc_metrics="file", recc_nonce="7-99")
    row = {"nonce": "7-99", "blocks": 1, **dict.fromkeys(recc_cost.PUBLISHED, 0), "hits": 1}
    with open(recc_cost.sidecar_path(inv), "w") as out:
        out.write(json.dumps(row) + "\n")
    report = tracer.load_and_summarize(_log(tmp_path, _hit(100, 1)), invocation_log_path=inv)
    assert report["recc"][EL]["metrics"]["hits"] == 1 and report["recc"][EL]["network"] is None
    assert _worth(report) is None


def test_a_new_result_recc_did_not_make_came_from_the_server(tmp_path):
    report = _report(tmp_path, HIT + MISS, _hit(100, 1) + _miss(200, 3), SERVER)
    assert (report["recc_server"]["shared_hits"], report["recc_server"]["unread"]) == (1, None)
    assert "recc_metrics_unattributed" not in report
    detail = "\n".join(_worth(report)["detail"])
    assert "http://cache:9092: 1 hit this machine did not hold, if only recc writes" in detail and "4.0K in" in detail


def test_a_failed_lookup_that_was_compiled_and_uploaded_is_no_shared_hit(tmp_path):
    text = HIT + FAILED + "recc.upload_missing_local_build_output_blobs:6|ms\n"
    report = _report(tmp_path, text, _hit(100, 1) + _miss(200, 3), SERVER)
    assert report["recc_server"]["shared_hits"] == 1


@pytest.mark.parametrize(
    ("server", "why"),
    [
        ({"other_builds": 1}, "another build"),
        ({"elsewhere": True}, "another cache"),
        ({"gone_results": 4}, "4 results left"),
        ({"new_results": None}, "could not be listed"),
        ({"new_results": 9}, "do not fit"),
        ({"new_results": 0}, "do not fit"),
    ],
)
def test_shared_hits_that_cannot_be_told_are_unread_with_the_reason(tmp_path, server, why):
    got = _report(tmp_path, HIT + MISS, _hit(100, 1) + _miss(200, 3), {**SERVER, **server})["recc_server"]
    assert got["shared_hits"] is None and why in got["unread"]
    assert why in "\n".join(_worth({"recc": {}, "recc_server": {**got, "stall_ms": 9000}})["detail"])


def test_without_recc_s_metrics_the_shared_hits_are_unread(tmp_path):
    report = _report(tmp_path, "", _hit(100, 1), SERVER)
    assert report["recc_server"]["shared_hits"] is None and "redirect" in report["recc_server"]["unread"]


def test_no_server_no_block(tmp_path):
    assert "recc_server" not in _report(tmp_path, HIT, _hit(100, 1))


def test_a_stall_leads_the_finding_and_names_the_server(tmp_path):
    report = _report(tmp_path, "", _hit(100, 1), {**SERVER, "stall_ms": 24_000, "stalled_compiles": 4})
    finding = _worth(report)
    assert finding["severity"] == "medium"
    assert finding["title"] == "Nothing compiled while 4 compiles waited 24.0 s for the cache at http://cache:9092"


def test_a_line_that_did_not_parse_leaves_the_network_unread(tmp_path):
    report = _report(tmp_path, HIT + "recc.query_action_cache:1.5|c\n", _hit(100, 1), SERVER)
    assert report["recc"][EL]["metrics"]["unparsed_lines"] and report["recc"][EL]["network"] is None


def test_compiles_a_signal_ended_price_nothing(tmp_path):
    cut = [(pid, up, at, end if pid in (401, 402) else None, cmd, cpu) for pid, up, at, end, cmd, cpu in _miss(400, 7)]
    block = _report(tmp_path, HIT, _hit(100, 1) + cut)["recc"][EL]
    assert block["compile_runs"] == 1 and block["compile_cpu_us"] == 0 and block["metrics"]["hits"] == 1
    assert block["saved_cpu_us"] is None and block["priced_by"] is None


def _two_sandboxes(tmp_path, second):
    bind = _statsd(tmp_path, "7-99", HIT + MISS)
    _statsd(tmp_path, "7-98", second)
    (tmp_path / "bind" / recc_worth.SERVER_FILE).write_text(json.dumps({**SERVER, "new_results": 3}))
    inv = _invocation(tmp_path, recc_metrics="file", recc_nonce="7-99")
    recc_cost.write_sidecar(bind, inv, tracer.regular_file)
    return tracer.load_and_summarize(_log(tmp_path, _hit(100, 1) + _miss(200, 3)), invocation_log_path=inv)


def test_two_sandboxes_that_uploaded_make_the_shared_hits_a_floor(tmp_path):
    """One action compiled in both at once is two uploads and one new name."""
    report = _two_sandboxes(tmp_path, HIT + MISS)
    assert (report["recc_server"]["shared_hits"], report["recc_server"]["at_least"]) == (1, True)
    assert "at least 1 hit" in "\n".join(_worth(report)["detail"])


@pytest.mark.parametrize(("new", "want"), [(3, (1, True)), (4, (2, False))])
def test_two_uploads_in_one_sandbox_make_a_floor_until_every_hit_is_shared(tmp_path, new, want):
    server = {**SERVER, "new_results": new}
    read = _report(tmp_path, HIT * 2 + MISS * 2, _hit(100, 1) + _miss(200, 3), server)["recc_server"]
    assert (read["shared_hits"], read["at_least"]) == want


def test_one_upload_makes_it_a_count(tmp_path):
    read = _report(tmp_path, HIT * 2 + MISS, _hit(100, 1) + _miss(200, 3), SERVER)["recc_server"]
    assert (read["shared_hits"], read["at_least"]) == (1, False)


COUNTS = {"nonce": "7-99", "blocks": 1, **dict.fromkeys((*recc_cost.PUBLISHED, *recc_statsd.NETWORK), 1)}


@pytest.mark.parametrize(
    "row",
    [
        {"server": {**SERVER, "new_results": "1"}},
        {"server": {**SERVER, "addresses": 5}},
        {"server": {**SERVER, "stall_ms": "1"}},
        {"server": {key: value for key, value in SERVER.items() if key != "host_rx_bytes"}},
        {**COUNTS, "server": 5},
        {**COUNTS, "server": {**SERVER, "addresses": ["http://evil"]}},
        {**COUNTS, "nonce": "8-1", "uploads": "x"},
    ],
)
def test_a_bad_sidecar_row_is_never_the_server_s_and_ends_no_report(tmp_path, row):
    inv = _invocation(tmp_path, recc_metrics="file", recc_nonce="7-99")
    with open(recc_cost.sidecar_path(inv), "w") as out:
        out.writelines(json.dumps(each) + "\n" for each in (row, {"server": SERVER}))
    report = tracer.load_and_summarize(_log(tmp_path, _hit(100, 1)), invocation_log_path=inv)
    assert report["recc_server"].items() >= SERVER.items()


def test_an_earlier_report_nested_past_reading_is_a_usage_error(tmp_path):
    (tmp_path / "was.json").write_text("[" * 200_000)
    with pytest.raises(argparse.ArgumentTypeError):
        recc_worth.earlier_blocks(str(tmp_path / "was.json"))


def test_a_saved_block_of_another_shape_is_left_as_it_is():
    report = {"recc": {EL: 5}}
    recc_worth.price_from(report, {EL: {"compile_cpu_us": 9, "compile_runs": 1}})
    assert report == {"recc": {EL: 5}}


@pytest.mark.parametrize(
    "block", [5, {}, {"compile_cpu_us": "1", "compile_runs": 1}, {"compile_cpu_us": 10**400, "compile_runs": 1}]
)
def test_an_earlier_report_of_another_shape_is_a_usage_error(tmp_path, block):
    path = tmp_path / "was.json"
    path.write_text(json.dumps({"recc": {EL: block}}))
    with pytest.raises(argparse.ArgumentTypeError):
        recc_worth.earlier_blocks(str(path))
