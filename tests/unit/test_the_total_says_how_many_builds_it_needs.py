"""UX-4222: a total that is not judged says how many earlier builds of the same elements there are, and how many it takes."""

from types import SimpleNamespace

import pytest

from bga.compare import FEW_ALIKE, total_unjudged_line
from tests.unit.test_a_review_is_judged_by_its_elements import BOTH, COMMENT, GATE, USUAL, _at, _row, _run
from tests.unit.test_the_band_comes_from_the_class import _compare
from tests.unit.test_the_band_is_drawn_on_the_candidates_host import HOST_A


@pytest.fixture
def home(tmp_path):
    (tmp_path / "project.conf").write_text("name: ux4222\n", encoding="utf-8")
    return tmp_path / ".bga" / "runs"


@pytest.mark.parametrize("builds, said", [
    (0, "0 earlier builds on this kind of machine built the same elements, 4 are needed"),
    (2, "2 earlier builds on this kind of machine built the same elements, 4 are needed"),
    (3, "3 earlier builds on this kind of machine built the same elements, 4 are needed"),
    (4, None),
])  # fmt: skip
def test_the_baseline_is_one_of_them(home, builds, said):
    few = ("a.bst", "b.bst")
    for day in range(1, 11):
        _run(home, day, _at(1, few if day > builds else USUAL), HOST_A)
    status, why = _row(_compare("@class", _run(home, 20, _at(1)), *BOTH, *COMMENT)[1], "Wall-clock regression")
    assert (status, why) == ("not applied", said) if said else status == "pass"


def test_without_the_band_no_count_is_claimed(home):
    for day in range(1, 11):
        _run(home, day, _at(1), HOST_A)
    why = _row(_compare("@class", _run(home, 20, _at(1)), *GATE, *COMMENT)[1], "Wall-clock regression")[1]
    assert why.startswith("`--band-from-class` was not passed")


def test_enough_of_them_with_other_stored_output_are_not_called_too_few():
    comparison = SimpleNamespace(element_history={"total_withheld": FEW_ALIKE, "total_alike_n": 5})
    said = total_unjudged_line(comparison)
    assert said.startswith("5 earlier builds") and "needed" not in said and "took the stored output" in said
