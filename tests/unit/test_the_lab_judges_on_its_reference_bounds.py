"""`--reference R` runs R repeats first; every later run is judged on twice their readings, named in lab.json (UX-2333)."""

import pytest

from tools.vcpu import lab

TOPO = {"params": {"dtlto": False, "max_jobs": "N"}}


def harness(late=5.0, late_max=40.0, lag=3.0, gap=0.11, eof=2.0, drift=None, exit_ok=True):
    out = {
        "lateness_p99_ms": {"value": late, "verdict": "pass"},
        "lateness_max_ms": {"value": late_max, "verdict": "pass"},
        "start_lag_p99_ms": {"value": lag, "verdict": "pass"},
        "spacing_p99_s": {"value": gap, "verdict": "pass"},
        "done_to_eof_p99_ms": {"value": eof, "verdict": "pass"},
        "exit": {"value": 0, "verdict": "pass" if exit_ok else "refuse"},
        "records_window": {"value": 1, "verdict": "pass"},
    }
    if drift is not None:
        out["sensor_drift"] = {"value": drift[0], "compared": drift[1], "verdict": "pass"}
    return out


class Staged(lab.Lab):
    """The lab's `execute` with every run staged: each records the bounds it was judged on."""

    def __init__(self, readings):  # no topology, cgroup or meter
        self.readings, self.runs, self.meters, self.c0 = readings, [], {}, 4
        self.topo = {"name": "t", "sha256": "0", "params": TOPO["params"]}

    def start(self):
        pass

    def launch_meter(self, key, s):
        self.meters[key] = type("Meter", (), {"stop": lambda self: None})()

    def settle(self, meter):
        pass

    def teardown(self):
        self.meters.clear()
        return []

    def run_dir(self, s):
        return None

    def run_one(self, s, **_kw):
        h = self.readings[s["kind"], s["arm"], s["repeat"]] if s["kind"] == "reference" else harness()
        return {"id": f"{s['kind']}-{s['arm']}-r{s['repeat']}", **s, "affinity": None, "harness": h} | {
            "judged_on": self.judged_on()["values"]
        }


def plan(reference=3, arms=("off", "auto")):
    return lab.expand(TOPO, [13, 4], list(arms), [7, 8], 1, reference=reference)


def readings():
    off = {("reference", "off", r): harness(late=v, late_max=10 * v) for r, v in enumerate((4.0, 9.5, 6.0))}
    pool = {("reference", "auto", r): harness(drift=(v, 40)) for r, v in enumerate((1.0, 0.95, 0.975))}
    return off | pool


class TestThePlan:
    def test_the_reference_runs_first_off_and_one_pool_arm_at_the_smallest_n_on_the_first_seed(self):
        specs = plan()
        ref = [(s["kind"], s["n"], s["arm"], s["seed"], s["repeat"]) for s in specs[:6]]
        assert ref == [("reference", n, a, 7, r) for a, n in (("off", 4), ("auto", 13)) for r in range(3)]
        assert all(s["kind"] != "reference" for s in specs[6:])

    def test_no_reference_asked_runs_none_and_an_off_only_plan_runs_off_alone(self):
        assert not [s for s in plan(0) if s["kind"] == "reference"]
        assert {s["arm"] for s in plan(arms=("off",)) if s["kind"] == "reference"} == {"off"}

    def test_the_cli_passes_reference_into_the_plan(self, tmp_path, capsys):
        topo = tmp_path / "t"
        topo.mkdir()
        doc = {"params": TOPO["params"], "plan": {"cores": [4], "arms": ["off"], "repeats": 1, "seeds": [1]}}
        (topo / "bga-topology.json").write_text(__import__("json").dumps(doc))
        assert lab.main([str(topo), "--out", str(tmp_path / "o"), "--plan", "--reference", "2"]) == 0
        kinds = [__import__("json").loads(x)["kind"] for x in capsys.readouterr().out.splitlines()]
        assert kinds == ["reference", "reference", "normal"]


