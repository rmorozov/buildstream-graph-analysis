"""UX-3820: the tier gate reads a file's own seconds, not what xdist's placement added to it.

A page the session shares is built by whichever test asks first, and a module fixture once on each worker that got one of
the file's tests; both turned the daily timing job red on files nothing had changed.
"""

import os
import pathlib
import subprocess
import sys

import defusedxml.ElementTree as ET
import pytest

REPO = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))

from tests import tiers
from tools import dev_tier_drift as drift

CELL = """
import time
import pytest
from tests import pages
import pages as bare

# UX-4261: its own clock, which only a sleep moves; a late wake-up on a busy runner added 50 ms to a real one.
now = [0.0]
time.sleep = lambda s: now.append(now[-1] + s)
time.perf_counter = lambda: now[-1]

@pytest.fixture(scope="session")
def everywhere():
    time.sleep(0.3)

@pytest.fixture(scope="module")
def inner():
    time.sleep(0.2)

@pytest.fixture(scope="module", params=["a", "b"])
def outer(inner, request):
    pages._shared(("ux-3820", request.param), lambda work: time.sleep(0.5))
    time.sleep(0.4)

@pytest.fixture(scope="module")
def asked(): time.sleep(0.6)

@pytest.fixture(scope="module")
def of_outer(outer, request):
    bare._shared(("ux-3820 before", request.getfixturevalue("outer")), lambda work: time.sleep(0.3))
    request.getfixturevalue("asked")
    time.sleep(0.2)

def test_one(everywhere): bare._shared("ux-3820 bare", lambda work: time.sleep(0.3))
def test_two(outer): time.sleep(0.15)
def test_three(of_outer): pass
"""


def test_a_run_says_what_each_test_paid_for_others(tmp_path):
    (tmp_path / "test_cell.py").write_text(CELL)
    env = {**os.environ, "PYTHONPATH": f"{REPO}:{REPO / 'tests'}", "TMPDIR": str(tmp_path)}
    argv = ["-p", "conftest", "-p", "no:xdist", "-q", "--junitxml=out.xml", "--rootdir=.", "test_cell.py"]
    done = subprocess.run(
        [sys.executable, "-m", "pytest", *argv], cwd=tmp_path, env=env, capture_output=True, text=True
    )
    assert done.returncode == 0, done.stdout + done.stderr
    told = {
        case.get("name"): [(p.get("name"), *p.get("value").split()) for p in case.iter("property")]
        for case in ET.parse(tmp_path / "out.xml").iter("testcase")
    }
    each = {name: [(kind, float(s), *of) for kind, s, *of in paid] for name, paid in told.items()}
    assert each == {
        "test_one": [(tiers.PAGE, 0.3, "::everywhere[0]"), (tiers.PAGE, 0.3)],
        "test_two[a]": [
            (tiers.WIDE, 0.2, "test_cell.py::inner[0]"),
            (tiers.PAGE, 0.5),
            (tiers.WIDE, 0.4, "test_cell.py::outer[0]"),
        ],
        "test_two[b]": [(tiers.PAGE, 0.5), (tiers.WIDE, 0.4, "test_cell.py::outer[1]")],
        "test_three[a]": [
            (tiers.PAGE, 0.3),
            (tiers.WIDE, 0.6, "test_cell.py::asked[0]"),
            (tiers.WIDE, 0.2, "test_cell.py::of_outer[0]"),
        ],
        "test_three[b]": [(tiers.WIDE, 0.2, "test_cell.py::of_outer[1]")],
    }


#: 12-25's red: 4 s of tests and a 7 s fixture on one worker, then on two; 12-22's: a 60 s page.
FILE = "tests.unit.test_the_view_parses_nothing"
ONCE = [(9.0, [(tiers.WIDE, "7.0 f::store[0]")]), (2.0, [])]
SPLIT = [(9.0, [(tiers.WIDE, "7.0 f::store[0]")]), (9.0, [(tiers.WIDE, "6.8 f::store[0]")])]
PAGED = [*ONCE, (60.5, [(tiers.PAGE, "60.5")])]
OTHER = [(9.0, [(tiers.WIDE, "7.0 f::store[0]")]), (9.0, [(tiers.WIDE, "7.0 f::store[1]")])]
SLOWER = [(19.0, [(tiers.WIDE, "17.0 f::store[0]")]), (2.0, [])]


@pytest.mark.parametrize(
    "cases, seconds",
    [(ONCE, 11.0), (SPLIT, 11.2), (PAGED, 11.0), (OTHER, 18.0), (SLOWER, 21.0)],
    ids=["on one worker", "on two", "with a shared page", "two params", "a fixture that got slower"],
)
def test_a_files_seconds_do_not_move_with_the_placement(tmp_path, cases, seconds):
    body = "".join(
        f'<testcase classname="{FILE}" name="t" time="{time}"><properties>'
        + "".join(f'<property name="{name}" value="{value}"/>' for name, value in told)
        + "</properties></testcase>"
        for time, told in cases
    )
    (tmp_path / "junit.xml").write_text(f"<testsuites><testsuite>{body}</testsuite></testsuites>")
    assert drift.measured(tmp_path / "junit.xml") == {f"{FILE.replace('.', '/')}.py": pytest.approx(seconds)}
