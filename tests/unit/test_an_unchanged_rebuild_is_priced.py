"""`UX-1807`: which rebuilds came out identical under a new key, and the build time above them.

The first class reads three real builds (`tests/fixtures/cutoff_pair`);
the second gives each input class its own small graph.
"""

import json
import pathlib
import random
import shutil

import jsonschema
import pytest

from bga import artifact_weight, schemas
from bga.cli import main
from bga.cutoff import project, render
from bga.graph.edg import compute_rebuild_reach, compute_rebuild_triggers
from bga.ingest.models import DependencyEdge, Element, Graph

#: The header `bst` prints, enough for an extraction.
LOG = f"    Targets:       all.bst\n\nPipeline\n      cached {'0' * 64} all.bst \n{'=' * 79}\n"
PAIR = pathlib.Path(__file__).resolve().parents[1] / "fixtures" / "cutoff_pair"
S = 1_000_000


def _run(capsys, *argv):
    code = main(["cutoff", *map(str, argv)])
    return code, capsys.readouterr().out


def _json(capsys, before, after):
    code, out = _run(capsys, before, after, "--format", "json")
    assert code == 0
    document = json.loads(out)
    jsonschema.validate(document, schemas.schema(schemas.CUTOFF))
    return document


def _rows(document):
    return {row["element"]: row for row in document["cutoff"]["elements"]}


class TestThreeRealBuilds:
    def test_a_comment_reads_identical_and_its_consumers_are_priced(self, capsys):
        document = _json(capsys, PAIR / "before", PAIR / "comment")
        rows = _rows(document)
        assert rows["base.bst"]["verdict"] == "identical"
        assert (rows["base.bst"]["cause"], rows["base.bst"]["skipped"]) == ("own", False)
        consumers = rows["user.bst"]["build_us"] + rows["unrelated.bst"]["build_us"]
        assert rows["base.bst"]["saved_us"] == document["cutoff"]["saved_us"] == consumers > S
        assert {uid for uid, row in rows.items() if row["skipped"]} == set(rows) - {"base.bst"}
        assert "toolchain.bst" not in rows, "its key did not move"

    def test_a_code_change_reads_different_and_the_next_level_still_stops(self, capsys):
        rows = _rows(_json(capsys, PAIR / "before", PAIR / "code"))
        assert rows["base.bst"]["verdict"] == "different"
        assert rows["base.bst"]["saved_us"] is None and rows["base.bst"]["above_us"] > S
        assert not rows["user.bst"]["skipped"], "it stages the library that changed"
        assert rows["bundle.bst"]["skipped"], "it stages only user.bst, which came out the same"

    def test_the_refs_of_the_two_builds_differ_where_the_files_do_not(self):
        """What a comparison of the proto rather than the files tree would read as a change."""
        keys = [
            next(
                e["cache_key"]
                for e in json.loads((PAIR / b / "graph.json").read_text())["elements"]
                if e["uid"] == "base.bst"
            )
            for b in ("before", "comment")
        ]
        refs = [artifact_weight.find_ref(str(PAIR / "cache"), None, "base.bst", key) for key in keys]
        protos = [pathlib.Path(ref).read_bytes() for ref in refs]
        outputs = [artifact_weight.read_output(ref) for ref in refs]
        assert protos[0] != protos[1]
        assert outputs[0]["files"] == outputs[1]["files"] and outputs[0]["weak_key"] != outputs[1]["weak_key"]

    def test_a_capture_without_the_block_reads_the_cache_it_names(self, capsys, tmp_path):
        recorded = _json(capsys, PAIR / "before", PAIR / "comment")
        for build in ("before", "comment"):
            shutil.copytree(PAIR / build, tmp_path / build)
            path = tmp_path / build / "run-context.json"
            context = json.loads(path.read_text())
            del context["artifact_outputs"]
            context["cache_capacity"]["cachedir"] = str(PAIR / "cache")
            path.write_text(json.dumps(context))
        live = _json(capsys, tmp_path / "before", tmp_path / "comment")
        assert [run["artifacts_from"] for run in live["runs"]] == ["cache", "cache"]
        assert live["cutoff"] == recorded["cutoff"]

    def test_the_text_leads_with_the_answer(self, capsys):
        code, out = _run(capsys, PAIR / "before", PAIR / "comment")
        assert code == 0 and "Skipped: 4 of 5 re-keyed elements" in out
        assert "saved above  base.bst" in out

    def test_a_failed_build_is_not_a_duration_to_save(self, capsys, tmp_path):
        shutil.copytree(PAIR / "comment", tmp_path / "run")
        path = tmp_path / "run" / "trace.json"
        trace = json.loads(path.read_text())
        built = [s for s in trace["spans"] if s["task_key"].startswith("user.bst|") and "|BUILD|" in s["task_key"]]
        assert built
        for span in built:
            span["status"] = "FAILURE"
        path.write_text(json.dumps(trace))
        assert _rows(_json(capsys, PAIR / "before", tmp_path / "run"))["user.bst"]["build_us"] is None

    @pytest.mark.parametrize(
        "damage",
        [
            lambda c: c["artifact_outputs"]["elements"].update({"base.bst": None}),
            lambda c: c["artifact_outputs"]["elements"].update({"base.bst": {}}),
            lambda c: c["artifact_outputs"]["elements"]["base.bst"].pop("files"),
        ],
    )
    def test_a_damaged_row_is_unknown_and_not_a_traceback(self, damage, capsys, tmp_path):
        shutil.copytree(PAIR / "comment", tmp_path / "run")
        path = tmp_path / "run" / "run-context.json"
        context = json.loads(path.read_text())
        damage(context)
        path.write_text(json.dumps(context))
        document = _json(capsys, PAIR / "before", tmp_path / "run")
        assert _rows(document)["base.bst"]["unknown_reason"] == "candidate_incomplete"

    def test_an_unwritable_output_is_an_error_and_not_a_traceback(self, capsys, tmp_path):
        assert _run(capsys, PAIR / "before", PAIR / "comment", "-o", tmp_path / "no" / "x")[0] == 2

    def test_the_same_run_twice_is_a_mistake_and_a_missing_one_an_error(self, capsys, tmp_path):
        code, out = _run(capsys, PAIR / "before", PAIR / "before")
        assert code == 2 and "named twice" in out
        assert _run(capsys, PAIR / "before", tmp_path)[0] == 2


