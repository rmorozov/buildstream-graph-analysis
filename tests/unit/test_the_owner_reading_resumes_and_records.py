"""UX-2017: `tools/owner_reading.py` writes one JSON the four rows read, resumes without re-running a finished
leg, records a failed leg and runs the rest, and records a leg the head cannot run as skipped with its reason."""

import json
import subprocess
import sys
import tarfile
from pathlib import Path

import pytest

from tools import owner_reading as o

ROOT = Path(__file__).resolve().parents[2]
ROWS = ("UX-1280", "UX-1520", "UX-1548", "UX-1858", "UX-2215", "UX-2216", "UX-2502", "UX-2503")


def _run(tmp_path, runner, *extra):
    out = tmp_path / "reading.json"
    code = o.main(["--dry-run", "--out", str(out), *extra], runner=runner)
    return code, json.loads(out.read_text())


class Recorder:
    def __init__(self, fail=(), stop=None):
        self.calls, self.fail, self.stop = [], set(fail), stop

    def __call__(self, leg, out):
        if leg.name == self.stop:
            raise KeyboardInterrupt
        self.calls.append(leg.name)
        code, text = o.fake_leg(leg, out)
        return (1, text) if leg.name in self.fail else (code, text)


def test_the_cli_dry_run_writes_the_json_and_the_tarball(tmp_path):
    out = tmp_path / "reading.json"
    run = subprocess.run(
        [sys.executable, str(ROOT / "tools/owner_reading.py"), "--dry-run", "--out", str(out)],
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert run.returncode == 0, run.stderr
    reading = json.loads(out.read_text())
    assert reading["schema"] == o.SCHEMA and reading["head"]["sha"] and reading["host"]["kernel"]
    assert reading["estimate_min"] > 0 and "at most" in run.stdout
    with tarfile.open(tmp_path / "reading.logs.tar.gz") as tar:
        assert "reading.json.d/pairs/builds.txt" in tar.getnames()


def test_every_row_has_a_leg_and_every_leg_carries_its_arms(tmp_path):
    code, reading = _run(tmp_path, Recorder())
    assert code == 0
    assert {row for leg in o.LEGS for row in leg.rows} == set(ROWS)
    for leg in o.LEGS:
        entry = reading["legs"][leg.name]
        if entry["status"] == "skipped" or leg.name == "calibrate":
            continue
        assert entry["status"] == "ok" and entry["rows"] == list(leg.rows)
        arms = {b["arm"] for b in entry["builds"]}
        assert arms == set(leg.arms), leg.name
        assert {b["repeat"] for b in entry["builds"]} == {1, 2, 3}, leg.name
    pairs = reading["legs"]["pairs"]
    first = pairs["builds"][0]
    assert (first["wall_s"], first["peak"], first["cores_busy"]) == (101.0, 8, 8.0)
    assert first["books"]["final"][0]["balanced"] is True
    assert pairs["notices"] and all("::notice" in n for n in pairs["notices"])
    assert pairs["load_before"] and len(pairs["load_before"]) == 3


def test_a_resumed_run_skips_finished_legs(tmp_path):
    with pytest.raises(KeyboardInterrupt):
        _run(tmp_path, Recorder(stop="calibrate"))
    first = json.loads((tmp_path / "reading.json").read_text())
    assert [first["legs"][n]["status"] for n in ("subpool", "tokencost", "calibrate")] == ["ok", "ok", "interrupted"]
    again = Recorder()
    code, reading = _run(tmp_path, again)
    assert code == 0
    assert "subpool" not in again.calls and "tokencost" not in again.calls
    assert again.calls[0] == "calibrate"
    assert reading["legs"]["subpool"]["builds"] == first["legs"]["subpool"]["builds"]


def test_a_failed_leg_is_recorded_and_the_rest_still_run(tmp_path):
    failing = Recorder(fail={"cap3"})
    code, reading = _run(tmp_path, failing)
    assert code == 1
    assert reading["legs"]["cap3"]["status"] == "failed" and reading["legs"]["cap3"]["exit_code"] == 1
    assert reading["legs"]["memgiant"]["status"] == "ok" and "memgiant" in failing.calls
    again = Recorder()
    assert _run(tmp_path, again)[0] == 0
    assert again.calls == ["cap3"]


def test_a_leg_that_raises_is_recorded_as_failed(tmp_path):
    def runner(leg, out):
        if leg.name == "pairs":
            raise OSError("no such file")
        return o.fake_leg(leg, out)

    code, reading = _run(tmp_path, runner)
    assert code == 1 and reading["legs"]["pairs"]["status"] == "failed"
    assert "no such file" in reading["legs"]["pairs"]["tail"] and reading["legs"]["cap3"]["status"] == "ok"


def test_a_leg_the_head_cannot_run_is_skipped_with_its_reason(tmp_path, monkeypatch):
    # a head without graviton_arms.sh's `gate` mode, whichever head this runs on
    monkeypatch.setattr(o.BY_NAME["gate"], "needs", lambda: o._gate_mode('echo "usage: $0 pairs|cap3|diag"'))
    _, reading = _run(tmp_path, Recorder())
    gate = reading["legs"]["gate"]
    assert gate["status"] == "skipped" and "UX-1856" in gate["reason"]
    assert o._gate_mode('echo "usage: $0 pairs|cap3|gate|diag"') is None
    assert o._gate_mode('echo "usage: $0 pairs|cap3|diag"')


def test_another_head_refuses_to_resume(tmp_path, monkeypatch):
    _run(tmp_path, Recorder(), "--only", "subpool")
    monkeypatch.setattr(o, "head", lambda: {"sha": "0" * 40, "dirty": False})
    assert o.main(["--dry-run", "--out", str(tmp_path / "reading.json")], runner=Recorder()) == 2


def test_a_build_line_with_no_peak_reads_none(tmp_path):
    (tmp_path / "builds.txt").write_text(
        "off wall 139.9s head 1.2s tail 3.4s cpu 751s mem 300M giant-peak ? jobserver -\n"
    )
    build = o.parse(o.BY_NAME["pairs"], tmp_path, "")["builds"][0]
    assert (build["arm"], build["peak"], build["cores_busy"], build["books"]) == ("off", None, 5.37, None)


def test_the_token_leg_prints_what_the_reader_parses(capsys):
    from tests import subpool_measure, token_fault

    if token_fault.build_helper() is None:
        pytest.skip("no C compiler on PATH")
    subpool_measure.tokens(calls=3)
    builds = o.parse(o.BY_NAME["tokencost"], Path("/nonexistent"), capsys.readouterr().out)["builds"]
    assert {(b["arm"], b["repeat"]) for b in builds} == {(a, r) for a in ("bare", "client") for r in (1, 2, 3)}
    assert all(b["acquires"] == (3 if b["arm"] == "client" else 0) for b in builds)


def test_a_dry_run_never_resumes_into_a_measured_reading(tmp_path, monkeypatch):
    _run(tmp_path, Recorder(), "--only", "subpool")
    monkeypatch.setattr(o, "_refusals", lambda reading, state: [])
    again = Recorder()
    assert o.main(["--out", str(tmp_path / "reading.json")], runner=again) == 2 and again.calls == []


def test_another_cpu_set_refuses_to_resume(tmp_path, monkeypatch):
    _run(tmp_path, Recorder(), "--only", "subpool")
    real = o.host()
    monkeypatch.setattr(o, "host", lambda: {**real, "usable_cpus": [*real["usable_cpus"], 9999]})
    again = Recorder()
    assert o.main(["--dry-run", "--out", str(tmp_path / "reading.json")], runner=again) == 2 and again.calls == []
    assert json.loads((tmp_path / "reading.json").read_text())["host"]["usable_cpus"] == real["usable_cpus"]


def test_a_fresh_plan_keeps_the_reading_and_its_state(tmp_path):
    _run(tmp_path, Recorder(), "--only", "subpool")
    before = sorted(p.name for p in (tmp_path / "reading.json.d").iterdir())
    assert o.main(["--dry-run", "--plan", "--fresh", "--out", str(tmp_path / "reading.json")], runner=Recorder()) == 0
    assert (tmp_path / "reading.json").is_file() and not (tmp_path / "reading.json.old").exists()
    assert sorted(p.name for p in (tmp_path / "reading.json.d").iterdir()) == before


def test_a_measured_patched_leg_the_reader_refuses_is_failed_and_retried(tmp_path):
    # fake_leg leaves no stamped bst log, so patched_arms.read() refuses every build
    leg = o.BY_NAME["patched"]
    measured = {"dry_run": False, "legs": {}}
    o._leg(leg, measured, tmp_path, o.fake_leg)
    entry = measured["legs"]["patched"]
    assert entry["exit_code"] == 0 and entry["patched"]["problems"]
    assert entry["status"] == "failed"
    dry = {"dry_run": True, "legs": {}}
    o._leg(leg, dry, tmp_path, o.fake_leg)
    assert dry["legs"]["patched"]["status"] == "ok"
