"""UX-596: the same saving, in the unit the lead argues in.

Measured on `main` before this item, on `tests/fixtures/macro_micro/run`:

    core.bst      19.1s (44.1% of path)  -> fixing it saves 12.1s (26.1%)
    Together, the top 3 are worth 23.1s (50% of the build)

Every price is in build seconds, for one project, and nothing converts
them to anything a budget speaks (`roles.md`'s R8 row, `UX-580`).

The trap this file guards is the item's own Out of Scope: **a made-up
default rate presented as a figure is the anecdote this replaces**. So
two properties, and the second is why the first is not enough - with no
rate the report is byte-identical to before, and with one, no converted
figure can be printed apart from the rate that converted it.
"""

import json
import os
import pathlib
import shutil
import subprocess
import sys

import pytest

from bga.analyzer import BuildEfficiencyAnalyzer, _run_instance
from bga.findings import compute_findings
from bga.ingest.models import RunContext
from bga.report import rate
from bga.report.text import _format_compute_cost, format_text

REPO = pathlib.Path(__file__).resolve().parents[2]
FIXTURE = REPO / "tests/fixtures/macro_micro/run"

RATE = "90 USD/machine-hour"
HOURS = "1.5 engineer-hours/build-hour"


@pytest.fixture(scope="module")
def analysis():
    analyzer = BuildEfficiencyAnalyzer()
    analyzer.load(FIXTURE)
    return analyzer.analyze()


def _block(analysis, value, monkeypatch):
    if value is None:
        monkeypatch.delenv(rate.ENV_VAR, raising=False)
    else:
        monkeypatch.setenv(rate.ENV_VAR, value)
    return _format_compute_cost(analysis, compute_findings(analysis))


class TestWithNoRateNothingIsInvented:
    def test_the_machines_own_core_hours_are_said_and_nothing_else(self, analysis, monkeypatch):
        """`UX-3735`: 46.13 s on the capture's 4 cores is 0.0513 core-hours, with no setting."""
        lines = _block(analysis, None, monkeypatch)
        assert "an estimate, time x this host's 4 logical CPUs" in lines[1]
        assert lines[2].endswith("46.13s = 0.0513 core-hours") and "the whole build" in lines[2]
        assert lines[3].endswith("12.05s = 0.0134 core-hours")

    @pytest.mark.parametrize("instance", [None, {}, {"host_manifest": {"cpu_count": 4}}])
    def test_a_capture_that_names_no_cpus_prices_nothing(self, analysis, monkeypatch, instance):
        monkeypatch.setattr(analysis, "run_instance", instance)
        assert _block(analysis, None, monkeypatch) == []

    @pytest.mark.parametrize(
        "recorded, priced",
        [
            ({"host_cpu_count": 64, "host_physical_cores": 32}, (64, "host_cpu_count")),
            ({"host_cpu_count": 64, "host_physical_cores": 32, "cpu_budget": 4}, (4, "cpu_budget")),
            ({"host_manifest": {"cpu_count": 8}}, (8, "host_cpu_count")),
            ({}, None),
            *(({"host_manifest": {"cpu_count": bad}}, None) for bad in (True, "4", 2.5, 0, -1, 10**310)),
            *(({"host_cpu_count": bad}, None) for bad in (True, "4", 2.5, 0, -1, 10**310)),
        ],
    )
    def test_the_cpus_priced_are_the_declared_ones_else_the_hosts(self, analysis, monkeypatch, recorded, priced):
        """A quota is in no count a host shows, so a declared budget wins, and the host's count says what it assumes."""
        instance = _run_instance(RunContext(**recorded), None)
        assert instance.get("priced_cpus") == (priced and {"count": priced[0], "source": priced[1]})
        monkeypatch.setattr(analysis, "run_instance", instance)
        said = "\n".join(_block(analysis, None, monkeypatch))
        assert bool(said) == bool(priced)
        if priced:
            assert ("4 CPUs declared for this build" in said) == (priced[1] == "cpu_budget")
            assert ("an estimate" in said) and ("as if the build had them to itself" in said) == (
                priced[1] != "cpu_budget"
            )

    def test_a_synthetic_run_is_priced(self, tmp_path):
        """It records `host_cpu_count` and no host manifest."""
        from tests import pages

        run = pages.two_plane_run(tmp_path, name="store", runs=1)
        analyzer = BuildEfficiencyAnalyzer()
        analyzer.load(pathlib.Path(run))
        assert "host_manifest" not in json.loads((pathlib.Path(run) / "run-context.json").read_text())
        assert "core-hours: an estimate" in format_text(analyzer.analyze())

    def test_a_large_figure_is_a_count(self):
        assert rate.core_hours(3_600_000_000 * 1234, {"count": 10}) == "12,340 core-hours"
        assert rate.core_hours(44_000, {"count": 4}) == "under 0.0001 core-hours"
        assert rate.core_hours(4_000_000, {"count": 4}) == "0.0044 core-hours"
        assert rate.core_hours(1_800_000_000, {"count": 16}) == "8 core-hours"

    def test_and_the_report_says_nothing_about_units(self, analysis, monkeypatch):
        monkeypatch.delenv(rate.ENV_VAR, raising=False)
        text = format_text(analysis)

        assert "USD" not in text and "engineer-hour" not in text

    def test_no_rate_is_carried_anywhere_to_fall_back_on(self):
        """The item's Out of Scope, as a guard rather than a promise: a
        default would make every figure below a number `bga` appears to
        have measured."""
        assert rate.supplied({}) is None
        assert rate.supplied({"OTHER": RATE}) is None
        source = (REPO / "bga/report/rate.py").read_text()
        assert "DEFAULT" not in source


