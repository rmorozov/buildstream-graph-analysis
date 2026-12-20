"""UX-2276: C1-C4 reckon from raw rows, C5a, C5b and C6 read beside them, each verdict with its k-of-k bound.

Fixtures are the rows a capture leaves (ledger, hook trace, meter records, vault count); no bst, no process runs.
`CheckedLab.judge` is driven with a fake meter and sampler to show the keys land in `runs[i]` and a hook-off run is skipped.
What this cannot run: the real tracer's ledger, the hook's clock against the meter's, a real `acct`.
"""

import json
import types

import pytest

from tools.jobserver import _io
from tools.vcpu import checks, lab, topology, wrap

CHAIN64 = {"family": "chain", "depth": 64, "units": 1, "unit_s": "0.1,0", "max_jobs": 4, "builders": 1}


def acquire(pid, tokens=1, **extra):
    return {"event": "acquire", "tool": "bga-token", "pid": pid, "tokens": tokens, "inv": "i", "pidns": "p", **extra}


def release(pid, **extra):
    return {"event": "release", "tool": "bga-token", "pid": pid, "tokens": 1, "inv": "i", "pidns": "p", **extra}


def move(action, pool, t_us=1):
    return {"action": action, "cause": "x", "pool": pool, "t_us": t_us}


def proc(pid, start, end, element="a.bst", tool="cc1"):
    base = {"pid": pid, "ppid": 1, "element": element, "tool": tool}
    return [{**base, "event": "START", "ts": start}, {**base, "event": "END", "ts": end}]


BIND = [acquire(1), release(1)]


def test_c1_reckons_the_pool_from_the_seed_and_names_no_controller_under_fixed():
    home = checks.c1(BIND, "fixed", seed=3, vault_close=3)
    assert (home["verdict"], home["controller"], home["pool"]) == ("pass", "no controller", 3)
    short = checks.c1(BIND, "fixed", seed=3, vault_close=2)
    assert short["verdict"] == "fail" and "1 tokens not home" in short["findings"][0]
    assert checks.c1(BIND, "fixed", seed=3, vault_close=None)["verdict"] == "unjudged"


def test_c1_counts_adds_less_withdraws_and_fails_a_disagreement_with_the_product():
    rows = [move("add", 4), move("add", 5), move("withdraw", 4), move("hold", 4)]
    ok = checks.c1(rows, "auto", seed=3, vault_close=4)
    assert (ok["verdict"], ok["pool"], ok["adds"], ok["withdraws"]) == ("pass", 4, 2, 1)
    final = {"event": "final", "pool": 4, "vault": 4, "balanced": False}
    said = checks.c1([*rows, final], "auto", seed=3, vault_close=4)
    assert said["verdict"] == "fail" and said["product_says"]["balanced"] is False
    assert "disagreement" in said["findings"][0]
    lied = checks.c1([*rows, {**final, "balanced": True}], "auto", seed=3, vault_close=3)
    assert lied["verdict"] == "fail" and any("product says balanced" in f for f in lied["findings"])


def test_c1_records_a_killed_trees_unseen_loss_and_fails_it_on_a_run_with_no_landed_kill():
    """UX-2236: null `_UNSEEN` is `lost_unseen` on a landed kill when its `unseen` is the reckoning's shortfall."""
    assert checks._UNSEEN == _io._UNSEEN
    final = {"event": "final", "pool": 3, "vault": 1, "balanced": None, "unknown": _io._UNSEEN, "unseen": 2}
    killed = checks.c1([final], "patched", seed=3, vault_close=1, killed=True)
    assert (killed["verdict"], killed["lost_unseen"], killed["findings"]) == ("pass", 2, [])
    unkilled = checks.c1([final], "patched", seed=3, vault_close=1)
    assert unkilled["verdict"] == "fail" and "no landed kill" in unkilled["findings"][0]
    off = checks.c1([{**final, "unseen": 1}], "patched", seed=3, vault_close=1, killed=True)
    assert off["verdict"] == "fail" and "unseen 1 != pool - vault 2" in off["findings"][0]


