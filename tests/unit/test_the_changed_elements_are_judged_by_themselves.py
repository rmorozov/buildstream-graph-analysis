"""UX-3425: what a change did to the elements it reached is said, and gated on, where the build's total drowns it."""

import collections
import functools
import itertools
import json
import math
import pathlib
import random
import sys
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from test_a_cross_host_verdict_reads_against_the_median_ratio import HOST_A, HOST_B
from test_a_gate_does_not_fail_what_only_the_host_did import TRIALS, _comparison, _failed, _read, _wall
from test_a_shift_is_the_machines_where_same_key_elements_prove_it import KEPT
from test_a_verdict_is_beyond_its_control_groups_noise import HALF, NOISY, ONE_WAY, _candidate, _compare, _doc, _pair
from test_a_verdict_is_beyond_its_control_groups_noise import _graph_holds_every_element as _graph_holds_every_element

from bga import cli, compare, shift
from bga.ingest.models import NormalizedTask, TaskKey, TaskKind

MANY = {"kept": 290, "changed": 10}


def _wobble(rng, noise, heavy):
    """One reading's noise; `heavy` is Student's t on 3 degrees, whose far readings are common."""
    unit = rng.gauss(0, 1) / math.sqrt(rng.gammavariate(1.5, 2) / 3) if heavy else rng.gauss(0, 1)
    return max(0.3, 1 + noise * unit)


def _pairs(host=1.0, planted=0.0, kept=30, changed=5, middle=2.7, noise=0.02, heavy=False):
    for seed in range(TRIALS):
        rng = random.Random(seed)
        true = [max(0.3, rng.lognormvariate(middle, 1.0)) * 1e6 for _ in range(kept + changed)]
        same = [i < kept for i in range(kept + changed)]
        before = [_read(us * _wobble(rng, noise, heavy), rng) for us in true]
        grew = [host * _wobble(rng, noise, heavy) * (1 + planted * (not k)) for k in same]
        after = [_read(us * by, rng) for us, by in zip(true, grew)]
        # Dispatch order mixes the two, as a graph does.
        order = rng.sample(range(len(true)), len(true))
        yield [before[i] for i in order], [after[i] for i in order], [same[i] for i in order]


def _longer(before, after, uids, ratio, slower):
    return _wall(after) - _wall([ratio * before[i] if i in uids else took for i, took in enumerate(after)])


def _judged(pairs, alone=True):
    """`alone`: the re-keyed elements are told apart, so they are judged by themselves."""
    for before, after, same in pairs:
        pair = _comparison(before, after, same)
        if alone:
            rows = [
                {"uid": i, "presence": "both", "baseline_us": b, "candidate_us": c, "same_key": k, "new_key": not k}
                for i, (b, c, k) in enumerate(zip(before, after, same))
            ]
            replay = functools.partial(_longer, before, after)
            decided = shift.decide(None, rows, False, None, compare.DEFAULT_BAND_K)
            pair.shift_discount = shift.on_the_wall(decided, rows, replay)
        yield pair


def _named(pairs, moved=("slower", "faster")):
    return sum((pair.shift_discount["rekeyed"] or {}).get("moved") in moved for pair in _judged(pairs))


@pytest.mark.parametrize("host", [0.85, 1.0, 1.15])
@pytest.mark.parametrize("noise", [{}, {"heavy": True}, {"noise": 0.05}, {"noise": 0.05, "heavy": True}])
def test_ten_changed_of_three_hundred_are_named_and_nothing_changed_is_not(noise, host):
    assert _named(_pairs(host, 0.25, **MANY, **noise), ("slower",)) >= 70
    assert _named(_pairs(host, -0.25, **MANY, **noise), ("faster",)) >= 70
    assert _named(_pairs(host, **MANY, **noise)) <= 5


@pytest.mark.parametrize("heavy", [False, True])
@pytest.mark.parametrize(
    "mix",
    [{}, {"kept": 60, "middle": 1.0}, {"kept": 6}, {"kept": 5, "changed": 30}, {"noise": 0.05}],
    ids=["long", "many-short", "six-unchanged", "five-unchanged", "noisy"],
)
def test_nothing_changed_is_named_and_failed_in_at_most_five_of_a_hundred(mix, heavy):
    for host in (1.0, 1.15):
        assert _named(_pairs(host, heavy=heavy, **mix)) <= 5
        assert _failed(_judged(_pairs(host, heavy=heavy, **mix)), None) <= 5


