"""`UX-1684`: a test that reaches a module only through a rendered page is selected by a declared edge."""

import pathlib
import sys

REPO = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "tools"))

import dev_touching as touching

SAY_ONCE = "tests/unit/test_findings_say_each_thing_once.py"


def test_a_findings_change_selects_the_say_once_guard():
    selected, why = touching.select(["bga/findings.py"], census=False)
    assert SAY_ONCE in selected and "declared" in why[SAY_ONCE]


def test_every_declared_edge_names_files_that_exist():
    stale = [p for module, tests in touching.DECLARED.items() for p in (module, *tests) if not (REPO / p).is_file()]
    assert stale == [], f"a declared edge names a missing file: {stale}"


def test_a_module_with_no_declared_edge_selects_no_declared_file():
    selected, why = touching.select(["bga/report.py"], census=False)
    assert not any("declared" in reasons for reasons in why.values())
