"""UX-3621: an element an action cache answered is named, and its missing time hides no slowdown and is no speedup."""

import json
import re

import pytest

from bga.cli import main
from tools import _run_context_common as common
from tools import bst_native_build_tracer as tracer
from tools.reuse import log as reuse_log

S = 1_000_000
#: One chain on one builder, so the build is as long as the sum: 10 elements of 10 s, `a` and `b` of 40 s.
BASE = {"a.bst": 40 * S, "b.bst": 40 * S, **{f"e{i}.bst": 10 * S for i in range(10)}}
TOOK = {"answered": 1, "ran": 0}


def _run(tmp_path, name, times, reused=None, keys=None, tasks=True):
    run_dir = tmp_path / name
    run_dir.mkdir()
    identity = {"manifest_hash": "toy", "targets": ["e9.bst"]}
    spans, at = [], 0
    for uid, dur in times.items():
        spans.append(
            {
                "task_key": f"{uid}|BUILD|BUILD|0",
                "ts_us": at,
                "dur_us": dur,
                "resources": ["PROCESS"],
                "primary_resource": "PROCESS",
            }
        )
        at += dur
    host = {"schema": "host/v2", "cpu_model": "Xeon", "cpu_count": 4, "memory_bytes": 16 << 30}
    context = {
        "trace_epsilon_us": 1000,
        "resource_capacities": {"PROCESS": 1},
        "max_jobs": 1,
        "native_max_jobs": 4,
        "run_identity": identity,
        "wall_clock": {"start_us": 0, "end_us": at},
        "host_manifest": host,
        **({} if reused is None else {"reused_commands": {"elements": reused, "logs_read": 12, "logs_unread": 0}}),
    }
    (run_dir / "run-context.json").write_text(json.dumps(context))
    uids = list(times)
    graph = {
        "elements": [
            {"uid": uid, "requested_target": uid == "e9.bst", "cache_key": (keys or {}).get(uid, f"key-{uid}")}
            for uid in uids
        ],
        "dependencies": [{"predecessor": a, "successor": b, "type": "build"} for a, b in zip(uids, uids[1:])],
        "run_identity_hash": "toy",
    }
    (run_dir / "graph.json").write_text(json.dumps(graph))
    (run_dir / "trace.json").write_text(json.dumps({"run_identity_hash": "toy", "spans": spans, "phases": []}))
    return str(run_dir)


@pytest.fixture
def compared(tmp_path, capsys):
    """`(document, text, exit code of the gate, what the gate said)` of a baseline against `times`."""

    def go(times, reused, baseline=None, taken=None, flags=(), new=None):
        moved = new or [uid for uid in BASE if times[uid] != BASE[uid] or uid in reused]
        pair = [
            _run(tmp_path, "base", {**BASE, **(baseline or {})}, taken),
            _run(tmp_path, "cand", times, reused, dict.fromkeys(moved, "new")),
        ]
        assert main(["compare", *pair, "--format", "json"]) == 0
        document = json.loads(capsys.readouterr().out)
        assert main(["compare", *pair]) == 0
        text = capsys.readouterr().out
        code = main(["compare", *pair, "--fail-on-regression", "--allow-mismatch", *flags])
        return document, text, code, capsys.readouterr()

    return go


def _row(document, uid):
    return next(row for row in document["element_deltas"]["rows"] if row["element_uid"] == uid)