@pytest.mark.parametrize("host", [1.0, 1.15])
def test_the_gate_finds_a_quarter_more_on_five_of_thirty_five_again(host):
    """The total alone found 76 on equal hosts and failed every slower one; the total and its range find a third."""
    pairs = list(_pairs(host, 0.25))
    assert _failed(_judged(pairs, alone=False), None) <= 45
    assert _failed(_judged(pairs), None) >= 60


def test_the_gate_still_asks_that_the_build_took_longer():
    """All ten slower and the total not over the limit: said beside the verdict, and no failure."""
    for pair in _judged(_pairs(1.0, 0.25, **MANY)):
        base, total = pair.baseline_metrics["total_duration_us"], pair.candidate_metrics["total_duration_us"]
        beyond = total / (pair.shift_discount["ratio"] or 1) / base - 1
        assert not compare.regression_gate_failed(pair) or beyond >= 0.01


def _group(kept, changed, k=3.0):
    def rows(pairs):
        return [{"baseline_us": b, "candidate_us": c} for b, c in pairs]

    return shift.rekeyed(rows(kept), rows(changed), k)


def test_the_groups_noise_is_the_unchanged_elements_scatter_carried_to_its_lengths():
    """Two lengths of control; a long changed element by its time, short ones by their root, whichever is wider."""
    kept = [(10_500_000, 10_600_000), (10_500_000, 10_400_000), (40_500_000, 41_000_000), (40_500_000, 40_000_000)]
    kept.append((10_500_000, 10_500_000))
    scatter = 5 / 4 * (2 * 0.1**2 + 2 * 0.5**2)
    sigma = scatter**0.5 / 112.5
    for changed, own in (
        ([(200_500_000, 220_500_000)], 200.5**2 / (3 * 10.5**2 + 2 * 40.5**2)),
        ([(2_500_000, 2_700_000)] * 4, 10 / 112.5),
    ):
        got, before = _group(kept, changed), sum(b for b, _ in changed) / 1e6
        assert got["ratio"] == pytest.approx(sum(c for _, c in changed) / 1e6 / before)
        noise = 3 * 5 / 4 * math.hypot((scatter * own) ** 0.5, sigma * before) / before
        assert got["ratio_high"] - got["ratio"] == pytest.approx(noise)
        assert got["ratio"] - got["ratio_low"] == pytest.approx(noise)
        assert got["beyond_us"] == pytest.approx(sum(c - b for b, c in changed))


def test_a_movement_under_one_percent_is_not_named_however_quiet_the_machine():
    still = [(100_500_000, 100_500_000)] * 9
    assert _group(still, [(100_500_000, 101_300_000)])["moved"] is None
    assert _group(still, [(100_500_000, 101_700_000)])["moved"] == "slower"
    assert _group(still, [(100_500_000, 99_300_000)])["moved"] == "faster"


@pytest.mark.parametrize(
    ("options", "host", "switch"),
    [
        ({"kept": KEPT[:4]}, HOST_A, None),
        ({"kept": list(HALF)}, HOST_A, None),
        ({"kept": KEPT, "settings": ((2, 3), (4, 4))}, HOST_A, None),
        ({"kept": KEPT, "settings": ((2, 3), (4, 4))}, HOST_B, None),
        ({"kept": KEPT}, HOST_A, "--discount-shift=never"),
        ({"kept": KEPT}, HOST_A, "--discount-shift=always"),
    ],
    ids=["four-unchanged", "nothing-rekeyed", "settings", "settings-two-hosts", "never", "always"],
)
def test_no_group_is_judged_where_nothing_measured_the_machine(tmp_path, capsys, options, host, switch):
    pair = _pair(tmp_path, _candidate(NOISY), host=host, **options)
    flags = [switch] if switch else []
    assert _doc(capsys, *pair, *flags)["shift_discount"]["rekeyed"] is None
    assert "with a new cache key" not in _compare(capsys, *pair, *flags)[0]


