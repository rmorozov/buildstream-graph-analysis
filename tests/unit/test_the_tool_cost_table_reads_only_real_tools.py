"""UX-2277: the lab's tool cost table reads the kernel's accounting, the hook-off run's rows net of the hook.

Records are packed with the kernel's struct acct_v3 layout (linux/acct.h, 64 bytes) and a comp_t encoder copied
from kernel/acct.c; real-kernel cases run under `acct(2)` and skip where it is unavailable. A lab execution runs
under `AccountedLab` on UX-2275's stub-bst rig. What this cannot run: bst, bwrap, the hook, a real make.
"""

import contextlib
import json
import os
import pathlib
import signal
import struct
import subprocess
import sys
import threading
import time

import pytest

from tests.unit.test_a_lab_run_is_refused_when_its_harness_lagged import (  # noqa: F401  fixtures
    gcc_step,
    idle_host_not_needed,
    orphans,
    rig,
    spec,
    tools,
    topo_dir,
)
from tools.vcpu import costs, ident, lab, runcg

RECORD = struct.Struct("<BBHIIIIIIf" + "H" * 8 + "16s")
TICK = 0.01
T0 = 1_700_000_000  # the meter's mono 1000 is wall T0 in the fixtures
REPO = pathlib.Path(__file__).resolve().parents[2]
ACCT_UNUSABLE = "acct(2) unavailable here: the probe's reason is on stderr"


def usable() -> None:
    """Skip where acct(2) does not work; queue behind another accounting user (the switch is machine-global)."""
    end = time.monotonic() + 120
    while True:
        why = costs.probe()
        if why is None:
            return
        if "already in use" in why and time.monotonic() > end:
            pytest.fail(f"accounting stayed held for 120 s (a leaked lock?): {why}")
        if "already in use" not in why:
            print(f"acct(2): {why}", file=sys.stderr)
            pytest.skip(ACCT_UNUSABLE)
        time.sleep(0.2)


def comp_t(value: int) -> int:
    """kernel/acct.c encode_comp_t: base-8 exponent, 13-bit mantissa, rounding on the last dropped bit."""
    exp = rnd = 0
    while value > 0x1FFF:
        rnd = value & 4
        value >>= 3
        exp += 1
    if rnd:
        value += 1
        if value > 0x1FFF:
            value >>= 3
            exp += 1
    return (exp << 13) + value


def pack(pid, ppid, comm, ut=0, st=0, btime=T0 + 1, etime=100.0) -> bytes:
    fields = (0, 3, 0, 0, 0, 0, pid, ppid, btime, etime, comp_t(ut), comp_t(st), 0, 0, 0, 0, 0, 0)
    return RECORD.pack(*fields, comm.encode())


def read(tmp_path, specs, name="acct.v3"):
    path = tmp_path / name
    path.write_bytes(b"".join(pack(*s) for s in specs))
    return costs.read_acct(path)


def tracer(extra=None, arm="off", pid=100):
    pids = {str(pid): {"comm": "python3", "ppid": 1, "utime": 40, "stime": 10}}
    pids.update(extra or {})
    return {
        "id": "r",
        "kind": "normal",
        "arm": arm,
        "n": 4,
        "seed": 1,
        "repeat": 0,
        "affinity": None,
        "all_jobs": False,
        "route": "bst",
        "no_hook": False,
        "harness": {"queued_share": {"value": 0.01}},
        "sampler": {"pids": pids, "cpu_s": 0.3},
    }


def trace(*rows):
    out = []
    for event, pid, ppid, ts, element, comm, cpu in rows:
        out.append({"event": event, "pid": pid, "ppid": ppid, "ts": ts, "element": element, "comm": comm, "cpu": cpu})
    return out


class TestTheKernelsRecord:
    def test_the_packed_layout_is_the_64_byte_acct_v3_row(self):
        assert RECORD.size == 64 == costs.ACCT_V3.size

    def test_a_comp_t_past_81_9_s_decodes_to_its_rounded_value(self):
        assert costs.decode_comp_t(comp_t(8191)) == (8191, 1)
        assert costs.decode_comp_t(comp_t(8199)) == (8200, 8)  # 81.99 s decodes to 82.00 s, 8 ticks wide
        assert costs.decode_comp_t(comp_t(70_001))[1] == 64  # past 655 s the step is 64 ticks

    def test_a_rounded_field_widens_the_bound_to_hold_the_true_value(self, tmp_path):
        low, high = costs.interval(read(tmp_path, [(5, 1, "x", 8199, 0)]))
        assert low <= 81.99 <= high and high - low >= 0.16

    def test_a_record_of_another_version_is_skipped(self, tmp_path):
        blob = bytearray(pack(5, 1, "x", 3, 0))
        blob[1] = 2
        (tmp_path / "old").write_bytes(bytes(blob) + b"\0" * 10)
        assert costs.read_acct(tmp_path / "old") == []


class TestTheSumsAndTheirBounds:
    def test_200_records_of_zero_ticks_print_zero_to_4_s_and_no_p50(self, tmp_path):
        recs = read(tmp_path, [(1000 + i, 1, "make", 0, 0) for i in range(200)])
        row = costs.acct_row(recs)
        assert row["cpu_s"] == [0.0, pytest.approx(4.0)] and row["count"] == 200
        assert "p50_s" not in row and "p95_s" not in row
        table = costs.tool_costs(tracer(), recs=recs, trace=[])
        assert "p50" not in costs.render(table) and "[0.00, 4.00] s" in costs.render(table)

    def test_a_p50_prints_only_from_two_ticks(self, tmp_path):
        one = costs.acct_row(read(tmp_path, [(i + 10, 1, "x", 1, 0) for i in range(9)]))
        two = costs.acct_row(read(tmp_path, [(i + 10, 1, "x", 1, 1) for i in range(9)]))
        assert "p50_s" not in one and two["p50_s"] == pytest.approx(0.02)

    def test_utime_and_stime_are_truncated_apart_so_the_bound_is_two_ticks_a_record(self, tmp_path):
        low, high = costs.interval(read(tmp_path, [(5, 1, "x", 3, 4)]))
        assert (low, high) == (pytest.approx(0.07), pytest.approx(0.09))


class TestSampledRowsPreferTheSamplersTicks:
    def test_the_bst_row_is_the_samplers_exact_ticks_with_acct_beside(self, tmp_path):
        run = tracer({"101": {"comm": "bst", "ppid": 100, "utime": 8199, "stime": 0}})
        recs = read(tmp_path, [(101, 100, "bst", 8199, 0), (100, 1, "python3", 40, 10)])
        sampled = costs.tool_costs(run, recs=recs, trace=[])["sampled"]
        assert sampled["bst"]["cpu_s"] == pytest.approx(81.99) and sampled["bst"]["source"] == "sampler /proc stat"
        assert sampled["bst"]["acct_s"][0] <= 81.99 <= sampled["bst"]["acct_s"][1]
        assert sampled["bst"]["gap_ticks"] == 1  # acct decoded 8200
        assert sampled["tracer"]["cpu_s"] == pytest.approx(0.5)

    def test_the_tracer_and_bst_are_not_tool_rows(self, tmp_path):
        run = tracer({"101": {"comm": "bst", "ppid": 100, "utime": 5, "stime": 0}})
        recs = read(tmp_path, [(101, 100, "bst", 5, 0), (100, 1, "python3", 40, 10), (102, 101, "make", 4, 0)])
        assert set(costs.tool_costs(run, recs=recs, trace=[])["tools"]) == {"make"}