class TestTheComparison:
    def test_a_slower_element_is_seen_behind_two_answered_ones(self, compared):
        times = {**BASE, "a.bst": 2 * S, "b.bst": 2 * S, "e3.bst": 30 * S}
        document, text, code, _ = compared(times, {"a.bst": TOOK, "b.bst": TOOK})
        assert document["candidate"]["total_duration_us"] < document["baseline"]["total_duration_us"]
        assert document["verdict_kind"] == "regressed" and code == 4
        assert document["reused"] == {
            "elements": {"a.bst": "candidate", "b.bst": "candidate"},
            "baseline_us": 80 * S,
            "candidate_us": 4 * S,
            "read_total_us": 200 * S,
            "read_delta_us": 20 * S,
            "read_delta_share": pytest.approx(20 / 180),
        }
        assert "the candidate took stored output for 2 elements that the baseline built: a.bst, b.bst" in text
        assert "124.0s is read as 200.0s" in text
        assert re.search(r"REGRESSED.*\+20\.\d+", text) and "(-" not in text.split("Certified Floors")[0]

    def test_the_answered_elements_are_no_speedup(self, compared):
        times = {**BASE, "a.bst": 2 * S, "b.bst": 2 * S}
        document, text, code, _ = compared(times, {"a.bst": TOOK, "b.bst": TOOK})
        assert document["verdict_kind"] == "different_work" and code == 0
        assert document["reused"]["read_delta_us"] == 0
        assert "IMPROVED" not in text
        for uid in ("a.bst", "b.bst"):
            row = _row(document, uid)
            assert (row["presence"], row["delta_us"], row["verdict_kind"]) == ("reused", None, "not_comparable")
        assert document["element_deltas"]["counts"]["reused"] == 2
        assert document["element_deltas"]["counts"]["shrank"] == 0

    def test_an_element_that_ran_again_is_no_slowdown(self, compared):
        """The baseline took it from the cache, the candidate built it."""
        document, _, code, _ = compared(dict(BASE), {}, {"a.bst": 2 * S}, {"a.bst": TOOK})
        assert document["reused"]["elements"] == {"a.bst": "baseline"}
        assert document["reused"]["read_delta_us"] == 0
        assert document["verdict_kind"] == "different_work" and code == 0

    def test_answered_in_both_runs_is_an_ordinary_element(self, compared):
        times = {**BASE, "a.bst": 2 * S}
        document, _, code, _ = compared(times, {"a.bst": TOOK}, {"a.bst": 2 * S}, {"a.bst": TOOK})
        assert "reused" not in document and _row(document, "a.bst")["presence"] == "both"
        assert document["verdict_kind"] == "no_significant_change" and code == 0

    def test_the_machines_ratio_is_read_without_them(self, compared):
        """The unchanged elements ran x1.2; the answered one is put back at x1.2 of its baseline, and nothing is left over."""
        times = {uid: round(us * 1.2) for uid, us in BASE.items()} | {"a.bst": 2 * S}
        document, _, code, _ = compared(times, {"a.bst": TOOK}, new=["a.bst", "b.bst"])
        assert document["shift_discount"]["same_key_max"] == pytest.approx(1.2)
        assert document["shift_discount"]["rekeyed"]["n"] == 1
        assert document["reused"]["read_total_us"] == 216 * S
        assert document["verdict_kind"] == "host_speed" and code == 0

    def test_a_comparison_without_a_record_says_nothing_new(self, compared):
        document, text, code, _ = compared({**BASE, "e3.bst": 30 * S}, {})
        assert "reused" not in document and "stored output" not in text
        assert "reused" not in document["element_deltas"]["counts"]
        assert document["verdict_kind"] == "regressed" and code == 4

    def test_the_comment_reads_the_same_total(self, compared):
        times = {**BASE, "a.bst": 2 * S, "e3.bst": 30 * S}
        *_, said = compared(times, {"a.bst": TOOK}, flags=("--format", "ci-comment"))
        assert "180.0s → 200.0s" in said.out and "+20.0s (+11.1%)" in said.out
        assert "took stored output for 1 element that the baseline built: a.bst" in said.out


def test_a_pair_whose_tasks_are_unread_is_read_by_no_gate(monkeypatch, compared):
    monkeypatch.setattr("bga.compare._replay", lambda *_: None)
    document, _, code, said = compared({**BASE, "a.bst": 2 * S, "e3.bst": 30 * S}, {"a.bst": TOOK})
    assert document["verdict_kind"] == "not_comparable" and "reused" in document["low_confidence_reasons"]
    assert code == 0 and "not applied" in said.err


def test_one_run_names_what_it_took(tmp_path, capsys):
    assert main(["analyze", _run(tmp_path, "one", BASE, {"a.bst": TOOK})]) == 0
    assert "Reused: 1 element took stored output, so its time is a lookup's: a.bst" in capsys.readouterr().out


BLOCK = """\
[--:--:--] START   {e}: Running commands

    make
{after}
[00:00:01] SUCCESS {e}: Running commands
[00:00:01] SUCCESS [aaaaaaaa] {e}: Build
"""
BGA = "bga-reuse: answered 00f8df9a2a2f in 0.01s"
OWN = "[--:--:--] INFO    {e}: Action result found in action cache"
RAN = "bga-reuse: ran 6146bbf08ee8 in 0.01s (no earlier result)\nmake: done"