def test_an_element_whose_key_a_run_does_not_know_is_not_called_changed(tmp_path, capsys):
    pair = _pair(tmp_path, _candidate(ONE_WAY), kept=KEPT)
    path = pathlib.Path(pair[0]) / "graph.json"
    graph = json.loads(path.read_text())
    for element in graph["elements"]:
        if element["uid"] == "e11.bst":
            element["cache_key"] = "????????"
    path.write_text(json.dumps(graph))
    assert _doc(capsys, *pair)["shift_discount"]["rekeyed"]["n"] == 5


#: Unchanged elements whose range the totals below sit inside, so by them alone no direction is claimed.
SETTLED = (1.02, 1.05, 1.03, 1.06, 1.03, 1.05)
#: The fixture runs its elements one at a time, so one builder replays them.
SERIAL = ((1, 1), (4, 4))


@pytest.mark.parametrize("rest, kind, code", [(1.08, "regressed", 4), (1.01, "improved", 0), (1.06, "host_speed", 0)])
def test_the_changed_elements_settle_what_the_total_cannot(tmp_path, capsys, monkeypatch, rest, kind, code):
    pair = _pair(tmp_path, _candidate(SETTLED, rest=rest), kept=KEPT, settings=SERIAL)
    doc = _doc(capsys, *pair)
    block = doc["shift_discount"]
    totals = doc["baseline"]["total_duration_us"], doc["candidate"]["total_duration_us"]
    assert compare._straddles(*totals, block, None), block
    assert doc["verdict_kind"] == kind, block["rekeyed"]
    line = shift.rekeyed_line(block)
    assert line in _compare(capsys, *pair)[0]
    comment = _compare(capsys, *pair, "--fail-on-regression", "--format", "ci-comment", code=code)[0]
    assert f"{line}." in comment and ("| FAIL |" in comment) is (code == 4)
    why = doc["verdict_provenance"]["rule"]["sentence"]
    assert (f"whose ends differ, so the changed elements decide: {line}" in why) is (kind != "host_speed"), why
    paths = {row["path"] for row in doc["verdict_provenance"]["evidence"] if row["resolved"]}
    assert "shift_discount.rekeyed.ratio" in paths
    err = _compare(capsys, *pair, "--fail-on-regression", code=code)[1]
    assert (f"the gate reads what is beyond that; {line}" in err) is (code == 4), err
    monkeypatch.setattr(shift, "rekeyed", lambda *_: None)
    assert _doc(capsys, *pair)["verdict_kind"] == "host_speed"
    _compare(capsys, *pair, "--fail-on-regression")


def test_a_gate_on_the_band_reads_the_changed_elements_too():
    band = {"n": 5, "low_us": 94_000_000, "high_us": 106_000_000}
    for moved, fails in (("slower", True), ("faster", False), (None, False)):
        block = {
            "ratio": 1.1,
            "ratio_high": 1.16,
            "judges_gate": True,
            "basis": "same-key",
            "rekeyed": {"moved": moved, "settles": True, "wall_us": 20_000_000},
        }
        pair = SimpleNamespace(
            baseline_metrics={"total_duration_us": 100_000_000},
            candidate_metrics={"total_duration_us": 122_000_000},
            deltas={"total_duration_us": 22_000_000},
            baseline_band=band,
            verdict_kind="regressed",
            shift_discount=block,
        )
        assert compare.regression_gate_failed(pair, against_band=True) is fails


def test_a_group_settles_only_its_own_way_on_one_host_and_a_total_it_accounts_for():
    """Total 100 s to 121 s at x1.1: 10 s beyond the machine, so 5 s of that machine's 5.5 s are half of it."""

    def settled(moved, wall_us, settles=True, total=121_000_000):
        block = {"ratio": 1.1, "rekeyed": {"moved": moved, "settles": settles, "wall_us": wall_us, "beyond_us": 10**9}}
        kinds = compare.VERDICT_SENTENCES
        return {kind for kind in kinds if compare._rekeyed_settle(kind, block, 100_000_000, total)}

    assert settled("slower", 5_600_000) == {"regressed"}
    assert settled("slower", 5_400_000) == set()
    assert settled("faster", -5_600_000, total=99_000_000) == {"improved"}
    assert settled("faster", -5_400_000, total=99_000_000) == set()
    # Slower elements that made the build shorter, or that no replay read.
    assert settled("slower", -5_600_000) == settled("slower", 0) == settled("slower", None) == set()
    assert settled("slower", 5_600_000, settles=False) == settled(None, 5_600_000, settles=False) == set()