class TestTheHookRow:
    def pair(self, tmp_path, off_ledger=(), on_ledger=(), off_run=None):
        on = read(tmp_path, [(200 + i, 100, "make", 13, 0) for i in range(3)] + [(210, 100, "wrapper", 5, 0)], "on")
        off_recs = read(
            tmp_path, [(300 + i, 100, "make", 10, 0) for i in range(3)] + [(310, 100, "wrapper", 5, 0)], "off"
        )
        off = {"recs": off_recs, "pids": tracer()["sampler"]["pids"], "run": off_run or {**tracer(), "no_hook": True}}
        return costs.tool_costs(tracer(), recs=on, trace=[], off=off, ledgers=(on_ledger, off_ledger))

    def test_makes_row_equals_the_hook_off_record_and_the_hook_row_is_on_less_off(self, tmp_path):
        table = self.pair(tmp_path)
        assert table["tools"]["make"]["cpu_s"] == [pytest.approx(0.30), pytest.approx(0.36)]  # the off records
        assert "label" not in table["tools"]["make"] and table["label"] == "net of the hook"
        make = table["hook"]["by_comm"]["make"]
        assert make["cpu_s"] == [pytest.approx(0.39 - 0.36), pytest.approx(0.45 - 0.30)]
        assert (make["count_on"], make["count_off"]) == (3, 3)
        assert table["hook"]["by_comm"]["wrapper"]["cpu_s"][0] == pytest.approx(-0.02)
        assert table["hook"]["cpu_s"][0] == pytest.approx(0.03 - 0.02)

    def test_a_pair_whose_control_rows_add_more_than_one_token_apart_is_refused(self, tmp_path):
        adds = [{"action": "add", "tokens": 1}] * 3
        table = self.pair(tmp_path, off_ledger=adds[:1], on_ledger=adds)
        assert "refused" in table["hook"] and "net of" not in table["label"]
        assert table["label"] == "hook included" and table["tools"]["make"]["cpu_s"][0] == pytest.approx(0.39)
        assert "refused" not in self.pair(tmp_path, off_ledger=adds[:2], on_ledger=adds)["hook"]

    def test_a_pair_whose_control_rows_withdraw_more_than_one_token_apart_is_refused(self, tmp_path):
        drops = [{"action": "withdraw", "tokens": 1}] * 3
        assert "refused" in self.pair(tmp_path, off_ledger=drops[:1], on_ledger=drops)["hook"]
        assert "refused" in self.pair(tmp_path, off_ledger=drops, on_ledger=drops[:1])["hook"]
        assert "refused" not in self.pair(tmp_path, off_ledger=drops[:2], on_ledger=drops)["hook"]

    @pytest.mark.parametrize(
        "field,value",
        [
            ("affinity", 2),
            ("kind", "c5a"),
            ("repeat", 1),
            ("all_jobs", True),
            ("n", 8),
            ("seed", 2),
            ("route", "dtlto"),
        ],
    )
    def test_a_hook_off_run_that_differs_in_any_field_but_the_hook_is_refused(self, tmp_path, field, value):
        table = self.pair(tmp_path, off_run={**tracer(), "no_hook": True, field: value})
        assert "refused" in table["hook"] and table["label"] == "hook included", field

    def test_a_hook_off_run_of_kind_hookoff_is_the_twin_of_the_normal_run(self, tmp_path):
        table = self.pair(tmp_path, off_run={**tracer(), "no_hook": True, "kind": "hookoff"})
        assert table["label"] == "net of the hook"

    def test_tool_costs_refuses_an_off_pair_for_a_run_whose_arm_is_not_off(self, tmp_path):
        run = {**tracer(arm="auto")}
        recs = read(tmp_path, [(200, 100, "make", 13, 0)])
        off = {"recs": recs, "pids": run["sampler"]["pids"], "run": {**run, "no_hook": True}}  # a pair in every field
        table = costs.tool_costs(run, recs=recs, trace=[], off=off, ledgers=((), ()))
        assert "refused" in table["hook"] and table["label"] == "hook included"

    def test_under_auto_and_patched_the_hook_row_reads_off_arm_only(self, tmp_path):
        recs = read(tmp_path, [(200, 100, "make", 13, 0)])
        for arm in ("auto", "patched"):
            table = costs.tool_costs(tracer(arm=arm), recs=recs, trace=[])
            assert table["hook"] == "off arm only" and table["label"] == "hook included"

    def test_an_off_pair_with_no_hook_off_run_says_so(self, tmp_path):
        recs = read(tmp_path, [(200, 100, "make", 13, 0)])
        assert costs.tool_costs(tracer(), recs=recs, trace=[])["hook"].startswith("none")


class TestWithNoAcct:
    ROWS = (
        ("START", 200, 100, 1.0, "a.bst", "make", None),
        ("END", 200, 100, 3.0, "a.bst", "make", 0.5),
        ("START", 201, 100, 1.0, "b.bst", "make", None),
        ("END", 201, 100, 2.0, "b.bst", "make", 0.25),
        ("END", 202, 100, 2.0, "b.bst", "cc1", 9.0),
    )

    def test_the_rows_are_the_hooks_gross_end_lines_labelled_hook_included_with_no_hook_row(self):
        table = costs.tool_costs(tracer(), recs=[], trace=trace(*self.ROWS))
        assert table["tools"]["make"]["cpu_s"] == [pytest.approx(0.75)] * 2 and table["tools"]["make"]["count"] == 2
        assert table["tools"]["make"]["label"] == table["label"] == "hook included"
        assert "hook" not in table and "cc1" not in table["tools"]
        assert "hook included" in costs.render(table)
        assert table["tools"]["make"]["elements"] == {
            "a.bst": {"count": 1, "cpu_s": [pytest.approx(0.5)] * 2},
            "b.bst": {"count": 1, "cpu_s": [pytest.approx(0.25)] * 2},
        }
        assert table["unattributed"]["count"] == 0


class TestMiniatureAndSpans:
    def test_compile_tools_are_counted_apart_and_never_summed(self, tmp_path):
        recs = read(tmp_path, [(200, 100, "cc1", 500, 0), (201, 100, "as-real", 9, 0), (202, 100, "make", 4, 0)])
        table = costs.tool_costs(tracer(), recs=recs, trace=[])
        assert set(table["tools"]) == {"make"} and table["miniature"]["cc1"] == {
            **table["miniature"]["cc1"],
            "count": 1,
        }
        assert "cpu_s" not in table["miniature"]["cc1"] and table["miniature"]["as-real"]["count"] == 1

    def test_wall_prints_only_for_a_span_with_no_charge_at_or_under_it(self):
        rows = trace(
            ("START", 200, 100, 1.0, "a", "ninja", None),
            ("START", 201, 200, 1.5, "a", "sh", None),
            ("START", 202, 201, 1.6, "a", "gcc", None),
            ("END", 202, 201, 4.0, "a", "gcc", 0.1),
            ("END", 201, 200, 4.1, "a", "sh", 0.1),
            ("END", 200, 100, 5.0, "a", "ninja", 0.1),
            ("START", 210, 100, 6.0, "a", "cmake", None),
            ("END", 210, 100, 8.5, "a", "cmake", 0.0),
        )
        spans = costs.no_charge_spans(rows, charged={202})
        assert spans == {"cmake": {"count": 1, "span_s": pytest.approx(2.5)}}

    def test_a_lifetime_is_its_sandbox_pid_and_start_not_its_pid(self, tmp_path):
        """Codex pass 3 on #427: two sandboxes' make at pid 5, box A's charged under its cc1 child, box A's pid 5
        reused by a second make (start 1200) after its first died: box B's and the reuse's spans print."""
        head = "pid={} ppid={} ts={} element={} inv={}{} start={} argv=whole cmd=/usr/bin/{}\n"
        cpu = " utime=0.1 stime=0.0"
        rows = [
            ("START", 5, 1, 1.0, "a.bst", "boxA", "", 1000, "make"),
            ("START", 6, 5, 1.1, "a.bst", "boxA", "", 1001, "cc1"),
            ("START", 5, 1, 1.2, "b.bst", "boxB", "", 1005, "make"),
            ("START", 6, 5, 1.3, "b.bst", "boxB", "", 1006, "cc1"),
            ("END", 6, 5, 1.9, "a.bst", "boxA", cpu, 1001, "cc1"),
            ("END", 5, 1, 2.0, "a.bst", "boxA", cpu, 1000, "make"),
            ("END", 6, 5, 2.9, "b.bst", "boxB", cpu, 1006, "cc1"),
            ("END", 5, 1, 3.0, "b.bst", "boxB", cpu, 1005, "make"),
            ("START", 5, 1, 4.0, "a.bst", "boxA", "", 1200, "make"),
            ("END", 5, 1, 5.0, "a.bst", "boxA", cpu, 1200, "make"),
        ]
        log = tmp_path / "hook.log"
        log.write_text("".join(f"{r[0]} " + head.format(*r[1:]) for r in rows))
        charge = {"row": "charge", "element": "a.bst", "peer_nspid": [7006, 6], "peer_start": 1001, "peer_inv": "boxA"}
        spans = costs.no_charge_spans(costs.trace_rows(log), ident.ProcSet([charge]))
        assert spans == {"make": {"count": 2, "span_s": pytest.approx(1.8 + 1.0)}}


