"""UX-4008: `bga release-trend` names what moved between two releases, and nothing that did not."""

import json

import jsonschema
import pytest

from bga import cli, schemas
from bga.release_trend import read, render
from tests.release_store import ELEMENTS, HOST, MINUTE, Store, dearer, planted, without


@pytest.fixture(scope="module")
def store(tmp_path_factory):
    return planted(tmp_path_factory.mktemp("releases") / "project")


def _one(document):
    (population,) = document["populations"]
    return population


def _moved(change):
    return {row["element_uid"].split("/")[1].split(".")[0]: row["presence"] for row in change["moved"]}


def _adds_up(change):
    return change["elements_change_us"] == sum(row["change_us"] for row in change["moved"]) + change["rest_us"]


class TestThePlantedStore:
    def test_the_planted_changes_are_named_and_nothing_else(self, store):
        first, second = _one(read(str(store.root), "night"))["changes"]
        assert _moved(first) == {"e10": "both"}
        assert _moved(second) == {"rust": "new", "e08": "both", "e03": "gone"}
        assert first["moved"][0]["change_us"] == pytest.approx(4 * MINUTE, rel=0.1)

    def test_the_rows_and_the_rest_are_the_difference(self, store):
        population = _one(read(str(store.root), "night"))
        cost = {row["release"]: row["elements_us"] for row in population["releases"]}
        for change in population["changes"]:
            assert _adds_up(change)
            assert change["elements_change_us"] == cost[change["after"]] - cost[change["before"]]

    def test_a_fix_built_last_stands_by_its_version_and_is_no_base(self, store):
        document = read(str(store.root), "night")
        population = _one(document)
        assert document["ordered_by"] == "version"
        assert [row["release"] for row in population["releases"]] == ["27.0.0", "27.1.0", "27.1.1", "28.0.0"]
        assert [(c["before"], c["after"]) for c in population["changes"]] == [
            ("27.0.0", "27.1.0"),
            ("27.1.0", "28.0.0"),
        ]
        fix = population["releases"][2]
        assert (fix["finished"], fix["read"], fix["duration_us"], fix["core_us"]) == (2, 0, None, None)

    def test_what_is_not_read_is_counted(self, store):
        document = read(str(store.root), "night")
        assert document["left_out"] == {"failed": 1, "no_release": 1, "other_class": 4}
        read_of = {row["release"]: (row["finished"], row["read"]) for row in _one(document)["releases"]}
        assert read_of == {"27.0.0": (12, 10), "27.1.0": (6, 6), "27.1.1": (2, 0), "28.0.0": (10, 10)}

    def test_the_text_says_the_same(self, store):
        said = render(read(str(store.root), "night"))
        assert "components/rust.bst  new" in said and "components/e03.bst  gone" in said
        assert "too few: 3 finished builds are needed" in said
        assert "Left out: 1 declared no release, 4 of another build type, 1 failed." in said
        assert "the build had them to itself" in said

    def test_the_document_is_its_schema(self, store):
        for kind in ("night", None):
            jsonschema.validate(read(str(store.root), kind), schemas.schema(schemas.RELEASE_TREND))


class TestTheCommand:
    def _run(self, capsys, *argv):
        code = cli.main(["release-trend", *argv])
        said = capsys.readouterr()
        return code, said.out, said.err

    def test_a_tree_of_bundles_answers_as_the_store_does(self, store, tmp_path, capsys, monkeypatch):
        tree = store.bundles(tmp_path / "kept")
        monkeypatch.chdir(store.root)
        _, here, _ = self._run(capsys, "--type", "night", "--format", "json")
        monkeypatch.chdir(tmp_path)
        code, there, _ = self._run(capsys, "--type", "night", "--bundles", str(tree), "--format", "json")
        here, there = json.loads(here), json.loads(there)
        assert code == 0 and there.pop("source") == {"kind": "bundles", "path": str(tree)}
        assert here.pop("source")["kind"] == "store" and here == there

    def test_without_a_type_it_lists_them_and_compares_none(self, store, capsys, monkeypatch):
        monkeypatch.chdir(store.root)
        code, out, _ = self._run(capsys)
        assert code == 0 and "bga release-trend --type night" in out
        assert "night: 32 builds, releases: 27.0.0, 27.1.0, 27.1.1, 28.0.0" in out and "->" not in out

    @pytest.mark.parametrize(
        "argv, said", [(("--type", "nite"), "its types: night, review"), (("--bundles", "x"), "x")]
    )
    def test_a_name_it_does_not_hold_exits_2(self, store, capsys, monkeypatch, argv, said):
        monkeypatch.chdir(store.root)
        code, out, err = self._run(capsys, *argv)
        assert code == 2 and said in err and not out

    def test_no_project_and_an_empty_store_exit_2(self, tmp_path, capsys, monkeypatch):
        monkeypatch.chdir(tmp_path)
        assert self._run(capsys)[0] == 2
        Store(tmp_path / "p")
        monkeypatch.chdir(tmp_path / "p")
        code, _, err = self._run(capsys)
        assert code == 2 and "no capture in" in err


