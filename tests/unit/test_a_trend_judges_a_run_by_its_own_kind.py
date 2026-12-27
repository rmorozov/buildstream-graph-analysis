"""UX-4004: the store's verdicts are drawn from one build class on one host.

A night that takes twice as long as a review, with nothing changed, is no regression. An element's history
is `test_part_29_reads_the_store_it_has.py`'s.
"""

import json

import pytest

from bga import buildclass
from tools.bga_snapshot import _mark_verdicts, store_listing

SECOND = 1_000_000


def _row(seconds, build_class=None, host="A", hit_rate=None, **more):
    row = {"total_duration_us": int(seconds * SECOND), "host_class": host, "cache_hit_rate": hit_rate, **more}
    return {**row, "build_class": build_class} if build_class else row


def _kinds(rows):
    _mark_verdicts(rows)
    return [row["verdict_kind"] for row in rows]


NIGHT, REVIEW = {"type": "night", "variant": {}}, {"type": "review", "variant": {"arch": "x86_64"}}
# Four pairs with the short one first: pooled, each long one is over the short ones' range.
PAIRS = [100, 200, 101, 202, 100, 201, 101, 200, 100, 202]


@pytest.mark.parametrize(
    "which",
    [
        pytest.param([{"build_class": REVIEW}, {"build_class": NIGHT}], id="two classes on one host"),
        pytest.param([{"host": "A"}, {"host": "B"}], id="one class on two hosts"),
        pytest.param([{"hit_rate": 0.9}, {"hit_rate": 0.0}], id="on a cache and with none"),
        pytest.param([{"build_class": REVIEW}, {}], id="declared and not"),
    ],
)
def test_nothing_changed_and_no_run_is_called_regressed(which):
    kinds = _kinds([_row(seconds, **which[index % 2]) for index, seconds in enumerate(PAIRS)])

    assert not {"regressed", "improved"} & set(kinds), kinds
    assert kinds[-2:] == ["no_significant_change"] * 2, "each is judged, by its own"


def test_a_slower_run_of_one_class_is_still_called(monkeypatch):
    rows = [_row(seconds, **({"build_class": NIGHT} if index % 2 else {})) for index, seconds in enumerate(PAIRS)]
    assert _kinds([*rows, _row(140), _row(280, build_class=NIGHT)])[-2:] == ["regressed", "regressed"]


def test_a_store_that_declares_nothing_is_one_population():
    assert _kinds([_row(100, host=None) for _ in range(4)] + [_row(200, host=None)])[-1] == "regressed"


def test_a_class_with_too_few_runs_is_not_judged():
    rows = [_row(100) for _ in range(5)] + [_row(200, build_class=NIGHT) for _ in range(3)]
    assert _kinds(rows)[-3:] == [None] * 3


def test_a_run_that_built_nothing_is_not_what_the_next_one_is_judged_by():
    rows = [_row(5, hit_rate=1.0) for _ in range(4)] + [_row(100, hit_rate=0.5) for _ in range(4)]
    assert _kinds(rows)[-1] == "no_significant_change"


def test_the_key_groups_what_same_class_pools():
    odd = ["review", ["review"], {"type": ["x"], "variant": "y"}, {"variant": {"a": ["1"], "b": None}}]
    populations = [
        [None, {}],
        [NIGHT],
        [REVIEW],
        [{"type": "review"}, {"type": "review", "variant": {}}],
        [{"variant": {"a": "1"}}],
    ]
    for index, population in enumerate(populations):
        for one in population:
            for other_index, others in enumerate(populations):
                for other in others:
                    assert buildclass.same_class(one, other) == (index == other_index), (one, other)
    rows = [_row(100, build_class=block) for block in odd]
    assert _kinds(rows) == [None] * 4, "one odd context does not stop the store's listing"


@pytest.fixture
def store(tmp_path):
    """Ten stored builds, reviews and nights in turn."""
    (tmp_path / "project.conf").write_text("name: x\n")
    for index in range(10):
        declared, factor = (NIGHT, 2) if index % 2 else (REVIEW, 1)
        run = tmp_path / ".bga" / "runs" / f"202609{index + 1:02d}T000000Z" / "run"
        run.mkdir(parents=True)
        clock = {"start_us": 0, "end_us": factor * 100 * SECOND}
        (run / "run-context.json").write_text(json.dumps({"wall_clock": clock, "build_class": declared}))
    return tmp_path


def test_the_listing_of_that_store_calls_none_regressed(store):
    kinds = [row["verdict_kind"] for row in store_listing(str(store))["snapshots"]]
    assert set(kinds) == {None, "no_significant_change"}, kinds
