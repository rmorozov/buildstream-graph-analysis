"""UX-554: a red CI job still says which test was red.

`UX-491` made the drift gate's verdict reach a log-tail reader. It did
it on the steps that run when the suite *passed* - so on the one run
where the record matters, the junit was discarded with the runner and
the assertion had scrolled out of the log window the API returns.
Round 81 could not name four red jobs on its own PR.

Two claims, two instruments: the workflow keeps the file whatever the
suite did, and `tools/dev_junit_tail.py` turns it into the lines a
truncated log still needs.

`UX-589`: and a third line saying whose junit it read. Round 83 spent
four measurements disbelieving a true report because nothing in it
could be matched against the suite's own summary.
"""

import os
import pathlib
import re
import subprocess
import sys
import time

import pytest
import yaml

REPO = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))

from tools import dev_junit_tail as tail

WORKFLOW = REPO / ".github/workflows/ci.yml"
TAIL = REPO / "tools/dev_junit_tail.py"

JUNIT = """<?xml version="1.0" encoding="utf-8"?>
<testsuites><testsuite name="pytest" errors="1" failures="1" tests="3">
<testcase classname="tests.unit.test_a" name="test_green" time="0.01"/>
<testcase classname="tests.unit.test_b" name="test_red" time="0.01">
<failure message="AssertionError: 0 == 1&#10;second line">body</failure></testcase>
<testcase classname="tests.unit.test_c" name="test_broken" time="0.01">
<error message="RuntimeError: it threw">body</error></testcase>
</testsuite></testsuites>
"""


def _steps():
    document = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))
    for job in document["jobs"].values():
        yield from job.get("steps", [])


def _tail(path):
    result = subprocess.run([sys.executable, str(TAIL), str(path)], capture_output=True, text=True, cwd=REPO)
    return result.returncode, result.stdout + result.stderr


class TestTheRecordOutlivesTheRunner:
    def test_the_junit_is_uploaded_whatever_the_suite_did(self):
        """The whole item. An upload gated on success is an upload that
        never happens on the run you need it for."""
        kept = [
            s
            for s in _steps()
            if "upload-artifact" in str(s.get("uses", "")) and "junit" in str(s.get("with", {}).get("path", ""))
        ]
        assert kept, "no step uploads the junit; a failed suite discards the only record naming what failed"
        for step in kept:
            assert "always()" in str(step.get("if", "")), (
                f"the junit upload is conditional on {step.get('if')!r}, so "
                f"it does not run on the failure it exists for"
            )

    def test_a_step_names_the_failures_on_the_failure_path(self):
        """`UX-491`'s rule, on the path where the gate does not run: the
        log tail must carry the verdict even when truncated."""
        named = [s for s in _steps() if "dev_junit_tail" in str(s.get("run", ""))]
        assert named, "nothing prints the failing ids on the failure path"
        assert any("failure()" in str(s.get("if", "")) for s in named), "the naming step does not run on failure"

    @pytest.mark.parametrize("root", [False, True])
    def test_the_root_cells_report_is_read_only_where_they_ran(self, tmp_path, root):
        """UX-4183: a red suite stops the job before them, and the log then ended on a report that could not be read."""
        (step,) = [s for s in _steps() if "junit-root.xml" in str(s.get("run", "")) and "junit_tail" in s["run"]]
        for name in ("junit", "junit-root")[: 1 + root]:
            (tmp_path / f"{name}.xml").write_text(JUNIT, encoding="utf-8")
        script = step["run"].replace("${{ runner.temp }}", str(tmp_path)).replace("python ", f"{sys.executable} ")
        result = subprocess.run(["bash", "-e", "-c", script], capture_output=True, text=True, cwd=REPO)
        out = result.stdout + result.stderr
        assert result.returncode == 0, out
        assert out.count("2 test(s) failed") == 1 + root, out
        assert "could not be read" not in out, out


class TestTheTailNamesThem:
    def test_it_names_every_failure_and_error(self, tmp_path):
        path = tmp_path / "junit.xml"
        path.write_text(JUNIT, encoding="utf-8")
        code, out = _tail(path)
        assert code == 0, out
        assert "2 test(s) failed" in out, out
        assert "tests.unit.test_b::test_red" in out
        assert "tests.unit.test_c::test_broken" in out
        assert "AssertionError: 0 == 1" in out
        assert "tests.unit.test_a" not in out, "a passing test is named, so the list is not the failures"

    def test_a_multi_line_message_is_cut_to_its_first_line(self, tmp_path):
        """The point is a legible tail, not a second copy of the log."""
        path = tmp_path / "junit.xml"
        path.write_text(JUNIT, encoding="utf-8")
        _code, out = _tail(path)
        assert "second line" not in out, out

    def test_a_junit_with_no_failure_says_so(self, tmp_path):
        """Non-vacuity: the suite can fail at collection or in `make`,
        and a tool that printed nothing would read as 'nothing failed'."""
        path = tmp_path / "junit.xml"
        path.write_text(
            '<?xml version="1.0"?><testsuites><testsuite '
            'name="pytest"><testcase classname="a" name="b"/>'
            '</testsuite></testsuites>',
            encoding="utf-8",
        )
        code, out = _tail(path)
        assert code == 0
        assert "records no failure" in out, out

    def test_an_unreadable_junit_does_not_mask_the_real_failure(self, tmp_path):
        """It runs *after* a failing suite. Exiting non-zero here would
        replace the reader's error with this tool's own."""
        code, out = _tail(tmp_path / "absent.xml")
        assert code == 0, "the tail masked the failure it was reporting on"
        assert "could not be read" in out, out


