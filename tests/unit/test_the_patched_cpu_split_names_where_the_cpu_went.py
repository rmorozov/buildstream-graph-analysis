"""UX-2370: `tools/patched_cpu.py` splits an arm's host CPU into the elements' traced CPU and the rest, per element,
binary and sampled command, and refuses a missing capture or a `patched` arm that ran stock bst."""

import json

from tools import patched_cpu as p


def test_a_comm_with_spaces_and_parentheses_parses():
    fields = " ".join(["S"] + ["0"] * 10 + ["150", "50"] + ["0"] * 6 + ["4242"] + ["0"] * 20)
    assert p.stat_cpu(f"77 (buildbox (run) x) {fields}") == ("buildbox (run) x", 4242, 200)


def _build(tmp_path, arm, i, host, elements, live=True):
    with (tmp_path / "builds.txt").open("a") as f:
        f.write(f"mixed-{arm} wall 50.0s head 1.0s tail 2.0s cpu {host}s mem 900M giant-peak 8 pool -\n")
    cost = {
        e: {"available": True, "measured_cpu_us": s * 1e6, "by_cpu": [{"binary": "cc1", "cpu_us": s * 1e6}]}
        for e, s in elements.items()
    }
    (tmp_path / f"mixed-{arm}-{i}.json").write_text(json.dumps({"binary_cost": cost}))
    (tmp_path / f"mixed-{arm}-{i}.log").write_text("bga: bst-patch: jobserver live on 2.8.2\n" if live else "")
    (tmp_path / f"mixed-{arm}-{i}.procs.json").write_text(json.dumps({"bst": host - sum(elements.values())}))


def test_outside_is_host_less_traced_and_the_delta_names_the_element(tmp_path):
    _build(tmp_path, "off", 1, 160.0, {"giant.bst": 100.0, "n1.bst": 40.0})
    _build(tmp_path, "patched", 1, 210.0, {"giant.bst": 100.0, "n1.bst": 70.0})
    reading = p.read(tmp_path)
    assert reading["problems"] == []
    off, patched = reading["rows"]
    assert (off["traced_s"], off["outside_s"]) == (140.0, 20.0)
    assert (patched["traced_s"], patched["outside_s"]) == (170.0, 40.0)
    assert patched["elements"] == {"giant.bst": 100.0, "n1.bst": 70.0}
    assert patched["binaries"] == {"cc1": 170.0}
    text = p.render(reading)
    assert "patched - off by elements: n1:+30.0,giant:+0.0" in text
    assert "patched - off by procs: bst:+20.0" in text


def test_the_median_is_over_repeats(tmp_path):
    for i, host in enumerate((150.0, 160.0, 200.0), 1):
        _build(tmp_path, "off", i, host, {"giant.bst": 100.0})
    (row,) = p.read(tmp_path)["rows"]
    assert (row["n"], row["host_s"], row["outside_s"]) == (3, 160.0, 60.0)


def test_a_stock_patched_arm_and_a_missing_capture_are_refused(tmp_path):
    _build(tmp_path, "patched", 1, 210.0, {"giant.bst": 100.0}, live=False)
    _build(tmp_path, "off", 1, 160.0, {"giant.bst": 100.0})
    (tmp_path / "mixed-off-1.json").unlink()
    problems = p.read(tmp_path)["problems"]
    assert any("ran stock bst" in x for x in problems)
    assert any("mixed-off-1: no capture" in x for x in problems)


def test_an_element_without_measured_cpu_refuses_the_split(tmp_path):
    _build(tmp_path, "off", 1, 160.0, {"giant.bst": 100.0})
    report = tmp_path / "mixed-off-1.json"
    cost = json.loads(report.read_text())
    cost["binary_cost"]["narrow-01.bst"] = {"available": False, "note": "no CPU time was measured"}
    report.write_text(json.dumps(cost))
    assert any("no measured CPU for narrow-01.bst" in x for x in p.read(tmp_path)["problems"])


def test_a_process_older_than_the_sampler_counts_from_its_first_sample():
    tick = p._TICK
    seen = {
        ("10", 50): ("runner", 1000 * tick, 1003 * tick),  # started before the sampler at 100
        ("20", 150): ("cc1", 0, 4 * tick),  # started after: all of it
    }
    assert p.account(seen, 100) == {"runner": 3.0, "cc1": 4.0}
