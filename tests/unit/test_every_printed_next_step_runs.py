"""UX-2900..2905: every step a `Next:` block prints parses with the real parser and runs.

Steps are read from the printed text, on the committed fixtures and on a temporary store of two snapshots.
`bga snapshot` steps need `bst` and a sandbox: parsed, then stood in for by a copy of the newest snapshot.
"""

import json
import os
import pathlib
import re
import shlex
import shutil
import subprocess
import sys
import types

import pytest

from bga import cli, edge_whatif, next_steps, producer, schemas
from bga.analyzer import BuildEfficiencyAnalyzer, _run_instance
from bga.correlate import format_correlation
from tools import bga_snapshot

REPO = pathlib.Path(__file__).resolve().parents[2]
TIMELINE = REPO / "tests/fixtures/with_timeline/run"
MACRO = REPO / "tests/fixtures/macro_micro/run"
PLANE2 = REPO / "tests/fixtures/macro_micro/plane2.json"
OLDER, NEWER = "20260101T000000Z", "20260102T000000Z"


def _store(tmp_path, source=MACRO, plane2=PLANE2):
    """A project whose store holds two snapshots of `source`; the newest run's directory."""
    project = tmp_path / "project"
    for stamp in (OLDER, NEWER):
        snapshot = project / ".bga" / "runs" / stamp
        shutil.copytree(source, snapshot / "run")
        if plane2:
            shutil.copy(plane2, snapshot / "plane2.json")
    (project / "project.conf").write_text("name: next\nmin-version: 2.0\n", encoding="utf-8")
    return project / ".bga" / "runs" / NEWER / "run"


def _say(capsys, argv):
    code = cli.main(argv)
    said = capsys.readouterr()
    return code, said.out, said.out + said.err


def _steps(text):
    """`(reason, argv)` per step of the printed `Next:` block; a heading with no step under it fails."""
    lines = text.splitlines()
    if "Next:" not in lines:
        return []
    found, rest = [], lines[lines.index("Next:") + 1 :]
    while len(rest) > 1 and rest[0].startswith("  ") and rest[1].startswith("    bga "):
        found.append((rest[0].strip(), shlex.split(rest[1])))
        rest = rest[2:]
    assert found, f"`Next:` with no step under it:\n{text[-600:]}"
    return found


def _runs(capsys, argv):
    """`argv` parses into the command it names, and that command answers."""
    assert argv[0] == "bga", argv
    if argv[1] == "snapshot":
        parsed = bga_snapshot.create_parser().parse_args(argv[2:])
        assert [token for token in parsed.cmd if token != "--"] == argv[argv.index("--") + 1 :], argv
        return
    try:
        cli.create_parser().parse_args(argv[1:])
    except SystemExit as stopped:
        if stopped.code == 0:  # `--help`
            return
        pytest.fail(f"the parser rejects `{shlex.join(argv)}`")
    code, _out, said = _say(capsys, argv[1:])
    assert code == 0, (argv, said[-800:])
    assert "Refused" not in said and "Refusing" not in said, (argv, said[-800:])


def _as_if_captured(project):
    """What a `bga snapshot` step leaves: a newer snapshot, here a copy of the newest, for the next step to read."""
    runs = pathlib.Path(project, ".bga", "runs")
    newest = sorted(runs.iterdir())[-1]
    shutil.copytree(newest, runs / f"{int(newest.name[:8]) + 1}T000000Z")


def _runs_where_it_says(capsys, command, reason, argv):
    """A store alias resolves only in its project, so the sentence names it; the step runs from there."""
    named = re.search(r"[Rr]un it in (.+)\.$", reason)
    # `analyze`'s own steps are `compute_next_steps`', which name the project on some only.
    if command != "analyze" and (argv[1] == "snapshot" or any(word.startswith("@") for word in argv)):
        assert named, (reason, argv)
    here = os.getcwd()
    os.chdir(named.group(1) if named else here)
    try:
        _runs(capsys, argv)
        if argv[1] == "snapshot":
            _as_if_captured(os.getcwd())
    finally:
        os.chdir(here)


def _published_too(capsys, argv, steps):
    """UX-2906: `--format json` publishes the steps the text prints, in the shape its `--schema` declares."""
    code, out, said = _say(capsys, [*argv, "--format", "json"])
    assert code == 0, said[-800:]
    document = json.loads(out)
    assert [(step["reason"].strip(), step["argv"]) for step in document["next_steps"]] == steps, argv
    declared = schemas.schema(document["schema"])
    step_shape = declared["properties"]["next_steps"]
    assert len(steps) <= step_shape["maxItems"]
    argv_shape = step_shape["items"]["properties"]["argv"]
    assert all(len(words) <= argv_shape.get("maxItems", len(words)) for _reason, words in steps), argv


def _printed_and_run(capsys, argv):
    """What `bga ARGV` prints as next steps, each of them run."""
    code, out, said = _say(capsys, argv)
    assert code == 0, said[-800:]
    steps = _steps(out)
    _published_too(capsys, argv, steps)
    for reason, step_argv in steps:
        _runs_where_it_says(capsys, argv[0], reason, step_argv)
    return [step_argv for _reason, step_argv in steps]


class TestTheBlock:
    def test_no_steps_print_no_heading(self):
        assert next_steps.render([]) == []
        assert next_steps.appended("answer", []) == "answer"

    def test_a_step_is_its_reason_and_its_command(self):
        one = next_steps.step("i", "why", ["bga", "blast", "a b.bst", "@last"], "s")
        assert next_steps.appended("answer", [one]) == "answer\n\nNext:\n  why\n    bga blast 'a b.bst' @last"


class TestAnalyzeAlreadyPrintsOne:
    @pytest.mark.parametrize("run", [TIMELINE, MACRO], ids=["with_timeline", "macro_micro"])
    def test_outside_a_store(self, capsys, run):
        assert _printed_and_run(capsys, ["analyze", str(run)])

    def test_in_a_store(self, tmp_path, monkeypatch, capsys):
        run = _store(tmp_path)
        monkeypatch.chdir(run.parents[3])
        commands = _printed_and_run(capsys, ["analyze", str(run)])
        assert any(argv[1] == "snapshot" for argv in commands), commands


def _full_width(run, jobs=2, busy=1.9, waited_us=0, used=None, pinned=False):
    """`core.bst` keeps `busy` of its `jobs` jobs busy; every other element is granted `jobs` too."""
    graph = json.loads((run / "graph.json").read_text(encoding="utf-8"))
    for element in graph["elements"]:
        one = pinned and element["uid"] == "core.bst"
        element.update(max_jobs=1 if one else jobs, notparallel=one)
    (run / "graph.json").write_text(json.dumps(graph), encoding="utf-8")
    _context(run, native_max_jobs=jobs, host_cpu_count=4)
    path = run.parent / "plane2.json"
    report = json.loads(path.read_text(encoding="utf-8"))
    core = report["cpu_time"]["per_element"]["core.bst"]
    core["cpu_per_wall_second"] = busy
    if used is not None:
        core["cpu_us"] = int(used * report["wall_span_s"] * 1e6)
    asked = next(row for row in report["per_element_parallelism"] if row["element"] == "core.bst")
    asked.update(requested_jobs=jobs, findings=[])
    core.update(runq_us=waited_us, runq_cpu_us=1_000_000, runq_measured=9, runq_unmeasured=0)
    path.write_text(json.dumps(report), encoding="utf-8")


BOUND = dict(element="core.bst", peak_bytes=8e9, pool_size=4, host_memory_bytes=16e9, reserve_jobs=1, fit_jobs=1)


