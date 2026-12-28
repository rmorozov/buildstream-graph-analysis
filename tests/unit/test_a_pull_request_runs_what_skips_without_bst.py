"""`UX-2412`: a pull request runs the tests `bst-tests` exists for, not the whole suite a second time.

Four claims: the job's steps hold per event (the suite off a pull request, the lane on one, the pinned tier on
both); every census reason naming bst, bwrap, buildstream or a staged tree is in the lane or named as excluded;
the collection clause marks a skipif on a lane reason; a skip on a lane reason from a test in neither lane is a
complaint at the session's end, a buildstream import skip's generated reason included.
"""

import ast
import pathlib
import re
import sys
import types

REPO = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "tests"))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import conftest
from test_a_run_red_for_another_reason_adopts_nothing import _holds, _jobs, _status

NAMES_BST = re.compile(r"bst|bwrap|buildstream|staged", re.IGNORECASE)
JOURNEY = (
    "the journey needs bst, bwrap and example 06's staged toolchain (files/toolchain, written by generate_sources.py)"
)


def _context(event):
    return {"matrix": {"os": "ubuntu-24.04"}, "github": {"event_name": event}}


def _steps():
    steps = _jobs()["bst-tests"]["steps"]
    (tier,) = [s for s in steps if re.search(r"-m bst\b(?!_)", s.get("run") or "")]
    (lane,) = [s for s in steps if "bst_job" in (s.get("run") or "")]
    (suite,) = [s for s in steps if re.search(r"\bmake test(?!-)", s.get("run") or "")]
    return tier, lane, suite


def _on(step, event):
    return _holds(step.get("if"), _context(event), _status(["success"]))


def test_the_suite_runs_off_a_pull_request_the_lane_on_one_the_tier_on_both():
    tier, lane, suite = _steps()
    assert [_on(suite, e) for e in ("push", "pull_request")] == [True, False], suite.get("if")
    assert [_on(lane, e) for e in ("push", "pull_request")] == [False, True], lane.get("if")
    assert [_on(tier, e) for e in ("push", "pull_request")] == [True, True], tier.get("if")


def test_the_lane_selects_what_the_tier_does_not_and_runs_in_the_cgroup():
    _, lane, _ = _steps()
    assert '-m "bst_job and not bst and not lab_root"' in lane["run"], lane["run"]
    assert lane["run"].strip().startswith("tools/ci_lab_cgroup.sh "), lane["run"]


def test_every_census_reason_naming_bst_is_in_the_lane_or_excluded_by_name():
    named = {reason for reason in conftest.KNOWN_SKIP_REASONS if NAMES_BST.search(reason)}
    assert named, "the pattern found no census reason: it reads nothing"
    lost = sorted(named - conftest.BST_JOB_REASONS - set(conftest.BST_JOB_EXCLUDED))
    assert not lost, f"{lost} name bst and are neither in BST_JOB_REASONS nor in BST_JOB_EXCLUDED"
    assert JOURNEY in conftest.BST_JOB_REASONS


def test_the_lane_and_its_exclusions_are_subsets_of_the_census_and_disjoint():
    known = set(conftest.KNOWN_SKIP_REASONS)
    assert known >= conftest.BST_JOB_REASONS, sorted(conftest.BST_JOB_REASONS - known)
    assert set(conftest.BST_JOB_EXCLUDED) <= known, sorted(set(conftest.BST_JOB_EXCLUDED) - known)
    assert not conftest.BST_JOB_REASONS & set(conftest.BST_JOB_EXCLUDED)
    assert all(conftest.BST_JOB_EXCLUDED.values()), "an exclusion names its reason"


def test_what_skips_without_a_host_gold_runs_on_the_image_that_has_one():
    """`ubuntu-latest`, where the pull request's suite runs, has none since 26.04."""
    golds = {reason for reason in conftest.KNOWN_SKIP_REASONS if "ld.gold" in reason}
    assert len(golds) == 2 and golds <= conftest.BST_JOB_REASONS, sorted(golds - conftest.BST_JOB_REASONS)
    assert "ubuntu-24.04" in _jobs()["bst-tests"]["strategy"]["matrix"]["os"]


