"""UX-2332: `lab --kill S` SIGKILLs a pool arm's bst S s after its first cc1, and judges the books it leaves."""

from tools.vcpu import lab, topology

TOPO = topology.build({"family": "chain", "depth": 1, "units": "1", "unit_s": "0.1,0.0"}, 1, "unstaged")


def test_a_kill_run_is_planned_per_pool_arm_n_seed_and_time():
    specs = lab.expand(TOPO, [4, 13], ["off", "patched"], [1], 1, kill=[3.0, 20.0], c0=4)
    kills = [(s["n"], s["arm"], s["kill_s"]) for s in specs if s["kind"] == "kill"]
    assert kills == [(4, "patched", 3.0), (13, "patched", 3.0), (4, "patched", 20.0), (13, "patched", 20.0)]
    assert all(s["kill_s"] is None for s in specs if s["kind"] == "normal")
    box = lab.Lab.__new__(lab.Lab)
    assert box.run_id(specs[-1]) == "kill-n13-patched-s1-r0-k20"


def _exit(code, killed):
    return lab.harness_checks([], [], [], n=4, exit_code=code, cpus=4, killed=killed)["exit"]


def test_a_landed_kill_excuses_the_exit_and_a_missed_one_refuses():
    assert _exit(-9, True)["verdict"] == "pass"
    assert _exit(0, False)["verdict"] == "refuse"
    assert _exit(1, None)["verdict"] == "refuse"  # a normal run's non-zero exit still refuses


def test_the_bst_and_its_cc1_are_found_through_the_process_tree():
    target = TOPO["target"]
    procs = {
        10: (1, ["python3", "-m", "bga.cli", "capture", "run"]),
        11: (10, ["python3", "/r/tools/jobserver/bst_patch.py", "/v/bst", "build", target]),
        12: (11, ["buildbox-run-bubblewrap"]),
        13: (12, ["bwrap"]),
        14: (13, ["/bga-model/libexec/cc1-real", "-quiet"]),
        20: (1, ["/x/cc1"]),
    }
    bst = [p for p, (_, a) in procs.items() if lab._is_bst(a, target)]
    assert bst == [11]
    assert lab._under(procs, 14, 11) and not lab._under(procs, 20, 11)
    assert lab._is_bst(["/v/bin/bst", "build", target], target) and not lab._is_bst(["bst", "show", target], target)


def test_c4_does_not_call_a_kill_run_s_exit_a_failure():
    from tools.vcpu import checks

    rec = [{"row": "mark", "mono": 0.0}, {"row": "drop", "mono": 1.0}]
    trace = [{"event": "START", "ts": 0.5, "pid": 9}]
    facts = {"exit_code": 247, "offset": None}
    killed = checks.c4(rec, trace, TOPO, "patched", 4, killed=True, **facts)
    normal = checks.c4(rec, trace, TOPO, "patched", 4, **facts)
    assert not any("exited" in f for f in killed["findings"])
    assert "bst exited 247, not 0" in normal["findings"]


def test_a_kill_run_s_books_are_summarized_apart_from_the_normal_runs():
    from tools.vcpu import checks

    fail = {"C1": {"verdict": "fail"}, "C6": {"verdict": "pass"}}
    ok = {"C1": {"verdict": "pass"}, "C6": {"verdict": "pass"}}
    runs = [
        {"kind": "normal", "n": 13, "arm": "patched", "checks": ok},
        {"kind": "kill", "n": 13, "arm": "patched", "checks": fail},
    ]
    out = checks.summarize(runs)
    assert out["N13:patched"]["C1"]["failed"] == 0
    assert out["N13:patched:kill"]["C1"]["failed"] == 1