class TestAnalyzeTriesThePool:
    """UX-3706: only where a chain element fills its jobs, cores were idle, and the `Builders:` line proposes `auto`."""

    def _asked(self, tmp_path, monkeypatch, capsys, **measured):
        run = _store(tmp_path)
        _full_width(run, **measured)
        monkeypatch.chdir(run.parents[3])
        return _printed_and_run(capsys, ["analyze", "@last"])

    def test_idle_cores_beside_a_full_element(self, tmp_path, monkeypatch, capsys):
        commands = self._asked(tmp_path, monkeypatch, capsys)
        assert ["bga", "snapshot", "--fresh-cache", "--jobserver", "auto"] in [argv[:5] for argv in commands], commands
        # The block's own `compare` follows the capture; a second one would say the same.
        assert _verbs(commands).count("compare") == 1, commands

    @pytest.mark.parametrize(
        "measured",
        [
            {"busy": 1.2},
            {"waited_us": 2_000_000},
            {"used": 3.5},
            {"jobs": 1, "busy": 1.0},
            {"jobs": 4, "busy": 3.9},
            {"pinned": True, "busy": 1.0},
        ],
        ids=["half of its jobs", "it waited for a core", "no core idle", "one job", "as wide as the host", "pinned"],
    )
    def test_nothing_to_lend_or_no_use_for_it(self, tmp_path, monkeypatch, capsys, measured):
        commands = self._asked(tmp_path, monkeypatch, capsys, **measured)
        assert _verbs(commands).count("snapshot") == 1, commands

    def test_a_pool_that_memory_bounds_is_not_offered(self, tmp_path, monkeypatch, capsys):
        sized = cli._builder_pool_recommendation
        monkeypatch.setattr(cli, "_builder_pool_recommendation", lambda *a: {**sized(*a), "memory_bound": BOUND})
        commands = self._asked(tmp_path, monkeypatch, capsys)
        assert _verbs(commands).count("snapshot") == 1, commands

    def test_a_run_that_had_the_pool_is_not_asked_to_try_it(self, tmp_path, monkeypatch, capsys):
        run = _store(tmp_path)
        _full_width(run)
        _context(run, jobserver={"mode": "auto", "ceiling": 3})
        monkeypatch.chdir(run.parents[3])
        steps = json.loads(_say(capsys, ["analyze", "@last", "--format", "json"])[1])["next_steps"]
        assert "try-the-builders" not in [step["id"] for step in steps]


class TestEachConditionOfThePoolStep:
    """UX-3706: one reading moved off a run that gets the step."""

    def _steps(self, tmp_path, row=(), entry=(), pool=(), **result):
        run = _store(tmp_path)
        _context(run, producer=producer.stamp())
        core = {"element_uid": "core.bst", "realizable_saving_us": 100, "element_kind": "cmake", **dict(entry)}
        ran = {
            "builder_pool_recommendation": {
                "builders": 2,
                "max_jobs": 2,
                "jobserver": "auto",
                "configured": (2, 2, "off"),
                "host_cpu_count": 8,
                **dict(pool),
            },
            "plane2_capacity": {"cores_busy": 3.0},
            "signals": {"critical_path_detail": [core]},
            "total_duration_us": 1000,
            "slot_savings": None,
            **result,
        }
        plane2 = {"core.bst": {"resolved_jobs": 2, "cores_busy": 1.8, **dict(row)}}
        analyzer = BuildEfficiencyAnalyzer()
        analyzer.load(run)
        instance = _run_instance(analyzer.run_context, analyzer.loaded_from)
        return next_steps.pool_steps(types.SimpleNamespace(**ran), plane2, str(run), instance)

    def test_the_file_views_cores_are_in_the_ones_the_build_used(self, tmp_path):
        """Codex on PR 551: `cores_busy` leaves out `buildbox-fuse`, so its cores were offered as idle."""
        (step,) = self._steps(tmp_path, plane2_capacity={"cores_busy": 3.0, "file_view_cores": 3.9})
        assert "used 6.9 of 8 cores on average (3.9 of them on the sandboxes' file view)" in step["reason"]

    def test_the_run_they_are_moved_from_gets_it(self, tmp_path):
        (step,) = self._steps(tmp_path)
        assert "core.bst kept 1.8 of its 2 jobs busy" in step["reason"] and "3.0 of 8 cores" in step["reason"]

    def test_a_reading_over_its_jobs_is_not_printed_as_one(self, tmp_path):
        (step,) = self._steps(tmp_path, row={"cores_busy": 2.3})
        assert "kept 2.0 of its 2 jobs busy" in step["reason"]

    @pytest.mark.parametrize(
        "moved",
        [
            {"slot_savings": {"rows": [1]}},
            {"plane2_capacity": {}},
            {"plane2_capacity": {"cores_busy": 7.1}},
            {"plane2_capacity": {"cores_busy": 3.0, "file_view_cores": 4.1}},
            {"entry": {"element_kind": "manual"}},
            {"entry": {"element_kind": "unknown"}},
            {"entry": {"realizable_saving_us": 99}},
            {"row": {"cores_busy": 1.4}},
            {"row": {"cores_busy": 2.6}},
            {"row": {"resolved_jobs": 1, "cores_busy": 1.0}},
            {"pool": {"jobserver": "off"}},
            {"pool": {"memory_bound": BOUND}},
            {"pool": {"configured": (2, 2, "auto")}},
        ],
        ids=str,
    )
    def test_it_takes_the_step_away(self, tmp_path, moved):
        assert self._steps(tmp_path, **moved) == []


#: The block a project pastes into its own `AGENTS.md` (`UX-3707`).
AGENTS_BLOCK = re.search(r"```markdown\n(.*?)```", (REPO / "AGENTS.md").read_text(encoding="utf-8"), re.S)[1]


class TestTheBlockForAgents:
    COMMANDS = re.findall(r"`(bga [^`]+)`", AGENTS_BLOCK)

    @pytest.mark.parametrize("command", COMMANDS)
    def test_each_command_in_it_runs(self, tmp_path, monkeypatch, capsys, command):
        run = _store(tmp_path)
        monkeypatch.chdir(run.parents[3])
        argv = shlex.split(command.replace("ELEMENT", "core.bst").replace("TARGET", "all.bst"))
        if argv[1] != "doctor":
            return _runs(capsys, argv)
        # Its exit code is about this host, where there may be no `bst`.
        assert "Read a finished capture: yes" in _say(capsys, argv[1:])[2]

    def test_what_it_says_the_short_document_holds(self, tmp_path, monkeypatch, capsys):
        run = _store(tmp_path)
        monkeypatch.chdir(run.parents[3])
        assert "bga analyze @last --format json-brief" in self.COMMANDS
        said = json.loads(_say(capsys, ["analyze", "@last", "--format", "json-brief"])[1])
        assert all(said[key] for key in ("headline", "findings", "floors", "next_steps"))

    def test_it_starts_with_doctor(self):
        assert self.COMMANDS[0] == "bga doctor ."

    def test_it_says_what_a_full_build_beside_a_rebuild_gets(self, tmp_path, monkeypatch, capsys):
        run = _store(tmp_path, source=CUTOFF_PAIR / "comment", plane2=None)
        shutil.rmtree(run.parents[1] / OLDER / "run")
        shutil.copytree(CUTOFF_PAIR / "before", run.parents[1] / OLDER / "run")
        monkeypatch.chdir(run.parents[3])
        code, _out, said = _say(capsys, ["compare", "@prev", "@last"])
        assert code == 6 and "Refusing" in said and "refuses a full build beside a rebuild" in AGENTS_BLOCK


CUTOFF_PAIR = REPO / "tests/fixtures/cutoff_pair"