class TestElementsAreAMeasuredJoin:
    def starts(self, pids, element, ppid=100):
        return [("START", p, ppid, 1.0, element, "make", None) for p in pids]

    def test_each_element_gets_the_ticks_of_the_records_that_chain_to_it_not_a_share_of_the_end_count(self, tmp_path):
        recs = read(tmp_path, [(300 + i, 100, "make", 1, 0) for i in range(9)] + [(400, 100, "make", 100, 0)])
        rows = trace(*self.starts(range(300, 309), "a.bst"), *self.starts([400], "b.bst"))
        make = costs.tool_costs(tracer(), recs=recs, trace=rows)["tools"]["make"]
        assert make["elements"]["a.bst"] == {"count": 9, "cpu_s": [pytest.approx(0.09), pytest.approx(0.27)]}
        assert make["elements"]["b.bst"] == {"count": 1, "cpu_s": [pytest.approx(1.0), pytest.approx(1.02)]}

    def test_a_child_reaches_its_element_through_the_ppid_chain(self, tmp_path):
        recs = read(tmp_path, [(200, 100, "sh", 1, 0), (201, 200, "make", 7, 0), (202, 201, "make", 5, 0)])
        rows = trace(*self.starts([200], "a.bst"))
        make = costs.tool_costs(tracer(), recs=recs, trace=rows)["tools"]["make"]
        assert make["elements"]["a.bst"]["count"] == 2 and make["elements"]["a.bst"]["cpu_s"][0] == pytest.approx(0.12)

    def test_a_record_no_chain_reaches_an_element_from_prints_no_element_row_and_one_unattributed_row(self, tmp_path):
        recs = read(tmp_path, [(300, 100, "make", 6, 0), (301, 100, "make", 4, 0), (302, 100, "ninja", 3, 0)])
        table = costs.tool_costs(tracer(), recs=recs, trace=trace(*self.starts([300], "a.bst")))
        assert set(table["tools"]["make"]["elements"]) == {"a.bst"} and table["tools"]["ninja"]["elements"] == {}
        gone = table["unattributed"]
        assert gone["count"] == 2 and gone["cpu_s"][0] == pytest.approx(0.07)
        assert gone["by_comm"]["make"]["count"] == 1 and gone["by_comm"]["ninja"]["count"] == 1

    def test_the_elements_and_the_unattributed_row_add_up_to_the_tools_row(self, tmp_path):
        recs = read(tmp_path, [(300 + i, 100, "make", i + 1, 0) for i in range(5)])
        table = costs.tool_costs(tracer(), recs=recs, trace=trace(*self.starts([300, 301, 302], "a.bst")))
        make = table["tools"]["make"]
        parts = [e["cpu_s"][0] for e in make["elements"].values()] + [table["unattributed"]["cpu_s"][0]]
        assert sum(parts) == pytest.approx(make["cpu_s"][0])
        assert sum(e["count"] for e in make["elements"].values()) + table["unattributed"]["count"] == make["count"]

    def test_the_samplers_environ_reading_roots_an_element_where_the_hook_saw_none(self, tmp_path):
        pids = {"300": {"comm": "make", "ppid": 100, "element": "s.bst", "utime": 1, "stime": 0}}
        recs = read(tmp_path, [(300, 100, "make", 5, 0), (301, 300, "make", 5, 0)])
        make = costs.tool_costs(tracer(pids), recs=recs, trace=[])["tools"]["make"]
        assert make["elements"]["s.bst"]["count"] == 2

    def test_a_shebang_scripts_name_is_a_comm_the_trace_can_match_and_a_miss_is_counted(self, tmp_path):
        recs = read(tmp_path, [(200, 100, "configure", 2, 0), (201, 100, "make", 2, 0)])
        rows = trace(
            ("END", 200, 100, 2.0, "a", "sh", 0.1), ("END", 201, 100, 2.0, "a", "make", 0.1),
            ("END", 202, 100, 2.0, "a", "ghost", 0.1),
        )  # fmt: skip
        rows[0]["script"] = "configure"  # argv `sh ./configure`: the kernel may have named it `configure`
        got = costs.tool_costs(tracer(), recs=recs, trace=rows)["comm_miss"]
        assert got == {"trace_ends": 3, "no_acct_comm": 1, "interpreter_script_ends": 1}

    def test_trace_rows_read_an_interpreters_script_argument(self, tmp_path):
        log = tmp_path / "t.log"
        log.write_text(
            "END pid=5 ppid=1 ts=1.0 element=a utime=0.1 stime=0.0 cmd=/bin/sh ./configure --x\n"
            "END pid=6 ppid=1 ts=1.0 element=a utime=0.1 stime=0.0 cmd=/bin/sh -c true\n"
            "END pid=7 ppid=1 ts=1.0 element=a utime=0.1 stime=0.0 cmd=/usr/bin/make -j4\n"
        )
        assert [r["script"] for r in costs.trace_rows(log)] == ["configure", "", ""]


class TestTheIdleRate:
    def test_no_quiet_window_prints_undefined_and_no_residual(self):
        series = [(i * 0.1, i * 5) for i in range(20)]
        events = [i * 0.1 - 0.05 for i in range(1, 20)]  # an event inside every 100 ms window
        got = costs.idle_figures(10.0, series, events, jobs=7)
        assert got == {"idle_rate": "undefined", "residual_s_per_job": "undefined"}
        assert costs.idle_figures(10.0, [], [], jobs=7)["idle_rate"] == "undefined"

    def test_a_quiet_window_gives_the_median_rate_and_the_per_job_residual(self):
        series = [(i * 0.1, i * 5) for i in range(11)]  # 0.5 CPU s per s
        got = costs.idle_figures(2.0, series, [], jobs=4)
        assert got["idle_rate"] == pytest.approx(0.5) and got["residual_s_per_job"] == pytest.approx((2.0 - 0.5) / 4)