def _view(name, keys, outputs, edges, build_us=None):
    graph = Graph(
        elements=[Element(uid=uid, cache_key=key) for uid, key in keys.items()],
        dependencies=[DependencyEdge(a, b, kind, both) for a, b, kind, both in edges],
    )
    return {
        "run": name,
        "graph": graph,
        "keys": keys,
        "outputs": outputs,
        "outputs_from": "capture",
        "build_us": build_us or {},
    }


def _out(files="f", weak="w", public="p", source="ref"):
    return {"source": source, "weak_key": weak, "files": files, "public_data": public}


BUILD, BOTH, WIDE = ("build", False), ("build", True), ("build", None)


def _said(edges, before, after, **kind):
    """The text for `_price`'s document."""
    said = []
    _price(edges, before, after, said=said, **kind)
    return "\n".join(said)


def _price(edges, before, after, unmoved=(), unbuilt=(), said=None):
    """`before`/`after`: `{uid: output}`. Every element is re-keyed unless `unmoved`, and takes one second."""
    old = {uid: f"{uid}1" for uid in before}
    new = {uid: old[uid] if uid in unmoved else f"{uid}2" for uid in after}
    edges = [(a, b, *kind) for a, b, kind in edges]
    build_us = {uid: S for uid in after if uid not in unmoved and uid not in unbuilt}
    document = project(_view("a", old, before, edges), _view("b", new, after, edges, build_us))
    jsonschema.validate(document, schemas.schema(schemas.CUTOFF))
    text = render(document)
    if said is not None:
        said += text
    return document["cutoff"], _rows(document)


CHAIN = [("lib", "app", BUILD), ("app", "image", BUILD)]