class TestCompareLeadsToCutoff:
    """UX-3706: on three real builds, where the pair measured rebuilds from unchanged inputs."""

    COMMAND = ["bga", "cutoff", str(CUTOFF_PAIR / "before"), str(CUTOFF_PAIR / "comment")]

    def _compare(self, capsys, *names, more=()):
        return _say(capsys, ["compare", *(str(CUTOFF_PAIR / name) for name in names), *more])

    def test_a_refused_pair_is_the_one_cutoff_reads(self, capsys):
        code, _out, said = self._compare(capsys, "before", "comment")
        ((reason, argv),) = _steps(said)
        assert code == 6 and argv == self.COMMAND and reason.startswith("4 of 5 re-keyed elements were built again")
        _runs(capsys, argv)

    def test_a_compared_pair_ends_in_it_too(self, capsys):
        argv = ["compare", *self.COMMAND[2:], "--allow-mismatch"]
        assert _printed_and_run(capsys, argv) == [self.COMMAND]

    def test_the_figure_is_the_one_cutoff_prints(self, capsys):
        reason = _steps(self._compare(capsys, "before", "comment")[2])[0][0]
        cutoff = json.loads(_say(capsys, [*self.COMMAND[1:], "--format", "json"])[1])["cutoff"]
        assert f"{cutoff['saved_us'] / 1e6:.1f} s of {cutoff['rekeyed_build_us'] / 1e6:.1f} s" in reason

    @pytest.mark.parametrize("pair", [("before", "code"), ("code", "comment")])
    def test_a_change_that_reached_the_output_does_not(self, capsys, pair):
        assert "bga cutoff" not in self._compare(capsys, *pair, more=["--allow-mismatch"])[2]

    @pytest.mark.parametrize("outputs", [None, {}, {"elements": None}, {"elements": []}])
    def test_nor_does_a_capture_that_recorded_no_output(self, tmp_path, monkeypatch, capsys, outputs):
        monkeypatch.setattr("bga.cutoff.read_outputs", lambda *_: pytest.fail("read a cache"))
        for name in ("before", "comment"):
            shutil.copytree(CUTOFF_PAIR / name, tmp_path / name)
            _context(tmp_path / name, artifact_outputs=outputs)
        said = _say(capsys, ["compare", str(tmp_path / "before"), str(tmp_path / "comment")])[2]
        assert "Refusing" in said and "bga cutoff" not in said

    @pytest.mark.parametrize("saved, rekeyed, asked", [(50, 1000, 1), (49, 1000, 0), (0, 0, 0), (None, 1000, 0)])
    def test_the_share_it_takes(self, monkeypatch, capsys, saved, rekeyed, asked):
        priced = {"saved_us": saved, "rekeyed_build_us": rekeyed, "rekeyed": 5, "skipped": 4, "skipped_not_built": 0}
        monkeypatch.setattr("bga.cutoff._priced", lambda *_: priced)
        assert self._compare(capsys, "before", "comment")[2].count("bga cutoff") == asked

    @pytest.mark.parametrize("error", [ValueError, KeyError, TypeError, AttributeError])
    def test_a_damaged_record_costs_the_step_alone(self, monkeypatch, capsys, error):
        def damaged(*_):
            raise error("x")

        monkeypatch.setattr("bga.cutoff._priced", damaged)
        code, _out, said = self._compare(capsys, "before", "comment")
        assert code == 6 and "bga cutoff" not in said and "Traceback" not in said

    @pytest.mark.parametrize("older", ["renamed", "elsewhere", "another store"])
    def test_a_run_with_no_alias_keeps_both_as_paths(self, tmp_path, monkeypatch, capsys, older):
        run = _store(tmp_path, source=CUTOFF_PAIR / "comment", plane2=None)
        shutil.rmtree(run.parents[1] / OLDER)
        places = {
            "renamed": run.parents[1] / "zz-base",
            "elsewhere": tmp_path,
            "another store": tmp_path / "other/.bga/runs" / OLDER,
        }
        before = places[older] / "run"
        shutil.copytree(CUTOFF_PAIR / "before", before)
        monkeypatch.chdir(tmp_path)
        ((reason, argv),) = _steps(_say(capsys, ["compare", str(before), str(run)])[2])
        assert argv == ["bga", "cutoff", str(before), str(run)] and "Run it in" not in reason
        _runs(capsys, argv)

    def test_in_a_store_it_spells_the_aliases(self, tmp_path, monkeypatch, capsys):
        run = _store(tmp_path, source=CUTOFF_PAIR / "comment", plane2=None)
        shutil.rmtree(run.parents[1] / OLDER / "run")
        shutil.copytree(CUTOFF_PAIR / "before", run.parents[1] / OLDER / "run")
        monkeypatch.chdir(run.parents[3])
        ((reason, argv),) = _steps(_say(capsys, ["compare", "@prev", "@last"])[2])
        assert argv == ["bga", "cutoff", "@" + OLDER, "@" + NEWER]
        _runs_where_it_says(capsys, "compare", reason, argv)


@pytest.fixture(autouse=True)
def _no_inherited_repository(monkeypatch):
    """A git hook or `rebase --exec` exports `GIT_DIR`, which would turn the fixture's git onto this repository."""
    for name in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR", "GIT_OBJECT_DIRECTORY"):
        monkeypatch.delenv(name, raising=False)


def _checkout(project):
    """`project` as a git checkout holding `core.bst`, committed."""
    (project / "elements").mkdir(exist_ok=True)
    (project / "elements" / "core.bst").write_text("kind: manual\n", encoding="utf-8")
    conf = project / "project.conf"
    conf.write_text("name: next\nmin-version: 2.0\nelement-path: elements\n", encoding="utf-8")
    for args in (["init", "-q"], ["add", "project.conf", "elements"], ["commit", "-qm", "x"]):
        who = ["-c", "user.name=n", "-c", "user.email=n@example.invalid", "-c", "commit.gpgsign=false"]
        subprocess.run(["git", "-C", str(project), *who, *args], check=True, capture_output=True)


def _unplaced(run, uid):
    """`uid`'s span ends before what it waits for does: the analysis drops it and the trace still has it."""
    path = run / "trace.json"
    trace = json.loads(path.read_text(encoding="utf-8"))
    start = min(span["ts_us"] for span in trace["spans"])
    for span in trace["spans"]:
        if span["task_key"].startswith(uid + "|"):
            span["ts_us"], span["dur_us"] = start, 1_000_000
    path.write_text(json.dumps(trace), encoding="utf-8")
    return run


def _verbs(commands):
    return [argv[1] for argv in commands]


class TestBlast:
    @pytest.mark.parametrize("target", ["core.bst", "files/src/core"], ids=["element", "path"])
    def test_prices_the_element_it_resolved_to(self, capsys, target):
        commands = _printed_and_run(capsys, ["blast", target, str(TIMELINE)])
        assert commands == [["bga", "whatif", str(TIMELINE), "--element", "core.bst"]]

    def test_in_a_checkout_it_asks_how_often_too(self, tmp_path, monkeypatch, capsys):
        run = _store(tmp_path)
        project = run.parents[3]
        _checkout(project)
        monkeypatch.chdir(project)
        commands = _printed_and_run(capsys, ["blast", "core.bst"])
        assert commands == [
            ["bga", "whatif", "@" + NEWER, "--element", "core.bst"],
            ["bga", "churn", "--target", "core.bst"],
        ]

    def test_a_named_project_is_named_to_churn_too(self, tmp_path, capsys):
        project = tmp_path / "named"
        project.mkdir()
        _checkout(project)
        commands = _printed_and_run(capsys, ["blast", "core.bst", str(TIMELINE), "--project", str(project)])
        assert commands[1] == ["bga", "churn", str(project), "--target", "core.bst"], commands

    def test_with_no_git_history_it_does_not_ask_how_often(self, tmp_path, capsys):
        (tmp_path / "elements").mkdir()
        (tmp_path / "elements" / "core.bst").write_text("kind: manual\n", encoding="utf-8")
        (tmp_path / "project.conf").write_text("name: x\nelement-path: elements\n", encoding="utf-8")
        commands = _printed_and_run(capsys, ["blast", "core.bst", str(TIMELINE), "--project", str(tmp_path)])
        assert _verbs(commands) == ["whatif"], commands

    def test_an_element_with_no_measured_time_is_not_priced(self, capsys):
        assert _printed_and_run(capsys, ["blast", "toolchain.bst", str(TIMELINE)]) == []

    def test_an_element_the_analysis_drops_is_not_priced(self, tmp_path, capsys):
        run = _unplaced(pathlib.Path(_copy(tmp_path, "run")), "lib-f.bst")
        assert _printed_and_run(capsys, ["blast", "lib-f.bst", str(run)]) == []

    def test_a_cheap_answer_prices_nothing(self, capsys):
        assert _printed_and_run(capsys, ["blast", "core.bst", str(TIMELINE), "--no-cost"]) == []

    @pytest.mark.parametrize(
        "recorded, asked",
        [(["-o", "debug", "True"], ["--option", "debug", "True"]), (["-o", "ghost", "1"], None)],
        ids=["declared", "churn-refuses"],
    )
    def test_how_often_is_asked_under_the_builds_own_options(self, tmp_path, monkeypatch, capsys, recorded, asked):
        run = _store(tmp_path)
        project = run.parents[3]
        _checkout(project)
        options = "options:\n  debug:\n    type: bool\n    default: False\n    description: d\n"
        with open(project / "project.conf", "a", encoding="utf-8") as handle:
            handle.write(options)
        graph = json.loads((run / "graph.json").read_text(encoding="utf-8"))
        graph["cache_fingerprint"] = {**graph.get("cache_fingerprint", {}), "bst_global_options": recorded}
        (run / "graph.json").write_text(json.dumps(graph), encoding="utf-8")
        monkeypatch.chdir(project)
        commands = _printed_and_run(capsys, ["blast", "core.bst"])
        churn = [argv[2:] for argv in commands if argv[1] == "churn"]
        assert churn == ([["--target", "core.bst", *asked]] if asked else []), commands

    def test_a_run_of_another_store_names_the_project_churn_reads(self, tmp_path, monkeypatch, capsys):
        run = _store(tmp_path)
        other = tmp_path / "other"
        other.mkdir()
        _checkout(other)
        monkeypatch.chdir(other)
        commands = _printed_and_run(capsys, ["blast", "core.bst", str(run)])
        assert commands[1] == ["bga", "churn", str(other), "--target", "core.bst"], commands

    def test_the_json_is_the_answer_alone(self, capsys):
        code, out, _said = _say(capsys, ["blast", "core.bst", str(TIMELINE), "--format", "json"])
        assert code == 0 and "Next:" not in out and json.loads(out)["direct_elements"] == ["core.bst"]