class TestLabJson:
    A, B, C = "normal-n4-off-s1-r0", "hookoff-n4-off-s1-r0", "normal-n4-auto-s1-r0"

    def lab_dir(self, tmp_path, c_verdict="refused", starts=True, comm="make"):
        """A (hook on), B (its hook-off twin), C (auto): one meter, marks at mono 1000, 1100 and 1200; the sampled
        pids carry their wall `start` (A at T0 + 1, B at T0 + 101, C at T0 + 201) unless `starts` is False."""
        out = tmp_path / "topo"
        runs_dir, meter = out / "runs", out / "meters" / "m"
        runs_dir.mkdir(parents=True)
        meter.mkdir(parents=True)
        rows = []
        for label, mono in ((self.A, 1000.0), (self.B, 1100.0), (self.C, 1200.0)):
            rows += [{"row": "mark", "label": label, "mono": mono}]
            rows += [{"row": "tick", "mono": mono + 0.5, "wall": T0 + mono - 1000 + 0.5}]
            rows += [{"row": "charge", "peer_pid": 9999, "peer_nspid": [9999, 200]}] if label == self.A else []
            rows += [{"row": "tick", "mono": mono + 50, "wall": T0 + mono - 1000 + 50}]
        rows += [{"row": "closing", "cpu_s": 1.5, "selftest_cpu_ns": 80000}]
        (meter / "records.jsonl").write_text("\n".join(json.dumps(r) for r in rows))
        on, off = str(runs_dir / "on.modelled.json"), str(runs_dir / "off.modelled.json")
        (runs_dir / "on.modelled.log").write_text(
            "START pid=200 ppid=100 ts=1.0 element=a.bst cmd=/usr/bin/make -j4\n"
            "END pid=200 ppid=100 ts=9.0 element=a.bst utime=0.5 stime=0.1 cmd=/usr/bin/make -j4\n"
        )
        base = {
            "kind": "normal",
            "n": 4,
            "seed": 1,
            "repeat": 0,
            "affinity": None,
            "all_jobs": False,
            "route": "bst",
            "model_dir": str(meter),
            "harness": {"queued_share": {"value": 0.0}},
        }

        def at(wall, **fields):
            return {
                "comm": "python3",
                "ppid": 1,
                "utime": 40,
                "stime": 10,
                **fields,
                **({"start": wall} if starts else {}),
            }

        mk = {"comm": "make", "ppid": 500, "element": "a.bst", "utime": 1, "stime": 0}
        runs = [
            {**base, "id": self.A, "arm": "off", "no_hook": False, "verdict": "passed", "capture": on,
             "sampler": {"cpu_s": 0.2, "pids": {"100": at(T0 + 1)}}},
            {**base, "id": self.B, "arm": "off", "no_hook": True, "kind": "hookoff", "verdict": "passed",
             "capture": off, "sampler": {"cpu_s": 0.2, "pids": {"500": at(T0 + 101), "501": at(T0 + 101, **mk)}}},
            {**base, "id": self.C, "arm": "auto", "no_hook": False, "verdict": c_verdict, "capture": on,
             "sampler": {"cpu_s": 0.2, "pids": {"700": at(T0 + 201)}}},
        ]  # fmt: skip
        (out / "lab.json").write_text(json.dumps({"schema": "bga-lab/1", "modelled": True, "runs": runs}))
        b, c = T0 + 101, T0 + 201
        specs = [
            (100, 1, "python3", 40, 10), (200, 100, comm, 13, 0), (201, 200, "sh", 2, 0), (202, 200, "cc1", 400, 0),
            (500, 1, "python3", 40, 10, b), (501, 500, "make", 10, 0, b), (502, 501, "sh", 2, 0, b),
            (503, 501, "cc1", 400, 0, b), (700, 1, "python3", 40, 10, c), (701, 700, "make", 9, 0, c),
            (900, 1, "stranger", 777, 0),
            (200, 100, "make", 777, 0, T0 - 5000), (501, 500, "make", 555, 0, T0 - 5000),  # earlier runs' pids, reused
            (205, 200, "make", 333, 0, T0 + 5000),  # a child of the reused pid 200, born 5000 s after its life
        ]  # fmt: skip
        (out / "acct.v3").write_bytes(b"".join(pack(*s) for s in specs))
        return out

    def runs(self, doc):
        return {r["id"]: r for r in doc["runs"]}

    def test_each_passed_run_gets_its_table_from_its_own_pids_and_the_hook_off_pair(self, tmp_path):
        out = self.lab_dir(tmp_path)
        doc = costs.annotate(out)
        by_id = self.runs(doc)
        table = by_id[self.A]["tool_costs"]
        assert table["tools"]["make"]["cpu_s"][0] == pytest.approx(0.10)  # the hook-off record, not the hook-on 0.13
        assert table["hook"]["by_comm"]["make"]["cpu_s"][1] == pytest.approx(0.15 - 0.10)
        assert "stranger" not in table["tools"] and "stranger" not in table["hook"]["by_comm"]
        assert table["miniature"]["cc1"]["count"] == 1
        assert table["tools"]["make"]["elements"]["a.bst"]["count"] == 1
        assert table["sampled"]["meter"] == {"cpu_s": 1.5, "per_charge_ns": 80000, "scope": "its whole life"}
        assert by_id[self.B]["tool_costs"]["feeds"] == self.A
        assert "tool_costs" not in by_id[self.C]  # a refused harness prints no costs
        assert json.loads((out / "lab.json").read_text())["runs"][0]["tool_costs"] == table

    def test_a_pid_reused_from_another_life_is_not_taken(self, tmp_path):
        table = self.runs(costs.annotate(self.lab_dir(tmp_path)))[self.A]["tool_costs"]
        make = table["hook"]["by_comm"]["make"]
        assert (make["count_on"], make["count_off"]) == (
            1,
            1,
        )  # the T0 - 5000 pids 200 and 501 and the pid 205 born 5000 s after its parent are out
        assert table["tools"]["make"]["cpu_s"][1] < 0.2 and table["acct_join"].startswith("sampled")

    def test_a_run_whose_sampled_pids_carry_no_start_reads_no_acct_at_all(self, tmp_path):
        table = self.runs(costs.annotate(self.lab_dir(tmp_path, starts=False)))[self.A]["tool_costs"]
        assert table["label"] == "hook included" and table["acct_join"].startswith("none")
        assert "hook" not in table

    @pytest.mark.parametrize("field,value", [("affinity", 2), ("kind", "c5a"), ("repeat", 1), ("all_jobs", True)])
    def test_a_hook_off_run_pairs_only_with_the_run_equal_in_every_field_but_the_hook(self, tmp_path, field, value):
        out = self.lab_dir(tmp_path)
        doc = json.loads((out / "lab.json").read_text())
        doc["runs"][0][field] = value
        (out / "lab.json").write_text(json.dumps(doc))
        by_id = self.runs(costs.annotate(out))
        assert by_id[self.A]["tool_costs"]["hook"].startswith("none") and by_id[self.B]["tool_costs"]["feeds"] is None

    def test_an_auto_run_does_not_take_the_hook_off_pair(self, tmp_path):
        table = self.runs(costs.annotate(self.lab_dir(tmp_path, c_verdict="passed")))[self.C]["tool_costs"]
        assert table["hook"] == "off arm only" and table["label"] == "hook included"

    def test_with_no_acct_file_the_table_is_the_gross_hook_rows_and_no_hook_row(self, tmp_path):
        out = self.lab_dir(tmp_path)
        (out / "acct.v3").unlink()
        table = costs.annotate(out)["runs"][0]["tool_costs"]
        assert table["label"] == "hook included" and "hook" not in table
        assert table["tools"]["make"]["cpu_s"] == [pytest.approx(0.6)] * 2

    def test_the_written_table_carries_no_time_claim_key(self, tmp_path):
        doc = costs.annotate(self.lab_dir(tmp_path))
        assert not [k for k in lab._keys(doc) if lab.TIME_KEYS.search(k)]

    def test_a_tool_named_like_a_time_claim_refuses_and_leaves_lab_json_as_it_was(self, tmp_path):
        out = self.lab_dir(tmp_path, comm="wall")
        before = (out / "lab.json").read_bytes()
        with pytest.raises(lab.Refused, match="time claim"):
            costs.annotate(out, None)
        assert (out / "lab.json").read_bytes() == before

    def test_a_failed_write_leaves_lab_json_whole_and_no_temp_file(self, tmp_path, monkeypatch):
        out = self.lab_dir(tmp_path)
        before = (out / "lab.json").read_bytes()

        def boom(*_a):
            raise OSError("disk full")

        monkeypatch.setattr(costs.os, "replace", boom)
        with pytest.raises(OSError):
            costs.annotate(out)
        assert (out / "lab.json").read_bytes() == before
        assert sorted(p.name for p in out.iterdir()) == ["acct.v3", "lab.json", "meters", "runs"]

    def test_the_cli_probe_reports_and_the_table_prints(self, tmp_path, capsys):
        out = self.lab_dir(tmp_path)
        assert costs.main([str(out)]) == 0
        assert self.A in capsys.readouterr().out
        assert os.path.exists(out / "lab.json")


class TestTheJoinIsByIdentity:
    """A6 and F8: a record is a sampled pid's by (pid, btime), never by pid alone, and a child chains by its parent's life."""

    @pytest.mark.parametrize(
        "delta,joins", [(-0.97, True), (0.88, True), (1.005, True), (-1.005, True), (1.02, False), (-1.02, False)]
    )
    def test_a_btime_within_one_second_and_a_tick_of_the_sampled_start_joins(self, tmp_path, delta, joins):
        every = read(tmp_path, [(100, 1, "x", 1, 0, T0 + 10)])  # btime - start = delta
        got = costs.join(every, {"100": {"start": T0 + 10 - delta}})
        assert bool(got) is joins

    def test_a_stranger_with_a_reused_pid_never_joins_and_neither_does_its_child(self, tmp_path):
        every = read(tmp_path, [(100, 1, "stranger", 9, 0, T0 - 5000), (300, 100, "child", 9, 0, T0 - 4999)])
        assert costs.join(every, {"100": {"start": T0 + 10}}) == []

    def test_a_child_chains_only_while_its_parents_life_holds_its_btime(self, tmp_path):
        every = read(
            tmp_path,
            [(100, 1, "p", 1, 0, T0 + 10, 500.0), (300, 100, "in", 1, 0, T0 + 13), (301, 300, "deep", 1, 0, T0 + 14),
             (302, 100, "late", 1, 0, T0 + 310), (303, 100, "early", 1, 0, T0 + 10 - 300)],
        )  # fmt: skip
        assert [r.comm for r in costs.join(every, {"100": {"start": T0 + 10}})] == ["p", "in", "deep"]

    def test_two_runs_whose_pids_collide_each_hold_only_their_own_records(self, tmp_path):
        every = read(
            tmp_path,
            [(100, 1, "p1", 1, 0, T0 + 10, 50.0), (300, 100, "c1", 1, 0, T0 + 11),
             (100, 1, "p2", 1, 0, T0 + 200, 50.0), (300, 100, "c2", 1, 0, T0 + 201)],
        )  # fmt: skip
        one = [r.comm for r in costs.join(every, {"100": {"start": T0 + 10.4}})]
        two = [r.comm for r in costs.join(every, {"100": {"start": T0 + 200.4}})]
        assert (one, two) == (["p1", "c1"], ["p2", "c2"])

    def test_a_sampled_pid_with_no_start_joins_nothing(self, tmp_path):
        assert costs.join(read(tmp_path, [(100, 1, "x", 1, 0, T0 + 10)]), {"100": {"comm": "x"}}) == []

    def test_the_samplers_start_is_wall_seconds_through_realtime_less_boottime(self, monkeypatch):
        """Each child's recorded start is within 0.05 s of its fork; /proc/stat's integer btime is off by up to 1 s."""
        sampler, spans = lab.Sampler("/nonexistent"), []
        children = []
        try:
            for _ in range(5):
                before = time.time()
                children.append(subprocess.Popen(["sleep", "5"]))
                spans.append((before, time.time()))
                time.sleep(0.13)
            monkeypatch.setattr(lab.runcg, "members", lambda cg: [c.pid for c in children])
            sampler._sample()
        finally:
            for c in children:
                c.kill()
                c.wait()
        for child, (before, after) in zip(children, spans):
            assert before - 0.05 <= sampler.pids[child.pid]["start"] <= after + 0.05