class TestEveryConvertedFigureNamesItsRate:
    def test_the_rate_is_stated_as_the_reader_s_input(self, analysis, monkeypatch):
        lines = _block(analysis, RATE, monkeypatch)

        assert lines[2].strip().startswith(f"rate: {RATE}")
        assert "an input you supplied" in lines[2]
        assert "not anything this run measured" in lines[2]

    def test_no_converted_figure_is_printed_apart_from_its_rate(self, analysis, monkeypatch):
        """The acceptance test's mutation, as the assertion: find every
        line carrying a figure in the supplied unit and require the rate
        on that same line - not merely somewhere in the block, which a
        heading would satisfy while every pasted row travelled alone."""
        lines = _block(analysis, RATE, monkeypatch)
        converted = [line for line in lines[3:] if " USD" in line]

        assert converted, "no figure was converted at all"
        for line in converted:
            assert f"at {RATE}" in line, line

    def test_the_same_holds_for_an_engineer_hours_rate(self, analysis, monkeypatch):
        lines = _block(analysis, HOURS, monkeypatch)
        converted = [line for line in lines[3:] if " engineer-hours" in line]

        assert converted
        for line in converted:
            assert f"at {HOURS}" in line, line

    def test_the_seconds_stay_beside_the_conversion(self, analysis, monkeypatch):
        """The measurement is the seconds; the conversion is the
        reader's arithmetic on top. A row that dropped the seconds would
        publish the derived number as the fact."""
        lines = _block(analysis, RATE, monkeypatch)

        assert "46.13s = 0.0513 core-hours; 1.15 USD at 90 USD/machine-hour" in lines[3], "the whole build comes first"
        assert "12.05s = 0.0134 core-hours; 0.30 USD at 90 USD/machine-hour" in lines[4]