class TestWhatif:
    def test_an_element_asks_what_it_rebuilds(self, capsys):
        commands = _printed_and_run(capsys, ["whatif", str(TIMELINE), "--element", "core.bst"])
        assert commands == [["bga", "blast", "core.bst", str(TIMELINE)]]

    def test_an_edge_asks_about_the_element_that_is_edited(self, capsys):
        commands = _printed_and_run(capsys, ["whatif", str(MACRO), "--drop-edge", "core.bst", "lib-a.bst"])
        assert commands == [["bga", "blast", "lib-a.bst", str(MACRO)]]

    def test_in_a_store_it_says_to_measure_again(self, tmp_path, monkeypatch, capsys):
        run = _store(tmp_path)
        monkeypatch.chdir(run.parents[3])
        commands = _printed_and_run(capsys, ["whatif", "--element", "core.bst", "--element", "lib-a.bst"])
        assert _verbs(commands) == ["blast", "blast", "snapshot"], commands

    @pytest.mark.parametrize(
        "ran",
        [
            ["bst", "-o", "arch", "a b", "--builders", "4", "build", "all.bst"],
            ["./build.sh", "my groups/all.bst"],
        ],
        ids=["options", "wrapper"],
    )
    def test_measure_again_runs_the_build_as_recorded(self, tmp_path, monkeypatch, capsys, ran):
        run = _store(tmp_path)
        context = bga_snapshot._capture_context(str(run.parents[3]), ran, {})
        (run.parent / "capture-context.txt").write_text(context, encoding="utf-8")
        monkeypatch.chdir(run.parents[3])
        commands = _printed_and_run(capsys, ["whatif", "@last", "--element", "core.bst"])
        assert _snapshot_of(commands) == ran

    @pytest.mark.parametrize(
        "context",
        [
            "command=bst -o debug true build all.bst\n",
            "command=./build.sh all.bst\n",
            'argv=["bst", "build", "all.bst"]\nplan: plan.json\n',
            'argv=["bst", "build", "all.bst"]\nbst_patch: jobserver 2.8.2\n',
        ],
        ids=["old-options", "old-wrapper", "plan", "bst-patch"],
    )
    def test_a_build_that_cannot_be_captured_again_is_not_offered(self, tmp_path, monkeypatch, capsys, context):
        run = _store(tmp_path)
        (run.parent / "capture-context.txt").write_text(context, encoding="utf-8")
        monkeypatch.chdir(run.parents[3])
        commands = _printed_and_run(capsys, ["whatif", "@last", "--element", "core.bst"])
        assert _verbs(commands) == ["blast"], commands
        assert _printed_and_run(capsys, ["sweep", "@last"]) == []

    def test_an_element_named_twice_is_asked_about_once(self, capsys):
        argv = ["whatif", str(TIMELINE), "--element", "core.bst", "--element", "core.bst"]
        assert _printed_and_run(capsys, argv) == [["bga", "blast", "core.bst", str(TIMELINE)]]

    def test_a_long_selection_is_capped_and_says_so(self, capsys):
        names = ["core.bst", "lib-a.bst", "lib-b.bst", "lib-c.bst"]
        argv = ["whatif", str(TIMELINE), *(word for name in names for word in ("--element", name))]
        assert [step[2] for step in _printed_and_run(capsys, argv)] == names[:3]
        assert "What changing lib-b.bst rebuilds (+1 more selected)." in _say(capsys, argv)[1]

    def test_with_no_recorded_target_there_is_nothing_to_capture(self, tmp_path, monkeypatch, capsys):
        run = _store(tmp_path)
        context = json.loads((run / "run-context.json").read_text(encoding="utf-8"))
        del context["run_identity"]["targets"]
        (run / "run-context.json").write_text(json.dumps(context), encoding="utf-8")
        monkeypatch.chdir(run.parents[3])
        assert _verbs(_printed_and_run(capsys, ["whatif", "--element", "core.bst"])) == ["blast"]

    @pytest.mark.parametrize(
        "asked",
        [["--element", "toolchain.bst"], ["--element", "nope.bst"], ["--drop-edge", "lib-a.bst", "core.bst"], []],
        ids=["unmeasured", "unknown", "no-such-edge", "nothing"],
    )
    def test_a_refusal_suggests_nothing(self, capsys, asked):
        code, out, _said = _say(capsys, ["whatif", str(MACRO), *asked])
        unknown = "nope.bst" in asked or "--drop-edge" in asked  # UX-2193
        assert code == (2 if unknown else 0) and "Next:" not in out, out[-600:]

    def test_the_json_is_the_answer_alone(self, capsys):
        code, out, _said = _say(capsys, ["whatif", str(TIMELINE), "--element", "core.bst", "--format", "json"])
        assert code == 0 and "Next:" not in out and json.loads(out)["selected"] == ["core.bst"]


def _joined(edges, projected_us, saving_us=1_000_000, baseline_us=43_200_000):
    """A join that holds one restructuring over `edges`, as `correlate_steps` reads it."""
    projection = {
        "projected_us": projected_us,
        "saving_us": saving_us,
        "replayed_baseline_us": baseline_us,
    }
    return {"restructuring": [{"edges": [list(edge) for edge in edges], "projection": projection}]}


def _macro_replay():
    analyzer = BuildEfficiencyAnalyzer()
    analyzer.load(MACRO)
    analyzer.analyze(MACRO)
    return analyzer.graph, analyzer.replay_scheduler