class TestTheJoinWidensOnlyByAMeasuredShift:
    """L2: CLOCK_BOOTTIME - CLOCK_MONOTONIC moved in the run (a suspend): btime lands that much later than the start."""

    def labs(self, tmp_path, shift, late=30):
        out = TestLabJson().lab_dir(tmp_path)
        doc = json.loads((out / "lab.json").read_text())
        run = doc["runs"][0]
        run["sampler"]["pids"]["100"]["start"] = T0 + 1 - late  # btime - start = late
        run["sampler"]["boot_shift"] = shift
        (out / "lab.json").write_text(json.dumps(doc))
        return out

    def test_a_30_s_shift_widens_the_join_by_30_s_and_says_so(self, tmp_path):
        table = costs.annotate(self.labs(tmp_path, [100.0, 130.0]))["runs"][0]["tool_costs"]
        assert table["acct_join"] == "suspended: acct join widened by 30.000 s"
        assert table["label"] == "net of the hook" and table["tools"]["make"]["count"] == 1

    def test_with_no_measured_shift_the_same_records_do_not_join(self, tmp_path):
        table = costs.annotate(self.labs(tmp_path, [100.0, 100.0]))["runs"][0]["tool_costs"]
        assert table["acct_join"].startswith("sampled") and table["label"] == "hook included"

    def test_a_shift_below_a_tenth_of_a_second_is_read_noise_and_widens_nothing(self, tmp_path):
        table = costs.annotate(self.labs(tmp_path, [100.0, 100.05], late=0))["runs"][0]["tool_costs"]
        assert table["acct_join"].startswith("sampled")


class TestASuspendedAccountingPrintsGross:
    """A10: a sentinel missing from the file, or statvfs under 4%, and the run's rows are the hook's, labelled."""

    def doc(self, tmp_path, sentinels, free=None, acct="on", extra=()):
        out = TestLabJson().lab_dir(tmp_path)
        doc = json.loads((out / "lab.json").read_text())
        doc["acct"] = acct
        if sentinels is not None:
            doc["runs"][1]["acct_sentinels"] = self.MARKS  # the hook-off twin was bracketed, whole
            doc["runs"][0]["acct_sentinels"] = sentinels
        if free is not None:
            doc["runs"][0]["acct_free_min"] = free
        (out / "lab.json").write_text(json.dumps(doc))
        with open(out / "acct.v3", "ab") as handle:
            handle.write(b"".join(pack(*s) for s in extra))
        return out

    MARKS = [{"pid": 4242, "start": T0 + 1.0}, {"pid": 4243, "start": T0 + 90.0}]
    BOTH = [(4242, 1, "true", 0, 0, T0 + 1), (4243, 1, "true", 0, 0, T0 + 90)]

    def table(self, out):
        return costs.annotate(out)["runs"][0]["tool_costs"]

    def test_with_both_sentinels_in_the_file_the_rows_are_acct_s(self, tmp_path):
        table = self.table(self.doc(tmp_path, self.MARKS, free=99.9, extra=self.BOTH))
        assert table["label"] == "net of the hook" and table["acct_join"].startswith("sampled")

    def test_a_sentinel_missing_from_the_file_prints_gross_and_says_acct_suspended(self, tmp_path):
        table = self.table(self.doc(tmp_path, self.MARKS, free=99.9, extra=self.BOTH[:1]))
        assert table["label"] == "hook included" and table["basis"] == "hook END lines, gross"
        assert table["acct_join"].startswith("acct suspended") and "4243" in table["acct_join"]
        assert "hook" not in table and "acct suspended" in costs.render(table)

    def test_a_statvfs_reading_under_4_percent_prints_gross(self, tmp_path):
        table = self.table(self.doc(tmp_path, self.MARKS, free=1.6, extra=self.BOTH))
        assert table["label"] == "hook included" and table["acct_join"].startswith("acct suspended: statvfs 1.6%")

    def test_a_lab_that_turned_acct_on_but_recorded_no_sentinel_is_not_trusted(self, tmp_path):
        assert self.table(self.doc(tmp_path, None))["acct_join"].startswith("acct suspended: no sentinel")

    def test_a_file_read_by_hand_with_no_lab_acct_key_needs_no_sentinel(self, tmp_path):
        assert self.table(self.doc(tmp_path, None, acct="off"))["acct_join"].startswith("sampled")

    def test_a_lab_that_did_not_ask_for_acct_prints_gross_labelled_so_whatever_file_lies_beside_it(self, tmp_path):
        """Pass 10 item 1: a stale acct.v3 beside an unasked run is never joined; `--acct FILE` still reads one."""
        out = self.doc(tmp_path, None, acct=costs.NOT_REQUESTED, extra=self.BOTH)
        table = self.table(out)
        assert table["acct_join"] == "acct not requested" and table["basis"] == "hook END lines, gross"
        assert "acct: acct not requested" in costs.render(table)
        assert costs.annotate(out, out / "acct.v3")["runs"][0]["tool_costs"]["acct_join"].startswith("sampled")


class TestTheChargeRowsCarryTheInnerPid:
    def test_the_hook_s_pid_is_the_last_element_of_the_peers_nspid(self, tmp_path):
        """The fixture's charge row is peer_pid 9999, peer_nspid [9999, 200]; the hook logged pid 200."""
        table = costs.annotate(TestLabJson().lab_dir(tmp_path))["runs"][0]["tool_costs"]
        assert "make" not in table["spans"]  # pid 200 is charged: its span is not a no-charge span


@pytest.fixture
def kernel(tmp_path, monkeypatch):
    """acct(2), the sentinel and root, in memory: `file` is where the fake kernel writes now."""

    class Fake:
        calls: list = []
        file = None
        refuse_off = False

        def acct(self, path):
            if path is None and self.refuse_off:
                return "Operation not permitted"
            if path:
                assert os.path.exists(os.path.join(costs.ACCT_DIR, "acct.json")), "acct on before the owner record"
            self.calls.append(path and str(path))
            self.file = path and str(path)
            return None

        def sentinel(self):
            if self.file:
                with open(self.file, "ab") as handle:
                    handle.write(b"\0" * 64)
            return {"pid": 1, "start": 0.0}

    fake = Fake()
    fake.calls = []
    monkeypatch.setattr(costs, "ACCT_DIR", str(tmp_path / "run"))
    monkeypatch.setattr(costs, "_root", lambda: True)
    monkeypatch.setattr(costs, "_acct", fake.acct)
    monkeypatch.setattr(costs, "sentinel", fake.sentinel)
    monkeypatch.setattr(costs, "HOST_PACCT", (str(tmp_path / "host-pacct"),))  # absent unless a cell makes it
    return fake


def owner(costs_dir, pid, alive, path="/gone/acct.v3", pidns=None):
    """An owner record at `costs_dir`; `alive` names this process, else a pid that has exited."""
    if not alive:
        child = subprocess.Popen(["/bin/true"])
        child.wait()
        pid = child.pid
    start = int(open(f"/proc/{pid}/stat").read().rpartition(")")[2].split()[19]) if alive else 1
    ns = os.stat("/proc/self/ns/pid").st_ino if pidns is None else pidns
    os.makedirs(costs_dir, exist_ok=True)
    pathlib.Path(costs_dir, "acct.json").write_text(json.dumps({"pidns": ns, "pid": pid, "start": start, "path": path}))
    return pid