class TestWhatIsNeverComparedTogether:
    def test_two_machines_are_two_tables(self, tmp_path):
        store = Store(tmp_path / "p").nights("1.0", 3)
        other = {**HOST, "cpu_model": "Other CPU"}
        store.nights("2.0", 3, dearer(e10=2), host_manifest=other)
        document = read(str(store.root), "night")
        assert [one["changes"] for one in document["populations"]] == [[], []]
        assert "No machine built two of these releases the same way" in render(document)

    def test_a_cold_build_is_not_beside_a_cached_one(self, tmp_path):
        cold = {"queue_summary": {"build": {"processed": 20, "skipped": 0, "failed": 0}}}
        store = Store(tmp_path / "p").nights("1.0", 3).nights("2.0", 3)
        store.nights("2.0", 1, dearer(e20=5), **cold)
        document = read(str(store.root), "night")
        assert [one["run_mode"] for one in document["populations"]] == ["incremental", "full"]
        assert [[row["finished"] for row in one["releases"]] for one in document["populations"]] == [[3, 3], [1]]
        assert "Too few to read, night, builds from nothing" in render(document)

    def test_a_variant_is_its_own_table(self, tmp_path):
        store = Store(tmp_path / "p").nights("1.0", 3)
        store.nights("2.0", 3, build_class={"type": "night", "variant": {"sanitizer": "address"}})
        assert {tuple(one["variant"].items()) for one in read(str(store.root), "night")["populations"]} == {
            (),
            (("sanitizer", "address"),),
        }

    def test_a_build_that_took_everything_from_the_cache_is_left_out(self, tmp_path):
        store = Store(tmp_path / "p").nights("1.0", 3)
        store.build("1.0", {}, queue_summary={"build": {"processed": 0, "skipped": 25, "failed": 0}})
        store.build("1.0", wall_clock={})
        document = read(str(store.root), "night")
        assert document["left_out"] == {"built_nothing": 1, "no_recorded_duration": 1}
        assert "1 with no recorded time, 1 with everything cached" in render(document)


class TestTheOrder:
    def test_names_that_are_no_versions_go_by_first_capture(self, tmp_path):
        store = Store(tmp_path / "p").nights("spring", 3).nights("autumn", 3).nights("spring", 1)
        document = read(str(store.root), "night")
        assert document["ordered_by"] == "first_capture"
        assert [row["release"] for row in _one(document)["releases"]] == ["spring", "autumn"]

    def test_a_version_is_read_as_numbers(self, tmp_path):
        store = Store(tmp_path / "p").nights("27.10.0", 3).nights("27.9.0", 3)
        assert [row["release"] for row in _one(read(str(store.root), "night"))["releases"]] == ["27.9.0", "27.10.0"]


class TestWhatMoved:
    def _change(self, store):
        (change,) = _one(read(str(store.root), "night"))["changes"]
        assert _adds_up(change)
        return change

    def test_nothing_changed_names_nothing(self, tmp_path):
        change = self._change(Store(tmp_path / "p").nights("1.0", 10, noise=0.03).nights("2.0", 10, noise=0.03))
        assert change["moved"] == [] and change["inside_noise"]

    def test_a_change_inside_the_noise_of_either_release_is_none(self, tmp_path):
        """The earlier release held still and the later one swings: its median alone would be outside."""
        store = Store(tmp_path / "p")
        for ratio in (1, 1.001, 0.999, 1, 1):
            store.build("1.0", dearer(e10=ratio), noise=0)
        for ratio in (0.7, 0.9, 1.1, 1.4, 1.2):
            store.build("2.0", dearer(e10=ratio), noise=0)
        change = self._change(store)
        assert change["moved"] == [] and change["rest_us"] == pytest.approx(MINUTE, abs=1)

    def test_an_element_the_other_release_mostly_cached_is_not_called_new(self, tmp_path):
        """Its graph held it, and some of its builds built it."""
        less = without(ELEMENTS, "e05", "e06")
        store = Store(tmp_path / "p").nights("1.0", 3, less, graph=ELEMENTS, noise=0)
        store.nights("1.0", 1, without(ELEMENTS, "e06"), graph=ELEMENTS, noise=0).nights("2.0", 4, noise=0)
        change = self._change(store)
        assert _moved(change) == {"e05": "built_more_often", "e06": "built_more_often"}
        said = render(read(str(store.root), "night"))
        assert "components/e05.bst  built in 4 of 4 builds, 1 of 4 before" in said
        assert "built by half of the builds or fewer: 1.0 1." in said

    def test_an_element_built_twice_has_no_noise_to_be_judged_by(self, tmp_path):
        store = Store(tmp_path / "p").nights("1.0", 2, noise=0)
        store.nights("1.0", 1, without(ELEMENTS, "e05"), graph=ELEMENTS, noise=0)
        change = self._change(store.nights("2.0", 3, dearer(e05=2), noise=0))
        assert change["moved"] == [] and change["unjudged"] == 1
        assert "1 built too seldom to judge" in render(read(str(store.root), "night"))

    def test_a_retried_build_counts_each_try(self, tmp_path):
        spans = [{"task_key": f"a.bst|BUILD|BUILD|{n}", "ts_us": 0, "dur_us": MINUTE} for n in (0, 1)]
        spans.append({"task_key": "a.bst|FETCH|FETCH|0", "ts_us": 0, "dur_us": 50 * MINUTE})
        store = Store(tmp_path / "p").nights("1.0", 3, {"a.bst": 0}, trace={"spans": spans})
        assert _one(read(str(store.root), "night"))["releases"][0]["elements_us"] == 2 * MINUTE

    def test_one_that_was_built_once_and_left_again_is_not_new(self, tmp_path):
        less = without(ELEMENTS, "e05")
        store = Store(tmp_path / "p").nights("1.0", 1, noise=0).nights("1.0", 3, less, noise=0)
        assert _moved(self._change(store.nights("2.0", 4, noise=0))) == {"e05": "built_more_often"}

    def test_a_release_is_read_as_it_was_left(self, tmp_path):
        """Its first two builds were half as long; the last ten are what it cost."""
        store = Store(tmp_path / "p").nights("1.0", 2, wall=30 * MINUTE).nights("1.0", 10, wall=60 * MINUTE)
        store.build("1.0", wall=90 * MINUTE)
        (row,) = _one(read(str(store.root), "night"))["releases"]
        assert (row["finished"], row["read"], row["duration_us"]) == (13, 10, 60 * MINUTE)
        assert row["longest_us"] == 90 * MINUTE


