"""UX-1858: the gate's win is read as the jobs' own peak, with cores busy reported beside it; census.py prices the rest.

`check_gate.py` is fed arm directories laid out as `arms.sh` writes them. Three real hook captures
(`tests/fixtures/forced_width/`, `capture.sh`: make 4.3, one per spelling, 64 `burn` jobs forced to -j8) are the
ungated arms: widths under the hook, not gate arms. A gated arm's log is built here in the hook's START/END
shape at the peak a case needs. The ledger is ticked out of a real `PoolController` whose vault a saturating make has
drained, so it withdraws nothing and holds at its seed; the host series and the report are written in the shapes
`HostSampler` and `report_block` write. The readings themselves come from CI and CodSpeed, which have `bst` and `bwrap`.
"""

import importlib.util
import json
import os
import pathlib
import re
import subprocess
import sys

import pytest
import yaml

from tools.jobserver import _io, controller

REPO = pathlib.Path(__file__).resolve().parents[2]
EXAMPLE = REPO / "examples/20-forced-width"
FIXTURES = REPO / "tests/fixtures/forced_width"
ELEMENTS = ("makefile.bst", "eval.bst", "expand.bst")
HOST = {"nproc": 4, "cpu_model": "Test CPU", "kernel": "6.1.0"}
FAIL_LINE = re.compile(r"^FAIL gate: repeat [0-9]+: [^ ]+ peak [0-9]+ over", re.M)  # the CI mutation leg's grep