class TestWhoMayTurnAcctOn:
    """F6, L4, P9-6, against an in-memory kernel: the record and the lock decide; a foreign accton is taken over."""

    def test_a_lab_that_is_not_root_touches_no_lock_no_record_and_no_syscall(self, tmp_path, monkeypatch, kernel):
        monkeypatch.setattr(costs, "_root", lambda: False)
        with pytest.raises(costs.Unavailable, match="not root"):
            costs.Accounting(tmp_path / "a.v3").__enter__()
        assert not os.path.exists(costs.ACCT_DIR) and kernel.calls == []

    def test_the_lock_is_opened_read_only(self, tmp_path, monkeypatch, kernel):
        seen_flags = []
        real = os.open
        monkeypatch.setattr(costs.os, "open", lambda p, f, *a: seen_flags.append((str(p), f)) or real(p, f, *a))
        with costs.Accounting(tmp_path / "a.v3"):
            pass
        flags = [f for p, f in seen_flags if p.endswith("acct.lock")]
        assert flags and all(f & os.O_ACCMODE == os.O_RDONLY for f in flags)

    def test_a_held_lock_is_busy_after_the_wait_it_was_given_and_not_before(self, tmp_path, kernel):
        held = costs._lock(0)
        try:
            began = time.monotonic()
            with pytest.raises(costs.Busy):
                costs.Accounting(tmp_path / "a.v3", wait=1).lock()
            assert 0.9 <= time.monotonic() - began < 5
        finally:
            os.close(held)
        assert kernel.calls == []

    def test_a_lock_released_inside_the_wait_is_taken(self, tmp_path, kernel):
        held = costs._lock(0)
        timer = threading.Timer(0.3, os.close, [held])
        timer.start()
        with costs.Accounting(tmp_path / "a.v3", wait=20):
            assert kernel.calls == [str(tmp_path / "a.v3")]
        timer.join()

    def test_a_live_owner_in_the_record_is_busy_and_acct_is_not_called(self, tmp_path, kernel):
        owner(costs.ACCT_DIR, os.getpid(), alive=True)
        with pytest.raises(costs.Busy, match="by lab"):
            costs.Accounting(tmp_path / "a.v3").lock()
        assert kernel.calls == [] and os.path.exists(os.path.join(costs.ACCT_DIR, "acct.json"))
        os.close(costs._lock(0))  # the lock was released

    def test_an_owner_in_another_pid_namespace_is_never_judged_dead(self, tmp_path, kernel):
        owner(costs.ACCT_DIR, os.getpid(), alive=True, pidns=1)
        with pytest.raises(costs.Busy, match="other pid namespace"):
            costs.Accounting(tmp_path / "a.v3").lock()

    def test_a_dead_owners_acct_is_turned_off_before_this_labs_goes_on_and_its_record_is_replaced(
        self, tmp_path, kernel
    ):
        owner(costs.ACCT_DIR, 0, alive=False, path=str(tmp_path / "dead.v3"))
        with costs.Accounting(tmp_path / "a.v3"):
            record = json.loads(pathlib.Path(costs.ACCT_DIR, "acct.json").read_text())
            assert record["pid"] == os.getpid() and record["path"] == str(tmp_path / "a.v3")
        assert kernel.calls == [None, str(tmp_path / "a.v3"), None]
        assert not os.path.exists(os.path.join(costs.ACCT_DIR, "acct.json"))

    def test_a_dead_owners_unlinked_acct_file_is_turned_off_on_the_record_alone(self, tmp_path, kernel):
        owner(costs.ACCT_DIR, 0, alive=False, path=str(tmp_path / "unlinked.v3"))  # the file is not there to grow
        costs.Accounting(tmp_path / "a.v3").lock().close()
        assert kernel.calls[:1] == [None]

    def test_a_foreign_accton_is_taken_over_for_the_run_and_left_off_after_it(self, tmp_path, kernel):
        """Pass 10 item 1: the kernel gives no way to ask whether acct is on; `--acct` says the lab takes it over."""
        kernel.file = str(tmp_path / "pacct")  # an admin's accton writes there
        with costs.Accounting(tmp_path / "a.v3"):
            assert kernel.file == str(tmp_path / "a.v3")
        assert kernel.calls == [str(tmp_path / "a.v3"), None] and kernel.file is None

    def test_the_owner_record_is_written_before_acct_goes_on_and_removed_after_it_goes_off(self, tmp_path, kernel):
        with costs.Accounting(tmp_path / "a.v3"):  # the fake asserts the record exists when acct is called
            assert os.path.exists(os.path.join(costs.ACCT_DIR, "acct.json"))
        assert not os.path.exists(os.path.join(costs.ACCT_DIR, "acct.json"))

    def test_an_acct_off_the_kernel_refuses_leaves_the_record_for_the_next_root_start(self, tmp_path, kernel):
        kernel.refuse_off = True
        with costs.Accounting(tmp_path / "a.v3"):
            pass
        assert os.path.exists(os.path.join(costs.ACCT_DIR, "acct.json"))
        os.close(costs._lock(0))

    def test_an_acct_the_kernel_refuses_leaves_no_record_no_lock_and_no_off_call(self, tmp_path, monkeypatch, kernel):
        monkeypatch.setattr(
            costs, "_acct", lambda p: kernel.calls.append(p and str(p)) or ("Operation not permitted" if p else None)
        )
        with pytest.raises(costs.Unavailable, match="Operation not permitted"):
            costs.Accounting(tmp_path / "a.v3").__enter__()
        assert kernel.calls == [str(tmp_path / "a.v3")]
        assert not os.path.exists(os.path.join(costs.ACCT_DIR, "acct.json"))
        os.close(costs._lock(0))

    def test_accounting_installs_no_handler_so_the_labs_own_unwind_takes_term(self, tmp_path, kernel):
        assert signal.getsignal(signal.SIGTERM) is signal.SIG_DFL
        with costs.Accounting(tmp_path / "a.v3"):
            assert signal.getsignal(signal.SIGTERM) is signal.SIG_DFL
            saved = lab.install_handlers()
            try:
                assert signal.SIGTERM in saved  # (SIGHUP may be SIG_IGN under nohup, which the lab leaves alone)
            finally:
                lab.restore_handlers(saved)

    def test_the_names_the_per_run_window_and_the_global_lock_left_are_gone(self):
        for gone in ("LOCK", "run_window", "within", "SLACK_S", "_terminate", "chain", "_growing", "PACCT_PATHS"):
            assert not hasattr(costs, gone), gone