class TestEachInputClass:
    def test_only_the_public_data_moved_is_a_change(self):
        """Its integration commands and split rules are what a consumer reads beside the files."""
        before = {"lib": _out(), "app": _out(), "image": _out()}
        priced, rows = _price(CHAIN, before, {**before, "lib": _out(weak="x", public="q")})
        assert rows["lib"]["verdict"] == "public_data_differs"
        assert not rows["app"]["skipped"] and rows["image"]["skipped"]
        assert priced["saved_us"] == S

    @pytest.mark.parametrize("source", ["ref_absent", "failed", "workspaced", "incomplete"])
    def test_an_unread_output_is_a_change_and_is_named(self, source):
        before = {"lib": _out(), "app": _out(), "image": _out()}
        priced, rows = _price(CHAIN, before, {**before, "lib": {"source": source, "weak_key": "x"}})
        assert (rows["lib"]["verdict"], rows["lib"]["unknown_reason"]) == ("unknown", f"candidate_{source}")
        assert not rows["app"]["skipped"]
        assert priced["unknown"] == 1

    def test_a_baseline_with_no_artifact_leaves_nothing_to_keep(self):
        before = {"lib": _out(), "app": {"source": "failed", "weak_key": "w"}, "image": _out()}
        _, rows = _price(CHAIN, before, {"lib": _out(weak="x"), "app": _out(), "image": _out()})
        assert rows["lib"]["verdict"] == "identical"
        assert not rows["app"]["skipped"] and not rows["image"]["skipped"]

    def test_a_new_element_is_unknown_and_never_saved(self):
        before = {"lib": _out(), "app": _out()}
        _, rows = _price(CHAIN, before, {**before, "lib": _out(weak="x"), "image": _out()})
        assert (rows["image"]["unknown_reason"], rows["image"]["cause"]) == ("new_element", "unknown")
        assert not rows["image"]["skipped"]
        assert rows["app"]["skipped"]

    def test_a_consumer_edited_too_rebuilds_whatever_its_dependency_did(self):
        before = {"lib": _out(), "app": _out(), "image": _out()}
        priced, rows = _price(CHAIN, before, {"lib": _out(weak="x"), "app": _out(weak="y"), "image": _out()})
        assert not rows["app"]["skipped"] and rows["image"]["skipped"]
        assert rows["app"]["cause"] == "own_or_dependency"
        assert priced["saved_us"] == S

    def test_a_runtime_dependency_is_staged_with_the_one_that_needs_it(self):
        """image build-depends on app only, and app's runtime closure is in its sandbox."""
        before = {"lib": _out(), "app": _out(), "image": _out()}
        after = {**before, "lib": _out(files="g", weak="x")}
        _, through = _price([("lib", "app", BOTH), ("app", "image", BUILD)], before, after)
        assert not through["image"]["skipped"]
        _, stops = _price(CHAIN, before, after)
        assert stops["image"]["skipped"]
        priced, wide = _price([("lib", "app", WIDE), ("app", "image", WIDE)], before, after)
        assert not wide["image"]["skipped"] and priced["build_scopes"] == "widened"

    def test_an_unread_weak_key_leaves_the_consumers_cause_open(self):
        before = {"lib": _out(), "app": _out()}
        _, rows = _price(CHAIN[:1], before, {"lib": {"source": "ref_absent"}, "app": _out(weak="y")})
        assert rows["app"]["cause"] == "own_or_dependency"

    def test_an_output_that_moved_under_one_key_is_a_change(self):
        """Evicted and rebuilt, or two caches: whatever stages it saw something else."""
        edges = [("lib", "app", BUILD), ("tool", "app", BUILD)]
        before = {"lib": _out(), "tool": _out(), "app": _out()}
        after = {"lib": _out(weak="x"), "tool": _out(files="g"), "app": _out(files="h")}
        priced, rows = _price(edges, before, after, unmoved=("tool",))
        assert priced["same_key_different"] == ["tool"] and "tool" not in rows
        assert not rows["app"]["skipped"] and not rows["app"]["irreproducible"]
        assert priced["saved_us"] == 0

    @pytest.mark.parametrize("side", ["before", "after"])
    def test_an_unread_output_under_one_key_is_a_change(self, side):
        """The key says it was not re-keyed, not that both builds staged the same bytes."""
        edges = [("lib", "app", BUILD), ("tool", "app", BUILD), ("app", "image", BUILD)]
        before = {"lib": _out(), "tool": _out(), "app": _out(), "image": _out()}
        after = {**before, "lib": _out(weak="x"), "app": _out(files="h")}
        {"before": before, "after": after}[side]["tool"] = {"source": "ref_absent"}
        priced, rows = _price(edges, before, after, unmoved=("tool",))
        assert priced["same_key_unread"] == ["tool"] and priced["same_key_different"] == []
        assert "tool" not in rows and priced["unknown"] == 0
        assert not rows["app"]["skipped"] and not rows["app"]["irreproducible"]
        assert priced["saved_us"] == 0

    def test_two_changes_under_one_consumer_count_it_once(self):
        edges = [("a", "app", BUILD), ("b", "app", BUILD)]
        before = {"a": _out(), "b": _out(), "app": _out()}
        priced, rows = _price(edges, before, {"a": _out(weak="x"), "b": _out(weak="x"), "app": _out()})
        assert rows["a"]["saved_us"] == rows["b"]["saved_us"] == priced["saved_us"] == S
        _, one = _price(edges, before, {"a": _out(weak="x"), "b": _out(files="g", weak="x"), "app": _out()})
        assert one["a"]["saved_us"] == 0 and one["b"]["above_us"] == S

    def test_the_same_inputs_and_another_output_is_not_reproducible(self):
        before = {"lib": _out(), "app": _out(), "image": _out()}
        priced, rows = _price(CHAIN, before, {"lib": _out(weak="x"), "app": _out(files="g"), "image": _out(files="h")})
        assert rows["app"]["irreproducible"] and rows["app"]["skipped"]
        assert not rows["image"]["irreproducible"], "its input did read different"
        assert rows["image"]["skipped"], "a cutoff keeps app's old output, so image sees no change"
        assert not rows["lib"]["irreproducible"]
        assert priced["irreproducible"] == 1

    def test_a_skipped_element_that_was_pulled_saves_no_build_time(self):
        before = {"lib": _out(), "app": _out(), "image": _out()}
        priced, rows = _price(CHAIN, before, {**before, "lib": _out(weak="x")}, unbuilt=("app",))
        assert rows["app"]["skipped"] and rows["app"]["build_us"] is None
        assert (priced["skipped"], priced["skipped_not_built"], priced["saved_us"]) == (2, 1, S)

    def test_nothing_re_keyed_is_said(self):
        before = {"lib": _out(), "app": _out()}
        priced, _ = _price(CHAIN[:1], before, before, unmoved=("lib", "app"))
        assert priced["rekeyed"] == 0


