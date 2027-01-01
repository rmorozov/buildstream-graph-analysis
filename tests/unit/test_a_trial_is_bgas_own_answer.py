"""`UX-4664`: less of one kind of work is bga's answer: `bga whatif --left KIND=SHARE`, served as it is printed.

The toy build of `UX-1357` at three builders, with two programs in `h1.bst` and one in `app.bst`. The run is replayed in the
order it started its elements, so with nothing changed the replay is the run.
"""

import json
import urllib.request

import pytest

from bga import recipes, work_kinds
from tests.unit.test_an_edge_what_if_prunes_the_closure_it_alone_pulled import DOC_EDGE, S, _whatif, _write_run
from tools import bga_view as view

PROGRAMS = {
    "h1.bst": {"lto1": 30, "cc1plus": 10},
    "h2.bst": {"cc1": 30, "python3": 10},
    "app.bst": {"clang-20": 4},
    "rt.bst": {"ld.bfd": 25, "cc1": 15},
}


def write_programs(run, programs=PROGRAMS):
    cost = {
        uid: {"binaries": [{"binary": name, "cpu_us": cpu * S} for name, cpu in spent.items()]}
        for uid, spent in programs.items()
    }
    (run.parent / "plane2.json").write_text(json.dumps({"binary_cost": cost}))


@pytest.fixture
def run(tmp_path):
    run = _write_run(tmp_path)
    write_programs(run)
    return run


def _left(run, *args):
    return json.loads(_whatif(run, *args, "--format", "json"))["left"]


def test_an_element_shrinks_with_the_cpu_it_no_longer_spends(run):
    projected = _left(run, "--element", "h1.bst", "--left", "lto=0")["projected"]
    assert projected["elements"] == [{"element": "h1.bst", "duration_us": 10 * S, "after_us": 2.5 * S}]
    # rt.bst holds app.bst until second 40, so the shorter chain moves nothing in the build.
    assert (projected["baseline_makespan_us"], projected["makespan_after_us"], projected["saving_us"]) == (
        41 * S,
    ) * 2 + (0,)
    both = _left(run, "--element", "h1.bst", "--element", "rt.bst", "--left", "lto=0", "--left", "link=0")["projected"]
    assert both["makespan_after_us"] == int(26.5 * S) and both["saving_us"] == int(14.5 * S)


def test_with_no_element_every_one_that_was_read_is_asked(run):
    left = _left(run, "--left", "compile=0.5")
    assert left["every_element"] and left["kinds"] == {"compile": 0.5}
    after = {row["element"]: row["after_us"] for row in left["projected"]["elements"]}
    assert after == {"h1.bst": 8.75 * S, "h2.bst": 6.25 * S, "app.bst": 0.5 * S, "rt.bst": 32.5 * S}
    assert left["projected"]["not_read"] == 4


def test_with_all_the_work_left_the_replay_is_the_run(run):
    projected = _left(run, "--element", "app.bst", "--left", "rest=1")["projected"]
    assert projected["elements"] == [] and projected["saving_us"] == 0
    assert projected["baseline_makespan_us"] == projected["makespan_after_us"] == 41 * S


def test_ready_builds_start_in_the_order_the_run_started_them(tmp_path):
    """Two builders, 3 + 3 beside 2 + 2 + 2: the run ends at 6 s, and with the longest ready one first it would end at 7."""
    lengths = {"a.bst": 3, "b.bst": 3, "c.bst": 2, "d.bst": 2, "e.bst": 2}
    run = _write_run(
        tmp_path, lengths, [], tuple(lengths), {"a.bst": 0, "c.bst": 0, "d.bst": 2, "b.bst": 3, "e.bst": 4}
    )
    context = json.loads((run / "run-context.json").read_text())
    context["resource_capacities"]["PROCESS"] = 2
    context["wall_clock"]["end_us"] = 6 * S
    (run / "run-context.json").write_text(json.dumps(context))
    write_programs(run, {"a.bst": {"cc1": 1}})
    assert _left(run, "--element", "a.bst", "--left", "rest=1")["projected"]["baseline_makespan_us"] == 6 * S


def test_a_need_taken_away_with_it_is_one_change(run):
    projected = _left(run, "--element", "app.bst", "--left", "compile=0", "--drop-edge", *DOC_EDGE)["projected"]
    assert projected["pruned"] == ["doc.bst", "h1.bst", "h2.bst", "h3.bst", "rt.bst"]
    assert projected["makespan_after_us"] == 4 * S  # base and lib; app.bst is instant
    assert projected["kept_elements_us"] == 40 * S  # a runtime edge: everything is still built (`UX-3422`)
    text = _whatif(run, "--element", "app.bst", "--left", "compile=0", "--drop-edge", *DOC_EDGE)
    assert text.index("as runtime edges") < text.index("Deleted outright")


@pytest.mark.parametrize(("kind", "kept"), [("build", 60 * S), ("runtime", None)])
def test_a_need_kept_at_runtime_still_gates_whoever_builds_on_its_needer(tmp_path, kind, kept):
    """c.bst builds on b.bst: with a.bst needed by b.bst at runtime alone, c.bst still waits its 40 s."""
    lengths = {"a.bst": 40, "b.bst": 1, "c.bst": 20}
    edges = [("a.bst", "b.bst", kind), ("b.bst", "c.bst", "build")]
    run = _write_run(tmp_path, lengths, edges, ("c.bst",), {"a.bst": 0, "b.bst": 40, "c.bst": 41})
    write_programs(run, {"b.bst": {"cc1": 1}})
    ask = ("--element", "b.bst", "--drop-edge", "a.bst", "b.bst")
    projected = _left(run, *ask, "--left", "rest=1")["projected"]
    assert projected["pruned"] == ["a.bst"] and projected["kept_elements_us"] == kept
    alone = json.loads(_whatif(run, *ask[2:], "--format", "json"))
    assert alone["edges"]["projected"].get("kept_elements_us") == kept, "the trial and `--drop-edge` alone disagree"


