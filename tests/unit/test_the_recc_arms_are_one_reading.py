"""UX-1812: `tools/recc_arms.py` reads js / recc / both x cold / warm as one reading and refuses
what is not an arm; `graviton_arms.sh recc` runs the five builds the reader names."""

import json
import re
from pathlib import Path

from tools import recc_arms

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = (ROOT / "examples/11-serial-giant/graviton_arms.sh").read_text()
WORKFLOW = (ROOT / ".github/workflows/codspeed-probe.yml").read_text()


def _report(arm, hits=None, misses=None, block=None, neighbour_peak=2):
    recc, js, warm = recc_arms.MODES[arm]
    hits = (257 if warm else 0) if hits is None else hits
    misses = (0 if warm else 257) if misses is None else misses
    report = {
        "jobserver": 4 if js else None,
        "wall_span_s": 60.0,
        "per_element_parallelism": [
            {"element": "giant.bst", "peak_work_concurrency": 4, "work_process_count": 900},
            {"element": "neighbour.bst", "peak_work_concurrency": neighbour_peak, "work_process_count": 800},
        ],
    }
    if js:
        report["jobserver_pool"] = {"capacity": 4}
        report["jobserver_ledger"] = [
            {"action": "hold", "busy_cores": 1, "pool": 2, "t_us": 1},
            {"action": "hold", "busy_cores": 1, "pool": 0, "t_us": 2},
            {"action": "hold", "busy_cores": 4, "pool": 0, "t_us": 3},
            {"action": "hold", "busy_cores": 4, "pool": 0, "t_us": 4},
        ]
    if block is None and recc:
        block = {"giant.bst": {"metrics": {"hits": hits, "misses": misses}}}
    if block:
        report["recc"] = block
    return report


def _all(**override):
    return {arm: [override.get(arm.replace("-", "_")) or _report(arm)] for arm in recc_arms.MODES}


def test_five_true_arms_read_clean_with_hit_rate_and_shares():
    reading = recc_arms.read(_all())
    assert reading["problems"] == []
    by_arm = {r["arm"]: r for r in reading["rows"]}
    assert by_arm["recc-cold"]["rate"] == 0.0 and by_arm["recc-warm"]["rate"] == 1.0
    assert by_arm["js"]["rate"] is None and by_arm["recc-warm"]["idle"] is None
    assert (by_arm["both-warm"]["idle"], by_arm["both-warm"]["starved"]) == (0.25, 0.25)
    assert by_arm["both-warm"]["neighbour"] == (2, 800)


def _priced(arm, hits, misses, compile_cpu_us, compile_runs):
    block = {
        "metrics": {"hits": hits, "misses": misses},
        "compile_cpu_us": compile_cpu_us,
        "compile_runs": compile_runs,
        "deps_cpu_us": 1_000_000,
        "recc_cpu_us": 3_000_000,
        "avoided_cpu_us": None,
    }
    return _report(arm, block={"giant.bst": block})


def test_a_warm_arm_is_priced_from_its_own_cold_pass_and_shows_recc_cost():
    reports = _all(
        recc_cold=_priced("recc-cold", 0, 257, 25_700_000, 257),
        recc_warm=_priced("recc-warm", 257, 0, 0, 0),
        both_cold=_priced("both-cold", 0, 100, 50_000_000, 100),
        both_warm=_priced("both-warm", 50, 50, 0, 0),
    )
    rows = {r["arm"]: r for r in recc_arms.read(reports)["rows"]}
    assert (rows["recc-warm"]["avoided_s"], rows["recc-warm"]["cost_s"]) == (25.7, 4.0)
    assert rows["both-warm"]["avoided_s"] == 25.0  # its own cold's 500 ms a compile, not recc-cold's 100 ms
    assert rows["recc-cold"]["avoided_s"] is None and rows["recc-cold"]["cost_s"] == 4.0
    assert rows["js"]["cost_s"] is None


def test_a_warm_arm_whose_cold_pass_compiled_nothing_is_not_priced():
    reports = _all(recc_cold=_priced("recc-cold", 0, 0, 0, 0), recc_warm=_priced("recc-warm", 5, 0, 0, 0))
    assert {r["arm"]: r["avoided_s"] for r in recc_arms.read(reports)["rows"]}["recc-warm"] is None
    out = recc_arms.render(recc_arms.read(_all()))
    assert "avoid s*" in out and "priced from the arm's cold pass" in out