class TestTheLabHoldsAccountingInTheOrderTheDecisionNames:
    def lab(self, tmp_path, topo_dir, monkeypatch, steps=None, **kw):  # noqa: F811
        class Seamed(costs.AccountedLab):
            def _step(self, name):
                (steps if steps is not None else []).append(name)
                if name == "acct_on" and kw.get("land"):
                    raise SystemExit(143)

        wait, acct = kw.get("acct_wait", 0.0), kw.get("acct", True)
        return Seamed(topo_dir, tmp_path / "out", quiet_wait=0, jitter=0.0, acct_wait=wait, acct=acct)

    def test_acct_lock_comes_before_the_sweep_flock_and_acct_goes_on_after_it_and_off_at_the_end(
        self,
        tmp_path,
        topo_dir,  # noqa: F811
        monkeypatch,
        kernel,
        lab_cgroup,
    ):
        seq = []
        real_lock, real_sweep = costs._lock, runcg.sweep
        monkeypatch.setattr(costs, "_lock", lambda wait: seq.append("acct.lock") or real_lock(wait))
        monkeypatch.setattr(runcg, "sweep", lambda *a, **k: seq.append("flock") or real_sweep(*a, **k))
        lb = self.lab(tmp_path, topo_dir, monkeypatch, seq)
        try:
            lb.execute([])
        finally:
            lb.close()
        assert seq == ["acct.lock", "lock", "sweep", "flock", "cg_made", "acct_on", "acct_off"]
        assert lb.acct_note == "on" and kernel.calls == [str(lb.root / "acct.v3"), None]

    def test_a_lab_that_finds_accounting_held_runs_on_gross_and_says_busy(
        self,
        tmp_path,
        topo_dir,  # noqa: F811
        monkeypatch,
        kernel,
        lab_cgroup,
    ):
        held = costs._lock(0)
        lb = self.lab(tmp_path, topo_dir, monkeypatch, acct_wait=0.2)
        lb.root.mkdir(parents=True, exist_ok=True)
        try:
            lb.execute([])
            doc = json.loads(lb.write().read_text())
        finally:
            lb.close()
            os.close(held)
        assert doc["acct"].startswith("no acct: busy") and kernel.calls == []

    def test_a_lab_that_is_not_root_runs_gross_and_says_so(
        self,
        tmp_path,
        topo_dir,  # noqa: F811
        monkeypatch,
        kernel,
        lab_cgroup,
    ):
        monkeypatch.setattr(costs, "_root", lambda: False)
        lb = self.lab(tmp_path, topo_dir, monkeypatch)
        try:
            lb.execute([])
        finally:
            lb.close()
        assert lb.acct_note.startswith("no acct: not root") and kernel.calls == []

    def test_a_host_whose_kernel_refuses_acct_still_runs_and_says_so(
        self,
        tmp_path,
        topo_dir,  # noqa: F811
        monkeypatch,
        kernel,
        lab_cgroup,
    ):
        monkeypatch.setattr(costs, "_acct", lambda p: "Operation not permitted" if p else None)
        lb = self.lab(tmp_path, topo_dir, monkeypatch)
        try:
            lb.execute([])
            doc = json.loads(lb.write().read_text())
        finally:
            lb.close()
        assert doc["acct"] == "no acct: Operation not permitted"

    def test_a_signal_landing_just_after_acct_goes_on_turns_it_off_and_frees_the_lock(
        self,
        tmp_path,
        topo_dir,  # noqa: F811
        monkeypatch,
        kernel,
        lab_cgroup,
    ):
        lb = self.lab(tmp_path, topo_dir, monkeypatch, land=True)
        try:
            with pytest.raises(SystemExit):
                lb.execute([])
        finally:
            lb.close()
        assert kernel.calls == [str(lb.root / "acct.v3"), None]
        os.close(costs._lock(0))

    def test_without_acct_requested_a_root_lab_never_calls_acct_or_takes_its_lock(
        self,
        tmp_path,
        topo_dir,  # noqa: F811
        monkeypatch,
        kernel,
    ):
        """Pass 10 item 1: acct(2) is opt-in; root (faked here) and a free switch are not a request."""
        touched = []
        monkeypatch.setattr(costs, "_lock", lambda wait: touched.append("acct.lock"))
        monkeypatch.setattr(costs, "_owner", lambda: touched.append("record"))
        steps = []
        lb = self.lab(tmp_path, topo_dir, monkeypatch, steps, acct=False)
        lb.root.mkdir(parents=True, exist_ok=True)
        try:
            lb.execute([])
            doc = json.loads(lb.write().read_text())
        finally:
            lb.close()
        assert kernel.calls == [] and touched == [] and "acct_on" not in steps
        assert doc["acct"] == "acct not requested" and not os.path.exists(costs.ACCT_DIR)

    @pytest.mark.parametrize("growing", [True, False])
    def test_a_lab_that_finds_a_known_pacct_growing_says_taken_over_and_leaves_acct_off(
        self,
        tmp_path,
        topo_dir,  # noqa: F811
        monkeypatch,
        kernel,
        lab_cgroup,
        growing,
    ):
        """Pass 6 #1, the session's ruling: `--acct` is an explicit takeover; lab.json names it when acct was recording."""
        host = pathlib.Path(costs.HOST_PACCT[0])
        host.touch()
        kernel.file = str(host) if growing else None  # an admin's accton writes there, a record a process exit
        lb = self.lab(tmp_path, topo_dir, monkeypatch)
        try:
            lb.execute([])
            doc = json.loads(lb.write().read_text())
        finally:
            lb.close()
        assert doc["acct"] == ("taken over" if growing else "on")
        assert kernel.calls == [str(lb.root / "acct.v3"), None] and kernel.file is None

    @pytest.mark.parametrize("alive, holds", [(False, False), (True, True), (True, False)])
    def test_a_default_root_start_turns_a_dead_labs_acct_off_and_leaves_a_live_ones_alone(
        self,
        tmp_path,
        topo_dir,  # noqa: F811
        monkeypatch,
        kernel,
        alive,
        holds,
    ):
        """Pass 6 #4: a default lab's one acct(2) call undoes a dead --acct lab's takeover, named by its record."""
        own = tmp_path / "dead.v3"
        own.touch()
        owner(costs.ACCT_DIR, os.getpid(), alive=alive, path=str(own))
        kernel.file = str(own)  # acct is still writing into the owner's own file
        held = costs._lock(0) if holds else -1  # a live lab holds the switch for its on-span
        lb = self.lab(tmp_path, topo_dir, monkeypatch, acct=False)
        lb.root.mkdir(parents=True, exist_ok=True)
        try:
            lb.execute([])
            doc = json.loads(lb.write().read_text())
        finally:
            lb.close()
            if held >= 0:
                os.close(held)
        record = os.path.exists(os.path.join(costs.ACCT_DIR, "acct.json"))
        assert doc["acct"] == "acct not requested"
        assert (kernel.calls, record) == (([], True) if alive else ([None], False))

    def test_a_dead_labs_record_is_settled_only_when_its_own_file_grows_not_a_foreign_accton(self, tmp_path, kernel):
        """Pass 7: the record's death plus an admin's later accton must not switch the admin's acct off."""
        own, admin = tmp_path / "dead.v3", tmp_path / "admin.pacct"
        own.touch()
        admin.touch()
        owner(costs.ACCT_DIR, 0, alive=False, path=str(own))
        kernel.file = str(admin)  # the admin ran accton after the lab died
        costs.settle_dead()
        assert kernel.calls == [] and kernel.file == str(admin)
        assert not os.path.exists(os.path.join(costs.ACCT_DIR, "acct.json"))  # the record is dropped
        owner(costs.ACCT_DIR, 0, alive=False, path=str(own))
        kernel.file = str(own)
        costs.settle_dead()
        assert kernel.calls == [None] and kernel.file is None
        assert not os.path.exists(os.path.join(costs.ACCT_DIR, "acct.json"))

    def test_lab_json_is_replaced_once_and_carries_acct(self, tmp_path, topo_dir, monkeypatch):  # noqa: F811
        """Pass 10 item 5: AccountedLab.write replaced lab.json a second time to add `acct`."""
        calls, real = [], os.replace
        monkeypatch.setattr(os, "replace", lambda a, b: calls.append(str(b)) or real(a, b))
        lb = costs.AccountedLab(topo_dir, tmp_path / "out", quiet_wait=0, jitter=0.0)
        lb.root.mkdir(parents=True)
        doc = json.loads(lb.write().read_text())
        assert calls == [str(lb.root / "lab.json")] and doc["acct"] == "acct not requested" and "verdicts" in doc

    @pytest.mark.parametrize("argv, asked", [([], False), (["--acct"], True)])
    def test_the_lab_command_asks_for_acct_only_with_its_flag(self, topo_dir, tmp_path, monkeypatch, argv, asked):  # noqa: F811
        made = []
        monkeypatch.setattr(costs, "AccountedLab", lambda *a, **kw: made.append(kw) or kw)
        monkeypatch.setattr(lab, "drive", lambda lb, specs: tmp_path / "lab.json")
        plan = ["--cores", "4", "--arms", "off", "--seeds", "1", "--repeats", "1"]
        assert lab.main([str(topo_dir), "--out", str(tmp_path / "o"), *plan, *argv]) == 0
        assert [kw["acct"] for kw in made] == [asked]

    @pytest.mark.parametrize("twice", [1, 3])
    def test_a_signal_at_closes_entry_still_turns_acct_off_and_is_raised_after(
        self,
        tmp_path,
        topo_dir,  # noqa: F811
        monkeypatch,
        kernel,
        lab_cgroup,
        twice,
    ):
        """Pass 10 item 3 (gap.sh): a TERM landing before close's section left acct.json and acct on."""
        real, landed = costs.Accounting.close, []

        def close(acc):
            if len(landed) < twice:
                landed.append(1)
                raise SystemExit(143)  # what the lab's unwind handler raises at close's first bytecode
            real(acc)

        monkeypatch.setattr(costs.Accounting, "close", close)
        lb = self.lab(tmp_path, topo_dir, monkeypatch)
        try:
            with pytest.raises(SystemExit) as raised:
                lb.execute([])
            assert raised.value.code == 143 and kernel.calls == [str(lb.root / "acct.v3"), None]
            assert not os.path.exists(os.path.join(costs.ACCT_DIR, "acct.json"))
            os.close(costs._lock(0))
        finally:
            monkeypatch.setattr(costs.Accounting, "close", real)
            lb.close()

    def test_the_labs_close_releases_accounting_too_so_mains_finally_repeats_it(
        self,
        tmp_path,
        topo_dir,  # noqa: F811
        monkeypatch,
        kernel,
        lab_cgroup,
    ):
        lb = self.lab(tmp_path, topo_dir, monkeypatch)
        lb.handle = costs.Accounting(lb.root / "acct.v3", step=lb._step)  # as `execute` leaves it when cut short
        lb.handle.lock()
        lb.start()
        lb.handle.turn_on()
        lb.close()
        assert kernel.calls == [str(lb.root / "acct.v3"), None] and lb.handle.held == -1


ROOT = os.geteuid() == 0
ROOT_CELL = [pytest.mark.lab_root, pytest.mark.skipif(not ROOT, reason="not root: acct cells")]


@contextlib.contextmanager
def tmpfs(path, size="4m"):
    path.mkdir()
    made = subprocess.run(
        ["mount", "-t", "tmpfs", "-o", f"size={size}", "tmpfs", str(path)], capture_output=True, text=True
    )
    if made.returncode:
        print(f"mount tmpfs: {made.stderr.strip()}", file=sys.stderr)
        pytest.skip(ACCT_UNUSABLE)
    try:
        yield path
    finally:
        subprocess.run(["umount", "-l", str(path)], capture_output=True)


def record_pid():
    """The pid in the machine-wide owner record, None without one: another worker's lab may hold it."""
    try:
        return json.loads(pathlib.Path(costs.ACCT_DIR, "acct.json").read_text())["pid"]
    except (OSError, ValueError, KeyError):
        return None


def fill_to(path, percent_free: float) -> None:
    st = os.statvfs(path)
    keep = int(st.f_blocks * percent_free / 100)
    with open(path / "filler", "wb") as handle:
        handle.write(b"\0" * ((st.f_bavail - keep) * st.f_frsize))


class TestARealKernel:
    pytestmark = ROOT_CELL

    def test_a_real_process_under_acct_decodes_to_its_ticks_and_its_comm(self, tmp_path):
        usable()
        path = tmp_path / "real.v3"
        code = "import time\nt = time.process_time()\nwhile time.process_time() - t < 0.30: pass\nprint(time.process_time())"
        with costs.Accounting(path, wait=120):
            child = subprocess.Popen([sys.executable, "-c", code], stdout=subprocess.PIPE, text=True)
            cpu = float(child.communicate()[0])
        mine = [r for r in costs.read_acct(path) if r.pid == child.pid]
        assert mine and mine[0].comm.startswith("python"), "the kernel wrote no record for the child"
        low, high = costs.interval(mine)
        assert low - 0.03 <= cpu <= high + 0.03, (low, high, cpu)  # the child's own CPU, read at its exit

    def test_the_btime_of_60_real_children_is_within_one_tick_and_a_second_of_the_samplers_start(self, tmp_path):
        usable()
        path, kids, starts = tmp_path / "join.v3", [], {}
        with costs.Accounting(path, wait=120):
            for _ in range(60):
                kid = subprocess.Popen(["sleep", "0.1"])
                kids.append(kid)
                ticks = int(open(f"/proc/{kid.pid}/stat").read().rpartition(")")[2].split()[19])
                starts[str(kid.pid)] = {"start": round(ticks / lab.CLK_TCK + lab.wall_of_boot(), 3)}
                time.sleep(0.017)
            for kid in kids:
                kid.wait()
        every = costs.read_acct(path)
        gaps = [r.btime - starts[str(r.pid)]["start"] for r in every if str(r.pid) in starts and r.comm == "sleep"]
        print(f"60 real children: btime - start in [{min(gaps):+.3f}, {max(gaps):+.3f}] s", file=sys.stderr)
        assert len(gaps) == 60 and all(abs(g) < costs.JOIN_S for g in gaps)
        assert len(costs.join(every, starts)) >= 60