class TestARedFileNamesTheRowsItGuards:
    """`UX-3750`: a guard that reds on main is connected to its closed row by the job, not by hand."""

    ROWS = (
        ("UX-101-done.md", "🟢 Done", "**Guard:** `tests/unit/test_b.py::test_red`", ""),
        ("UX-0102-closed-too.md", "🟢 Done", "**Guard:** test_other.py, test_b.py", ""),
        ("UX-103-open.md", "🔴 Not Started", "**Flake:** `tests/unit/test_b.py`\n\n**Guard:** none — open", ""),
        (
            "UX-104-prose.md",
            "🟢 Done",
            "**Guard:** none — a reading",
            "`test_c.py` was red once.\n\n**Guard:** test_c.py\n",
        ),
        ("UX-105-longer.md", "🟢 Done", "**Guard:** test_b_and_more.py", ""),
    )

    @pytest.fixture
    def scenarios(self, tmp_path):
        for name, status, fields, body in self.ROWS:
            text = f"# x\n\n**Priority:** Low | **Status:** {status} | **Area:** tools\n\n{fields}\n\n## Motivation\n\n{body}"
            (tmp_path / name).write_text(text, encoding="utf-8")
        return tmp_path

    def test_open_and_closed_rows_are_told_apart_and_a_file_no_row_names_is_said(self, scenarios):
        found = [
            ("tests.unit.test_b::test_red", "failure", ""),
            ("tests.unit.test_b.TestX::test_two", "error", ""),
            ("tests.unit.test_c::test_broken", "error", ""),
        ]
        rows = tail.rows_naming(tail.red_files(found), scenarios)
        assert list(tail.said_of(rows)) == [
            "test_b.py - open: UX-103; closed: UX-102, UX-101",
            "test_c.py - no row names it",
        ]

    def test_the_log_and_the_jobs_page_both_carry_it(self, tmp_path, monkeypatch):
        """On the real task files: `UX-618` is closed and names this file."""
        path, page = tmp_path / "junit.xml", tmp_path / "summary.md"
        path.write_text(
            JUNIT.replace("tests.unit.test_b", f"tests.unit.{pathlib.Path(__file__).stem}"), encoding="utf-8"
        )
        monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(page))
        code, out = _tail(path)
        assert code == 0, out
        for said in (out, page.read_text(encoding="utf-8")):
            line = next(x for x in said.splitlines() if f"{pathlib.Path(__file__).name} - " in x)
            assert "UX-618" in line.split("closed: ")[1]
            assert "test_c.py - no row names it" in said

    def test_a_job_that_runs_the_suite_reads_the_junit_of_each_run_in_it(self):
        """The bst job kept no junit, so its reds named nothing; a run before the suite's is one more way to be red."""
        jobs = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))["jobs"]
        named = {}
        for name, job in jobs.items():
            steps = [(str(step.get("run", "")), step.get("if")) for step in job["steps"]]
            runs = [run for run, _ in steps if re.search(r"make test\b|-m pytest\b", run)]
            if not any("make test" in run for run in runs):
                continue
            read = " ".join(run for run, when in steps if "dev_junit_tail" in run and when == "failure()")
            kept = [re.search(r"--junitxml=.*?/(junit[\w-]*\.xml)", run) for run in runs]
            named[name] = [bool(k) and f"/{k.group(1)}" in read for k in kept]
        assert {"suite", "test", "bst-tests"} <= named.keys()
        assert all(all(each) for each in named.values()), named


class TestTheTailSaysWhoseJunitItRead:
    """`UX-589`. The names alone are unfalsifiable to their reader: run
    33750369347's two were true and were read as an artefact of an
    earlier step. The totals and the age are what make them checkable."""

    def test_the_totals_are_the_junits_own_header(self, tmp_path):
        path = tmp_path / "junit.xml"
        path.write_text(JUNIT, encoding="utf-8")
        _code, out = _tail(path)
        assert "3 test(s) recorded" in out, out
        assert "1 failure(s)" in out, out
        assert "1 error(s)" in out, out

    def test_a_junit_from_before_the_run_reports_its_age(self, tmp_path):
        """The clause the item was filed for. A junit no step of this
        run wrote is not refused - nothing in this workflow can produce
        one - but its age is on the line, so a reader can see it."""
        path = tmp_path / "junit.xml"
        path.write_text(JUNIT, encoding="utf-8")
        old = time.time() - 3 * 3600
        os.utime(path, (old, old))
        _code, out = _tail(path)
        assert "written 3.0h before this read" in out, out

    def test_a_junit_the_run_just_wrote_reads_as_seconds(self, tmp_path):
        """The discriminating half: an age that printed the same string
        for both would carry no information."""
        path = tmp_path / "junit.xml"
        path.write_text(JUNIT, encoding="utf-8")
        _code, out = _tail(path)
        assert "written 0s before this read" in out, out

    def test_the_line_is_printed_when_the_junit_records_no_failure(self, tmp_path):
        """The path a reader most needs it on: 'no failure' is either
        this run's collection error or somebody else's green suite."""
        path = tmp_path / "junit.xml"
        path.write_text(
            '<?xml version="1.0"?><testsuites><testsuite '
            'name="pytest" tests="9" failures="0" errors="0">'
            '<testcase classname="a" name="b"/>'
            '</testsuite></testsuites>',
            encoding="utf-8",
        )
        _code, out = _tail(path)
        assert "records no failure" in out, out
        assert "9 test(s) recorded" in out, out


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(pytest.main([__file__, "-v"]))
