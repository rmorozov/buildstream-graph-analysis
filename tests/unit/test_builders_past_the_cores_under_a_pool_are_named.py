"""UX-2015: builders past the usable CPUs under a pool, with a chain element below its width, get one line."""

from bga.cli import _builder_pool_text_lines
from bga.correlate import builders_starve_chain, correlate
from bga.ingest.models import RunContext
from tests.unit.test_a_low_cores_busy_chain_element_is_recommended import _native, analysed  # noqa: F401


def _ctx(builders, mode="auto", cpus=8):
    return RunContext(max_jobs=builders, host_cpu_count=cpus, jobserver={"mode": mode} if mode else None)


# UX-2009's mixed leg on CodSpeed x64 (8 CPUs): giant.bst 5.1 wide under auto32, 7.2 under off32, declared 8.
class TestTheRule:
    def test_auto_at_32_builders_names_the_starved_giant(self):
        line = builders_starve_chain(_ctx(32), "giant.bst", 5.1, 8)
        assert line.startswith("32 builders on 8 usable CPUs under --jobserver auto: giant.bst on the critical path")
        assert "kept 5.1 of its declared 8 cores busy" in line and "would use 2 builders" in line
        assert "does not say why" in line and "token" not in line  # UX-2016 falsified grant order as the cause

    def test_off_at_32_builders_is_silent(self):
        assert builders_starve_chain(_ctx(32, "off"), "giant.bst", 5.1, 8) is None

    def test_auto_at_8_builders_is_silent(self):
        assert builders_starve_chain(_ctx(8), "giant.bst", 5.1, 8) is None

    def test_a_giant_at_its_width_is_silent(self):
        assert builders_starve_chain(_ctx(32), "giant.bst", 7.2, 8) is None

    def test_a_cpu_budget_under_the_host_is_the_usable_count(self):
        ctx = RunContext(max_jobs=6, host_cpu_count=16, cpu_budget=4, jobserver={"mode": "auto"})
        assert builders_starve_chain(ctx, "giant.bst", 1.0, 4).startswith("6 builders on 4 usable CPUs")


def test_correlate_puts_the_line_on_the_chain_element(analysed):  # noqa: F811
    _run_dir, _result, analysis = analysed
    joined = correlate(analysis, _native(), run_context=_ctx(32))
    slow = next(e for e in joined["elements"] if e["element"] == "slow.bst")
    assert [r["id"] for r in slow["recommendations"]].count("builders-starve-chain") == 1
    off = correlate(analysis, _native(), run_context=_ctx(32, "off"))
    assert not any(r["id"] == "builders-starve-chain" for e in off["elements"] for r in e["recommendations"])


def test_analyze_prints_it_under_the_builders_block():
    recommendation = {
        "ready_set_width": 25,
        "ready_set_reading": "the replay",
        "safe_builder_cap": 2,
        "critical_path_max_jobs": 8,
        "pool_size": 8,
        "pool_reading": "host_cpu_count (8)",
        "builders": None,
        "starved_by_builders": builders_starve_chain(_ctx(32), "giant.bst", 5.1, 8),
    }
    lines = _builder_pool_text_lines(recommendation)
    assert lines[-2].startswith("  As run: 32 builders on 8 usable CPUs under --jobserver auto: giant.bst")