class TestCorrelate:
    def test_the_restructuring_step_prices_every_edge_and_prints_the_figure(self, capsys):
        """`UX-3221`: the biggest saving on the screen, as a command whose output holds its figure."""
        argv = ["correlate", str(MACRO), str(PLANE2)]
        _code, out, _said = _say(capsys, [*argv, "--format", "json"])
        (found,) = json.loads(out)["restructuring"]
        _code, block, _said = _say(capsys, argv)
        reason, step_argv = _steps(block)[0]
        dropped = [step_argv[i + 1 : i + 3] for i, word in enumerate(step_argv) if word == "--drop-edge"]
        assert step_argv[:3] == ["bga", "whatif", str(MACRO)] and dropped == found["edges"]
        assert reason == "Those 18 edges priced together."
        assert "finishes in 19.1 s against 43.2 s: 24.1 s less" in block and "in --format json, under" not in block
        code, answer, _said = _say(capsys, step_argv[1:])
        (line,) = [line for line in answer.splitlines() if line.startswith("  As runtime edges: ")]
        assert code == 0 and "43.2 s -> 19.1 s " in line

    def test_a_restructuring_that_prunes_nothing_reads_the_replayed_line(self, capsys):
        graph, scheduler = _macro_replay()
        edges = [("lib-a.bst", "lib-b.bst")]
        steps = next_steps.correlate_steps(_joined(edges, 40_200_000), str(MACRO), None, graph, scheduler)
        (step,) = steps
        assert step["reason"] == "That edge priced on its own."
        code, answer, _said = _say(capsys, step["argv"][1:])
        assert code == 0 and "  Replayed makespan: 43.2 s -> 40.2 s " in answer

    @pytest.mark.parametrize(
        ("projected_us", "saving_us", "edges"),
        [
            (40_200_000, 0, [("lib-a.bst", "lib-b.bst")]),
            (12_000_000, 1_000_000, [("lib-a.bst", "lib-b.bst")]),
            (43_200_000, 1_000_000, [("lib-b.bst", "lib-a.bst")]),
            (40_200_000, 1_000_000, [("lib-a.bst", "lib-b.bst")] * 41),
        ],
        ids=["saves-nothing", "another-figure", "no-such-edge", "over-forty"],
    )
    def test_no_step_that_would_not_print_the_figure(self, projected_us, saving_us, edges):
        joined = _joined(edges, projected_us, saving_us)
        assert next_steps.correlate_steps(joined, str(MACRO), None, *_macro_replay()) == []
        assert next_steps.correlate_steps({**joined, "restructuring": []}, str(MACRO), None, *_macro_replay()) == []

    def test_no_step_against_another_baseline_than_whatif_replays(self):
        joined = _joined([("lib-a.bst", "lib-b.bst")], 40_200_000, baseline_us=41_200_000)
        assert next_steps.correlate_steps(joined, str(MACRO), None, *_macro_replay()) == []

    @pytest.mark.parametrize(("count", "verbs"), [(40, ["whatif"]), (41, [])], ids=["forty", "forty-one"])
    def test_forty_edges_get_the_command_and_one_more_does_not(self, monkeypatch, count, verbs):
        monkeypatch.setattr(edge_whatif, "figure_line", lambda *_args: "replayed")
        joined = _joined([("a.bst", f"b{n}.bst") for n in range(count)], 1)
        steps = next_steps.correlate_steps(joined, str(MACRO), None, "graph", "scheduler")
        assert [step["argv"][1] for step in steps] == verbs

    def test_forty_edges_say_nothing_of_their_own_accord(self):
        edges = [["a.bst", f"b{n}.bst"] for n in range(40)]
        finding = {**_joined(edges, 1)["restructuring"][0], "elements": ["a.bst", "b0.bst"]}
        coverage = {"joined_elements": 2, "plane1_elements": 2, "plane2_elements": 2, "plane1_only_with_impact": []}
        text = format_correlation({"restructuring": [finding], "actionable": [], "coverage": coverage, "note": "-"})
        assert "Restructuring opportunity: 40 " in text and "are in --format json" not in text

    def test_it_follows_a_ranked_element_worth_more(self):
        joined = _joined([("lib-a.bst", "lib-b.bst")], 40_200_000)
        joined["actionable"] = [{"element": "core.bst", "potential_saving_us": 2_000_000}]
        steps = next_steps.correlate_steps(joined, str(MACRO), None, *_macro_replay())
        assert [step["argv"][1] for step in steps] == ["blast", "whatif"]

    @pytest.mark.parametrize(("count", "priced"), [(41, None), (41, []), (2, [])], ids=["forty-one", "no-step", "two"])
    def test_a_block_with_no_step_says_where_its_edges_are(self, count, priced):
        edges = [["a.bst", f"b{n}.bst"] for n in range(count)]
        finding = {**_joined(edges, 1)["restructuring"][0], "elements": ["a.bst", "b0.bst"]}
        coverage = {"joined_elements": 2, "plane1_elements": 2, "plane2_elements": 2, "plane1_only_with_impact": []}
        joined = {"restructuring": [finding], "actionable": [], "coverage": coverage, "note": "-"}
        text = format_correlation({**joined, "priced_edges": priced})
        assert f"    The {count} edges are in --format json, under restructuring.\n" in text

    def test_prices_the_first_ranked_element(self, capsys):
        commands = _printed_and_run(capsys, ["correlate", str(MACRO), str(PLANE2)])
        assert commands[1:] == [
            ["bga", "whatif", str(MACRO), "--element", "core.bst"],
            ["bga", "blast", "core.bst", str(MACRO)],
        ]

    def test_in_a_store_it_spells_the_alias(self, tmp_path, monkeypatch, capsys):
        run = _store(tmp_path)
        monkeypatch.chdir(run.parents[3])
        commands = _printed_and_run(capsys, ["correlate", "@last"])
        assert commands[0][:4] == ["bga", "whatif", "@" + NEWER, "--drop-edge"], commands
        assert commands[1] == ["bga", "whatif", "@" + NEWER, "--element", "core.bst"], commands

    def test_from_outside_the_project_it_says_where_to_run(self, tmp_path, monkeypatch, capsys):
        run = _store(tmp_path)
        (tmp_path / "elsewhere").mkdir()
        monkeypatch.chdir(tmp_path / "elsewhere")
        assert _verbs(_printed_and_run(capsys, ["correlate", str(run)])) == ["whatif", "whatif", "blast"]

    def test_an_unreliable_join_prices_nothing(self):
        joined = {"attribution_unreliable": "uids are wrong", "actionable": [{"element": "core.bst"}]}
        assert next_steps.correlate_steps(joined, str(MACRO)) == []

    def test_a_ranked_element_with_no_analyzed_duration_is_not_priced(self):
        joined = {"actionable": [{"element": "lib-f.bst"}]}
        steps = next_steps.correlate_steps(joined, str(MACRO), {"core.bst": 1})
        assert [step["argv"][1] for step in steps] == ["blast"], steps

    def test_the_json_is_the_join_alone(self, capsys):
        code, out, _said = _say(capsys, ["correlate", str(MACRO), str(PLANE2), "--format", "json"])
        assert code == 0 and "Next:" not in out and json.loads(out)["actionable"]


def _context(run, **fields):
    path = run / "run-context.json"
    path.write_text(json.dumps({**json.loads(path.read_text(encoding="utf-8")), **fields}), encoding="utf-8")


def _snapshot_of(commands):
    (argv,) = [argv for argv in commands if argv[1] == "snapshot"]
    return argv[argv.index("--") + 1 :]