class TestThePrice:
    def test_it_is_the_time_by_the_cpus_the_build_is_priced_at(self, tmp_path):
        store = Store(tmp_path / "p").nights("1.0", 3, wall=60 * MINUTE)
        store.nights("2.0", 3, wall=60 * MINUTE, cpu_budget=2)
        store.nights("3.0", 2, wall=60 * MINUTE).nights("3.0", 1, wall=60 * MINUTE, cpu_budget=2)
        rows = _one(read(str(store.root), "night"))["releases"]
        assert [row["core_us"] for row in rows] == [240 * MINUTE, 120 * MINUTE, None]
        assert [row["priced_cpus"] and row["priced_cpus"]["source"] for row in rows] == ["detected", "declared", None]


@pytest.mark.parametrize(
    "damage",
    [
        {"build_class": ["night"]},
        {"build_class": {"type": ["night"]}},
        {"build_class": {"type": "night", "variant": ["x"]}},
        {"build_class": {"type": "night", "variant": {"x": ["y"]}}},
        {"host_manifest": "a host"},
        {"release": 27},
        {"wall_clock": [1]},
        {"trace": {"spans": 5}},
        {"trace": {"spans": ["a", {"task_key": "x|BUILD|BUILD|0"}]}},
    ],
)
def test_one_damaged_capture_does_not_take_the_answer(tmp_path, damage):
    store = Store(tmp_path / "p").nights("1.0", 4, noise=0).nights("2.0", 4, dearer(e10=2), noise=0)
    store.build(**{"release": "2.0", "elements": dearer(e10=2), "noise": 0, **damage})
    document = read(str(store.root), "night")
    assert _moved(document["populations"][0]["changes"][0]) == {"e10": "both"}
    assert render(document)


@pytest.mark.parametrize(
    "trace",
    [
        "{",
        '{"spans": 5}',
        json.dumps({"spans": [{"task_key": "a|BUILD|BUILD|0", "dur_us": 1}, {"task_key": "b|BUILD|BUILD|0"}]}),
    ],
)
def test_a_build_that_does_not_say_its_element_times_is_left_out(tmp_path, trace):
    """Else its elements read as not built, and the release as cheaper."""
    store = Store(tmp_path / "p").nights("1.0", 3).nights("2.0", 3, noise=0)
    for _ in range(2):
        run = store.build("2.0", noise=0, queue_summary={"build": {"skipped": 5}})  # and no count of what was built
        (run / "trace.json").write_text(trace)
    document = read(str(store.root), "night")
    after = _one(document)["releases"][1]
    assert (after["finished"], after["read"], after["elements_us"]) == (3, 3, sum(ELEMENTS.values()))
    assert document["left_out"] == {"no_element_times": 2}
    assert "Left out: 2 with no readable element times." in render(document)


def test_a_trace_that_lost_an_element_is_left_out(tmp_path):
    """BuildStream's own count says that more was built."""
    store = Store(tmp_path / "p").nights("1.0", 3).nights("2.0", 3)
    path = store.build("2.0") / "trace.json"
    trace = json.loads(path.read_text())
    path.write_text(json.dumps({"spans": trace["spans"][:-1]}))
    document = read(str(store.root), "night")
    assert document["left_out"] == {"no_element_times": 1}
    assert _one(document)["changes"][0]["moved"] == []


def test_a_context_under_its_old_name_is_priced(tmp_path):
    store = Store(tmp_path / "p").nights("1.0", 3).nights("2.0", 3)
    for context in store.root.glob(".bga/runs/*/run/run-context.json"):
        context.rename(context.with_name("run_context.json"))
    assert [row["priced_cpus"]["count"] for row in _one(read(str(store.root), "night"))["releases"]] == [4, 4]