def test_a_fixed_arm_capture_with_one_unreleased_acquire_reads_c3_fail_beside_no_controller():
    ledger = [acquire(10), release(10), acquire(11), acquire(12), release(12)]
    leak = checks.c3(ledger, "fixed", exited={11})
    assert leak["verdict"] == "fail" and leak["controller"] == "no controller"
    (holder,) = leak["unpaired"]
    assert (holder["pid"], holder["tokens"], holder["exited"]) == (11, 1, True)
    assert checks.c3([acquire(1), release(1)], "fixed")["verdict"] == "pass"
    assert checks.c3(ledger, "off")["verdict"] == "not applicable"


def test_c3_pairs_by_holder_start_and_accepts_a_refund_row_as_the_pair():
    start = acquire(5, start=77)
    assert checks.c3([start, release(5, start=77)], "auto")["verdict"] == "pass"
    reused = checks.c3([start, release(5, start=78)], "auto")
    assert reused["verdict"] == "fail", "a reused pid is another holder"
    refunded = [acquire(6, 2), {"event": "leaked", "tool": "bga-token", "pid": 6, "tokens": 2}]
    assert checks.c3(refunded, "auto")["verdict"] == "pass"
    exit_refund = {"pid": None, "element": "e.bst", "tokens": 1}
    assert checks.c3([acquire(7, element="e.bst"), {"event": "closed", **exit_refund}], "auto")["verdict"] == "pass"
    assert checks.c3([acquire(1), release(1)], "auto", acquires_landed=2)["verdict"] == "fail"


WINDOW = (0.0, 20.0)


def test_c2_holds_work_to_the_pool_plus_one_slot_per_running_sandbox():
    trace = proc(1, 10.0, 12.0) + proc(2, 10.1, 12.0) + proc(3, 10.2, 12.0)
    wide = checks.c2(trace, [move("hold", 1, t_us=9_000_000)], "auto", seed=1, offset=0.0, window=WINDOW, escapes={})
    assert wide["verdict"] == "fail" and wide["worst"]["work"] == 3 and wide["worst"]["bound"] == 2
    held = checks.c2(trace, [move("add", 2, t_us=9_000_000)], "auto", seed=1, offset=0.0, window=WINDOW, escapes={})
    assert held["verdict"] == "pass"
    pinned = [{"element": "a.bst", "decision": "pinned"}]
    ignored = checks.c2(trace, [], "auto", seed=1, offset=0.0, decisions=pinned, escapes={})
    assert ignored["verdict"] == "pass", "a pinned sandbox is outside the pool"


def test_c2_reads_the_pool_at_each_control_row_not_only_at_hook_rows():
    """Codex pass 2 on #427: the pool fell to 2 and rose to 3 between two hook rows and C2 never read the 2."""
    trace = [row for pid in range(4) for row in proc(pid + 1, 10.0 + pid / 10, 12.0)]
    dip = [move("withdraw", 2, t_us=11_000_000), move("add", 3, t_us=11_500_000)]
    got = checks.c2(trace, dip, "auto", seed=3, offset=0.0, window=WINDOW, escapes={})
    assert got["verdict"] == "fail" and (got["worst"]["work"], got["worst"]["pool"]) == (4, 2), got["worst"]
    assert checks.c2(trace, dip[1:], "auto", seed=3, offset=0.0, window=WINDOW, escapes={})["verdict"] == "pass"


def test_c2_reads_an_exec_in_one_process_as_one_process_not_two():
    """Codex on #427: collect2 exec'ing as in pid 1 left a phantom collect2 live beside it."""
    base = {"pid": 1, "ppid": 1, "element": "a.bst"}
    chain = [
        {**base, "event": "START", "ts": 10.0, "tool": "collect2"},
        {**base, "event": "START", "ts": 10.1, "tool": "as"},
    ]
    trace = chain + [{**base, "event": "END", "ts": 12.0, "tool": "as"}] + proc(2, 10.2, 12.0)
    got = checks.c2(trace, [move("hold", 1, t_us=9_000_000)], "auto", seed=1, offset=0.0, window=WINDOW, escapes={})
    assert got["verdict"] == "pass", got