class TestSweepAndFloors:
    @pytest.mark.parametrize("command", ["sweep", "floors"])
    def test_in_a_store_they_end_in_the_builders_to_try(self, tmp_path, monkeypatch, capsys, command):
        run = _store(tmp_path)
        monkeypatch.chdir(run.parents[3])
        commands = _printed_and_run(capsys, [command, "@last"])
        assert _snapshot_of(commands) == ["bst", "--builders", "2", "build", "all.bst"]
        assert commands[1] == ["bga", "compare", "@" + NEWER, "@last"], commands

    @pytest.mark.parametrize("command", ["sweep", "floors"])
    def test_outside_a_store_they_print_no_step(self, capsys, command):
        assert _printed_and_run(capsys, [command, str(MACRO)]) == []

    def test_the_recorded_options_are_kept(self, tmp_path, monkeypatch, capsys):
        run = _store(tmp_path)
        ran = ["bst", "--log-file", "/tmp/build logs.txt", "--builders", "4", "build", "all.bst"]
        context = bga_snapshot._capture_context(str(run.parents[3]), ran, {})
        (run.parent / "capture-context.txt").write_text(context, encoding="utf-8")
        monkeypatch.chdir(run.parents[3])
        commands = _printed_and_run(capsys, ["sweep", "@last"])
        kept = ["--log-file", "/tmp/build logs.txt", "build", "all.bst"]
        assert _snapshot_of(commands) == ["bst", "--builders", "2", *kept]

    @pytest.mark.parametrize(
        "context, offered",
        [
            ("command=bst --builders 4 build all.bst\n", True),
            ("command=bst --log-file /tmp/build logs.txt build all.bst\n", False),
            ('command=bst build all.bst\nargv=["bst", "bui', False),
            ("command=bst build all.bst\nargv=42\n", False),
            ('command=bst build all.bst\nargv=["bst", 4, "build"]\n', False),
            ("command=bst build all.bst\nargv=[]\n", False),
            ("project=/p\n", False),
        ],
    )
    def test_a_command_that_cannot_be_read_back_is_not_offered(self, tmp_path, monkeypatch, capsys, context, offered):
        run = _store(tmp_path)
        (run.parent / "capture-context.txt").write_text(context, encoding="utf-8")
        monkeypatch.chdir(run.parents[3])
        commands = _printed_and_run(capsys, ["floors", "@last"])
        if offered:
            assert _snapshot_of(commands) == ["bst", "--builders", "2", "build", "all.bst"]
        else:
            assert commands == []

    def test_behind_a_wrapper_the_flag_has_no_place(self, tmp_path, monkeypatch, capsys):
        run = _store(tmp_path)
        context = bga_snapshot._capture_context(str(run.parents[3]), ["./build.sh", "all.bst"], {})
        (run.parent / "capture-context.txt").write_text(context, encoding="utf-8")
        monkeypatch.chdir(run.parents[3])
        assert _printed_and_run(capsys, ["floors", "@last"]) == []

    @pytest.mark.parametrize("command", ["sweep", "floors"])
    def test_an_older_run_is_compared_with_itself(self, tmp_path, monkeypatch, capsys, command):
        run = _store(tmp_path)
        monkeypatch.chdir(run.parents[3])
        commands = _printed_and_run(capsys, [command, "@" + OLDER])
        assert commands[1] == ["bga", "compare", "@" + OLDER, "@last"], commands

    @pytest.mark.parametrize(
        "where, what, verbs",
        [
            (NEWER, "incremental", []),
            (NEWER, "failed", ["snapshot"]),
            (NEWER, "contracts", ["snapshot"]),
            (OLDER, "incremental", ["snapshot", "compare"]),
        ],
        ids=["incremental", "failed", "contracts", "another-run-incremental"],
    )
    def test_the_compare_is_judged_against_the_run_analyzed(self, tmp_path, monkeypatch, capsys, where, what, verbs):
        run = _store(tmp_path)
        fields = {
            "incremental": {"queue_summary": {"build": {"processed": 8, "skipped": 3, "failed": 0}}},
            "failed": {"build_outcome": {"failed_elements": ["app.bst"], "failed_count": 1}},
            "contracts": {"producer": {"tool": "bga", "version": "0", "contracts": ["analyze/v1"]}},
        }[what]
        _context(run.parents[1] / where / "run", **fields)
        monkeypatch.chdir(run.parents[3])
        assert _verbs(_printed_and_run(capsys, ["sweep", "@last"])) == verbs

    def test_the_capture_says_to_start_from_an_empty_cache(self, tmp_path, monkeypatch, capsys):
        run = _store(tmp_path)
        monkeypatch.chdir(run.parents[3])
        _code, out, _said = _say(capsys, ["sweep", "@last"])
        assert "--fresh-cache" in _steps(out)[0][1], out[-600:]

    @pytest.mark.parametrize(
        "total_kb, line, offered",
        [
            (250_000, "Recommendation: memory-bound at 1 builder", False),
            (16_000_000, "Recommendation: builder-bound at 2 builders", True),
        ],
        ids=["memory-binds-first", "builders-bind"],
    )
    def test_the_step_is_the_recommended_count_or_none(self, tmp_path, monkeypatch, capsys, total_kb, line, offered):
        run = _store(tmp_path)
        header = {"schema": "host-samples/v1", "mem_total_kb": total_kb}
        (run.parent / "host-samples.jsonl").write_text(json.dumps(header) + "\n", encoding="utf-8")
        monkeypatch.chdir(run.parents[3])
        argv = ["sweep", "@last", "--plane2", str(run.parent / "plane2.json")]
        assert line in _say(capsys, argv)[1]
        assert bool(_printed_and_run(capsys, argv)) == offered

    def test_a_knee_the_envelope_says_does_not_fit_is_not_offered(self, tmp_path, monkeypatch, capsys):
        run = _store(tmp_path)
        _context(run, host_memory_mb=250, host_manifest=None)
        monkeypatch.chdir(run.parents[3])
        argv = ["sweep", "@last", "--plane2", str(run.parent / "plane2.json")]
        assert "MEMORY BINDS BEFORE THE KNEE" in _say(capsys, argv)[1]
        assert _printed_and_run(capsys, argv) == []

    @pytest.mark.parametrize("command", ["sweep", "floors"])
    def test_the_count_the_run_used_is_not_captured_again(self, tmp_path, monkeypatch, capsys, command):
        run = _store(tmp_path)
        capacities = {"PROCESS": 2, "DOWNLOAD": 10, "UPLOAD": 4}
        _context(run, resource_capacities=capacities)
        monkeypatch.chdir(run.parents[3])
        said = _say(capsys, [command, "@last"])[1]
        assert "capacity 2" in said or "Builders: 2 " in said, said[-900:]
        assert _printed_and_run(capsys, [command, "@last"]) == []

    @pytest.mark.parametrize(
        "pool, flags, build",
        [
            (
                {"builders": 12, "max_jobs": 4, "jobserver": "auto", "configured": (4, 4, "off")},
                ["--jobserver", "auto"],
                ["--builders", "12"],
            ),
            (
                {"builders": 3, "max_jobs": 4, "jobserver": "off", "configured": (4, 8, "off")},
                [],
                ["--builders", "3", "--max-jobs", "4"],
            ),
            (
                {"builders": 3, "max_jobs": 4, "jobserver": "off", "configured": (4, None, "off")},
                [],
                ["--builders", "3"],
            ),
            (
                {"builders": 2, "max_jobs": 4, "jobserver": "auto", "configured": (2, 4, "off")},
                ["--jobserver", "auto"],
                ["--builders", "2"],
            ),
        ],
    )
    def test_floors_tries_the_whole_proposed_pool(self, tmp_path, pool, flags, build):
        run = _store(tmp_path)
        _context(run, resource_capacities={"PROCESS": 2, "DOWNLOAD": 10, "UPLOAD": 4})
        steps = next_steps.floors_steps(pool, str(run), {"targets": ["all.bst"]})
        argv = ["bga", "snapshot", "--fresh-cache", *flags, "--", "bst", *build, "build", "all.bst"]
        assert steps[0]["argv"] == argv, steps
        assert bga_snapshot.create_parser().parse_args(steps[0]["argv"][2:]).jobserver == (flags or ["", "off"])[1]

    def test_with_no_recorded_target_neither_is_offered(self, tmp_path, monkeypatch, capsys):
        run = _store(tmp_path)
        identity = json.loads((run / "run-context.json").read_text(encoding="utf-8"))["run_identity"]
        _context(run, run_identity={**identity, "targets": []})
        monkeypatch.chdir(run.parents[3])
        assert _printed_and_run(capsys, ["sweep", "@last"]) == []
        assert _printed_and_run(capsys, ["floors", "@last"]) == []

    def test_another_resource_s_knee_is_no_builders_count(self, tmp_path):
        assert next_steps.sweep_steps({"DOWNLOAD": 3}, str(_store(tmp_path)), {"targets": ["all.bst"]}) == []

    @pytest.mark.parametrize("command", ["sweep", "floors"])
    def test_the_json_is_the_answer_alone(self, tmp_path, capsys, command):
        code, out, _said = _say(capsys, [command, str(_store(tmp_path)), "--format", "json"])
        assert code == 0 and "Next:" not in out and json.loads(out)


def _rekey(run, uid):
    """`uid` with another cache key: the change that made it grow (`UX-3416`: with no key moved, no `blast`)."""
    path = run / "graph.json"
    graph = json.loads(path.read_text(encoding="utf-8"))
    for element in graph["elements"]:
        if element["uid"] == uid:
            element["cache_key"] = "f" * 64
    path.write_text(json.dumps(graph), encoding="utf-8")