def test_whole_seconds_are_never_read_as_a_change():
    """Ten of 1.4 s beside long ones, read as 1 s or 2 s: named in under 5 of 100, where the scatter alone named 12."""
    named = 0
    for seed in range(TRIALS):
        rng = random.Random(seed)
        kept = [(_read(us, rng), _read(us, rng)) for us in [rng.uniform(100, 200) * 1e6 for _ in range(30)]]
        named += _group(kept, [(_read(1.4e6, rng), _read(1.4e6, rng)) for _ in range(10)])["moved"] is not None
    assert named <= 5
    assert _group([(5_000_000, 5_000_000)] * 5, [(1_000_000, 2_000_000)])["moved"] is None


def test_two_hosts_say_the_line_and_settle_nothing(tmp_path, capsys):
    (tmp_path / "one").mkdir()
    kinds = []
    for where, host in ((tmp_path / "one", HOST_A), (tmp_path, HOST_B)):
        pair = _pair(where, _candidate(SETTLED, rest=1.08), host=host, kept=KEPT, settings=SERIAL)
        doc = _doc(capsys, *pair)
        assert doc["shift_discount"]["rekeyed"]["moved"] == "slower"
        assert "took 4% longer than the unchanged ones predict" in _compare(capsys, *pair)[0]
        kinds.append((doc["verdict_kind"], doc["shift_discount"]["rekeyed"]["settles"]))
    assert kinds == [("regressed", True), ("host_speed", False)]


def test_a_failed_build_is_told_nothing_of_its_elements_speed():
    block = {"rekeyed": {"n": 1, "ratio": 0.5, "ratio_low": 0.5, "ratio_high": 0.5, "beyond_us": -1, "moved": "faster"}}
    said = {
        kind: compare.rekeyed_line(SimpleNamespace(verdict_kind=kind, shift_discount=block))
        for kind in ("not_comparable", "improved")
    }
    assert said["not_comparable"] is None and "50% shorter" in said["improved"]


def test_a_gate_with_no_changed_element_to_name_says_none_of_it():
    band = {"n": 5, "low_us": 94_000_000, "high_us": 106_000_000}
    pair = SimpleNamespace(
        baseline_metrics={"total_duration_us": 100_000_000},
        candidate_metrics={"total_duration_us": 110_000_000},
        baseline_band=band,
        verdict_kind="host_speed",
        shift_discount={
            "ratio": 1.0,
            "ratio_low": 0.95,
            "ratio_high": 1.05,
            "judges_gate": True,
            "basis": "same-key",
            "rekeyed": None,
        },
    )
    assert compare._straddles(100_000_000, 110_000_000, pair.shift_discount, band)
    assert compare.gate_rule_line(pair).endswith("the gate reads what is beyond that")


def test_one_report_says_one_size_of_change_that_would_not_show(tmp_path, capsys):
    text = _compare(capsys, *_pair(tmp_path, _candidate(ONE_WAY), kept=KEPT))[0]
    assert text.count("would not show") == 1 and "would not show in them" in text


@pytest.mark.parametrize(
    ("group", "said"),
    [
        (
            {"n": 10, "ratio": 1.25, "ratio_low": 1.18, "ratio_high": 1.32, "beyond_us": 37_100_000, "moved": "slower"},
            "the 10 timed elements with a new cache key took 25% longer than the unchanged ones predict "
            "(18% to 32% longer with noise), 37.1s in all",
        ),
        (
            {"n": 1, "ratio": 1.04, "ratio_low": 0.95, "ratio_high": 1.13, "beyond_us": 400_000, "moved": None},
            "the one timed element with a new cache key took 4% longer than the unchanged ones predict, inside its noise: "
            "a change under about 9% would not show in it",
        ),
        (
            {"n": 3, "ratio": 1.001, "ratio_low": 1.0, "ratio_high": 1.002, "beyond_us": 0, "moved": None},
            "the 3 timed elements with a new cache key took what the unchanged ones predict, inside their noise: "
            "a change under about 1% would not show in them",
        ),
    ],
)
def test_the_line_says_the_movement_or_how_much_would_not_show(group, said):
    assert shift.rekeyed_line({"rekeyed": group}) == said