def test_c2_keys_a_process_by_its_sandbox_and_pid_as_pair_events_does():
    """Codex on #427: pid 2 in two concurrent sandboxes of a.bst (inv x, y); x's END closed y's cc1."""
    x, y = proc(2, 10.0, 11.0), proc(2, 10.5, 12.0) + proc(3, 10.6, 12.0)
    trace = [{**r, "inv": "x"} for r in x] + [{**r, "inv": "y"} for r in y]
    late = [{**r, "inv": "y"} for r in proc(4, 11.5, 12.0)]
    facts = {"seed": 1, "offset": 0.0, "window": WINDOW, "escapes": {}}
    two = checks.c2(trace, [move("hold", 1, t_us=9_000_000)], "auto", **facts)
    assert two["verdict"] == "pass", ("three cc1s in two sandboxes at pool 1", two)
    one = checks.c2(trace + late, [move("hold", 1, t_us=9_000_000)], "auto", **facts)
    assert one["verdict"] == "fail" and one["worst"]["work"] == 3 and one["worst"]["bound"] == 2, one


def test_c2_reads_the_hooks_inv_none_as_no_sandbox_not_one_shared_sandbox(tmp_path):
    """The breaker on #427's answer: hook.c writes `inv=none`; pid 2 in a.bst and in b.bst became one process."""
    cmd = "argv=whole cmd=/usr/bin/cc1 a.c"
    lines = [
        f"START pid={p} ppid=1 ts={t + p / 100} element={e} inv=none {cmd}"
        for e, t in (("a.bst", 10.0), ("b.bst", 10.5))
        for p in (2, 3)
    ]
    lines += [f"END pid={p} ppid=1 ts=12.{p} element={e} inv=none {cmd}" for e in ("a.bst", "b.bst") for p in (2, 3)]
    (tmp_path / "t.log").write_text("\n".join(lines) + "\n")
    trace = lab.parse_trace(tmp_path / "t.log")
    got = checks.c2(trace, [move("hold", 1, t_us=9_000_000)], "auto", seed=1, offset=0.0, window=WINDOW, escapes={})
    assert got["verdict"] == "fail" and got["worst"]["work"] == 4 and got["worst"]["bound"] == 3, got


def test_the_trace_reader_carries_the_invocation_the_hook_writes(tmp_path):
    log = tmp_path / "t.log"
    log.write_text("START pid=2 ppid=1 ts=1.0 element=a.bst inv=x argv=whole cmd=/usr/bin/cc1 a.c\n")
    assert lab.parse_trace(log)[0]["inv"] == "x"


def test_c2_fails_an_escape_and_does_not_pass_unread_escapes():
    trace = proc(1, 1.0, 2.0)
    escape = {"a.bst": [{"pid": 4}]}
    assert checks.c2(trace, [], "fixed", seed=1, offset=0.0, escapes=escape)["verdict"] == "fail"
    assert checks.c2(trace, [], "fixed", seed=1, offset=0.0, escapes=None)["verdict"] == "unjudged"
    assert checks.c2(trace, [], "off", seed=1, offset=0.0, window=WINDOW, escapes={})["verdict"] == "not applicable"


def test_c1_is_unjudged_without_a_ledger_a_declared_seed_or_any_control_or_final_row():
    for ledger, seed in ((None, 3), ([], 3), (BIND, None)):
        assert checks.c1(ledger, "fixed", seed=seed, vault_close=3)["verdict"] == "unjudged"
    for ledger in (None, [], BIND):
        assert checks.c1(ledger, "auto", seed=3, vault_close=3)["verdict"] == "unjudged"
    assert checks.c1([move("add", 4)], "auto", seed=3, vault_close=4)["verdict"] == "pass"