class TestARealKernelStaysOff:
    pytestmark = ROOT_CELL

    def grew(self, path) -> bool:
        before = os.path.getsize(path)
        subprocess.run(["/bin/true"], check=True)
        return os.path.getsize(path) > before

    def test_the_lock_and_the_record_live_under_run_bga_lab_whatever_tmpdir_says(self, tmp_path):
        code = "from tools.vcpu import costs; print(costs.ACCT_DIR)"
        env = {**os.environ, "TMPDIR": str(tmp_path), "PYTHONPATH": str(REPO)}
        got = subprocess.run([sys.executable, "-c", code], env=env, cwd=REPO, capture_output=True, text=True)
        assert got.stdout.strip() == "/run/bga-lab", got.stderr

    def test_a_foreign_accton_is_taken_over_and_accounting_is_off_after_the_run(self, tmp_path):
        """Pass 10 item 1: what `--acct` documents, on the real kernel: the admin's file stops growing."""
        usable()
        foreign = tmp_path / "pacct"
        foreign.touch()
        acc = costs.Accounting(tmp_path / "a.v3")
        acc.held = costs._lock(120)  # held from the foreign accton on: no other worker's lab between
        try:
            assert costs._acct(foreign) is None and self.grew(foreign)
            acc._settle()
            acc.turn_on()
            assert not self.grew(foreign) and self.grew(tmp_path / "a.v3")
        finally:
            costs._acct(None)
            acc.close()
        assert not self.grew(foreign) and not self.grew(tmp_path / "a.v3")

    def test_a_dead_labs_acct_into_an_unlinked_file_is_turned_off_so_its_filesystem_can_unmount(self, tmp_path):
        usable()
        with tmpfs(tmp_path / "m") as mount:
            held = costs._lock(120)
            try:
                dead = mount / "dead.v3"
                dead.touch()
                assert costs._acct(dead) is None
                owner(costs.ACCT_DIR, 0, alive=False, path=str(dead))
                dead.unlink()  # acct now writes into an unlinked inode: no growth to see
                acc = costs.Accounting(tmp_path / "a.v3")
                acc.held = held
                acc._settle()
                umount = subprocess.run(["umount", str(mount)], capture_output=True, text=True)
                assert umount.returncode == 0, f"acct still pins the dead file: {umount.stderr}"
            finally:
                costs._acct(None)
                os.close(held)
        assert record_pid() != os.getpid()

    def test_a_signal_at_the_acct_on_seam_turns_accounting_off_exits_143_and_frees_the_record(self, tmp_path, topo_dir):  # noqa: F811
        usable()
        child, files = start_lab(tmp_path, topo_dir, wait=120, hold=1.0)
        try:
            wait_for(files["reached"])
            child.send_signal(signal.SIGTERM)
            assert child.wait(60) == 128 + signal.SIGTERM
            assert record_pid() != child.pid
            assert not self.grew(files["acct"])
        finally:
            if child.poll() is None:
                child.kill()
                child.wait()
            with costs.Accounting(tmp_path / "cleanup.v3", wait=120):  # whatever happened, turn it off
                pass


LAB = r"""
import json, os, sys, time
a = json.load(open(sys.argv[1]))
sys.path.insert(0, a["repo"])
from tools.vcpu import costs
class L(costs.AccountedLab):
    def _step(self, name):
        if name == "acct_on":
            open(a["reached"], "w").close()
            time.sleep(a["hold"])
lb = L(a["topo"], a["out"], quiet_wait=0, jitter=0.0, acct_wait=a["wait"], acct=True)
try:
    lb.execute([])
    print(lb.acct_note, flush=True)
finally:
    lb.close()
"""


def start_lab(tmp_path, topo_dir, wait, hold, name="lab"):  # noqa: F811
    """A lab in its own process, holding accounting open for `hold` s at the acct_on seam."""
    files = {k: str(tmp_path / f"{name}.{k}") for k in ("cfg", "reached")}
    out = tmp_path / name
    files["acct"] = str(out / json.loads((topo_dir / "bga-topology.json").read_text())["name"] / "acct.v3")
    pathlib.Path(files["cfg"]).write_text(
        json.dumps({"repo": str(REPO), "topo": str(topo_dir), "out": str(out), "wait": wait, "hold": hold, **files})
    )
    child = subprocess.Popen(
        [sys.executable, "-c", LAB, files["cfg"]], cwd=REPO, stdout=subprocess.PIPE, text=True,
        env={**os.environ, "PYTHONPATH": str(REPO)},
    )  # fmt: skip
    return child, files


def wait_for(path, seconds=60):
    end = time.monotonic() + seconds
    while not os.path.exists(path):
        assert time.monotonic() < end, f"{path} never appeared"
        time.sleep(0.02)


class TestTwoRootLabsQueueOnTheAcctLock:
    pytestmark = ROOT_CELL

    def test_a_second_lab_waits_for_the_first_and_both_print_acct_rows(self, tmp_path, topo_dir):  # noqa: F811
        usable()
        first, a = start_lab(tmp_path, topo_dir, wait=120, hold=1.5, name="one")
        second = None
        try:
            wait_for(a["reached"])  # the first holds acct_on for 1.5 s, with the lock
            second, b = start_lab(tmp_path, topo_dir, wait=120, hold=0.0, name="two")
            out1, out2 = first.communicate(timeout=120)[0].strip(), second.communicate(timeout=120)[0].strip()
        finally:
            for child in (first, second):
                if child is not None and child.poll() is None:
                    child.kill()
                    child.wait()
        assert (out1, out2) == ("on", "on"), "a lab that found accounting held went gross"
        with costs.Accounting(tmp_path / "cleanup.v3", wait=120):  # the switch is free and off after both
            pass


class TestARealSuspensionIsSeenByTheSentinel:
    pytestmark = ROOT_CELL

    def run_on(self, tmp_path, percent_free):
        usable()
        with tmpfs(tmp_path / "m") as mount:
            if percent_free < 100:
                fill_to(mount, percent_free)
            path = mount / "acct.v3"
            with costs.Accounting(path, wait=120) as acc:
                mark = acc.sentinel()
                time.sleep(0.45)  # the poller reads at 0.2 s
                low = acc.take_low()
            found = costs.seen(costs.read_acct(path), mark)
            print(f"A10 at {percent_free}% free: sentinel in file {found}, statvfs low {low}%", file=sys.stderr)
            return found, low

    def test_at_99_9_percent_free_the_sentinel_is_in_the_file(self, tmp_path):
        found, low = self.run_on(tmp_path, 100)
        assert found and low >= costs.RESUME_PCT

    def test_at_1_6_percent_free_the_kernel_pauses_acct_the_sentinel_is_missing_and_statvfs_reads_low(self, tmp_path):
        found, low = self.run_on(tmp_path, 1.6)
        assert not found and low < costs.RESUME_PCT


class TestARealLabRun:
    pytestmark = ROOT_CELL

    def test_a_real_lab_run_leaves_an_acct_file_annotate_joins_by_identity_and_accounting_is_off_after(
        self,
        rig,  # noqa: F811
        idle_host_not_needed,  # noqa: F811
        monkeypatch,
    ):
        usable()
        rig.steps(gcc_step(rig.tools, rig.topo_dir))
        lb = costs.AccountedLab(
            rig.topo_dir, rig.tmp / "out", quiet_wait=0, jitter=0.0, acct_wait=120, acct=True,
            capture_cmd=[sys.executable, str(rig.capture)], bst=str(rig.tmp / "bst"),
            env={"STUB_ENV": str(rig.env), "STUB_STEPS": str(rig.tmp / "steps.json")},
        )  # fmt: skip
        try:
            lb.execute([spec(), spec(kind="hookoff", no_hook=True)])
            path = lb.write()
        finally:
            lb.close()
        acct = path.parent / "acct.v3"
        before = os.path.getsize(acct)
        subprocess.run(["/bin/true"], check=True)
        assert acct.stat().st_size > 0 and os.path.getsize(acct) == before, "accounting is still on"
        doc = costs.annotate(path.parent)
        normal = doc["runs"][0]["tool_costs"]
        assert doc["acct"] == "on" and normal["label"] == "net of the hook"
        assert all(len(r["acct_sentinels"]) == 2 for r in doc["runs"])
        assert normal["acct_join"].startswith("sampled")
        assert normal["hook"]["by_comm"]["gcc"]["count_on"] == normal["hook"]["by_comm"]["gcc"]["count_off"] == 1
        assert normal["tools"]["gcc"]["count"] == 1 and "gcc" in normal["tools"]