def _variant(run, slower=0, drop=None):
    """`run` with `app.bst`, last on the chain, `slower` seconds longer, or with `drop` never built."""
    trace = run / "trace.json"
    document = json.loads(trace.read_text(encoding="utf-8"))
    spans = {span["task_key"].split("|")[0]: span for span in document["spans"]}
    spans["app.bst"]["dur_us"] += slower * 1_000_000
    # A second, smaller grower off the chain: `codegen.bst` ends long before `core.bst`.
    spans["codegen.bst"]["dur_us"] += 2_000_000 if slower > 0 else 0
    if slower > 0:
        _rekey(run, "app.bst")
    if drop:
        gone = spans[drop]
        document["spans"].remove(gone)
        spans["app.bst"]["ts_us"] -= gone["dur_us"]
        slower = -gone["dur_us"] / 1_000_000
    spans["all.bst"]["ts_us"] = spans["app.bst"]["ts_us"] + spans["app.bst"]["dur_us"]
    trace.write_text(json.dumps(document), encoding="utf-8")
    path = run / "run-context.json"
    context = json.loads(path.read_text(encoding="utf-8"))
    context["wall_clock"]["end_us"] += int(slower * 1_000_000)
    path.write_text(json.dumps(context), encoding="utf-8")
    return run


def _copy(tmp_path, name, **change):
    shutil.copytree(MACRO, tmp_path / name)
    return str(_variant(tmp_path / name, **change))


def _scaled(run, times, extra):
    """`run` on a machine `times` slower, with `lib-a.bst` `extra` seconds longer still."""
    trace = run / "trace.json"
    document = json.loads(trace.read_text(encoding="utf-8"))
    start = min(span["ts_us"] for span in document["spans"])
    lib = next(span for span in document["spans"] if span["task_key"].startswith("lib-a.bst|"))
    after = lib["ts_us"] + lib["dur_us"]
    for span in document["spans"]:
        late = span["ts_us"] >= after
        span["ts_us"] = start + int((span["ts_us"] - start) * times) + (extra * 1_000_000 if late else 0)
        span["dur_us"] = int(span["dur_us"] * times)
    lib["dur_us"] += extra * 1_000_000
    _rekey(run, "lib-a.bst")
    trace.write_text(json.dumps(document), encoding="utf-8")
    context = json.loads((run / "run-context.json").read_text(encoding="utf-8"))
    wall = context["wall_clock"]
    wall["end_us"] = wall["start_us"] + int((wall["end_us"] - wall["start_us"]) * times) + extra * 1_000_000
    _context(run, wall_clock=wall)
    return run


def _three(tmp_path, monkeypatch, slower=0):
    """A store of three runs, the middle one `slower`; the older and the newest did the same work."""
    run = _store(tmp_path)
    middle = run.parents[1] / "20260101T120000Z"
    shutil.copytree(run.parent, middle)
    if slower:
        _variant(middle / "run", slower=slower)
    monkeypatch.chdir(run.parents[3])
    return run


def _between(run, hour, **change):
    """A copy of the newest snapshot, dated between the two."""
    snapshot = run.parents[1] / f"20260101T{hour:02d}0000Z"
    shutil.copytree(run.parent, snapshot)
    return _variant(snapshot / "run", **change) if change else snapshot / "run"


def _compared(capsys, argv, verdict):
    _code, out, _said = _say(capsys, argv)
    assert f"Verdict: {verdict}" in out, out[:900]
    return _printed_and_run(capsys, argv)