def test_c3_is_unjudged_with_no_acquire_row_and_fails_a_real_holder_beside_a_refund():
    assert checks.c3(None, "auto")["verdict"] == "unjudged"
    assert checks.c3([], "fixed", acquires_landed=0)["verdict"] == "unjudged"
    assert checks.c3([], "fixed", acquires_landed=2)["verdict"] == "fail"
    refunded = {"event": "leaked", "tool": "bga-token", "pid": 21, "tokens": 1}
    both = checks.c3([acquire(20), acquire(21), refunded], "auto")
    assert both["verdict"] == "fail" and [h["pid"] for h in both["unpaired"]] == [20]


def test_c2_and_c4_are_unjudged_without_a_hook_start_row():
    topo = topology.build(CHAIN64, seed=1)
    for trace in ([], proc(1, 1.0, 2.0)[1:]):
        assert checks.c2(trace, [], "auto", seed=1, offset=0.0, escapes={})["verdict"] == "unjudged"
        assert checks.c4(run_rows(4), trace, topo, "auto", 4, exit_code=0, offset=1000.0)["verdict"] == "unjudged"


def test_c2_is_unjudged_with_no_ledger_file():
    trace = proc(1, 1.0, 2.0)
    assert checks.c2(trace, None, "fixed", seed=1, offset=0.0, escapes={})["verdict"] == "unjudged"


def test_c2_is_unjudged_when_a_control_row_cannot_be_placed_inside_the_meters_window():
    trace = proc(1, 10.0, 12.0) + proc(2, 10.1, 12.0) + proc(3, 10.2, 12.0)
    facts = {"seed": 1, "escapes": {}, "window": WINDOW}
    bare = {"action": "withdraw", "cause": "x", "pool": 0}
    assert checks.c2(trace, [bare], "auto", offset=0.0, **facts)["verdict"] == "unjudged"
    outside = move("withdraw", 0, t_us=99_000_000)
    assert checks.c2(trace, [outside], "auto", offset=0.0, **facts)["verdict"] == "unjudged"
    assert checks.c2(trace, [move("add", 2, 5_000_000)], "auto", offset=None, **facts)["verdict"] == "unjudged"


def test_the_clock_join_needs_the_tick_rows_wall_less_mono_to_hold_within_50_ms():
    steady = [{"row": "tick", "mono": t, "wall": 1000.0 + t} for t in range(5)]
    assert checks.clock_offset(steady) == 1000.0
    drifting = [{"row": "tick", "mono": t, "wall": 1000.0 + t + 0.2 * t} for t in range(5)]
    assert checks.clock_offset(drifting) is None
    assert checks.clock_offset([]) is None


def run_rows(t_end, charges=()):
    ticks = [
        {
            "row": "tick",
            "mono": t / 10,
            "wall": 1000.0 + t / 10,
            "R": 0,
            "B": 0,
            "T": 0,
            "runnable": 1,
            "busy": 0.0,
            "lateness_ms": 0.1,
        }
        for t in range(0, int(t_end) * 10 + 1)
    ]
    closing = {"row": "closing", "mono": float(t_end), "no_runnable": 0}  # UX-2313: a meter that closed
    return [{"row": "mark", "mono": 0.0}, *ticks, *charges, {"row": "drop", "mono": float(t_end)}, closing]


def test_a_64_deep_chain_of_tenth_second_units_passes_c4_with_its_overhead_term():
    topo = topology.build(CHAIN64, seed=1)
    base = lab.deadline_s(topo, 4, "auto", False)
    late = base + 50.0
    trace = [r for i in range(0, int(late), 5) for r in proc(i + 1, float(i), i + 0.5)]
    plain = checks.c4(run_rows(late), trace, topo, "auto", 4, exit_code=0, offset=1000.0)
    assert plain["verdict"] == "fail" and not plain["within_deadline"]
    overhead = checks.c4(run_rows(late), trace, topo, "auto", 4, exit_code=0, offset=1000.0, per_element_s=1.0)
    assert overhead["verdict"] == "pass" and overhead["overhead_s"] == 64.0
    assert overhead["deadline_s"] == pytest.approx(base + 64.0, abs=1e-3)