def test_a_cold_arm_with_hits_is_refused():
    bad = _report("recc-cold", hits=3, misses=254)
    assert recc_arms.read(_all(recc_cold=bad))["problems"] == ["recc-cold: cold arm with 3 hits (repeat 1)"]


def test_a_warm_arm_without_hits_is_refused():
    bad = _report("both-warm", hits=0, misses=257)
    assert recc_arms.read(_all(both_warm=bad))["problems"] == ["both-warm: warm arm with 0 hits (repeat 1)"]


def test_a_warm_arm_with_misses_is_refused():
    bad = _report("recc-warm", hits=200, misses=57)
    assert recc_arms.read(_all(recc_warm=bad))["problems"] == [
        "recc-warm: warm arm with 57 misses, so a cold compile leaked into it (repeat 1)"
    ]


def test_the_reader_step_fails_when_the_reader_refuses():
    step = WORKFLOW.split("- name: Read the recc arms", 1)[1].split("- name:", 1)[0]
    assert "shell: bash" in step and "| tee" in step


def test_a_recc_arm_with_no_block_is_refused():
    bad = _report("recc-warm")
    del bad["recc"]
    assert recc_arms.read(_all(recc_warm=bad))["problems"] == [
        "recc-warm: recc on but the report carries no recc block (repeat 1)"
    ]


def test_a_recc_arm_whose_block_has_no_counters_is_refused():
    bad = _report("both-cold", block={"giant.bst": {"metrics": None, "metrics_reason": "not-collected"}})
    assert recc_arms.read(_all(both_cold=bad))["problems"] == [
        "both-cold: a recc block has no counters (metrics_reason: not-collected), hits are unread (repeat 1)"
    ]


def test_a_js_arm_with_a_block_is_refused():
    bad = _report("js", block={"giant.bst": {"metrics": {"hits": 0, "misses": 1}}})
    assert recc_arms.read(_all(js=bad))["problems"] == ["js: recc off but the report carries a recc block (repeat 1)"]


def test_a_mislabelled_mode_is_refused_both_ways():
    with_jobserver = _report("both-cold")  # a jobserver report filed as recc-cold
    assert recc_arms.read(_all(recc_cold=with_jobserver))["problems"] == [
        "recc-cold: jobserver ran, the arm wants it off (repeat 1)"
    ]
    without = _report("recc-cold")  # a jobserver-off report filed as js
    del without["recc"]
    assert recc_arms.read(_all(js=without))["problems"] == ["js: jobserver did not run, the arm wants it on (repeat 1)"]


def test_a_missing_arm_is_refused():
    reports = _all()
    del reports["both-warm"]
    assert recc_arms.read(reports)["problems"] == ["both-warm: no report"]


def test_the_directory_reads_repeats_in_numeric_order_and_exit_codes_follow(tmp_path, capsys):
    for arm in recc_arms.MODES:
        for repeat in (10, 2):
            (tmp_path / f"{arm}-{repeat}.json").write_text(json.dumps(_report(arm, neighbour_peak=repeat)))
    (tmp_path / "js-2.json.jobserver_ledger.jsonl").write_text("{}")
    peaks = [r["per_element_parallelism"][1]["peak_work_concurrency"] for r in recc_arms.load(tmp_path)["js"].values()]
    assert peaks == [2, 10]
    assert recc_arms.main([str(tmp_path)]) == 0
    assert "neighbour peak both-warm: 2..10 over 2 repeats" in capsys.readouterr().out
    (tmp_path / "recc-warm-2.json").write_text(json.dumps(_report("recc-warm", hits=0, misses=257)))
    assert recc_arms.main([str(tmp_path)]) == 1
    assert "NOT AN ARM: recc-warm: warm arm with 0 hits (repeat 2)" in capsys.readouterr().out


