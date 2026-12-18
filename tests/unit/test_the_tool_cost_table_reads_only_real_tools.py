"""UX-2277: the lab's tool cost table reads the kernel's accounting, the hook-off run's rows net of the hook.

Records are packed with the kernel's struct acct_v3 layout (linux/acct.h, 64 bytes) and a comp_t encoder copied
from kernel/acct.c; real-kernel cases run under `acct(2)` and skip where it is unavailable. A lab execution runs
under `AccountedLab` on UX-2275's stub-bst rig. What this cannot run: bst, bwrap, the hook, a real make.
"""

import json
import os
import pathlib
import signal
import struct
import subprocess
import sys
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
from tools.vcpu import costs, lab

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


class TestARealKernel:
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


class TestLabJson:
    A, B, C = "normal-n4-off-s1-r0", "hookoff-n4-off-s1-r0", "normal-n4-auto-s1-r0"

    def lab_dir(self, tmp_path, c_verdict="refused", marks=True, comm="make"):
        """A (hook on), B (its hook-off twin), C (auto): one meter, marks at mono 1000, 1100 and 1200 (wall T0 + mono - 1000)."""
        out = tmp_path / "topo"
        runs_dir, meter = out / "runs", out / "meters" / "m"
        runs_dir.mkdir(parents=True)
        meter.mkdir(parents=True)
        rows = []
        for label, mono in ((self.A, 1000.0), (self.B, 1100.0), (self.C, 1200.0)):
            rows += [{"row": "mark", "label": label, "mono": mono}] if marks else []
            rows += [{"row": "tick", "mono": mono + 0.5, "wall": T0 + mono - 1000 + 0.5}]
            rows += [{"row": "charge", "peer_pid": 202}] if label == self.A else []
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
        stat = {"comm": "python3", "ppid": 1, "utime": 40, "stime": 10}
        mk = {"comm": "make", "ppid": 500, "element": "a.bst", "utime": 1, "stime": 0}
        runs = [
            {**base, "id": self.A, "arm": "off", "no_hook": False, "verdict": "passed", "capture": on,
             "sampler": {"cpu_s": 0.2, "pids": {"100": stat}}},
            {**base, "id": self.B, "arm": "off", "no_hook": True, "kind": "hookoff", "verdict": "passed",
             "capture": off, "sampler": {"cpu_s": 0.2, "pids": {"500": stat, "501": mk}}},
            {**base, "id": self.C, "arm": "auto", "no_hook": False, "verdict": c_verdict, "capture": on,
             "sampler": {"cpu_s": 0.2, "pids": {"700": stat}}},
        ]  # fmt: skip
        (out / "lab.json").write_text(json.dumps({"schema": "bga-lab/1", "modelled": True, "runs": runs}))
        b, c = T0 + 101, T0 + 201
        specs = [
            (100, 1, "python3", 40, 10), (200, 100, comm, 13, 0), (201, 200, "sh", 2, 0), (202, 200, "cc1", 400, 0),
            (500, 1, "python3", 40, 10, b), (501, 500, "make", 10, 0, b), (502, 501, "sh", 2, 0, b),
            (503, 501, "cc1", 400, 0, b), (700, 1, "python3", 40, 10, c), (701, 700, "make", 9, 0, c),
            (900, 1, "stranger", 777, 0),
            (200, 100, "make", 777, 0, T0 - 5000), (501, 500, "make", 555, 0, T0 - 5000),  # earlier runs' pids, reused
            (205, 200, "make", 333, 0, T0 + 5, 1_000_000.0),  # began in the window, ended 10000 s after it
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

    def test_a_pid_reused_from_outside_the_runs_window_is_not_taken(self, tmp_path):
        table = self.runs(costs.annotate(self.lab_dir(tmp_path)))[self.A]["tool_costs"]
        make = table["hook"]["by_comm"]["make"]
        assert (make["count_on"], make["count_off"]) == (
            1,
            1,
        )  # the T0 - 5000 pids 200 and 501 and the pid 205 that outlived the window are out
        assert table["tools"]["make"]["cpu_s"][1] < 0.2 and table["acct_window"].startswith("meter")

    def test_a_run_with_no_mark_in_its_meter_reads_no_acct_at_all(self, tmp_path):
        table = self.runs(costs.annotate(self.lab_dir(tmp_path, marks=False)))[self.A]["tool_costs"]
        assert table["label"] == "hook included" and table["acct_window"].startswith("none")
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


class TestARealKernelStaysOff:
    def grew(self, path) -> bool:
        before = os.path.getsize(path)
        subprocess.run(["/bin/true"], check=True)
        return os.path.getsize(path) > before

    def test_the_lock_is_one_path_whatever_tmpdir_says(self, tmp_path):
        code = "from tools.vcpu import costs; print(costs.LOCK)"
        env = {**os.environ, "TMPDIR": str(tmp_path), "PYTHONPATH": str(REPO)}
        got = subprocess.run([sys.executable, "-c", code], env=env, cwd=REPO, capture_output=True, text=True)
        assert got.stdout.strip() == "/tmp/bga-acct.lock", got.stderr

    def test_a_signal_just_after_acct_turns_it_on_turns_it_off_again(self, tmp_path, monkeypatch):
        calls = []

        def landed(path):
            calls.append(path and str(path))
            if path:
                raise SystemExit(143)  # the signal lands as the syscall returns: accounting is on

        monkeypatch.setattr(costs, "_acct", landed)
        with pytest.raises(SystemExit):
            costs.Accounting(tmp_path / "a.v3", wait=120).__enter__()
        assert calls == [str(tmp_path / "a.v3"), None]
        os.close(costs._lock(0))  # the lock is free again

    def test_an_acct_that_refuses_is_never_turned_off_for_a_foreign_user(self, tmp_path, monkeypatch):
        calls = []
        monkeypatch.setattr(
            costs, "_acct", lambda path: calls.append(path) or ("Operation not permitted" if path else None)
        )
        with pytest.raises(costs.Unavailable):
            costs.Accounting(tmp_path / "a.v3", wait=120).__enter__()
        assert calls == [str(tmp_path / "a.v3")]

    def test_a_signal_after_the_lab_entered_accounting_still_turns_it_off(self, tmp_path, topo_dir, monkeypatch):  # noqa: F811
        calls = []
        monkeypatch.setattr(costs, "_acct", lambda path: calls.append(path and "on") or None)
        monkeypatch.delenv("BGA_NO_ACCT", raising=False)
        enter = costs.Accounting.__enter__

        def late(self):
            enter(self)
            raise SystemExit(143)  # after `__enter__` returned, before the lab could keep the handle

        monkeypatch.setattr(costs.Accounting, "__enter__", late)
        lb = costs.AccountedLab(topo_dir, tmp_path / "out", quiet_wait=0, jitter=0.0)
        try:
            with pytest.raises(SystemExit):
                lb.execute([])
        finally:
            lb.close()
        assert calls == ["on", None]

    def test_a_bare_accounting_killed_by_sigterm_exits_through_its_handler_and_accounting_is_off(self, tmp_path):
        usable()
        path = tmp_path / "term.v3"
        code = (
            "import sys, time\nfrom tools.vcpu import costs\n"
            "with costs.Accounting(sys.argv[1], wait=120):\n    print('on', flush=True)\n    time.sleep(60)\n"
        )
        child = subprocess.Popen(
            [sys.executable, "-c", code, str(path)], cwd=REPO, env={**os.environ, "PYTHONPATH": str(REPO)},
            stdout=subprocess.PIPE, text=True,
        )  # fmt: skip
        try:
            assert child.stdout.readline().strip() == "on"
            child.send_signal(signal.SIGTERM)
            assert child.wait(30) == 128 + signal.SIGTERM
            assert not self.grew(path)
        finally:
            if child.poll() is None:
                child.kill()
            with costs.Accounting(tmp_path / "cleanup.v3", wait=120):  # whatever happened, turn it off
                pass


class TestTheLabTurnsAccountingOnAndOffAgain:
    def lab(self, tmp_path, topo_dir, monkeypatch, **kw):  # noqa: F811
        monkeypatch.delenv("BGA_NO_ACCT", raising=False)
        return costs.AccountedLab(topo_dir, tmp_path / "out", quiet_wait=0, jitter=0.0, **{"acct_wait": 120, **kw})

    def grew(self, path) -> bool:
        before = os.path.getsize(path)
        subprocess.run(["/bin/true"], check=True)
        return os.path.getsize(path) > before

    def test_a_real_lab_run_leaves_an_acct_file_annotate_maps_and_accounting_is_off_after(
        self,
        rig,  # noqa: F811
        idle_host_not_needed,  # noqa: F811
        monkeypatch,
    ):
        usable()
        rig.steps(gcc_step(rig.tools, rig.topo_dir))
        lb = self.lab(
            rig.tmp,
            rig.topo_dir,
            monkeypatch,
            capture_cmd=[sys.executable, str(rig.capture)],
            bst=str(rig.tmp / "bst"),
            env={"STUB_ENV": str(rig.env), "STUB_STEPS": str(rig.tmp / "steps.json")},
        )
        try:
            lb.execute([spec(), spec(kind="hookoff", no_hook=True)])
            path = lb.write()
        finally:
            lb.close()
        acct = path.parent / "acct.v3"
        assert acct.stat().st_size > 0 and not self.grew(acct)
        doc = costs.annotate(path.parent)
        normal = doc["runs"][0]["tool_costs"]
        assert doc["acct"] == "on" and normal["label"] == "net of the hook"
        assert normal["hook"]["by_comm"]["gcc"]["count_on"] == normal["hook"]["by_comm"]["gcc"]["count_off"] == 1
        assert normal["tools"]["gcc"]["count"] == 1 and "gcc" in normal["tools"]

    def test_a_signal_mid_run_turns_accounting_off(self, tmp_path, topo_dir, monkeypatch):  # noqa: F811
        usable()
        lb = self.lab(tmp_path, topo_dir, monkeypatch)

        def killed(*_a, **_k):
            raise SystemExit(143)

        monkeypatch.setattr(lb, "run_one", killed)
        try:
            with pytest.raises(SystemExit):
                lb.execute([spec()])
        finally:
            lb.close()
        assert (lb.root / "acct.v3").exists() and not self.grew(lb.root / "acct.v3")
        costs.probe()  # the lock is free again

    def test_a_lab_refuses_to_start_while_another_user_holds_accounting(self, tmp_path, topo_dir, monkeypatch):  # noqa: F811
        lb = self.lab(tmp_path, topo_dir, monkeypatch, acct_wait=0)
        held = costs._lock(120)
        try:
            with pytest.raises(costs.Busy):
                lb.execute([spec()])
        finally:
            os.close(held)
            lb.close()
        assert not lb.runs and not (lb.root / "meters").exists()

    def test_a_host_with_no_acct_still_runs_and_says_so(self, tmp_path, topo_dir, monkeypatch):  # noqa: F811
        monkeypatch.setattr(costs, "_acct", lambda path: "Operation not permitted")
        lb = self.lab(tmp_path, topo_dir, monkeypatch)
        try:
            lb.execute([])
            doc = json.loads(lb.write().read_text())
        finally:
            lb.close()
        assert doc["acct"] == "no acct: Operation not permitted"

    def test_bga_no_acct_leaves_accounting_alone(self, tmp_path, topo_dir, monkeypatch):  # noqa: F811
        monkeypatch.setattr(costs, "_acct", lambda path: pytest.fail("acct(2) was called"))
        monkeypatch.setenv("BGA_NO_ACCT", "1")
        lb = costs.AccountedLab(topo_dir, tmp_path / "out", quiet_wait=0, jitter=0.0)
        lb.root.mkdir(parents=True, exist_ok=True)
        try:
            lb.execute([])
            assert json.loads(lb.write().read_text())["acct"] == "off"
        finally:
            lb.close()