def test_c4_fails_a_ten_second_silence_and_a_log_line_or_a_live_charge_ends_it():
    topo = topology.build(CHAIN64, seed=1)
    trace = proc(1, 0.5, 1.0) + proc(2, 14.0, 15.0)
    quiet = checks.c4(run_rows(16), trace, topo, "auto", 4, exit_code=0, offset=1000.0)
    assert quiet["verdict"] == "fail" and quiet["max_gap_s"] >= 10
    logged = checks.c4(run_rows(16), trace, topo, "auto", 4, exit_code=0, offset=1000.0, stamps=[1005.0])
    assert logged["verdict"] == "pass", logged
    live = [{"row": "charge", "arrive": 1.0, "done": 14.0}]
    assert checks.c4(run_rows(16, live), trace, topo, "auto", 4, exit_code=0, offset=1000.0)["verdict"] == "pass"
    assert checks.c4(run_rows(16, live), trace, topo, "auto", 4, exit_code=1, offset=1000.0)["verdict"] == "fail"


def test_c4_stops_at_the_summary_line_so_the_quiet_after_it_is_no_hang():
    topo = topology.build(CHAIN64, seed=1)
    trace = proc(1, 0.5, 1.0)
    done = checks.c4(run_rows(30), trace, topo, "auto", 4, exit_code=0, offset=1000.0, summary=1002.0)
    assert done["verdict"] == "pass"


def test_c5a_flags_a_tool_reading_8_4_6_and_passes_8_4_8():
    def table(value):
        return {"dtlto|bga-token": {"children": value}}

    flagged = checks.c5a_verdict([(4, table(8)), (2, table(4)), (3, table(6))])
    assert flagged["verdict"] == "flagged" and flagged["flagged"][0]["form"] == "2c"
    clean = checks.c5a_verdict([(4, table(8)), (2, table(4)), (3, table(8))])
    assert clean["verdict"] == "pass"
    two_of_three = checks.c5a_verdict([(4, table(8)), (2, table(4)), (3, table(5))])
    assert two_of_three["verdict"] == "pass", "agreement at two of three points is no flag"


def test_c5b_lists_four_threads_at_n13_on_four_cpus_and_not_eight_that_equals_max_jobs():
    runs = [
        (13, {"e|odd": {"children": 0, "threads": 4}, "e|make": {"children": 0, "threads": 8}}, {13, 8}),
        (64, {"e|odd": {"children": 0, "threads": 4}, "e|make": {"children": 0, "threads": 8}}, {64, 8}),
    ]
    found = checks.c5b_verdict(runs, online=4)
    assert [s["tool"] for s in found["suspects"]] == ["e|odd"]
    assert found["verdict"] == "suspect, online-sized"


def test_every_c5_verdict_carries_its_bound_and_what_c5_cannot_see():
    flagged = checks.c5a_verdict([(4, {"t": {"procs": 8}}), (2, {"t": {"procs": 4}}), (3, {"t": {"procs": 6}})])
    suspects = checks.c5b_verdict([(13, {"t": {"children": 0, "threads": 4}}, set())], online=4)
    for verdict in (flagged, suspects, checks.bounded({"verdict": "unjudged"})):
        assert "excludes only races failing in more than 95%" in verdict["bound"]
        for named in ("only suspected", "50 ms", "casd", "UX-2278", "cgroup CPU quota", "make -l", "t_cap", "N 13"):
            assert named in verdict["cannot_see"], named