def test_the_script_runs_the_five_arms_the_reader_names_and_keeps_the_cache_warm():
    leg = SCRIPT[SCRIPT.index("    recc)  #") : SCRIPT.index("    overhead)")]
    names = {"js"} | {f"{a}-{p}" for a in ("recc", "both") for p in ("cold", "warm")}
    assert names == set(recc_arms.MODES)
    assert 'build js "$i"' in leg and 'build "$a-cold"' in leg and 'build "$a-warm"' in leg
    assert "recc:off both:auto" in leg
    assert leg.index("artifact delete giant.bst neighbour.bst") < leg.index("KEEP=1") < leg.index('build "$a-warm"')
    assert (
        leg.count("$RECC_CAPTURE") == 2 and "RECC_CAPTURE=${RECC_CAPTURE---recc-metrics redirect}" in SCRIPT
    )  # both recc captures, one switch
    assert re.search(r"^\s*KEEP=$", leg, re.M)  # the next cold pass wipes again
    assert '[ "${KEEP:-}" = 1 ] || { wipe_own_cache; rm -rf .bga; }' in SCRIPT


def test_the_workflow_offers_recc_and_reads_it():
    assert '"latepeak", "recc"]' in WORKFLOW
    assert "python3 -m tools.recc_arms" in WORKFLOW


def test_a_warm_repeat_is_priced_only_by_the_cold_repeat_with_its_own_id(tmp_path):
    """UX-1983 (Codex on #400): with cold 2 alone, warm 1 was priced from cold 2 and warm 2 went unpriced, silently."""
    reports = {arm: [_report(arm)] for arm in recc_arms.MODES}
    for arm, report in reports.items():
        (tmp_path / f"{arm}-1.json").write_text(json.dumps(report[0]))
    (tmp_path / "recc-cold-1.json").unlink()
    (tmp_path / "recc-cold-2.json").write_text(json.dumps(_priced("recc-cold", 0, 257, 25_700_000, 257)))
    (tmp_path / "recc-warm-2.json").write_text(json.dumps(_priced("recc-warm", 257, 0, 0, 0)))
    reading = recc_arms.read(recc_arms.load(tmp_path))
    priced = {(r["arm"], r["repeat"]): r["avoided_s"] for r in reading["rows"] if r["arm"] == "recc-warm"}
    assert priced == {("recc-warm", 1): None, ("recc-warm", 2): 25.7}
    assert reading["problems"] == ["recc-warm: no recc-cold repeat 1 to price it"]


def test_a_warm_arm_whose_counters_the_tree_disagrees_with_is_refused():
    """UX-1989 (Codex on #400): 30 deps-only invocations and 21 counted hits read 100% and priced 21 s, unrefused."""
    from tools.native_trace import recc_cost

    entry = {**recc_cost._blank(), "invocations": 30, "deps_runs": 30, "m_only": 30, "recc_cpu_us": 1, "deps_cpu_us": 1}
    metrics = {"hits": 21, "misses": 0, "execute_local": 0, "execute_remote": 0, "compiler_deps_ms": 0}
    block = recc_cost._block(entry, metrics, [{"recc_metrics": "file", "recc_nonce": "1-1"}])
    assert block["metrics_reason"]  # the fold's own flag, read here rather than typed
    reading = recc_arms.read(_all(recc_warm=_report("recc-warm", block={"giant.bst": block})))
    assert reading["problems"] == [
        "recc-warm: tree and metrics disagree on giant.bst, so the counters are not the whole run (repeat 1)"
    ]


def test_two_files_naming_one_repeat_id_are_a_problem_never_a_silent_pick(tmp_path):
    """UX-1991 (brk400c): cold-1 beside cold-01 kept whichever sorted last and priced warm 1 from it, exit 0."""
    for arm in recc_arms.MODES:
        (tmp_path / f"{arm}-1.json").write_text(json.dumps(_report(arm)))
    (tmp_path / "recc-cold-1.json").write_text(json.dumps(_priced("recc-cold", 0, 257, 2_570_000, 257)))
    (tmp_path / "recc-cold-01.json").write_text(json.dumps(_priced("recc-cold", 0, 257, 23_130_000, 257)))
    (tmp_path / "recc-cold-١.json").write_text(json.dumps(_priced("recc-cold", 0, 257, 23_130_000, 257)))
    (tmp_path / "recc-warm-1.json").write_text(json.dumps(_priced("recc-warm", 257, 0, 0, 0)))
    reading = recc_arms.read(recc_arms.load(tmp_path))
    assert reading["problems"] == ["recc-cold: 2 files name repeat 1"]
    assert {r["arm"]: r["avoided_s"] for r in reading["rows"]}["recc-warm"] is None
    assert recc_arms.main([str(tmp_path)]) == 1