def test_the_exit_code_is_the_cli_s(tmp_path, capsys):
    pair = _pair(tmp_path, _candidate(SETTLED, rest=1.08), kept=KEPT, settings=SERIAL)
    assert cli.main(["compare", *pair, "--fail-on-regression"]) == cli.EXIT_CODE_REGRESSION
    capsys.readouterr()


def _with_a_chain(tmp_path, beside, took_us):
    """Sixteen unchanged elements in a chain, 1.5 s to 4.5 s, and `x.bst`, re-keyed and slower, beside it or at its end."""
    chain = [f"c{i}.bst" for i in range(16)]
    base = {uid: 1_500_000 + 1_000_000 * (i % 4) for i, uid in enumerate(chain)} | {"x.bst": 10_500_000}
    noisy = {
        uid: round(us * (1.0, 1.16, 1.02, 1.14)[i // 4]) for i, (uid, us) in enumerate(base.items()) if uid in chain
    }
    pair = _pair(tmp_path, noisy | {"x.bst": took_us}, base=base, kept=chain)
    for run in map(pathlib.Path, pair):
        graph, trace = (json.loads((run / name).read_text()) for name in ("graph.json", "trace.json"))
        order = chain if beside else [*chain, "x.bst"]
        graph["dependencies"] = [
            {"predecessor": a, "successor": b, "dependency_type": "build"} for a, b in zip(order, order[1:])
        ]
        if beside:
            next(s for s in trace["spans"] if s["task_key"].startswith("x.bst"))["ts_us"] = 0
        context = json.loads((run / "run-context.json").read_text())
        context["wall_clock"]["end_us"] = max(s["ts_us"] + s["dur_us"] for s in trace["spans"])
        for name, document in (("graph.json", graph), ("trace.json", trace), ("run-context.json", context)):
            (run / name).write_text(json.dumps(document))
    return pair


@pytest.mark.parametrize("published", [False, True])
@pytest.mark.parametrize(
    ("beside", "took_us", "kind", "code"), [(True, 21_000_000, "host_speed", 0), (False, 15_000_000, "regressed", 4)]
)
def test_a_change_that_did_not_lengthen_the_build_is_named_and_fails_nothing(
    tmp_path, capsys, monkeypatch, beside, took_us, kind, code, published
):
    """`UX-3601`: one slower element beside the chain or in it, in a run read again and in one whose analysis was published."""
    monkeypatch.setattr(
        "test_a_cross_host_verdict_reads_against_the_median_ratio.UIDS", [*(f"c{i}.bst" for i in range(16)), "x.bst"]
    )
    pair = _with_a_chain(tmp_path, beside, took_us)
    if published:
        assert cli.main(["analyze", pair[1], "--format", "json"]) == 0
        (tmp_path / "analyze.json").write_text(capsys.readouterr()[0])
        assert compare._analyze_side(pathlib.Path(pair[1]), None, False)[0].published_document
    doc = _doc(capsys, *pair)
    group = doc["shift_discount"]["rekeyed"]
    totals = doc["baseline"]["total_duration_us"], doc["candidate"]["total_duration_us"]
    assert compare._straddles(*totals, doc["shift_discount"], None), doc["shift_discount"]
    assert group["moved"] == "slower" and group["settles"]
    assert group["wall_us"] == (0 if beside else pytest.approx(group["beyond_us"], abs=1))
    assert doc["verdict_kind"] == kind
    assert (
        "the one timed element with a new cache key took"
        in _compare(capsys, *pair, "--fail-on-regression", code=code)[0]
    )


@pytest.mark.parametrize(
    ("before", "after", "added"),
    [
        ({"FETCH": 40, "BUILD": 50}, {"FETCH": 40, "BUILD": 100}, 50),
        ({"FETCH": 40, "BUILD": 30}, {"FETCH": 40, "BUILD": 60}, 30),
        ({"FETCH": 90, "BUILD": 40}, {"FETCH": 10, "BUILD": 40}, -80),
        ({"BUILD": 50}, {"FETCH": 40, "BUILD": 100}, 50),
    ],
    ids=["the-build", "the-longest-is-another", "the-fetch", "a-task-of-one-run"],
)
def test_only_the_tasks_that_changed_are_timed_again(before, after, added):
    """An element's time is its longest task's, and a share of that is not a share of the others."""

    def run(times):
        tasks, at = [], 0
        for kind, took in times.items():
            key = TaskKey("x.bst", TaskKind(kind), kind)
            needs = [str(tasks[-1].task_key)] if tasks else []
            tasks.append(NormalizedTask(key, at, at, at + took * 1_000_000, needs))
            at += took * 1_000_000
        return SimpleNamespace(recorded=(tasks, {"PROCESS": 4}))

    longer = compare._wall_of(run(before), run(after))
    assert longer({"x.bst"}, 1.0, added > 0) == added * 1_000_000
    assert longer({"y.bst"}, 1.0, added > 0) == 0


def _dispatched(tasks, builders, holds=None):
    """`({key: start}, wall)` of `(key, us, the key it waits for)` in dispatch order: the first ready one takes a free builder.

    `holds` says before when a key does not start, for a reason that no run records."""
    holds = holds or {}
    start, done, running, now, left = {}, {None: 0}, [], 0, list(tasks)
    while left or running:
        for task in list(left):
            if len(running) < builders and max(done.get(task[2], math.inf), holds.get(task[0], 0)) <= now:
                start[task[0]] = now
                running.append((now + task[1], task[0]))
                left.remove(task)
        wake = [holds[t[0]] for t in left if len(running) < builders and holds.get(t[0], 0) > now and t[2] in done]
        now = min([end for end, _ in running] + wake)
        done |= {key: end for end, key in running if end == now}
        running = [one for one in running if one[0] != now]
    return start, max(us for us in done.values())


CHAIN, STILL = [f"c{i}.bst" for i in range(12)], [f"s{i}.bst" for i in range(6)]


def _tasks(side, on_path, times, extra, changed):
    """One run: a chain of twelve, six that stand still beside it, and the changed ones, first and beside it or at its end."""
    tasks, last = [], {}
    order = [*CHAIN, *changed] if on_path else CHAIN
    waits = dict(zip(order[1:], order))
    for uid in [*CHAIN, *STILL, *changed] if on_path else [*changed, *CHAIN, *STILL]:
        steps = {"BUILD": times[side][uid]}
        if uid in changed:
            steps = {"FETCH": 4_000_000, **steps} if extra == "fetch" else steps
            steps = {"PULL": 2_000_000} if side and extra == "pulled" else steps
        for kind, took in steps.items():
            key = f"{uid}|{kind}|{kind}|0"
            tasks.append((key, took, last.get(uid) or last.get(waits.get(uid))))
            last[uid] = key
    return tasks


HELD = {f"{uid}|BUILD|BUILD|0": 30_000_000 + 4_000_000 * i for i, uid in enumerate(STILL)}


@pytest.mark.parametrize("extra", ["plain", "fetch", "pulled", "held"])
@pytest.mark.parametrize("on_path", [True, False])
def test_every_shape_of_change_settles_only_what_it_did_to_the_build(tmp_path, monkeypatch, on_path, extra):
    """`UX-3601`: slower or faster, one or three, one to four builders, noise either way; a schedule made here is the truth."""
    decided, holds = collections.Counter(), HELD if extra == "held" else {}
    factors = (1.25, 0.8) if on_path else (2.0, 0.4)
    for cell in itertools.product(factors, (1, 3), (1, 2, 4), ((1.0, 1.16, 1.02, 1.14), (1.0, 0.86, 0.98, 0.88))):
        by, n, builders, noise = cell
        changed = [f"x{i}.bst" for i in range(n)]
        base = {uid: 1_500_000 + 1_000_000 * (i % 4) for i, uid in enumerate(CHAIN)}
        base |= dict.fromkeys(STILL, 2_500_000) | dict.fromkeys(changed, 6_500_000)
        times = (
            base,
            {
                **base,
                **{uid: round(base[uid] * noise[i % 4]) for i, uid in enumerate(CHAIN)},
                **dict.fromkeys(changed, round(6_500_000 * by)),
            },
        )
        monkeypatch.setattr("test_a_cross_host_verdict_reads_against_the_median_ratio.UIDS", [*CHAIN, *STILL, *changed])
        where = tmp_path / "-".join(map(str, (by, n, builders, noise[1])))
        where.mkdir()
        runs = [_tasks(side, on_path, times, extra, changed) for side in (0, 1)]
        pair = _pair(where, times[1], base=base, kept=[*CHAIN, *STILL], settings=((builders,) * 2, (4, 4)))
        for run, tasks in zip(map(pathlib.Path, pair), runs):
            start, wall = _dispatched(tasks, builders, holds)
            order = [*CHAIN, *changed] if on_path else CHAIN
            for name, change in (
                ("trace.json", {"spans": [_span(key, start[key], took) for key, took, _ in tasks]}),
                (
                    "graph.json",
                    {"dependencies": [{"predecessor": a, "successor": b} for a, b in zip(order, order[1:])]},
                ),
                ("run-context.json", {"wall_clock": {"start_us": 0, "end_us": wall}}),
            ):
                (run / name).write_text(json.dumps(json.loads((run / name).read_text()) | change))
        got = compare.compare_runs(*map(pathlib.Path, pair))
        block, group = got.shift_discount, got.shift_discount["rekeyed"]
        before, after = (_dispatched(tasks, builders, holds)[1] for tasks in runs)
        if group is None or not group["moved"]:
            continue
        starts = [_dispatched(tasks, builders, holds)[0] for tasks in runs]
        if any(start[key] != at for start in starts for key, at in holds.items()):
            continue  # Its hold ended while every builder was busy, which no run shows.
        # The run that is read: the slower one, with the changed tasks at the other's time.
        slow, scale = (1, block["ratio"]) if by > 1 else (0, 1 / block["ratio"])
        took = {key: us for key, us, _ in runs[1 - slow]}
        same = [(k, round(took[k] * scale) if k[0] == "x" and k in took else us, dep) for k, us, dep in runs[slow]]
        added = (before, after)[slow] - _dispatched(same, builders, holds)[1]
        ratio = block["ratio"]
        made, needed = added if slow else -added * ratio, after - ratio * before
        assert group["wall_us"] == pytest.approx(made, abs=5), (cell, made, group)
        decided["read"] += 1
        if not compare._straddles(before, after, block, None):
            continue
        kind = "regressed" if needed > 0 else "improved"
        theirs = made * needed > 0 and 2 * abs(made) >= abs(needed) >= 0.01 * ratio * before
        assert (got.verdict_kind == kind) is theirs, (cell, made, needed, group)
        decided[theirs] += 1
    assert decided["read"] >= 8 and decided[on_path] >= (0 if holds or on_path and extra == "pulled" else 8), decided


def _span(key, start, took):
    return {"task_key": key, "ts_us": start, "dur_us": took, "resources": ["PROCESS"], "primary_resource": "PROCESS"}


def _recorded(*tasks, builders=2):
    """A run of `(uid, start, seconds, what it waits for)`."""
    made = [
        NormalizedTask(
            TaskKey(uid, TaskKind.BUILD, "BUILD"), at, at, at + took, [f"{dep}|BUILD|BUILD|0" for dep in needs]
        )
        for uid, at, took, *needs in tasks
    ]
    return SimpleNamespace(recorded=(made, {"PROCESS": builders}))


S = 1_000_000


def test_a_start_that_the_shortened_task_did_not_hold_stays():
    """What Codex found: 'c' came at 50 s beside a builder that was free from 10 s on, so 'x' did not hold it."""
    before = _recorded(("x", 0, 1 * S), ("b", 0, 10 * S), ("c", 50 * S, 100 * S))
    after = _recorded(("x", 0, 100 * S), ("b", 0, 10 * S), ("c", 50 * S, 100 * S))
    assert compare._wall_of(before, after)({"x"}, 1.0, True) == 0
    assert compare._wall_of(after, before)({"x"}, 1.0, False) == 0
    # 'd' takes the builder that 'x' gives up, but had not come while the other stood free until 50 s.
    c_d = (("c", 50 * S, 100 * S), ("d", 100 * S, 60 * S))
    before, after = (_recorded(("x", 0, took), ("b", 0, 10 * S), *c_d) for took in (1 * S, 100 * S))
    assert compare._wall_of(before, after)({"x"}, 1.0, True) == 0


def test_a_delay_within_the_logs_second_is_kept_and_a_longer_one_is_nobodys():
    before, after = (_recorded(("a", 5 * S, took), ("b", 5 * S + took + S, 20 * S, "a")) for took in (20 * S, 30 * S))
    assert compare._wall_of(before, after)({"a"}, 1.0, True) == 10 * S
    assert compare._wall_of(after, before)({"a"}, 1.0, False) == -10 * S
    before, after = (_recorded(("a", 5 * S, t), ("b", 7 * S + t, 20 * S, "a")) for t in (20 * S, 30 * S))
    assert compare._wall_of(before, after)({"a"}, 1.0, True) == 0


def test_a_start_before_what_the_order_says_it_waited_for_stays():
    before, after = (_recorded(("a", 0, took), ("b", 30 * S, 40 * S, "a")) for took in (20 * S, 50 * S))
    assert compare._wall_of(before, after)({"a"}, 1.0, True) == 0


def test_no_random_schedule_saves_more_than_its_holds_let_it():
    """Holds that ended beside a free builder, one to five tasks shortened; truth is each start in the recorded order."""
    read = moved = 0
    for seed in range(1500):
        rng = random.Random(seed)
        builders, held = rng.randint(1, 5), rng.random() < 0.7
        keys = [f"t{i}.bst|BUILD|BUILD|0" for i in range(rng.randint(4, 24))]
        tasks = [
            (key, 60 * S * rng.randint(1, 10), rng.choice([None, *keys[:i]]) if i else None)
            for i, key in enumerate(keys)
        ]
        # Each off the lengths' grid by its own seconds, so that a hold's end is never a task's.
        holds = {
            key: 60 * S * rng.randint(1, 30) + 2 * S * i
            for i, key in enumerate(keys, 1)
            if held and rng.random() < 0.15
        }
        start, wall = _dispatched(tasks, builders, holds)
        if any(start[key] != at for key, at in holds.items()):
            continue
        cut = {key: round(took * rng.choice([0.02, 0.4, 0.8])) for key, took, _ in rng.sample(tasks, rng.randint(1, 4))}
        ends, done = [0] * builders, {None: 0}
        for key, took, dep in sorted(tasks, key=lambda t: (start[t[0]], start[t[0]] + t[1])):
            done[key] = max(min(ends), done[dep], holds.get(key, 0)) + cut.get(key, took)
            ends[ends.index(min(ends))] = done[key]
        run = _recorded(
            *((key.split("|")[0], start[key], took, *([dep.split("|")[0]] if dep else [])) for key, took, dep in tasks),
            builders=builders,
        )
        saved = compare._shortened(run.recorded, cut)
        assert 0 <= saved <= wall - max(done.values()), (seed, saved)
        assert saved == wall - max(done.values()) or holds, (seed, saved)
        read, moved = read + 1, moved + (saved > 0 and bool(holds))
    assert read > 700 and moved > 50, (read, moved)


def test_a_builder_that_all_waited_for_is_what_they_wait_for_again():
    before, after = _recorded(("x", 0, 5), ("a", 5, 9), builders=1), _recorded(("x", 0, 8), ("a", 8, 9), builders=1)
    assert compare._wall_of(before, after)({"x"}, 1.0, True) == 3
    assert compare._wall_of(before, after)({"x"}, 1.2, True) == 2
    assert compare._wall_of(after, before)({"x"}, 1.0, False) == -3
    # The time before the first task is the start of the session, not a builder that stood free.
    before, after = (_recorded(("x", 9 * S, t), ("a", 9 * S + t, S), builders=1) for t in (5 * S, 8 * S))
    assert compare._wall_of(before, after)({"x"}, 1.0, True) == 3 * S


def test_no_schedule_says_nothing():
    assert compare._wall_of(SimpleNamespace(), _recorded(("x", 0, 5))) is None
    assert compare._wall_of(_recorded(("x", 0, 5)), SimpleNamespace(recorded=None)) is None