def test_k_of_k_prints_the_bound_and_never_says_holds():
    got = checks.reading(3, 0)
    assert got["reading"] == "no failure in 3 of 3 runs" and "63%" in got["bound"]
    assert checks.reading(3, 2)["reading"] == "2 of 3 runs failed"
    runs = [{"kind": "normal", "n": 13, "arm": "auto", "checks": {"C3": {"verdict": "pass"}}} for _ in range(3)]
    summary = checks.summarize(runs)["N13:auto"]
    assert summary["C3"]["reading"] == "no failure in 3 of 3 runs" and "63%" in summary["C3"]["bound"]
    assert "holds" not in json.dumps(summary)
    skipped = [{"kind": "normal", "n": 4, "arm": "off", "checks": {"C1": {"verdict": "not applicable"}}}]
    assert checks.summarize(skipped)["N4:off"]["C1"]["reading"].startswith("not judged")


# --- the lab's keys -----------------------------------------------------------------------------------------------


@pytest.fixture
def judged(tmp_path):
    topo = topology.build({**CHAIN64, "depth": 4}, seed=1)
    box = checks.CheckedLab.__new__(checks.CheckedLab)
    box.topo, box.c0, box.driver = topo, 4, types.SimpleNamespace(unreaped=[])

    def judge(arm, ledger, *, vault_close, no_hook=False, code=0, seed=3, escapes=None, kill=None):
        paths = {k: str(tmp_path / f"r.modelled.{k}") for k in ("log", "wlog")} | {
            "json": str(tmp_path / "r.modelled.json")
        }
        lines = [
            "START pid=9 ppid=1 ts=1.0 element=a.bst cmd=/x/cc1\n",
            "END pid=9 ppid=1 ts=1.5 element=a.bst cmd=/x/cc1\n",
        ]
        (tmp_path / "r.modelled.log").write_text("".join(lines))
        (tmp_path / "r.modelled.wlog").write_text("[00:00:01] [1970-01-01 00:16:42,000] INFO: Pipeline Summary\n")
        wrap.write(
            paths["json"],
            {"jobserver_pool": {"seed": seed} if seed else {}, "jobserver_escapes": escapes or {}},
            {"cores": 4, "vault_close": vault_close},
        )
        (tmp_path / "r.modelled.json.jobserver_ledger.jsonl").write_text("".join(json.dumps(r) + "\n" for r in ledger))
        rows = run_rows(4, [{"row": "charge", "arrive": 1.0, "done": 1.5, "peer_pid": 9, "start_lag_ms": 1.0}])
        meter = types.SimpleNamespace(
            records=str(tmp_path / "rec.jsonl"), dir=str(tmp_path), manifest={"cores": 4, "t_cap": 4, "real_cpus": 4}
        )
        (tmp_path / "rec.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
        sampler = types.SimpleNamespace(table=lambda: {}, pids={}, cpu_s=0.0, samples=1)
        spec = {"n": 4, "arm": arm, "no_hook": no_hook, "all_jobs": False, "kind": "normal"}
        rid = "r"
        if kill is not None:
            spec |= {"kind": "kill", "kill_s": 4, "cpus": None, "seed": 1, "repeat": 0}
            rid = box.run_id(spec)
            box.killed = {rid: {"kill_s": 4, "landed": kill}}
        box.runs = [box.judge(spec, meter, paths, rid, (sampler, {"cpus": None}, code, []))]
        return box.runs[0]

    judge.box = box
    return judge


def test_judge_writes_c1_to_c4_and_c6_into_the_run_and_never_judges_a_hook_off_run(judged):
    out = judged("fixed", [acquire(9), release(9)], vault_close=3)
    assert out["verdict"] == "passed", out["harness"]
    assert {k: out["checks"][k]["verdict"] for k in ("C1", "C2", "C3", "C4", "C6")} == dict.fromkeys(
        ("C1", "C2", "C3", "C4", "C6"), "pass"
    )
    assert out["checks"]["C1"]["controller"] == "no controller"
    leak = judged("fixed", [acquire(9)], vault_close=3)
    assert leak["checks"]["C3"]["verdict"] == "fail"
    off = judged("fixed", [], vault_close=3, no_hook=True)
    assert "C1" not in off["checks"] and "judged" in off["checks"]
    off_refused = judged("fixed", [], vault_close=3, no_hook=True, code=2)
    assert off_refused["verdict"] == "refused" and "C1" not in off_refused["checks"]
    spec = {"n": 4, "arm": "fixed", "no_hook": True}
    assert checks.read_run({}, spec, {}, [], [], exit_code=1) == {}
    expected = {"exit": {"label": "expected: a hook-off run leaves no START/END lines"}}
    assert checks.read_run({}, {**spec, "no_hook": False}, {}, [], [], exit_code=1, harness=expected) == {}


def test_a_run_whose_checker_fails_is_failed_though_its_harness_passed_and_settle_keeps_it(judged):
    """Codex pass 2 on #427: the run verdict read the harness alone, and settle() rewrote it the same way."""
    out = judged("fixed", [acquire(9), release(9)], vault_close=3, escapes={"a.bst": [{"pid": 9}]})
    assert out["refused"] == [] and out["checks"]["C2"]["verdict"] == "fail"
    assert out["verdict"] == "failed"
    checks.CheckedLab.settle(judged.box, out["_meter"])
    assert out["refused"] == [] and out["verdict"] == "failed"
    unread = judged("fixed", [acquire(9), release(9)], vault_close=3, seed=None)
    assert unread["verdict"] == "unjudged", "an unjudged checker with none failing is no pass"


def test_the_labs_landed_kill_reaches_c1_through_checked_lab(judged):
    """UX-2236 guard audit: `CheckedLab.checks` hands C1 `killed` only when the run's kill landed."""
    final = {"event": "final", "pool": 3, "vault": 1, "balanced": None, "unknown": _io._UNSEEN, "unseen": 2}
    ledger = [acquire(9), release(9), final]
    landed = judged("fixed", ledger, vault_close=1, kill=True)["checks"]["C1"]
    assert (landed["verdict"], landed.get("lost_unseen")) == ("pass", 2), landed
    normal = judged("fixed", ledger, vault_close=1)["checks"]["C1"]
    assert normal["verdict"] == "fail" and "no landed kill" in " ".join(normal["findings"]), normal
    missed = judged("fixed", ledger, vault_close=1, kill=False)
    assert missed["refused"] == ["exit"] and missed["checks"]["C1"]["verdict"] == "unjudged", missed["checks"]


def test_an_undeclared_seed_is_never_invented_from_n(judged):
    out = judged("fixed", [acquire(9), release(9)], vault_close=3, seed=None)
    assert out["checks"]["C1"]["verdict"] == "unjudged" and out["checks"]["C2"]["verdict"] == "unjudged"
    assert out["checks"]["C3"]["verdict"] == "pass"


def test_a_refused_harness_leaves_c1_to_c4_unjudged(judged):
    out = judged("fixed", [acquire(9), release(9)], vault_close=3, code=1)
    assert out["verdict"] == "refused"
    assert [out["checks"][k]["verdict"] for k in ("C1", "C2", "C3", "C4")] == ["unjudged"] * 4


def test_lab_json_carries_the_summary_and_each_c5_verdict_with_its_bound(tmp_path):
    topo = topology.build({**CHAIN64, "depth": 4}, seed=1)
    box = checks.CheckedLab.__new__(checks.CheckedLab)
    box.topo, box.c0, box.root = topo, 4, tmp_path
    peaks = {"e|odd": {"children": 8, "threads": 1, "procs": 1}}
    box.runs = [
        {
            "kind": "normal" if c == 4 else "c5a",
            "n": 13,
            "arm": "auto",
            "seed": 1,
            "repeat": 0,
            "affinity": None if c == 4 else c,
            "all_jobs": False,
            "verdict": "passed",
            "affinity_seen": {"cpus": list(range(c))},
            "_peaks": {"e|odd": {**peaks["e|odd"], "children": 2 * c}},
            "checks": {"C3": {"verdict": "pass"}, "C6": {"verdict": "pass"}},
        }
        for c in (4, 2, 3)
    ]
    doc = json.loads(box.write().read_text())
    assert doc["c5"]["C5a:auto"]["verdict"] == "flagged" and "63%" not in doc["c5"]["C5a:auto"]["bound"]
    assert "cannot_see" in doc["c5"]["C5a:auto"] and "cannot_see" in doc["c5"]["C5b:auto"]
    assert doc["verdicts"]["N13:auto"]["C3"]["runs"] == 1
    assert "cannot see:" in checks.render(doc | {"runs": []})


def test_each_c5_verdict_carries_k_from_the_runs_it_read(tmp_path):
    topo = topology.build({**CHAIN64, "depth": 4}, seed=1)
    box = checks.CheckedLab.__new__(checks.CheckedLab)
    box.topo, box.c0, box.root = topo, 4, tmp_path
    box.runs = [
        {
            "kind": "normal" if c == 4 else "c5a",
            "n": 13,
            "arm": "auto",
            "seed": 1,
            "repeat": 0,
            "affinity": None if c == 4 else c,
            "all_jobs": False,
            "verdict": "passed",
            "affinity_seen": {"cpus": list(range(c))},
            "_peaks": {"e|odd": {"children": 2 * c, "threads": 1, "procs": 1}},
            "checks": {"C6": {"verdict": "pass"}},
        }
        for c in (4, 2, 3)
    ]
    box.runs += [{**box.runs[0], "seed": seed, "_peaks": {}} for seed in (2, 3)]
    doc = json.loads(box.write().read_text())
    a, b = doc["c5"]["C5a:auto"], doc["c5"]["C5b:auto"]
    assert a["k"] == 1 and "C5 read 1 run" in a["bound"] and "63%" not in a["bound"], "C5a read the first seed only"
    assert b["k"] == 3 and "C5 read 3 runs" in b["bound"] and "63%" in b["bound"], "C5b was fed three seeds' runs"


def test_a_make_only_run_reads_c3_from_the_capture_s_vault_through_judge(judged):
    """UX-2335: no acquire row; C3 reads the capture's `vault_close` against the declared seed and moves."""
    moves = [{"event": "control", "action": "add", "pool": 4}]
    home = judged("auto", moves, vault_close=4)["checks"]["C3"]
    assert home["verdict"] == "pass" and home["plane"].startswith("vault at close"), home
    lost = judged("auto", moves, vault_close=3)["checks"]["C3"]
    assert lost["verdict"] == "fail" and "1 tokens held" in lost["findings"][0], lost


def test_a_tick_preempted_between_its_clock_reads_is_an_outlier_not_a_drifting_clock():
    """UX-2450: at N 4 39 of 4,112 ticks sat > 5 ms off the median; their min-max spread (181 ms) unjudged C2 and C4."""
    ticks = [{"row": "tick", "mono": t, "wall": 1000.0 + t} for t in range(400)]
    ticks[7]["wall"] += 0.18
    assert checks.clock_offset(ticks) == 1000.0
    ticks[8:20] = [{**t, "wall": t["wall"] + 0.2} for t in ticks[8:20]]  # 13 of 400: past the 1% each side admits
    assert checks.clock_offset(ticks) is None


def test_a_short_run_or_a_low_outlier_keeps_the_whole_spread():
    """The verifier on round 236: two ticks 1 s apart joined, and 4 low outliers refused where 4 high ones joined."""
    assert (
        checks.clock_offset(
            [{"row": "tick", "mono": 0.0, "wall": 1000.0}, {"row": "tick", "mono": 1.0, "wall": 1002.0}]
        )
        is None
    )
    ticks = [{"row": "tick", "mono": t, "wall": 1000.0 + t} for t in range(400)]
    low = [{**t, "wall": t["wall"] - 0.2} if i < 3 else t for i, t in enumerate(ticks)]
    assert checks.clock_offset(low) == 1000.0