def test_an_element_nobody_read_is_refused_and_not_guessed(run):
    left = _left(run, "--element", "h3.bst", "--left", "lto=0")
    assert left["projected"] is None
    assert [one["elements"] for one in left["refusals"]] == [["h3.bst"]]


def _report(run, **more):
    at = run.parent / "plane2.json"
    at.write_text(json.dumps({**json.loads(at.read_text()), **more}))


def test_cpu_no_program_reported_always_stays(run):
    """The kernel charged h1.bst 60 s and its programs said 40: without link-time optimization half of it stays, not a quarter."""
    _report(run, cpu_time={"per_element": {"h1.bst": {"kernel_cpu_us": 60 * S}, "h2.bst": {"kernel_cpu_us": 90 * S}}})
    ask = ("--element", "h1.bst", "--left", "lto=0")
    assert _left(run, *ask)["projected"]["elements"] == [
        {"element": "h1.bst", "duration_us": 10 * S, "after_us": 5 * S}
    ]
    read = recipes.read(str(run))["recipes"]
    assert (
        read["h1.bst"]["work"] == {"lto": [30 * S, 0.5], "compile": [10 * S, 0.1667]}
        and read["h1.bst"]["unseen"] == 0.3333
    )
    # Over half of h2.bst was not seen, so nothing is said of it.
    left = _left(run, "--element", "h2.bst", "--left", "compile=0")
    assert left["projected"] is None and "did not see" in left["refusals"][0]["sentence"]
    assert read["h2.bst"]["work"] is None and _left(run, "--left", "compile=0")["projected"]["not_read"] == 5


def test_a_capture_that_cannot_tell_its_elements_apart_answers_nothing(run):
    _report(run, element_attribution={"reliable": False})
    for ask in (("--element", "h1.bst", "--left", "lto=0"), ("--left", "lto=0")):
        left = _left(run, *ask)
        assert left["projected"] is None and "which element a program ran for" in left["refusals"][0]["sentence"]
    assert not any(one["work"] for one in recipes.read(str(run))["recipes"].values())


@pytest.mark.parametrize("asked", ["lto", "lto=2", "nonsense=0.5", "lto=nan"])
def test_a_kind_or_a_share_that_is_none_is_refused(asked):
    with pytest.raises(work_kinds.argparse.ArgumentTypeError):
        work_kinds.asked(asked)


@pytest.mark.parametrize(
    ("program", "kind"),
    [("clang-20", "compile"), ("x86_64-unknown-linux-gnu-gcc", "compile"), ("ld.bfd", "link"), ("bash", "rest")],
)
def test_a_program_is_one_kind_of_work(program, kind):
    assert work_kinds.kind_of(program) == kind


@pytest.mark.parametrize(
    ("query", "args"),
    [
        ("elements=h1.bst&left=lto%3D0", ("--element", "h1.bst", "--left", "lto=0")),
        ("elements=&left=lto%3D0&left=compile%3D0.5", ("--left", "lto=0", "--left", "compile=0.5")),
        (
            "elements=app.bst&left=rest%3D1&drop_edge=doc.bst&drop_edge=app.bst",
            ("--element", "app.bst", "--left", "rest=1", "--drop-edge", *DOC_EDGE),
        ),
    ],
)
def test_the_served_answer_is_the_cli_answer(run, query, args):
    import threading

    httpd, url = view.serve(str(run), port=0, documents={})
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    try:
        served = json.loads(urllib.request.urlopen(f"{url.rstrip('/')}/whatif.json?{query}").read())
    finally:
        httpd.shutdown()
    assert json.dumps(served, indent=2) == _whatif(run, *args, "--format", "json").strip()


def test_a_trial_after_the_run_is_written_again_is_a_new_one(run):
    ask = lambda: view.whatif_answer(str(run), ["app.bst"], [], ["rest=1"])["left"]["projected"]["baseline_makespan_us"]
    assert ask() == 41 * S
    trace = json.loads((run / "trace.json").read_text())
    for span in trace["spans"]:
        span["dur_us"] += S * (span["task_key"].startswith("app.bst"))
    (run / "trace.json").write_text(json.dumps(trace))
    assert ask() == 42 * S


def test_a_recipe_says_what_ran_beside_it_and_where_its_cpu_went(run):
    read = recipes.read(str(run))
    assert next(iter(read["recipes"])) == "rt.bst" and read["span_us"] == 41 * S
    one = read["recipes"]["h1.bst"]
    assert one["work"] == {"lto": [30 * S, 0.75], "compile": [10 * S, 0.25]}
    assert one["beside"] == {"count": 3, "longest": ["rt.bst", "base.bst", "lib.bst"]}
    # The three that took 20 s of CPU or more; app.bst says nothing of what is usual.
    assert read["usual"]["compile"] == 0.375 and one["more_than_usual"] == "lto"
    assert read["recipes"]["h3.bst"]["work"] is None and read["recipes"]["h3.bst"]["more_than_usual"] is None


def test_a_saved_report_carries_the_longest_and_none_where_nothing_was_read(run, monkeypatch):
    monkeypatch.setattr(recipes, "SAVED", 3)
    held = recipes.saved(recipes.read(str(run)))
    assert list(held["recipes"]) == ["rt.bst", "h1.bst", "h2.bst"] and held["built"] == 8
    assert all(set(one["beside"]["longest"]) <= set(held["recipes"]) for one in held["recipes"].values())
    write_programs(run, {})
    assert recipes.saved(recipes.read(str(run))) is None