class TestTheTextSaysWhatTheFiguresLeaveOut:
    BEFORE = {"lib": _out(), "app": _out(), "image": _out()}

    @pytest.mark.parametrize(
        ("edges", "after", "kind", "sentence"),
        [
            (CHAIN, {"lib": _out(weak="x")}, {"unbuilt": ("app",)}, "1 of the skipped have no build in the candidate"),
            ([("lib", "app", WIDE)], {"lib": _out(weak="x")}, {}, "predates the runtime half"),
            (CHAIN, {"lib": {"source": "failed"}}, {}, "Unknown, candidate failed (1): lib"),
            (CHAIN, {"lib": _out(weak="x"), "app": _out(files="g")}, {}, "Not reproducible"),
            (CHAIN, {"lib": _out(files="g")}, {"unmoved": ("lib",)}, "Same key, different output"),
            (CHAIN, {"lib": {"source": "failed"}}, {"unmoved": ("lib",)}, "Same key, unread output"),
        ],
    )
    def test_each_line_is_printed_for_its_case(self, edges, after, kind, sentence):
        assert sentence in _said(edges, self.BEFORE, {**self.BEFORE, **after}, **kind)
        assert sentence not in _said(CHAIN, self.BEFORE, {**self.BEFORE, "lib": _out(weak="x")})