@pytest.fixture
def logs(tmp_path):
    """`write(element, *what followed each block)`; the log tree and Plane 1's log that names them."""
    root = tmp_path / "logs"
    plane1 = tmp_path / "plane1.log"
    plane1.write_text("")

    def write(element, *after):
        name = f"toy/{element[:-4]}/aaaaaaaa-build.20261225-061018.log"
        path = root / name
        path.parent.mkdir(parents=True)
        path.write_text("".join(BLOCK.format(e=element, after=text.format(e=element)) for text in after))
        with plane1.open("a") as handle:
            handle.write(f"[--:--:--][aaaaaaaa][   build:{element:<30}] START   {name}\n")
        return element, name

    write.root, write.plane1 = root, plane1
    return write


class TestTheLogs:
    @pytest.mark.parametrize(
        "after, counts",
        [
            ([BGA], (1, 0)),
            ([OWN], (1, 0)),
            ([OWN, "make: done"], (1, 1)),
            ([BGA, RAN], (1, 1)),
            ([RAN], (0, 1)),
            (["    " + BGA], (0, 1)),
        ],
    )
    def test_what_ran_and_what_was_answered(self, logs, after, counts):
        element, name = logs("x.bst", *after)
        assert tuple(reuse_log.commands(logs.root / name).values()) == counts
        found = reuse_log.reused([(element, name)], str(logs.root))
        assert found["elements"] == ({"x.bst": dict(zip(("answered", "ran"), counts))} if counts[0] else {})

    def test_a_log_that_cannot_be_read_is_counted_and_no_path_leaves_the_tree(self, logs, tmp_path):
        logs("x.bst", BGA)
        (tmp_path / "out.log").write_text(BGA)
        found = reuse_log.reused([("gone.bst", "toy/gone/a.log"), ("out.bst", "../out.log")], str(logs.root))
        assert found == {"elements": {}, "logs_read": 0, "logs_unread": 2}

    def test_the_capture_records_them_from_the_logs_plane_one_names(self, logs, monkeypatch, tmp_path):
        monkeypatch.setattr("bga.cache_capacity.log_root", lambda: str(logs.root))
        events = [
            {"ph": "B", "name": f"{element} [{name}]", "args": {"action": action, "element": element}}
            for (element, name), action in ((logs("x.bst", BGA), "build"), (logs("y.bst", BGA), "fetch"))
        ]
        context = {}
        common.add_reused_commands(context, events)
        assert context["reused_commands"] == {"elements": {"x.bst": TOOK}, "logs_read": 1, "logs_unread": 0}

    @pytest.mark.parametrize("declared, root", [(None, "c/logs"), ("${cachedir}/said", "c/said"), ("/var/x", "/var/x")])
    def test_the_log_tree_is_the_one_buildstream_writes(self, tmp_path, declared, root):
        from bga import cache_capacity

        conf = tmp_path / "buildstream.conf"
        conf.write_text(f"cachedir: {tmp_path}/c\n" + (f"logdir: {declared}\n" if declared else ""))
        found = cache_capacity.log_root({"XDG_CONFIG_HOME": str(tmp_path)})
        assert found == (root if root.startswith("/") else str(tmp_path / root))


class TestTheTracer:
    def test_an_answered_block_names_no_sandbox(self, logs):
        """`y` ran the same text beside it: the sandbox is `y`'s, where both were its candidates."""
        logs("x.bst", BGA)
        logs("y.bst", RAN)
        found = tracer.element_command_digests(str(logs.plane1), str(logs.root))
        assert list(found.digests.values()) == [["y.bst"]]
        assert found.no_sandbox == {"x.bst"}

    def test_an_answered_element_is_named_and_is_no_gap(self, logs, tmp_path):
        logs("x.bst", BGA)
        logs("y.bst", RAN)
        logs("z.bst", BGA, RAN)
        project = tmp_path / "project"
        (project / "elements").mkdir(parents=True)
        (project / "project.conf").write_text("name: toy\nelement-path: elements\n")
        for name in "xyz":
            (project / f"elements/{name}.bst").write_text("kind: manual\nconfig:\n  build-commands: [make]\n")
        reused = tracer._all_reused(str(logs.plane1), str(logs.root))
        found = tracer.detect_named_but_unobserved(str(project), ["x.bst", "y.bst", "z.bst"], {}, reused)
        assert found["reused_elements"] == ["x.bst"]
        assert found["elements_with_gap"] == ["y.bst", "z.bst"]