class TestEveryLaterRunIsJudgedOnTheReference:
    def test_lab_json_names_the_reference_bounds_and_each_later_run_read_them(self):
        lb = Staged(readings())
        lb.execute(plan())
        bounds = lb.bounds
        assert bounds["source"] == "reference" and bounds["read"] == 6 and len(bounds["runs"]) == 6
        values = bounds["values"]
        assert values["lateness_p99_ms"] == 19.0 and values["lateness_max_ms"] == 190.0
        assert values["drift_share"] == pytest.approx(0.9)  # the worst miss share 0.05, doubled
        later = [r for r in lb.runs if r["kind"] != "reference"]
        assert later and all(r["judged_on"] == values for r in later)
        assert all(r["judged_on"] == lab.BOUNDS for r in lb.runs if r["kind"] == "reference")
        assert lb.document()["bounds"] == bounds

    def test_without_a_reference_the_provisional_bounds_judge_and_lab_json_says_so(self):
        lb = Staged({})
        lb.execute(plan(0))
        assert lb.document()["bounds"] == {"source": "provisional", "values": lab.BOUNDS}
        assert all(r["judged_on"] == lab.BOUNDS for r in lb.runs)

    def test_a_drift_reference_with_no_miss_vouches_for_one_row_in_those_compared_not_for_all(self):
        clean = readings() | {("reference", "auto", r): harness(drift=(1.0, 40)) for r in range(3)}
        lb = Staged(clean)
        lb.execute(plan())
        assert lb.bounds["values"]["drift_share"] == pytest.approx(0.95)  # 1 - 2 x 1/40

    def test_a_reference_that_never_completed_refuses_the_plan(self):
        broken = {k: v | {"exit": {"value": 3, "verdict": "refuse"}} for k, v in readings().items()}
        lb = Staged(broken)
        with pytest.raises(lab.Refused, match="0 of 6 runs completed"):
            lb.execute(plan())
        assert all(r["kind"] == "reference" for r in lb.runs), "a later run ran on no bound"

    def test_a_reference_whose_drift_misses_more_than_a_quarter_refuses_the_plan(self):
        bad = readings() | {("reference", "auto", 0): harness(drift=(0.7, 40))}
        with pytest.raises(lab.Refused, match="sensor drift share"):
            Staged(bad).execute(plan())


class TestADriftCheckOnNothingIsNoPass:
    def test_no_control_row_reads_n_a_and_never_refuses(self):
        out = lab._drift([{"wall": 1.0, "busy": 1.0}], [], 4, lab.BOUNDS)
        assert out["verdict"] == "n/a" and out["compared"] == 0 and out["value"] is None

    def test_a_compared_row_still_reads_pass_or_refuse(self):
        ticks = [{"wall": 1.0 + i * 0.05, "busy": 2.0} for i in range(10)]
        assert lab._drift(ticks, [{"busy_cores": 2.0, "t_us": 1.4e6}], 4, lab.BOUNDS)["verdict"] == "pass"
        assert lab._drift(ticks, [{"busy_cores": 9.0, "t_us": 1.4e6}], 4, lab.BOUNDS)["verdict"] == "refuse"


class TestJudgeHandsTheLabsBoundsToTheHarness:
    def test_judge_passes_the_bounds_it_holds(self, monkeypatch):
        seen = {}

        class Seen(Exception):
            pass

        def capture(rec, trace, ledger, **facts):
            seen.update(facts)
            raise Seen

        for name, fake in (("meter_rows", lambda m: []), ("read_jsonl", lambda p: []), ("parse_trace", lambda p: [])):
            monkeypatch.setattr(lab, name, fake)
        monkeypatch.setattr(lab, "harness_need", lambda topo, n: 0.0)
        monkeypatch.setattr(lab, "harness_checks", capture)
        mine = dict(lab.BOUNDS, lateness_p99_ms=123.0)
        lb = Staged({})
        lb.bounds, lb.killed, lb.topo = {"source": "reference", "values": mine}, {}, {"as_folded": False}
        lb._start_row = lambda meter, run_id: 0
        spec = {"n": 4, "no_hook": False, "kill_s": None}
        with pytest.raises(Seen):
            lab.Lab.judge(lb, spec, None, {"json": "x.json", "log": "x.log"}, "r", (None, {"cpus": None}, 0, []))
        assert seen["bounds"] is mine


class TestTheVerifiersHoles:
    def test_an_empty_timing_reading_sets_no_bound_of_zero(self):
        runs = [{"harness": harness(late=0.0, late_max=0.0)}, {"harness": harness(late=0.0, late_max=0.0)}]
        values = lab.reference_bounds(runs)
        assert values["lateness_p99_ms"] == lab.BOUNDS["lateness_p99_ms"] and values["start_lag_p99_ms"] == 6.0

    def test_a_reference_whose_only_completed_runs_are_pool_runs_refuses(self):
        broken = readings() | {("reference", "off", r): harness(exit_ok=False) for r in range(3)}
        with pytest.raises(lab.Refused, match="3 of 6 runs completed, none on arm off"):
            Staged(broken).execute(plan())