def _load(name):
    spec = importlib.util.spec_from_file_location(name, EXAMPLE / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


check_gate = _load("check_gate")
census = _load("census")


def _log(kind, pid, ts, element, word="sh -c loop burn job"):
    cmd = word if kind == "START" else "cat"
    return f"{kind} pid={pid} ppid=1 ts={ts} element={element} inv=none start={pid} argv=whole cmd={cmd}\n"


def _waves(element, peak, jobs=64, base=1000.0):
    """The hook's records for `jobs` burn jobs in waves of `peak`, each a second long: the most alive at once is `peak`."""
    text = ""
    for job in range(jobs):
        start = base + job // peak
        text += _log("START", 5000 + job, start, element) + _log("END", 5000 + job, start + 0.9, element)
    return text


def _trace(peak, elements):
    """Real captured spellings when `peak` is None (each element's own file), else waves of `peak`."""
    if peak is None:
        out = ""
        for name in elements:
            text = (FIXTURES / f"{name.removesuffix('.bst')}.trace").read_text() if name in ELEMENTS else None
            out += text if text else (FIXTURES / "makefile.trace").read_text().replace("makefile.bst", name)
        return out
    return "".join(_waves(name, peak) for name in elements)


def _control_rows(scratch, ceiling, capacity, over, ticks, psi):
    """`ticks` rows from a real `PoolController` (ceiling, seed `ceiling - 1`) whose vault a saturating make has
    drained: `over` of them at busy above the capacity, the rest at it. It withdraws nothing, so `pool` holds."""
    scratch.mkdir()
    _path, fd, _seeded = _io.open_jobserver(ceiling, str(scratch))
    os.read(fd, ceiling)
    ledger = scratch / "ledger.jsonl"
    paths = {"cpu": str(scratch / "no-psi"), "memory": str(scratch / "no-mem")}
    pc = controller.PoolController(fd, ceiling, capacity, str(ledger), paths)
    for k in range(ticks):
        pc.tick(busy_cores=capacity + 1.9 if k < over or k == ticks - 1 else float(capacity), psi_some10=psi)
    os.close(fd)
    return [json.loads(line) for line in ledger.read_text().splitlines() if line.strip()]


def _arm(
    root,
    name,
    *,
    peak=None,
    p95=4.0,
    samples=40,
    busy_over=58,
    ticks=59,
    host=None,
    capacity=2,
    ceiling=4,
    seed=None,
    pool_max=None,
    outside=0,
    psi=None,
    report=None,
    elements=ELEMENTS,
):
    """One capture directory. Samples and ticks sit inside the jobs' window; `outside` idle samples sit before it.
    `peak` None is the real -j8 logs. The sim's pool: ceiling 4, seed 3, capacity 2; `pool_max` is the ledger's."""
    path = root / name
    path.mkdir(parents=True)
    host = host or HOST
    (path / "trace.log").write_text(_trace(peak, elements))
    jobs, _versions, last = check_gate.read_trace(str(path / "trace.log"))
    spans = [span for rows in jobs.values() for span in rows]
    start, end = min(s for s, _ in spans), max(e or last for _, e in spans)
    wall0, mono0 = 1_700_000_000.0, start - 100.0
    rows = [{"schema": "host-samples/v1", "wall_at_start": wall0, "monotonic_at_start": mono0}]
    rows += [{"t": start - 1000 + k, "cores": host["nproc"], "cpu_busy_cores": 0.1} for k in range(outside)]
    # one sample in twenty is idle, so the series' p95 is `p95`
    rows += [
        {
            "t": start + (end - start) * (k + 1) / (samples + 1),
            "cores": host["nproc"],
            "cpu_busy_cores": p95 if k % 20 else 1.0,
        }
        for k in range(samples)
    ]
    (path / "host-samples.jsonl").write_text("".join(json.dumps(row) + "\n" for row in rows))
    # the last tick is over capacity and stamped before the jobs: no row of the build's contrast
    ledger = _control_rows(path / "scratch", ceiling, capacity, busy_over, ticks + 1, psi)
    for k, row in enumerate(ledger):
        at = start + (end - start) * (k + 1) / (ticks + 1) if k < ticks else start - 60
        row["t_us"] = int((at - mono0 + wall0) * 1e6)
    ledger.insert(0, {"event": "acquire", "pid": 1, "t": 1.0})  # a non-tick row: never a control tick
    (path / "plane2.json.jobserver_ledger.jsonl").write_text("".join(json.dumps(row) + "\n" for row in ledger))
    held = max(row["pool"] for row in ledger if "action" in row)
    pool = {
        "ceiling": ceiling,
        "capacity": capacity,
        "seed": ceiling - 1 if seed is None else seed,
        "pool_max": held if pool_max is None else pool_max,
    }
    report = report if report is not None else {"jobserver": ceiling, "jobserver_pool": pool}
    (path / "plane2.json").write_text(json.dumps({**report, "per_element_parallelism": [{"peak_concurrency": 1}]}))
    (path / "host.json").write_text(json.dumps(host))
    return path


def _arms(tmp_path, repeats=3, ungated=None, gated=None, repeat=None):
    """`off-N` (gate left out, the real -j8 logs) and `on-N` (the sim's peak 4); `repeat` maps a repeat to its own
    `(ungated, gated)` overrides, beside those given to every repeat."""
    for n in range(1, repeats + 1):
        mine = (repeat or {}).get(n, ({}, {}))
        _arm(tmp_path, f"off-{n}", **{**(ungated or {}), **mine[0]})
        _arm(tmp_path, f"on-{n}", **{"peak": 4, **(gated or {}), **mine[1]})
    return tmp_path


def _run(root, *args, repeats=None):
    """The check over `root`, wanting as many repeats as the root has (`repeats` says otherwise)."""
    wanted = repeats or len(list(root.glob("off-*"))) or 1
    code, lines = check_gate.check(str(root), *args, repeats=wanted)
    return code, "\n".join(lines)


def test_the_recorded_spellings_each_force_eight_under_the_hook():
    for name in ELEMENTS:
        jobs, versions, last = check_gate.read_trace(str(FIXTURES / f"{name.removesuffix('.bst')}.trace"))
        assert {e: len(v) for e, v in jobs.items()} == {name: 64}
        assert check_gate.peaks(jobs, last) == {name: 8} and versions == {name: "4.3"}


def test_the_sims_arm_exits_zero_with_equal_cores_busy_and_every_tick_over_capacity(tmp_path):
    """Live PoolController sim, ceiling 4, capacity 2, seed 3: peak 4, the pool held at 3, busy_over 58/59 in both arms."""
    code, out = _run(_arms(tmp_path))
    assert code == 0, out
    assert out.splitlines()[-1].startswith("OK gate: 3 repeats")
    assert "gated bound 4 (seed 3, pool_max 3)" in out and "p95 4.00 -> 4.00" in out
    assert "over capacity 58/59 (98%) -> 58/59 (98%)" in out, out
    arm = check_gate.read_arm(str(tmp_path / "on-1"))
    assert (arm["peaks"]["makefile.bst"], arm["pool_max"], arm["capacity"]) == (4, 3, 2)


def test_the_gate_left_out_names_the_repeat_element_and_peak(tmp_path):
    code, out = _run(_arms(tmp_path), "off", "off")  # the CI mutation leg: `--gated off`
    assert code == 1 and FAIL_LINE.search(out), out
    assert "repeat 1: makefile.bst peak 8 over max(seed, pool_max) + 1 = 4" in out


@pytest.mark.parametrize(
    "pool, peak, code",
    [
        ({"ceiling": 4}, 4, 0),  # seed 3, pool_max 3: bound 4
        ({"ceiling": 4}, 5, 1),
        ({"ceiling": 7, "seed": 3, "pool_max": 5}, 6, 0),  # pool_max past the seed: bound 6
        ({"ceiling": 7, "seed": 3, "pool_max": 5}, 7, 1),
        ({"ceiling": 7, "seed": 3, "pool_max": 2}, 4, 0),  # seed past pool_max: bound 4
        ({"ceiling": 7, "seed": 3, "pool_max": 2}, 5, 1),
    ],
)
def test_the_gated_peak_is_held_to_the_larger_of_seed_and_pool_max_plus_one(tmp_path, pool, peak, code):
    got, out = _run(_arms(tmp_path, ungated=pool, gated={**pool, "peak": peak}))
    assert got == code, out
    assert code == 0 or FAIL_LINE.search(out)


def test_the_bound_is_not_the_capacity_and_cores_busy_is_not_a_gate(tmp_path):
    """The sim's arm has peak 4 over a capacity of 2; here the gated p95 and the ticks over capacity are the worse."""
    code, out = _run(_arms(tmp_path, ungated={"p95": 3.0}, gated={"p95": 3.9, "busy_over": 59}))
    assert code == 0, out  # a gated p95 above the ungated one, and more ticks over capacity: neither gates


def test_the_repeat_that_breaks_the_bound_is_named_and_every_repeat_reports_its_own_p95(tmp_path):
    root = _arms(
        tmp_path,
        repeat={
            1: ({"p95": 4.0}, {"p95": 3.5}),
            2: ({"p95": 4.1}, {"p95": 3.6}),
            3: ({"p95": 4.2}, {"peak": 9}),
        },
    )
    code, out = _run(root)
    assert code == 1 and "repeat 3: makefile.bst peak 9 over" in out and "repeat 1: makefile.bst peak" not in out, out
    reports = [line for line in out.splitlines() if line.startswith("repeat ") and "cores busy" in line]
    assert len(reports) == 3
    assert "p95 4.00 -> 3.50" in reports[0] and "p95 4.10 -> 3.60" in reports[1] and "p95 4.20 ->" in reports[2]


@pytest.mark.parametrize("repeat", [1, 2, 3])
def test_each_repeat_can_fail_the_call(tmp_path, repeat):
    code, out = _run(_arms(tmp_path, repeat={repeat: ({}, {"peak": 5})}))
    assert code == 1 and f"repeat {repeat}: makefile.bst peak 5" in out, out


def test_plane_ones_peak_is_not_read(tmp_path):
    root = _arms(tmp_path, repeats=1)
    for name in ("off-1", "on-1"):
        report = json.loads((root / name / "plane2.json").read_text())
        report["per_element_parallelism"] = [{"element": e, "peak_work_concurrency": 99} for e in ELEMENTS]
        (root / name / "plane2.json").write_text(json.dumps(report))
    code, out = _run(root)
    assert code == 0 and "99" not in out, out


def test_no_element_escaping_ungated_is_no_contrast_and_names_each_with_its_make(tmp_path):
    got, out = _run(_arms(tmp_path, repeats=1, ungated={"ceiling": 8}, gated={"ceiling": 8}))
    assert got == 2 and "no element escapes ungated" in out, out
    assert "('makefile.bst', '4.3')" in out, out


def test_the_ceiling_is_the_captures_not_an_argument(tmp_path):
    ok, _ = _run(_arms(tmp_path / "a", repeats=1, ungated={"ceiling": 7}, gated={"ceiling": 7, "peak": 7}))
    assert ok == 0  # escape: 8 > 7
    refused, _ = _run(_arms(tmp_path / "b", repeats=1, ungated={"ceiling": 8}, gated={"ceiling": 8}))
    assert refused == 2


@pytest.mark.parametrize("samples, code", [(19, 2), (20, 0)])
@pytest.mark.parametrize("arm", ["ungated", "gated"])
def test_fewer_than_twenty_host_samples_in_an_arm_is_no_contrast(tmp_path, arm, samples, code):
    got, out = _run(_arms(tmp_path, **{arm: {"samples": samples}}))
    assert got == code, out
    assert code == 0 or f"{samples} host samples, under 20" in out


def test_samples_outside_the_jobs_window_are_not_samples(tmp_path):
    got, out = _run(_arms(tmp_path, gated={"samples": 5, "outside": 200}))
    assert got == 2 and "5 host samples, under 20" in out, out


def test_the_ticks_are_read_where_the_jobs_ran(tmp_path):
    """The over-capacity tick stamped 60 s before the first job is no row of the build's contrast."""
    arm = check_gate.read_arm(str(_arm(tmp_path, "off-1", busy_over=12, ticks=40)))
    assert (arm["busy_over"], arm["ticks"]) == (12, 40)


def test_the_p95_is_nearest_rank():
    assert check_gate.p95(list(range(1, 101))) == 95
    assert check_gate.p95([1.0] * 19 + [9.0]) == 1.0 and check_gate.p95([1.0] * 18 + [9.0, 9.0]) == 9.0


@pytest.mark.parametrize("field, other", [("nproc", 8), ("cpu_model", "Other CPU"), ("kernel", "6.8.0")])
def test_arms_from_different_hosts_are_no_contrast(tmp_path, field, other):
    got, out = _run(_arms(tmp_path, gated={"host": {**HOST, field: other}}))
    assert got == 2 and "arms from different hosts" in out, out


def test_a_host_series_that_disagrees_with_the_fingerprint_is_a_different_host(tmp_path):
    root = _arms(tmp_path, repeats=1)
    rows = [json.loads(line) for line in (root / "on-1" / "host-samples.jsonl").read_text().splitlines()]
    for row in rows[1:]:
        row["cores"] = 8
    (root / "on-1" / "host-samples.jsonl").write_text("".join(json.dumps(row) + "\n" for row in rows))
    got, out = _run(root)
    assert got == 2 and "different hosts" in out, out


def test_a_missing_fingerprint_is_no_contrast(tmp_path):
    root = _arms(tmp_path, repeats=1)
    (root / "on-1" / "host.json").unlink()
    got, out = _run(root)
    assert got == 2 and "no host.json" in out, out


def test_arms_that_ran_different_pools_are_no_contrast(tmp_path):
    got, out = _run(_arms(tmp_path, gated={"capacity": 4}))
    assert got == 2 and "pools differ" in out, out


@pytest.mark.parametrize("missing", ["ceiling", "seed", "pool_max"])
def test_a_pool_value_unread_is_no_contrast(tmp_path, missing):
    pool = {"ceiling": 4, "capacity": 2, "seed": 3, "pool_max": 3, missing: None}
    got, out = _run(_arms(tmp_path, repeats=1, gated={"report": {"jobserver": 4, "jobserver_pool": pool}}))
    assert got == 2 and "names no integer ceiling, seed and pool_max: {" in out, out


@pytest.mark.parametrize(
    "gated, ungated",
    [
        ({"elements": ELEMENTS[:2]}, {}),
        ({}, {"elements": ELEMENTS[1:]}),
        ({"elements": ("unknown", *ELEMENTS[1:])}, {"elements": ("unknown", *ELEMENTS[1:])}),
    ],
)
def test_an_element_missing_from_an_arm_or_relabelled_unknown_is_no_contrast(tmp_path, gated, ungated):
    got, out = _run(_arms(tmp_path, repeats=1, gated=gated, ungated=ungated))
    assert got == 2 and "elements differ or are unlabelled" in out, out


def test_fewer_than_three_paired_arms_is_no_contrast(tmp_path):
    root = _arms(tmp_path, repeats=2)
    code, lines = check_gate.check(str(root))
    assert code == 2 and "3 repeats wanted" in lines[-1], lines
    _arm(root, "off-3")
    code, lines = check_gate.check(str(root))  # off-3 has no on-3: an unpaired repeat is not a third
    assert code == 2 and "3 ungated and 2 gated arms, 2 paired" in lines[-1], lines
    _arm(root, "on-4", peak=4)
    code, lines = check_gate.check(str(root))
    assert code == 2 and "2 paired" in lines[-1], lines
    code, lines = check_gate.check(str(root), repeats=2)
    assert code == 0, lines


def test_no_repeat_with_both_arms_is_no_contrast(tmp_path):
    _arm(tmp_path, "off-1")
    got, out = _run(tmp_path)
    assert got == 2 and "no repeat has both" in out, out


def test_one_repeat_refused_refuses_the_call(tmp_path):
    root = _arms(tmp_path)
    (root / "off-2" / "host-samples.jsonl").write_text(
        (root / "off-2" / "host-samples.jsonl").read_text().splitlines()[0] + "\n"
    )
    got, out = _run(root)
    assert got == 2 and "repeat 2: ungated has 0 host samples" in out, out


def test_the_psi_is_reported_only(tmp_path):
    got, out = _run(_arms(tmp_path, repeats=1))
    assert got == 0 and "psi max absent -> absent" in out, out
    got, out = _run(_arms(tmp_path / "p", repeats=1, ungated={"psi": 12.5}, gated={"psi": 30.0}))
    assert got == 0 and "psi max 12.5 -> 30.0" in out, out


# the job peak off the hook's records


def _read(tmp_path, text):
    log = tmp_path / "t.log"
    log.write_text(text)
    return check_gate.read_trace(str(log))


def test_a_job_with_no_end_is_alive_to_the_logs_last_line_and_a_tie_is_not_overlap(tmp_path):
    jobs, _versions, last = _read(
        tmp_path,
        _log("START", 1, 1.0, "e.bst")
        + _log("START", 2, 2.0, "e.bst")
        + _log("START", 3, 6.0, "e.bst")
        + _log("END", 2, 6.0, "e.bst")
        + _log("END", 3, 7.0, "e.bst"),
    )  # pid 1 never ends (killed); pid 2 ends as pid 3 starts
    assert last == 7.0 and jobs["e.bst"][0] == (1.0, None)
    assert check_gate.peaks(jobs, last) == {"e.bst": 2}  # 1 and 2 alive together, then 1 and 3: never three
    jobs, _versions, last = _read(
        tmp_path,
        _log("START", 1, 1.0, "e.bst")
        + _log("END", 1, 3.0, "e.bst")
        + _log("START", 2, 3.0, "e.bst")
        + _log("END", 2, 4.0, "e.bst"),
    )
    assert check_gate.peaks(jobs, last) == {"e.bst": 1}


def test_a_reused_pid_is_another_job(tmp_path):
    """pid 10 (start 100) never ends; pid 10 again (start 200) starts and ends: two jobs alive at once."""
    first = "START pid=10 ppid=1 ts=1.0 element=e.bst inv=none start=100 argv=whole cmd=sh -c loop burn job\n"
    again = "START pid=10 ppid=1 ts=2.0 element=e.bst inv=none start=200 argv=whole cmd=sh -c loop burn job\n"
    end = "END pid=10 ppid=1 ts=3.0 element=e.bst inv=none start=200 argv=whole cmd=cat\n"
    jobs, _versions, last = _read(tmp_path, first + again + end)
    assert jobs["e.bst"] == [(1.0, None), (2.0, 3.0)] and check_gate.peaks(jobs, last) == {"e.bst": 2}


def test_an_end_read_before_its_start_closes_that_job(tmp_path):
    end = "END pid=10 ppid=1 ts=3.0 element=e.bst inv=none start=100 argv=whole cmd=cat\n"
    start = "START pid=10 ppid=1 ts=2.0 element=e.bst inv=none start=100 argv=whole cmd=sh -c loop burn job\n"
    other = _log("START", 11, 2.5, "e.bst") + _log("END", 11, 9.0, "e.bst")
    jobs, _versions, last = _read(tmp_path, end + start + other)
    assert sorted(jobs["e.bst"]) == [(2.0, 3.0), (2.5, 9.0)]
    assert check_gate.peaks(jobs, last) == {"e.bst": 2}


def test_a_shell_that_wraps_a_burn_is_not_a_second_job_and_a_cut_line_is_skipped(tmp_path):
    wrapper = (
        "START pid=9 ppid=1 ts=1.0 element=e.bst inv=none start=9 argv=whole "
        "cmd=/bin/sh -c sh\\x20-c\\x20loop\\x20burn\\x20job-00\n"
    )
    cut = "START pid=11 ppid=1 ts=3.0 element=e.bst"
    jobs, _versions, _last = _read(
        tmp_path, wrapper + _log("START", 10, 1.0, "e.bst") + _log("END", 10, 2.0, "e.bst") + cut
    )
    assert jobs == {"e.bst": [(1.0, 2.0)]}


def test_the_fingerprint_names_nproc_cpu_model_and_kernel():
    out = subprocess.run(
        [sys.executable, str(EXAMPLE / "check_gate.py"), "--fingerprint"], capture_output=True, text=True
    )
    assert out.returncode == 0 and set(json.loads(out.stdout)) == {"nproc", "cpu_model", "kernel"}


def test_the_command_line_reads_the_arms_and_exits_with_the_verdict(tmp_path):
    root = _arms(tmp_path)
    run = [sys.executable, str(EXAMPLE / "check_gate.py"), str(root)]
    ok = subprocess.run(run, capture_output=True, text=True)
    mutated = subprocess.run([*run, "--gated", "off"], capture_output=True, text=True)
    assert (ok.returncode, mutated.returncode) == (0, 1), (ok.stdout, mutated.stdout)
    assert FAIL_LINE.search(mutated.stdout)
    assert subprocess.run([sys.executable, str(EXAMPLE / "check_gate.py")], capture_output=True).returncode == 2


# census.py


def _escape(reason="own pool", cmd="/usr/bin/make -j8", width=8, cpu=2_000_000, argv="whole"):
    return {"reason": reason, "cmd": cmd, "width": width, "descendant_cpu_us": cpu, "argv": argv}


def _report(escapes, sha="aa" * 32):
    return {"jobserver_escapes": escapes, "cache_key_set": {"sha256": sha, "elements": 3}}


OFF = _report(
    {
        "a.bst": [_escape(), _escape(cpu=3_000_000)],
        "b.bst": [
            _escape(cmd="/usr/bin/ninja", width="unlimited", cpu=5_000_000),
            _escape(cmd="cmake --build", width=None, cpu=None),
        ],
    }
)
ON = _report(
    {
        "a.bst": [_escape(cpu=1_000_000)],
        "b.bst": [_escape(reason="no jobserver client", cmd="/usr/bin/samu", width=None, cpu=500_000)],
    }
)


def test_the_census_prices_each_class_off_beside_on_at_fixed_sums():
    code, lines = census.census(OFF, ON)
    out = "\n".join(lines)
    assert code == 0, out
    assert "own pool                   make           numeric    2 pools, 5.0 CPU-s -> 1 pools, 1.0 CPU-s" in out
    assert "own pool                   ninja          unlimited  1 pools, 5.0 CPU-s -> 0 pools, 0.0 CPU-s" in out
    assert "no jobserver client        samu           unknown    0 pools, 0.0 CPU-s -> 1 pools, 0.5 CPU-s" in out
    assert "total" in out and "4 pools, 10.0 CPU-s (1 partial, left out) -> 2 pools, 1.5 CPU-s" in out
    assert "residue (gate on, priced): 2 pools, 1.5 CPU-s" in out
    assert census.NOT_PRICED in lines


def test_a_row_measured_for_only_some_descendants_is_partial_and_left_out_of_the_total_and_residue():
    short = {**_escape(cpu=3_000_000), "descendants": 2, "descendant_cpu_measured": 1}
    whole = {**_escape(cpu=1_000_000), "descendants": 2, "descendant_cpu_measured": 2}
    assert census.classes({"a.bst": [short, whole]}) == {
        ("own pool", "make", "numeric"): {"pools": 2, "cpu_us": 1_000_000, "partial": 1}
    }
    code, lines = census.census(_report({"a.bst": [short, whole]}), _report({"a.bst": [short]}))
    out = "\n".join(lines)
    assert code == 0 and "2 pools, 1.0 CPU-s (1 partial, left out) -> 1 pools, 0.0 CPU-s (1 partial, left out)" in out
    assert "residue (gate on, priced): 1 pools, 0.0 CPU-s (1 partial, left out)" in out and "3.0" not in out


def test_a_partial_row_is_counted_and_never_summed():
    cells = census.classes({"a.bst": [_escape(cpu=4_000_000), _escape(cpu=None), _escape(cpu=1_000_000)]})
    assert cells == {("own pool", "make", "numeric"): {"pools": 3, "cpu_us": 5_000_000, "partial": 1}}


def test_a_report_with_no_escapes_read_or_another_ref_is_no_census():
    code, lines = census.census({"jobserver_escapes": None}, ON)
    assert code == 2 and "gate off report read no escapes" in lines[0]
    code, lines = census.census(OFF, _report(ON["jobserver_escapes"], sha="bb" * 32))
    assert code == 2 and "two refs, not a before and after" in lines[0]
    for report in (
        {"jobserver_escapes": {}},
        {"jobserver_escapes": {}, "cache_key_set": {"sha256": None}},
        {"jobserver_escapes": {}, "cache_key_set": None},
    ):
        for pair in ((report, ON), (OFF, report)):
            code, lines = census.census(*pair)
            assert code == 2 and "no ref to compare" in lines[0], lines


# the wiring


def _step(workflow, name):
    text = (REPO / ".github/workflows" / workflow).read_text()
    steps = yaml.safe_load(text)["jobs"]
    for job in steps.values():
        for step in job["steps"]:
            if step.get("name", "").startswith(name):
                return step
    raise AssertionError(f"{workflow} has no step {name!r}")


def test_ci_reads_the_arms_on_push_and_the_mutation_leg_must_exit_one():
    step = _step("ci.yml", "Build + capture 20-forced-width")
    run = step["run"]
    assert step["if"] == "github.event_name == 'push' && matrix.group == 'graphs'"
    assert run.index("arms.sh") < run.index("check_gate.py") < run.index("--gated off")
    assert re.search(r'test "\$rc" -eq 1', run) and "tee \"$OUT/check.txt\"" in run
    grep = re.search(r"grep -Eq '([^']+)' \"\$OUT/mutation.txt\"", run)
    assert grep and grep.group(1) == FAIL_LINE.pattern and run.index("-eq 1") < run.index("grep -Eq")


def test_a_mutation_leg_that_exits_one_without_a_fail_line_is_refused(tmp_path):
    """The missing-directory run exits 1 with a traceback: `test $rc -eq 1` alone would take it for the gate seen."""
    run = _step("ci.yml", "Build + capture 20-forced-width")["run"]
    grep = re.search(r"grep -Eq '([^']+)'", run).group(1)
    check = [sys.executable, str(EXAMPLE / "check_gate.py")]
    gone = subprocess.run([*check, str(tmp_path / "missing"), "--gated", "off"], capture_output=True, text=True)
    assert gone.returncode == 1 and not re.search(grep, gone.stdout, re.M)
    seen = subprocess.run([*check, str(_arms(tmp_path)), "--gated", "off"], capture_output=True, text=True)
    assert seen.returncode == 1 and re.search(grep, seen.stdout, re.M)


def test_arms_off_then_on_with_the_switch_only_on_the_off_arm_at_half_the_cores():
    text = (EXAMPLE / "arms.sh").read_text()
    switch = 'if [ "$arm" = off ]; then export BST_TRACE_JSGATE=off; else unset BST_TRACE_JSGATE; fi'
    assert text.index("for arm in off on") < text.index(switch)
    assert "--jobserver auto --jobserver-capacity \"$CAP\"" in text and "CAP=$((NCPU / 2))" in text
    assert '--option width "$WIDTH"' in text
    assert "BUILDERS=$((NCPU / 8))" in text and "wipe_own_cache; rm -rf .bga" in text
    assert subprocess.run(["sh", "-n", str(EXAMPLE / "arms.sh")]).returncode == 0


def _width_for(nproc):
    """arms.sh's own `width_for`, run by sh."""
    text = (EXAMPLE / "arms.sh").read_text()
    function = text[text.index("width_for() {") : text.index("\n}\n", text.index("width_for() {")) + 3]
    done = subprocess.run(["sh", "-c", f"{function}\nwidth_for {nproc}"], capture_output=True, text=True)
    return done.returncode, done.stdout.strip()


@pytest.mark.parametrize(
    "nproc, want", [(2, (0, "8")), (4, (0, "8")), (8, (0, "16")), (16, (0, "32")), (63, (0, "64")), (64, (1, ""))]
)
def test_the_forced_width_is_the_first_rung_strictly_above_nproc(nproc, want):
    assert _width_for(nproc) == want


def test_a_host_with_no_rung_above_it_is_refused_with_an_error():
    text = (EXAMPLE / "arms.sh").read_text()
    assert 'WIDTH=$(width_for "$NCPU") || {' in text and "::error title=gate::nproc" in text and "exit 1" in text


def test_the_graviton_leg_execs_the_example_and_codspeed_reads_it():
    text = (REPO / "examples/11-serial-giant/graviton_arms.sh").read_text()
    assert '[ "$MODE" != gate ] || exec env OUT="$OUT" "$PROJ/../20-forced-width/arms.sh"' in text
    assert "|gate|" in text
    assert "check_gate.py" in _step("codspeed-probe.yml", "Read the gate arms")["run"]


def test_the_field_capture_dispatches_with_the_gate_off_and_names_the_ref_for_it():
    text = (REPO / ".github/workflows/real-project-capture.yml").read_text()
    workflow = yaml.safe_load(text)
    gate = workflow[True]["workflow_dispatch"]["inputs"]["gate"]
    assert gate["options"] == ["on", "off"] and gate["default"] == "on"
    assert (
        "_nogate" in workflow["env"]["REF_MODE"] and "github.event.inputs.gate == 'off'" in workflow["env"]["REF_MODE"]
    )
    capture = _step("real-project-capture.yml", "Capture the build (both planes)")["run"]
    assert (
        capture.index("--jobserver $(nproc)")
        < capture.index("export BST_TRACE_JSGATE=off")
        < capture.index("bst_native_build_tracer run")
    )


def test_the_example_elements_force_the_three_spellings_and_use_the_toolchain():
    spelled = {name: (EXAMPLE / "elements" / name).read_text() for name in ("makefile.bst", "eval.bst", "expand.bst")}
    assert "MAKEFLAGS += -j%{width}" in spelled["makefile.bst"]
    assert "--eval=MAKEFLAGS+=-j%{width}" in spelled["eval.bst"]
    assert "'MAKEFLAGS=-j$(N)' N=%{width}" in spelled["expand.bst"]
    assert all("toolchain.bst" in text and "%{iters}" in text for text in spelled.values())
    assert (EXAMPLE / "files/job/Makefile.in").read_text().count("burn") >= 2