def test_a_key_bst_could_not_resolve_is_not_an_unmoved_one():
    """`bst show` prints question marks; two builds share them and nothing else."""
    from types import SimpleNamespace as Run

    from bga.cutoff import run_view

    graph = Graph(elements=[Element(uid="lib", cache_key="?" * 8), Element(uid="app", cache_key="k")], dependencies=[])
    context = Run(artifact_outputs={"elements": {"lib": _out(), "app": _out()}})
    view = run_view(Run(run_context=context, graph=graph, normalized_tasks=[]))
    rows = _rows(project({**view, "run": "a"}, {**view, "run": "b"}))
    assert set(rows) == {"lib"} and rows["lib"]["unknown_reason"] == "unresolved_key"


@pytest.mark.parametrize(
    ("change", "check"),
    [
        (lambda a, b: b.update(run="a"), "same_run"),
        (lambda a, b: b.update(keys=dict.fromkeys(b["keys"])), "no_cache_keys"),
        (lambda a, b: b.update(keys={"other": "k"}), "no_shared_elements"),
        (lambda a, b: a.update(outputs={}), "no_artifacts"),
    ],
)
def test_a_pair_that_cannot_be_priced_is_refused_by_name(change, check):
    before = {"lib": _out(), "app": _out()}
    a, b = (_view(name, {"lib": name, "app": name}, before, []) for name in "ab")
    change(a, b)
    document = project(a, b)
    assert [r["check"] for r in document["refusals"]] == [check] and document["cutoff"] is None
    jsonschema.validate(document, schemas.schema(schemas.CUTOFF))


def test_the_reach_is_the_trigger_rule_read_the_other_way():
    """Over seeded random graphs, and the build scope against a walk by its definition."""
    rng = random.Random(1807)
    for _ in range(40):
        uids = [f"e{i}" for i in range(12)]
        kinds = [("build", True), ("build", False), ("runtime", None)]
        edges = [
            DependencyEdge(a, b, *rng.choice(kinds))
            for i, b in enumerate(uids)
            for a in uids[:i]
            if rng.random() < 0.25
        ]
        graph = Graph(elements=[Element(uid=uid) for uid in uids], dependencies=edges)
        triggers, reach = compute_rebuild_triggers(graph), compute_rebuild_reach(graph)
        stages = compute_rebuild_reach(graph, scope_only=True)
        for a in uids:
            assert reach[a] == {b for b in uids if a in triggers[b]}
        for b in uids:
            scope, todo = set(), [e.predecessor for e in edges if e.successor == b and e.dependency_type == "build"]
            while todo:
                uid = todo.pop()
                if uid not in scope:
                    scope.add(uid)
                    todo += [
                        e.predecessor
                        for e in edges
                        if e.successor == uid and (e.dependency_type == "runtime" or e.also_runtime)
                    ]
            assert {a for a in uids if b in stages[a]} == scope


@pytest.mark.parametrize(
    ("fields", "source"),
    [
        (b"\x10\x01", "ref"),
        (b"", "failed"),
        (b"\x10\x01\x38\x01", "workspaced"),
        (None, "incomplete"),
        (b"\x10\x01\x40\x05", "incomplete"),
    ],
)
def test_a_ref_says_when_its_output_cannot_be_compared(fields, source, tmp_path):
    """`build_success` is field 2 and absent when false; `was_workspaced` is field 7."""
    digest = b"\x0a\x40" + b"a" * 64
    outputs = b"\x42\x42" + digest + b"\x52\x42" + digest
    whole = fields is None or fields.endswith(b"\x40\x05")  # field 8 as a number, which no writer emits
    (tmp_path / "ref").write_bytes((fields or b"\x10\x01") if whole else fields + outputs)
    assert artifact_weight.read_output(str(tmp_path / "ref"))["source"] == source