class TestTheArithmeticAndWhatItIsAppliedTo:
    def test_an_hour_of_build_costs_the_rate(self):
        supplied = rate.parse(RATE)

        assert rate.convert(3_600_000_000, supplied) == pytest.approx(90.0)
        assert rate.convert(1_800_000_000, supplied) == pytest.approx(45.0)

    def test_the_joint_figure_is_published_not_summed(self, analysis, monkeypatch):
        """`UX-230`'s rule: two fixes on one chain do not add. The
        together row is `joint-saving`'s own number, and on this fixture
        that number differs from the sum of the rows above it."""
        lines = _block(analysis, RATE, monkeypatch)
        findings = compute_findings(analysis)
        joint = next(f for f in findings if f["id"] == "joint-saving")
        published = joint["evidence"]["joint_saving_us"]
        rows = [action for action in lines[3:-1] if "together" not in action and "the whole build" not in action]

        assert f"{published / 1e6:.2f}s" in lines[-2]
        assert len(rows) == 3
        assert published != 12_050_000 + 4_000_000 + 4_000_000

    def test_a_run_that_prices_no_fix_says_so(self, analysis, monkeypatch):
        """Silence would read as "this build is worth nothing to fix",
        which is a claim, and not the one being made."""
        monkeypatch.setenv(rate.ENV_VAR, RATE)

        lines = _format_compute_cost(analysis, [])

        assert "this run prices no fix" in " ".join(lines)
        assert [line.split("  ")[1] for line in lines if " USD " in line] == ["the whole build"]


class TestARateThatCannotBeUsedIsNamed:
    @pytest.mark.parametrize(
        "supplied",
        [
            "cheap",
            "90USD/machine-hour",
            "90 USD",
            "90 USD/fortnight",
            "-90 USD/machine-hour",
            "0 USD/machine-hour",
            "9" * 310 + " USD/machine-hour",
        ],
    )
    def test_it_refuses_rather_than_guessing(self, supplied):
        assert rate.parse(supplied).get("error"), supplied

    def test_and_the_report_says_why_instead_of_falling_silent(self, analysis, monkeypatch):
        """A reader who set a rate and got the unconverted report has no
        way to learn that the tool did not understand it."""
        lines = _block(analysis, "cheap", monkeypatch)

        assert "not applied" in lines[1]
        assert rate.ENV_VAR in lines[1]
        assert not [line for line in lines if " USD " in line]

    def test_both_denominators_are_accepted_and_kept_apart(self):
        """They are different arguments - what the runner cost, and what
        the wait cost - so the record keeps the one that was written."""
        assert rate.parse(RATE)["per"] == "machine-hour"
        assert rate.parse(HOURS)["per"] == "build-hour"


class TestTheRateIsNotAMeasurement:
    def test_it_never_reaches_the_published_document(self):
        """The seconds are what this run measured and the payload
        publishes them; the rate is the reader's input, and a
        schema-described record of a build is not where an input goes."""
        done = subprocess.run(
            [sys.executable, "-m", "bga.cli", "analyze", str(FIXTURE), "--format", "json"],
            capture_output=True,
            text=True,
            cwd=REPO,
            timeout=300,
            env={**os.environ, "PYTHONPATH": str(REPO), rate.ENV_VAR: RATE},
        )
        assert done.returncode == 0, done.stderr[-2000:]
        payload = json.loads(done.stdout)

        assert "USD" not in json.dumps(payload)
        assert rate.ENV_VAR not in json.dumps(payload)