class _Item:
    def __init__(self, *reasons):
        self.marks = [types.SimpleNamespace(name="skipif", kwargs={"reason": r}) for r in reasons]
        self.fspath = REPO / "tests" / "unit" / "test_x.py"
        self.added = []

    def iter_markers(self, name=None):
        return iter(m for m in self.marks if name is None or m.name == name)

    def add_marker(self, mark):
        self.added.append(mark.name)


def test_a_skipif_on_a_lane_reason_is_marked_at_collection_and_another_is_not():
    on, off, none = _Item(JOURNEY), _Item("some other reason"), _Item()
    conftest.pytest_collection_modifyitems(types.SimpleNamespace(rootpath=REPO), [on, off, none])
    assert "bst_job" in on.added
    assert "bst_job" not in off.added + none.added


def _report(reason, keywords, when="call"):
    return types.SimpleNamespace(
        when=when, skipped=True, longrepr=("f.py", 1, f"Skipped: {reason}"), keywords=keywords, nodeid="f.py::t"
    )


def test_a_lane_reason_skip_without_either_keyword_is_a_complaint(monkeypatch):
    seen = []
    monkeypatch.setattr(conftest, "_UNLANED", seen)
    conftest.pytest_runtest_logreport(_report("bst not found on PATH", {"small": 1}))
    conftest.pytest_runtest_logreport(_report("bst not found on PATH", {"bst": 1}))
    conftest.pytest_runtest_logreport(_report("bwrap not on PATH", {"bst_job": 1}, when="setup"))
    conftest.pytest_runtest_logreport(_report("a reason of nobody's", {"small": 1}))
    assert seen == [("f.py::t", "bst not found on PATH")]
    (complaint,) = conftest.lane_complaints(seen)
    assert "f.py::t" in complaint and "bst_job" in complaint


def test_the_session_fails_on_such_a_skip(monkeypatch):
    lines = []
    reporter = types.SimpleNamespace(write_sep=lambda *a, **k: None, write_line=lines.append)
    config = types.SimpleNamespace(
        option=types.SimpleNamespace(keyword="", markexpr=""),
        args=["tests"],
        pluginmanager=types.SimpleNamespace(get_plugin=lambda name: reporter),
    )
    session = types.SimpleNamespace(config=config, exitstatus=0)
    monkeypatch.setattr(conftest, "_SKIPS", conftest.collections.Counter())
    monkeypatch.setattr(conftest, "_UNLANED", [("f.py::t", "bst not found on PATH")])
    conftest.pytest_sessionfinish(session, 0)
    assert session.exitstatus == 1
    assert any("f.py::t" in line for line in lines), lines


def test_a_buildstream_import_skip_is_a_lane_reason(monkeypatch):
    seen = []
    monkeypatch.setattr(conftest, "_UNLANED", seen)
    reason = "could not import 'buildstream._frontend.cli': No module named 'buildstream'"
    conftest.pytest_runtest_logreport(_report(reason, {"small": 1}))
    conftest.pytest_runtest_logreport(
        _report("could not import 'jsonschema': No module named 'jsonschema'", {"small": 1})
    )
    assert seen == [("f.py::t", reason)]


IMPORT_SKIP_FILES = ("tests/unit/test_round16_debts.py", "tests/unit/test_the_kinds_read_carries_the_options.py")


def _skips_on_buildstream(fn):
    return any(
        isinstance(n, ast.Call)
        and getattr(n.func, "attr", "") == "importorskip"
        and n.args
        and str(getattr(n.args[0], "value", "")).startswith("buildstream")
        for n in ast.walk(fn)
    )


def test_each_buildstream_import_skip_in_the_tree_rides_the_lane():
    found, unmarked = [], []
    for name in IMPORT_SKIP_FILES:
        for fn in ast.walk(ast.parse((REPO / name).read_text(encoding="utf-8"))):
            if isinstance(fn, ast.FunctionDef) and _skips_on_buildstream(fn):
                found.append(fn.name)
                if not any(ast.unparse(d) == "pytest.mark.bst_job" for d in fn.decorator_list):
                    unmarked.append(fn.name)
    assert len(found) == 4 and unmarked == [], (found, unmarked)