def _ref(tmp_path, data):
    (tmp_path / "ref").write_bytes(data)
    return str(tmp_path / "ref")


@pytest.mark.parametrize(
    "tail",
    [
        b"\x42\x01\x0a",
        b"\x42\x02\x0a\x40",
        b"\x42\x42\x0a\x40" + b"a" * 9,
        b"\x42\x05\x0a\x03\xff\xfe\xfd",
        b"\x42\x01\x0b",
    ],
)
def test_a_damaged_digest_is_incomplete_and_not_a_traceback(tail, tmp_path):
    path = _ref(tmp_path, b"\x10\x01" + tail)
    assert artifact_weight.read_output(path) == {"source": "incomplete"}
    assert artifact_weight.read_ref(path) == {}


def test_no_cut_of_a_real_ref_reads_as_an_output(tmp_path):
    whole = next(p for p in (PAIR / "cache" / "artifacts" / "refs").rglob("*") if p.is_file()).read_bytes()
    said = artifact_weight.read_output(_ref(tmp_path, whole))
    assert said["source"] == "ref"
    for cut in range(len(whole)):
        row = artifact_weight.read_output(_ref(tmp_path, whole[:cut]))
        assert row["source"] != "ref" or row == said, cut
        artifact_weight.read_ref(str(tmp_path / "ref"))


def test_one_damaged_ref_costs_the_capture_one_row(tmp_path):
    """Codex on #452: the raise was suppressed with every healthy row beside it."""
    from tools._run_context_common import add_artifact_outputs

    shutil.copytree(PAIR / "cache", tmp_path / "cache")
    graph = json.loads((PAIR / "comment" / "graph.json").read_text())
    context = {"cache_capacity": {"cachedir": str(tmp_path / "cache")}}
    first = graph["elements"][0]
    ref = artifact_weight.find_ref(str(tmp_path / "cache"), "dep-usage-example", first["uid"], first["cache_key"])
    pathlib.Path(ref).write_bytes(b"\x10\x01\x42\x01\x0a")
    add_artifact_outputs(context, "dep-usage-example", graph)
    rows = context["artifact_outputs"]["elements"]
    assert rows.pop(first["uid"]) == {"source": "incomplete"}
    assert len(rows) == len(graph["elements"]) - 1 and {row["source"] for row in rows.values()} == {"ref"}


def test_a_damaged_directory_refuses_the_sum(tmp_path):
    root = "a" * 64
    (tmp_path / "objects" / "aa").mkdir(parents=True)
    (tmp_path / "objects" / "aa" / root[2:]).write_bytes(b"\x0a\x03\x12\x01\x0a")
    assert artifact_weight.walk_tree(str(tmp_path), (root, 5))[:2] == (None, None)


def test_a_capture_records_what_each_element_produced():
    from tools._run_context_common import add_artifact_outputs

    context = {"cache_capacity": {"cachedir": str(PAIR / "cache")}}
    graph = json.loads((PAIR / "comment" / "graph.json").read_text())
    add_artifact_outputs(context, "dep-usage-example", graph)
    assert (
        context["artifact_outputs"]
        == json.loads((PAIR / "comment" / "run-context.json").read_text())["artifact_outputs"]
    )


def test_the_capture_itself_writes_the_block(monkeypatch, tmp_path):
    import tools.bst_extract_run as extract

    graph = json.loads((PAIR / "comment" / "graph.json").read_text())
    monkeypatch.setattr(extract, "extract_graph", lambda *args, **kwargs: graph)
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path))
    (tmp_path / "buildstream").symlink_to(PAIR / "cache")
    (tmp_path / "project.conf").write_text("name: dep-usage-example\n")
    (tmp_path / "log").write_text(LOG)
    extract.extract_run(str(tmp_path), str(tmp_path / "log"), str(tmp_path / "run"), log_format="raw")
    written = json.loads((tmp_path / "run" / "run-context.json").read_text())["artifact_outputs"]["elements"]
    assert {row["source"] for row in written.values()} == {"ref"} and set(written) == {
        e["uid"] for e in graph["elements"]
    }