class TestADeclaredBuildRatePricesADay:
    """`UX-3735`: the terminal says what the page says: a day of each saving, in core-hours and agent-hours."""

    BUILDS = {"per_day": 40, "source": "declared in .bga/config"}

    @pytest.mark.parametrize(
        "money, said",
        [
            (None, "12.05s = 0.0134 core-hours; 0.536 core-hours (0.13 agent-hours) a day at 40 builds/day"),
            (RATE, "0.30 USD at 90 USD/machine-hour; 0.536 core-hours (0.13 agent-hours) a day at 40 builds/day"),
            ("90 USD/hour", "12.05s = 0.0134 core-hours; 0.536 core-hours (0.13 agent-hours) a day at 40 builds/day"),
        ],
    )
    def test_each_row_carries_the_day(self, analysis, monkeypatch, money, said):
        monkeypatch.setattr(analysis, "build_rate", self.BUILDS, raising=False)
        lines = _block(analysis, money, monkeypatch)
        assert any(line.endswith(said) for line in lines), lines
        assert "  rate: 40 builds/day, declared in .bga/config - never counted" in lines
        assert any("not applied" in line for line in lines) == (money == "90 USD/hour")

    @pytest.mark.parametrize("argv", [["analyze"], ["whatif", "--element", "core.bst"]])
    def test_the_commands_read_the_projects_own(self, tmp_path, capsys, monkeypatch, argv):
        from bga.cli import main

        monkeypatch.delenv(rate.ENV_VAR, raising=False)
        run = tmp_path / ".bga/runs/20260301T000000Z/run"
        shutil.copytree(FIXTURE, run)
        (tmp_path / "project.conf").write_text("name: p\nmin-version: 2.0\n")
        for declared in (False, True):
            if declared:
                (tmp_path / ".bga/config").write_text(json.dumps({"builds_per_day": 40}))
            assert main([argv[0], str(run), *argv[1:]]) == 0
            assert ("agent-hours) a day at 40 builds/day" in capsys.readouterr().out) == declared

    def test_a_builders_step_is_priced_as_the_page_prices_it(self, analysis, monkeypatch):
        """The page's own case in `test_a_saving_is_priced_per_day.py`: an action with a step and no element."""
        step = {"step": "Measure builders", "finding_id": "capacity-recommendation", "replayed_delta_us": 2_435_300_000}
        monkeypatch.setattr("bga.report.text.compute_headline", lambda *_: {"top_actions": [step]})
        monkeypatch.setattr(analysis, "build_rate", {**self.BUILDS, "per_day": 300}, raising=False)
        monkeypatch.setenv(rate.ENV_VAR, RATE)
        [row] = [line for line in _format_compute_cost(analysis, []) if "Measure builders, replayed" in line]
        assert "2.71 core-hours; 60.88 USD at 90 USD/machine-hour; 812 core-hours (202.94 agent-hours) a day" in row
        assert "prices no fix" not in row

    @pytest.mark.parametrize("stopped", [{"interrupted": True}, {"failed_elements": ["core.bst"], "failed_count": 1}])
    def test_a_part_of_a_build_is_not_priced_as_a_whole_one(self, analysis, monkeypatch, stopped):
        monkeypatch.setattr(analysis, "build_rate", self.BUILDS, raising=False)
        assert any("the whole build" in line for line in _block(analysis, RATE, monkeypatch))
        monkeypatch.setattr(analysis, "violations", [{"type": "build_failed", **stopped}])
        assert "THIS BUILD DID NOT FINISH" in format_text(analysis)
        assert "the whole build" not in "\n".join(_block(analysis, RATE, monkeypatch))

    def test_the_report_that_ends_a_capture_reads_it_too(self, tmp_path, capsys):
        from tools.bga_snapshot import _analyze

        run = tmp_path / ".bga/runs/20260301T000000Z/run"
        shutil.copytree(FIXTURE, run)
        (tmp_path / "project.conf").write_text("name: p\nmin-version: 2.0\n")
        (tmp_path / ".bga/config").write_text(json.dumps({"builds_per_day": 40}))
        _analyze(str(run), "", str(tmp_path / "a.json"))
        assert "agent-hours) a day at 40 builds/day" in capsys.readouterr().out
        assert "builds_per_day" not in (tmp_path / "a.json").read_text()

    @pytest.mark.parametrize("declared", ["Infinity", "NaN", "0", "true", '"40"', "1" + "0" * 310, "1e308"])
    def test_a_rate_that_is_no_number_is_undeclared(self, tmp_path, declared):
        from bga.build_rate import build_rate

        (tmp_path / ".bga").mkdir()
        (tmp_path / ".bga/config").write_text(f'{{"builds_per_day": {declared}}}')
        assert build_rate(str(tmp_path)) is None