class TestCompare:
    def test_a_regression_blasts_the_largest_grower(self, tmp_path, capsys):
        base, slow = _copy(tmp_path, "base"), _copy(tmp_path, "slow", slower=20)
        assert _compared(capsys, ["compare", base, slow], "REGRESSED") == [["bga", "blast", "app.bst", slow]]

    def test_a_regression_with_plane_2_passed_looks_inside(self, tmp_path, capsys):
        base, slow = _copy(tmp_path, "base"), _copy(tmp_path, "slow", slower=20)
        argv = ["compare", base, slow, "--candidate-plane2", str(PLANE2)]
        assert _compared(capsys, argv, "REGRESSED") == [
            ["bga", "blast", "app.bst", slow],
            ["bga", "correlate", slow, str(PLANE2)],
        ]

    def test_a_regression_in_a_store_looks_inside(self, tmp_path, monkeypatch, capsys):
        run = _variant(_store(tmp_path), slower=20)
        monkeypatch.chdir(run.parents[3])
        assert _compared(capsys, ["compare", "@prev", "@last"], "REGRESSED") == [
            ["bga", "blast", "app.bst", "@" + NEWER],
            ["bga", "correlate", "@" + NEWER],
        ]

    def test_the_grower_is_the_one_above_the_median_not_the_biggest(self, tmp_path, capsys):
        base = _copy(tmp_path, "base")
        shutil.copytree(MACRO, tmp_path / "slow")
        slow = str(_scaled(tmp_path / "slow", 1.3, 4))
        argv = ["compare", base, slow, "--discount-shift", "never"]
        assert "core.bst: +5." in _say(capsys, argv)[1]
        assert _compared(capsys, argv, "REGRESSED") == [["bga", "blast", "lib-a.bst", slow]]

    def test_a_uniform_slowdown_blasts_nothing(self, tmp_path, monkeypatch, capsys):
        """UX-3777: every element x1.3, so what is left above the ratio is rounding."""
        run = _scaled(_store(tmp_path), 1.3, 0)
        monkeypatch.chdir(run.parents[3])
        argv = ["compare", "@prev", "@last", "--discount-shift", "never"]
        assert "lib-f.bst: +1.25s (4.00s -> 5.25s), residual +0.05s" in _say(capsys, argv)[1]
        assert _compared(capsys, argv, "REGRESSED") == [["bga", "correlate", "@" + NEWER]]

    @pytest.mark.parametrize(("half_width_us", "steps"), [(4_100_000, 0), (3_000_000, 1)])
    def test_the_band_of_the_baseline_runs_is_the_one_asked(self, half_width_us, steps):
        row = {"element_uid": "a.bst", "presence": "both", "delta_us": 4_000_000}
        band = {"low_us": 100_000_000 - half_width_us, "high_us": 100_000_000 + half_width_us}
        pair = types.SimpleNamespace(
            element_deltas={"rows": [row]}, baseline_metrics={"total_duration_us": 100_000_000}, baseline_band=band
        )
        assert len(next_steps._why_it_regressed(pair, str(TIMELINE), None)) == steps

    def test_a_total_that_grew_with_no_element_names_none(self, tmp_path, capsys):
        base, late = _copy(tmp_path, "base"), _copy(tmp_path, "late")
        wall = json.loads((tmp_path / "late" / "run-context.json").read_text(encoding="utf-8"))["wall_clock"]
        _context(tmp_path / "late", wall_clock={**wall, "end_us": wall["end_us"] + 20_000_000})
        assert _compared(capsys, ["compare", base, late], "REGRESSED") == []
        # UX-3777: both runs built the same elements, so none was added, removed or cached.
        assert "grew, so what moved is outside the elements' own time" in _say(capsys, ["compare", base, late])[1]

    def test_a_relative_report_runs_from_where_the_step_says(self, tmp_path, monkeypatch, capsys):
        run = _variant(_store(tmp_path), slower=20)
        (tmp_path / "elsewhere").mkdir()
        shutil.copy(PLANE2, tmp_path / "elsewhere" / "report.json")
        monkeypatch.chdir(tmp_path / "elsewhere")
        older = str(run.parents[1] / OLDER / "run")
        commands = _compared(capsys, ["compare", older, str(run), "--candidate-plane2", "report.json"], "REGRESSED")
        assert commands[1] == ["bga", "correlate", "@" + NEWER, str(tmp_path / "elsewhere" / "report.json")]

    def test_the_report_beside_the_candidate_needs_no_path(self, tmp_path, monkeypatch, capsys):
        run = _variant(_store(tmp_path), slower=20)
        monkeypatch.chdir(run.parents[3])
        argv = ["compare", "@prev", "@last", "--candidate-plane2", str(run.parent / "plane2.json")]
        assert _compared(capsys, argv, "REGRESSED")[1] == ["bga", "correlate", "@" + NEWER]

    def test_a_list_is_no_report_whatever_it_holds(self, tmp_path):
        (tmp_path / "report.json").write_text('["by_element"]', encoding="utf-8")
        assert next_steps._correlate_argv(str(TIMELINE), str(TIMELINE), str(tmp_path / "report.json")) is None

    @pytest.mark.parametrize(
        "text",
        [
            "",
            "{}",
            '{"by_element": {}}',
            '{"by_element": ["app.bst"]}',
            '{"by_element": {"app.bst": {}}, "element_attribution": {"reliable": false}}',
        ],
        ids=["empty", "no-by-element", "no-elements", "list", "unreliable"],
    )
    def test_a_report_correlate_cannot_read_is_not_offered(self, tmp_path, monkeypatch, capsys, text):
        run = _variant(_store(tmp_path), slower=20)
        (run.parent / "plane2.json").write_text(text, encoding="utf-8")
        monkeypatch.chdir(run.parents[3])
        assert _verbs(_compared(capsys, ["compare", "@prev", "@last"], "REGRESSED")) == ["blast"]

    # Both pass Plane 2, so a verdict mapped to the regressed step would have one to print.
    def test_an_improvement_asks_for_nothing(self, tmp_path, capsys):
        base, slow = _copy(tmp_path, "base"), _copy(tmp_path, "slow", slower=20)
        argv = ["compare", slow, base, "--candidate-plane2", str(PLANE2)]
        assert _compared(capsys, argv, "IMPROVED") == []

    def test_no_change_beyond_noise_asks_for_nothing(self, tmp_path, capsys):
        one, two = _copy(tmp_path, "one"), _copy(tmp_path, "two")
        argv = ["compare", one, two, "--candidate-plane2", str(PLANE2)]
        assert _compared(capsys, argv, "NO SIGNIFICANT CHANGE") == []

    def test_different_work_names_a_run_that_did_the_same(self, tmp_path, monkeypatch, capsys):
        run = _store(tmp_path)
        project = run.parents[3]
        middle = project / ".bga" / "runs" / "20260101T120000Z"
        shutil.copytree(run.parent, middle)
        _variant(middle / "run", drop="lib-f.bst")
        monkeypatch.chdir(project)
        commands = _compared(capsys, ["compare", "@prev", "@last"], "DIFFERENT WORK")
        assert commands == [["bga", "compare", "@" + OLDER, "@" + NEWER]]

    def test_an_element_the_candidate_took_from_the_cache_is_not_asked_of_the_older_run(
        self, tmp_path, monkeypatch, capsys
    ):
        """UX-3777: the older run and the newest both had `lib-f.bst` cached, and the one between built it."""
        run = _three(tmp_path, monkeypatch)
        for stamp in (OLDER, NEWER):
            _variant(run.parents[1] / stamp / "run", drop="lib-f.bst")
        argv = ["compare", "@prev", "@last"]
        assert "1 not built in the candidate (per-element" in _say(capsys, argv)[1]
        assert _compared(capsys, argv, "DIFFERENT WORK") == [["bga", "compare", "@" + OLDER, "@" + NEWER]]

    # An older run did the same work, so only the verdict keeps these from naming it.
    def test_no_change_in_a_store_names_no_pair(self, tmp_path, monkeypatch, capsys):
        _three(tmp_path, monkeypatch)
        assert _compared(capsys, ["compare", "@prev", "@last"], "NO SIGNIFICANT CHANGE") == []

    def test_an_improvement_in_a_store_names_no_pair(self, tmp_path, monkeypatch, capsys):
        _three(tmp_path, monkeypatch, slower=20)
        assert _compared(capsys, ["compare", "@prev", "@last"], "IMPROVED") == []

    def test_a_run_whose_dropped_span_hides_other_work_is_not_the_pair(self, tmp_path, monkeypatch, capsys):
        run = _store(tmp_path)
        _between(run, 12, drop="lib-f.bst")
        older = _unplaced(run.parents[1] / OLDER / "run", "lib-f.bst")
        wall = json.loads((older / "run-context.json").read_text(encoding="utf-8"))["wall_clock"]
        _context(older, wall_clock={**wall, "end_us": wall["end_us"] - 4_000_000})
        monkeypatch.chdir(run.parents[3])
        assert _compared(capsys, ["compare", "@prev", "@last"], "DIFFERENT WORK") == []
        argv = [sys.executable, "-m", "bga.cli", "compare", "@prev", "@last"]
        env = {**os.environ, "PYTHONPATH": str(REPO)}
        said = subprocess.run(argv, env=env, capture_output=True, text=True, check=True).stderr
        assert "20260102T000000Z/plane2.json" in said and OLDER not in said and "Excluding" not in said, said

    def test_runs_that_lack_an_element_are_not_counted_as_tried(self, tmp_path, monkeypatch, capsys):
        run = _store(tmp_path)
        for hour in range(1, 1 + next_steps.PAIRS_TRIED):
            _between(run, hour, drop="lib-f.bst")
        monkeypatch.chdir(run.parents[3])
        commands = _compared(capsys, ["compare", "@prev", "@last"], "DIFFERENT WORK")
        assert commands == [["bga", "compare", "@" + OLDER, "@" + NEWER]]

    @pytest.mark.parametrize("failed, offered", [(4, True), (5, False)])
    def test_only_so_many_runs_are_put_to_compare(self, tmp_path, monkeypatch, capsys, failed, offered):
        run = _store(tmp_path)
        for hour in range(1, 1 + failed):
            _context(_between(run, hour), build_outcome={"failed_elements": ["app.bst"], "failed_count": 1})
        _between(run, 12, drop="lib-f.bst")
        monkeypatch.chdir(run.parents[3])
        commands = _compared(capsys, ["compare", "@prev", "@last"], "DIFFERENT WORK")
        assert commands == ([["bga", "compare", "@" + OLDER, "@" + NEWER]] if offered else [])

    @pytest.mark.parametrize("why", ["other elements", "more elements", "other mode", "failed", "other contracts"])
    def test_different_work_passes_over_a_run_that_would_not_pair(self, tmp_path, monkeypatch, capsys, why):
        run = _store(tmp_path)
        project = run.parents[3]
        older = run.parents[1] / OLDER / "run"
        middle = project / ".bga" / "runs" / "20260101T120000Z"
        shutil.copytree(run.parent, middle)
        _variant(middle / "run", drop="lib-f.bst")
        for each in (older, middle / "run", run):
            _context(each, producer={"tool": "bga", "version": "1", "contracts": ["analyze/v2"]})
        if why == "other elements":
            _variant(older, drop="lib-e.bst")
        elif why == "more elements":
            _variant(run, drop="lib-d.bst")
            _variant(middle / "run", drop="lib-d.bst")
        elif why == "other mode":
            _context(older, queue_summary={"build": {"processed": 8, "skipped": 3, "failed": 0}})
        elif why == "failed":
            _context(older, build_outcome={"failed_elements": ["app.bst"], "failed_count": 1})
        else:
            _context(older, producer={"tool": "bga", "version": "0", "contracts": ["analyze/v1"]})
        monkeypatch.chdir(project)
        assert _compared(capsys, ["compare", "@prev", "@last"], "DIFFERENT WORK") == []

    def test_different_work_outside_a_store_names_none(self, tmp_path, capsys):
        base, more = _copy(tmp_path, "base", drop="lib-f.bst"), _copy(tmp_path, "more")
        assert _compared(capsys, ["compare", base, more], "DIFFERENT WORK") == []

    @pytest.mark.parametrize("form", ["json", "ci-comment"])
    def test_the_other_formats_carry_no_block(self, tmp_path, capsys, form):
        base, slow = _copy(tmp_path, "base"), _copy(tmp_path, "slow", slower=20)
        code, out, _said = _say(capsys, ["compare", base, slow, "--format", form])
        assert code == 0 and "Next:" not in out and "bga blast" not in out
