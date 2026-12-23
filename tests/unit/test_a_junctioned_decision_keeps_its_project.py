"""UX-2187: a junctioned element's jobserver decision row and annotation keep its project. The shim records its
build root, the host re-keys the copied rows by the show's work directories and resolves annotations by root; a
seeded walk drives real shim processes, the copy, the join, the summary and the held tokens over the shapes."""

import json
import os
import random
import subprocess
import sys
from collections import Counter, defaultdict
from types import SimpleNamespace

import pytest
import yaml

from bga import cli
from bga.correlate import compute_jobserver_per_element
from tests.unit.test_bwrap_shim import REAL_BWRAP_ARGV
from tools import bst_native_build_tracer as tracer
from tools.bst_native_build_tracer import (
    FIELD_SEP,
    RECORD_SEP,
    _parse_jobserver_show_records,
    auth_by_root,
    forced_auth_summary,
    qualify_decisions,
    qualify_warnings,
    write_bwrap_shim,
    write_decisions_with_sandbox_make,
)
from tools.jobserver import ledger
from tools.jobserver.ledger import _credit_held, report_block
from tools.jobserver.shim_policy import build_root_key
from tools.native_trace.bwrap_shim import extract_build_root

OFF = "bga:\n  jobserver-auth: off\n"
FD = "bga:\n  jobserver-auth: fd\n"


def _record(name, root=None, subdir=None, cwd=None, public="{}", kind="cmake", raw_vars=None):
    variables = {"prefix": "/usr"}
    if root is not None:
        variables["build-root"] = root
    if subdir:
        variables["command-subdir"] = subdir
    if cwd is not None:
        variables["cwd"] = cwd
    body = raw_vars if raw_vars is not None else yaml.safe_dump(variables)
    return FIELD_SEP.join([name, kind, body, public, "[]", "[]"]) + RECORD_SEP


def _show(*records):
    return _parse_jobserver_show_records("".join(records))


def _argv(dir_arg, jobs="-j4"):
    argv = list(REAL_BWRAP_ARGV)
    argv[argv.index("JOBS") + 1] = jobs
    if dir_arg is None:
        return argv[: argv.index("--dir")] + argv[argv.index("--dir") + 2 :]
    argv[argv.index("--dir") + 1] = dir_arg
    return argv


class _Shim:
    """The written shim, run for real against a fake `bwrap`; every run appends to one decisions file."""

    def __init__(self, tmp_path):
        self.dir = tmp_path
        self.shim = write_bwrap_shim(str(tmp_path))
        fake = tmp_path / "real-bwrap"
        fake.write_text("#!/bin/sh\nexit 0\n")
        fake.chmod(0o755)
        os.mkfifo(tmp_path / "jobserver.fifo")
        self.log = tmp_path / "decisions.jsonl"
        self.env = {k: v for k, v in os.environ.items() if not k.startswith("BST_TRACE_")}
        self.env.update(
            BST_TRACE_REAL_BWRAP=str(fake),
            BST_TRACE_BIND_SRC=str(tmp_path),
            BST_TRACE_BIND_DST="/bga-trace",
            BST_TRACE_PRELOAD_SO="/bga-trace/hook.so",
            BST_TRACE_LOG_DST="/bga-trace/log",
            BST_TRACE_JOBSERVER=str(tmp_path / "jobserver.fifo"),
            BST_TRACE_PROJECT_MAX_JOBS="4",
        )

    def run(self, argv, **env):
        env = {**self.env, "BST_TRACE_JOBSERVER_DECISIONS": str(self.log), **env}
        proc = subprocess.run([sys.executable, self.shim, *argv], env=env, capture_output=True, text=True, check=False)
        assert proc.returncode == 0, proc.stderr

    def rows(self):
        text = self.log.read_text() if self.log.exists() else ""
        return [json.loads(line) for line in text.splitlines() if line.strip()]


def _table(tmp_path, content, name="by_root.json"):
    path = tmp_path / name
    path.write_text(content if isinstance(content, str) else json.dumps(content))
    return str(path)


def test_the_normalizer_keeps_dots_and_drops_empty_segments():
    assert build_root_key("//./..") == "./.."
    assert build_root_key("/buildstream//a/") == "buildstream/a"
    assert build_root_key("buildstream/p/../q") == "buildstream/p/../q"
    assert extract_build_root(["--dir", "//buildstream/./../x"]) == "buildstream/./../x"
    assert extract_build_root(["--dir", "/"]) is None


def test_the_show_parse_keys_each_work_directory():
    roots = _show(
        _record("a.bst", "/buildstream/p/a.bst"),
        _record("j.bst:a.bst", "/buildstream/q/a.bst"),
        _record("quoted.bst", raw_vars="build-root: '/buildstream/a b/quoted.bst'\n"),
        _record("dots.bst", "//buildstream/./../dots.bst"),
        _record("sub.bst", "/buildstream/p/sub.bst", subdir="x/y"),
        _record("script.bst", "/buildstream/p/script.bst", cwd="/buildstream/p/a.bst"),
        _record("rooted.bst", "/buildstream/p/rooted.bst", cwd="/"),
        _record("twin1.bst", "/buildstream/p/twin.bst"),
        _record("twin2.bst", "/buildstream/p/twin.bst"),
    )[4]
    assert roots["buildstream/p/a.bst"] == ["a.bst", "script.bst"]  # a script's cwd is its own claim
    assert roots["buildstream/q/a.bst"] == ["j.bst:a.bst"]
    assert roots["buildstream/a b/quoted.bst"] == ["quoted.bst"]
    assert roots["buildstream/./../dots.bst"] == ["dots.bst"]
    assert roots["buildstream/p/sub.bst/x/y"] == ["sub.bst"]
    assert roots["buildstream/p/twin.bst"] == ["twin1.bst", "twin2.bst"]
    assert not any("rooted.bst" in names for names in roots.values())  # a cwd that normalizes to empty claims nothing


def test_the_jobserver_show_reads_every_target(monkeypatch):
    seen = []

    def fake_run(argv, **kwargs):
        seen.append(argv)
        out = _record("a.bst", "/buildstream/p/a.bst") + _record("j.bst:a.bst", "/buildstream/q/a.bst")
        return SimpleNamespace(returncode=0, stdout=out, stderr="")

    monkeypatch.setattr(tracer.subprocess, "run", fake_run)
    kinds = tracer.read_jobserver_bst_show(".", ["bst", "build", "a.bst", "j.bst:a.bst"])[1]
    assert seen[0][-2:] == ["a.bst", "j.bst:a.bst"]
    assert kinds.build_roots == {"buildstream/p/a.bst": ["a.bst"], "buildstream/q/a.bst": ["j.bst:a.bst"]}


def test_the_row_names_its_build_root(tmp_path):
    shim = _Shim(tmp_path)
    shim.run(_argv("buildstream/acme-base/pkgs/zlib.bst"))
    shim.run(_argv("/buildstream-build"))
    shim.run(_argv("//buildstream/./../x.bst"))
    shim.run(_argv(None))
    roots = [row["build_root"] for row in shim.rows()]
    assert roots == ["buildstream/acme-base/pkgs/zlib.bst", "buildstream-build", "buildstream/./../x.bst", None]


@pytest.mark.parametrize(
    ("table", "expected"),
    [
        ({"buildstream/b/zlib.bst": "off"}, ("off", "annotation")),
        ({"buildstream/top/zlib.bst": "off"}, (None, None)),
        ({}, (None, None)),
        ("{not json", (None, None)),
        (None, (None, None)),
    ],
    ids=["own-root", "another-root", "empty-table", "unreadable", "absent-file"],
)
def test_a_by_root_table_is_the_only_table_the_shim_reads_once_set(tmp_path, table, expected):
    """The flat map names the short spelling every time; with the by-root env set it forces nothing."""
    shim = _Shim(tmp_path)
    flat = _table(tmp_path, {"zlib.bst": "fd"}, "flat.json")
    path = str(tmp_path / "gone.json") if table is None else _table(tmp_path, table)
    shim.run(_argv("buildstream/b/zlib.bst"), BST_TRACE_ELEMENT_AUTH_MAP=flat, BST_TRACE_ELEMENT_AUTH_BY_ROOT=path)
    row = shim.rows()[0]
    assert (row.get("forced_style"), row.get("forced_by")) == expected


def test_a_sandbox_with_no_dir_forces_nothing_under_a_by_root_table(tmp_path):
    shim = _Shim(tmp_path)
    shim.run(_argv(None), BST_TRACE_ELEMENT_AUTH_BY_ROOT=_table(tmp_path, {"buildstream/b/zlib.bst": "off"}))
    assert shim.rows()[0].get("forced_by") is None


def test_the_flat_map_stands_with_no_by_root_table(tmp_path):
    shim = _Shim(tmp_path)
    shim.run(_argv("buildstream/b/zlib.bst"), BST_TRACE_ELEMENT_AUTH_MAP=_table(tmp_path, {"zlib.bst": "fd"}, "f.json"))
    assert shim.rows()[0]["forced_by"] == "annotation"


def _stub_shim(monkeypatch):
    for name in ("compile_hook", "compile_token", "compile_jsgate", "probe_bwrap_shim"):
        monkeypatch.setattr(tracer, name, lambda _path: None)
    monkeypatch.setattr(tracer, "install_bwrap_shim", lambda _dir: "/usr/bin/bwrap")
    monkeypatch.setattr(tracer, "write_bwrap_shim", lambda d: os.path.join(d, "bwrap"))


def _composed_env(tmp_path, monkeypatch, roots, auth_map, jobserver=4, stale=False, deps=None, **extra):
    project = tmp_path / "proj"
    project.mkdir()
    _stub_shim(monkeypatch)
    seen = {}

    def fake_popen(cmd, cwd=None, env=None, **kw):
        seen["env"] = dict(env)
        if extra.get("jobserver_decisions_path"):  # the shim's one row, so the copy-out runs
            with open(env["BST_TRACE_JOBSERVER_DECISIONS"], "w", encoding="utf-8") as handle:
                handle.write(json.dumps({"element": "z.bst", "pid": 1, "build_root": "buildstream/p/z.bst"}) + "\n")
        for name in ("BST_TRACE_ELEMENT_AUTH_BY_ROOT", "BST_TRACE_ELEMENT_AUTH_MAP"):  # the scratch dies with the run
            if name in env:
                seen[name] = json.loads(open(env[name]).read())
        return type("P", (), {"wait": lambda self: 0})()

    monkeypatch.setattr(tracer.subprocess, "Popen", fake_popen)
    if stale:
        monkeypatch.setenv("BST_TRACE_ELEMENT_AUTH_BY_ROOT", "/stale")
        monkeypatch.setenv("BST_TRACE_ELEMENT_AUTH_MAP", "/stale")
    kinds = tracer._ElementKindsMap({"x.bst": "cmake"})
    kinds.build_roots = roots
    tracer.run_traced_build(
        str(project),
        ["bst", "build", "x.bst"],
        str(tmp_path / "t.log"),
        jobserver=jobserver,
        element_kinds=kinds,
        element_auth_map=auth_map,
        element_deps=deps,
        **extra,
    )
    return seen["env"], seen


def test_the_capture_sets_the_by_root_table_whenever_the_show_gave_roots(tmp_path, monkeypatch):
    twins = {"buildstream/p/z.bst": ["j.bst:z.bst", "k.bst:z.bst"]}
    env, tables = _composed_env(tmp_path, monkeypatch, twins, {"j.bst:z.bst": "off", "z.bst": "off"}, stale=True)
    assert tables["BST_TRACE_ELEMENT_AUTH_BY_ROOT"] == {}  # the owners disagree: no entry, and the table is still set
    assert "BST_TRACE_ELEMENT_AUTH_MAP" not in env  # an empty table must not hand the shim the flat map
    assert not env["BST_TRACE_ELEMENT_AUTH_BY_ROOT"].startswith(env["BST_TRACE_BIND_SRC"])  # no sandbox binds it


def test_the_capture_sets_the_flat_map_only_when_the_show_gave_no_roots(tmp_path, monkeypatch):
    env, tables = _composed_env(tmp_path, monkeypatch, {}, {"z.bst": "off"}, stale=True)
    assert "BST_TRACE_ELEMENT_AUTH_BY_ROOT" not in env
    assert tables["BST_TRACE_ELEMENT_AUTH_MAP"] == {"z.bst": "off"}


def test_a_capture_with_the_mode_off_sets_neither_table(tmp_path, monkeypatch):
    roots = {"buildstream/p/z.bst": ["z.bst"]}
    env, _tables = _composed_env(tmp_path, monkeypatch, roots, {"z.bst": "off"}, None, stale=True)
    assert not {"BST_TRACE_ELEMENT_AUTH_BY_ROOT", "BST_TRACE_ELEMENT_AUTH_MAP"} & set(env)


def test_a_root_maps_to_a_style_only_when_every_owner_declares_it():
    roots = {"r1": ["a", "b"], "r2": ["c", "d"], "r3": ["e", "f"], "r4": ["g"], "r5": ["h"], "r6": ["i", "k"]}
    auth = {"a": "off", "b": "off", "c": "off", "d": "fd", "e": "off", "g": "fd", "h": "keep", "i": "keep", "k": "keep"}
    assert auth_by_root(roots, auth) == {"r1": "off", "r4": "fd"}


def _row(**fields):
    return {"element": "pkgs/zlib.bst", "build_root": "buildstream/b/pkgs/zlib.bst", "kind": "cmake", **fields}


def test_a_copied_row_is_keyed_by_its_root_and_a_shared_or_missing_root_by_none():
    roots = {"buildstream/b/pkgs/zlib.bst": ["j:pkgs/zlib.bst"], "buildstream/s": ["x.bst", "y.bst"]}
    rows = [
        _row(),
        _row(build_root="buildstream/s"),
        _row(build_root="buildstream/gone"),
        _row(build_root=None),
        _row(build_root=7, element=5, project=["x"]),
    ]
    out, counts = qualify_decisions(rows, roots)
    assert [row["element"] for row in out] == ["j:pkgs/zlib.bst", None, None, None, None]
    assert [row["candidates"] for row in out[1:]] == [["x.bst", "y.bst"], [], [], []]
    assert [row["dir_tag"] for row in out] == ["pkgs/zlib.bst"] * 4 + [None]
    assert counts == {"shared": 1, "missing": 2, "rootless": 1, "kind_mismatch": 0}
    assert rows[0]["element"] == "pkgs/zlib.bst" and "dir_tag" not in rows[0]  # the input stands


def test_no_roots_leaves_every_row_as_written_and_marks_the_copy():
    rows = [_row(), _row(build_root=None)]
    out, counts = qualify_decisions(rows, {})
    assert out == [dict(row, qualified=False) for row in rows] and counts == dict.fromkeys(counts, 0)
    forged, _ = qualify_decisions([_row(candidates=["victim.bst"], dir_tag="forged")], {})
    assert "candidates" not in forged[0] and "dir_tag" not in forged[0]


def test_a_row_whose_kind_the_show_does_not_give_its_element_is_marked():
    out, counts = qualify_decisions([_row(kind="make")], {"buildstream/b/pkgs/zlib.bst": ["j:z"]}, {"j:z": "cmake"})
    assert out[0]["kind_mismatch"] is True and counts["kind_mismatch"] == 1
    assert (
        "kind_mismatch"
        not in qualify_decisions([_row()], {"buildstream/b/pkgs/zlib.bst": ["j:z"]}, {"j:z": "cmake"})[0][0]
    )


def test_the_warnings_print_each_count():
    lines = qualify_warnings({"shared": 3, "missing": 2, "rootless": 4, "kind_mismatch": 1})
    assert [line.split()[1] for line in lines] == ["3", "2", "1"]  # a rootless sandbox is no fault
    assert "shared-root" not in " ".join(qualify_warnings({})) and qualify_warnings(None) == []


def test_the_probe_is_read_by_the_shims_spelling_and_the_live_file_keeps_it(tmp_path):
    live = tmp_path / "live.jsonl"
    live.write_text(json.dumps(_row(pid=1)) + "\n")
    before = live.read_bytes()
    fifo = tmp_path / "pool" / "jobserver"
    fifo.parent.mkdir()
    (fifo.parent / "make_probe-pkgs_zlib.bst.json").write_text(
        json.dumps({"available": True, "version": "GNU Make 4.4.1\n"})
    )
    out = tmp_path / "copy.jsonl"
    counts = write_decisions_with_sandbox_make(str(live), str(out), str(fifo), {"buildstream/b/pkgs/zlib.bst": ["j:z"]})
    copied = json.loads(out.read_text())
    assert (copied["element"], copied["sandbox_make"], copied["auth_style"]) == ("j:z", "GNU Make 4.4.1", "fifo")
    assert live.read_bytes() == before and counts["shared"] == 0
    assert json.loads(before)["element"] == "pkgs/zlib.bst"  # the shim's spelling, byte for byte


def test_the_copy_prints_each_count_it_could_not_key(tmp_path, capsys):
    live = tmp_path / "live.jsonl"
    live.write_text(
        "".join(json.dumps(_row(build_root=root)) + "\n" for root in ("buildstream/s", "buildstream/s", "x"))
    )
    write_decisions_with_sandbox_make(str(live), str(tmp_path / "copy.jsonl"), None, {"buildstream/s": ["a", "b"]})
    err = capsys.readouterr().err
    assert "Warning: 2 sandbox(es) share a build root" in err and "Warning: 1 sandbox(es) ran in a build root" in err


def _forced(element, dir_tag, by="annotation", style="off", candidates=None, **rest):
    row = {"element": element, "dir_tag": dir_tag, "forced_by": by, "forced_style": style, "decision": "joined"}
    return {**row, **({"candidates": candidates} if candidates is not None else {}), **rest}


def test_the_summary_names_a_null_row_and_why_it_has_no_element():
    rows = [
        {"element": "pkgs/zlib.bst", "build_root": "buildstream/s", "forced_by": "annotation", "forced_style": "off"},
        {"element": "x.bst", "build_root": "buildstream/gone", "forced_by": "command_line", "forced_style": "fd"},
    ]
    roots = {"buildstream/s": ["j:pkgs/zlib.bst", "k:pkgs/zlib.bst"]}
    assert forced_auth_summary(rows, "fd:x.bst", {}, roots) == [
        "Jobserver auth: pkgs/zlib.bst (shared root) forced to off by its public: annotation",
        "Jobserver auth: x.bst (root not in show) forced to fd by --jobserver-auth-override",
    ]


def test_a_glob_matches_the_shims_spelling_not_the_full_name():
    row = {"element": "pkgs/glib.bst", "build_root": "buildstream/b/pkgs/glib.bst"}
    roots = {"buildstream/b/pkgs/glib.bst": ["j.bst:pkgs/glib.bst"]}
    assert forced_auth_summary([row], "off:pkgs/glib.bst;fd:nothing.bst", {}, roots) == [
        "Warning: --jobserver-auth-override glob 'nothing.bst' matched no element in this build"
    ]


def _shared_pair(**second):
    roots = {"buildstream/s": ["j:z.bst", "k:z.bst"]}
    row = {"element": "z.bst", "build_root": "buildstream/s", "decision": "joined", **second}
    return [row], roots, {"j:z.bst": "off", "k:z.bst": "fd"}


def test_an_annotation_dropped_by_a_shared_root_is_said():
    rows, roots, annotations = _shared_pair()
    lines = forced_auth_summary(rows, None, annotations, roots)
    assert len(lines) == 2 and all("was not forced by it" in line and "z.bst (shared root)" in line for line in lines)


@pytest.mark.parametrize(
    ("second", "no_inject"),
    [({"decision": "pinned"}, False), ({}, True), ({"forced_by": "command_line", "forced_style": "fd"}, False)],
    ids=["pinned", "no-inject", "command-line"],
)
def test_an_unforced_annotation_is_not_said_for_a_pin_an_inert_capture_or_the_command_line(second, no_inject):
    rows, roots, annotations = _shared_pair(**second)
    lines = forced_auth_summary(rows, None, annotations, roots, no_inject)
    assert not [line for line in lines if "was not forced" in line]


def test_an_annotation_naming_no_ran_element_or_outside_the_four_is_said_by_full_name():
    rows = [{"element": "a.bst", "build_root": "buildstream/a"}]
    roots = {"buildstream/a": ["a.bst"], "buildstream/g": ["j:gone.bst"], "buildstream/k": ["j:k.bst"]}
    lines = forced_auth_summary(rows, None, {"j:gone.bst": "off", "j:k.bst": "keep", "short.bst": "off"}, roots)
    assert lines == [
        "Warning: j:gone.bst's jobserver-auth annotation names an element this build never ran",
        "Warning: j:k.bst annotates jobserver-auth: keep, not one of fd, fifo, flto, off; ignored",
        "Warning: short.bst's jobserver-auth annotation cannot apply: its sandbox has no build directory",
    ]


def test_a_shared_root_pinned_element_is_refused_advice_and_a_missing_root_refuses_none(monkeypatch):
    seen = {}
    monkeypatch.setattr("bga.correlate.compute_max_jobs_advice", lambda *a, **kw: seen.update(kw) or {})
    analyzer = SimpleNamespace(
        read_host_samples=lambda: {"header": {}, "samples": [1]},
        graph=SimpleNamespace(elements=[]),
        normalized_tasks=[],
    )
    rows = [
        {"element": None, "decision": "pinned", "candidates": ["j:z.bst", "k:z.bst"]},
        {"element": None, "decision": "pinned", "candidates": []},
        {"element": "own.bst", "decision": "pinned"},
        {"element": None, "decision": "joined", "candidates": ["other.bst"]},
    ]
    cli._max_jobs_advice(analyzer, {"jobserver_decisions": rows})
    assert seen["pinned_elements"] == {"j:z.bst", "k:z.bst", "own.bst"}


def test_a_held_name_is_credited_to_the_element_its_one_invocation_is_keyed_to():
    held = {name: {"tokens_held_max": index} for index, name in enumerate(["twice", "own", "other", "norow", "null"])}
    invocations = {"twice": ["1", "2"], "own": ["3"], "other": ["4"], "norow": ["5"], "null": ["6"], "unseen": []}
    rows = [{"pid": 3, "element": "own"}, {"pid": 4, "element": "j:other"}, {"pid": 1, "element": "twice"}]
    rows += [{"pid": 6, "element": None, "candidates": ["a", "b"]}]
    kept, withheld = _credit_held(held, invocations, rows)
    assert kept == {"own": held["own"], "j:other": held["other"]} and withheld == 3


def test_the_reads_keep_the_invocations_each_raw_log_name_carries():
    one, two = tracer.JobserverReads(), tracer.JobserverReads()
    one.add({"pid": 1, "element": "z.bst", "invocation": "10"}, 0)
    two.add({"pid": 2, "element": "z.bst", "invocation": 11}, 1)
    two.add({"pid": 3, "element": "y.bst"}, 2)
    one.merge(two)
    assert one.invocations == {"z.bst": {"10", "11"}}


# --- the seeded walk: real shim processes, the copy, the join, the summary, the held tokens ---------------------

PREFIXES = ("", "j.bst:", "j.bst:b.bst:", "d.bst:")  # d.bst resolves to the same project as j.bst: a duplicate
PROJECTS = ("acme-os", "acme-mid", "acme-base", "acme-mid")
RELS = ("pkgs/zlib.bst", "pkgs/glib.bst", "app.bst", "a/b.bst")


def _population(rng):
    elements = []
    for prefix, project in zip(PREFIXES, PROJECTS):
        for rel in rng.sample(RELS, rng.randint(1, len(RELS))) if prefix else RELS[:2]:
            key = f"buildstream/{project}/{rel}"
            subdir = "sub/d" if rng.random() < 0.15 else None
            elements.append(
                {
                    "full": prefix + rel,
                    "rel": rel,
                    "root": "/" + key,
                    "subdir": subdir,
                    "key": key + ("/" + subdir if subdir else ""),
                    "style": rng.choice([None, None, "off", "fd"]),
                    "pinned": rng.random() < 0.15,
                    "omitted": rng.random() < 0.12,  # built, but the pre-build show did not list it
                }
            )
    taken = Counter(e["key"] for e in elements)
    for element in elements:
        element["omitted"] = element["omitted"] and taken[element["key"]] == 1  # a shared root is listed by its peer
    return elements


def _owners(elements):
    owners = defaultdict(list)
    for element in elements:
        if not element["omitted"]:
            owners[element["key"]].append(element["full"])
    return owners


def _walk(tmp_path, seed):
    rng = random.Random(seed)
    elements = _population(rng)
    public = {"off": OFF, "fd": FD, None: "{}"}
    show = _show(
        *(_record(e["full"], e["root"], e["subdir"], public=public[e["style"]]) for e in elements if not e["omitted"])
    )
    roots, flat = show[4], show[2]
    shim = _Shim(tmp_path)
    by_root = _table(tmp_path, auth_by_root(roots, flat))
    kinds = _table(tmp_path, {e["rel"] + ("/sub/d" if e["subdir"] else ""): "cmake" for e in elements}, "k.json")
    runs = []
    for element in elements:
        failed = rng.random() < 0.1  # the decision write fails: the sandbox runs and leaves no row
        before = len(shim.rows())
        dir_arg = "buildstream/" + element["key"].split("/", 1)[1]
        shim.run(
            _argv(dir_arg, "-j1" if element["pinned"] else "-j4"),
            BST_TRACE_ELEMENT_AUTH_BY_ROOT=by_root,
            BST_TRACE_ELEMENT_AUTH_MAP=_table(tmp_path, flat, "flat.json"),
            BST_TRACE_ELEMENT_KINDS=kinds,
            **({"BST_TRACE_JOBSERVER_DECISIONS": str(tmp_path / "nowhere" / "d.jsonl")} if failed else {}),
        )
        runs.append((element, len(shim.rows()) > before))
    return elements, runs, show, shim


def _spelling(element):
    return "/".join(element["key"].split("/")[2:])


@pytest.mark.parametrize("seed", range(8))
def test_a_seeded_walk_keys_every_row_to_the_uid_that_alone_owns_its_root(tmp_path, seed):
    elements, runs, show, shim = _walk(tmp_path, seed)
    roots, flat, owners = show[4], show[2], _owners(elements)
    live = shim.log.read_bytes() if shim.log.exists() else b""
    out = tmp_path / "copy.jsonl"
    fifo = str(tmp_path / "jobserver.fifo")
    counts = write_decisions_with_sandbox_make(str(shim.log), str(out), fifo, roots, tracer._parse_element_kinds(""))
    assert shim.log.read_bytes() == live, "the live decisions file is the shim's, byte for byte"
    copied = iter(read_rows(out))
    pairs = [(index, element, next(copied)) for index, (element, wrote) in enumerate(runs) if wrote]
    declared = {e["full"]: e["style"] for e in elements if not e["omitted"]}
    for _index, element, row in pairs:
        peers = owners.get(element["key"], [])
        alone = peers == [element["full"]]
        assert row["element"] == (element["full"] if alone else None), (seed, element["full"], row)
        assert row["dir_tag"] == _spelling(element)
        if row["element"] is None:
            assert row["candidates"] == peers  # `[]` when the show did not list the root
        styles = {declared[name] for name in peers}
        agreed = styles.pop() if len(styles) == 1 else None
        forced = agreed in ("off", "fd") and not element["pinned"]
        assert (row.get("forced_by") == "annotation") == forced, (seed, element["full"], row, peers)
    assert counts["shared"] == sum(1 for *_x, row in pairs if row["element"] is None and row["candidates"])
    assert counts["missing"] == sum(1 for *_x, row in pairs if row["element"] is None and row["candidates"] == [])
    uids = sorted({e["full"] for e in elements})
    joined = compute_jobserver_per_element(uids, [row for *_x, row in pairs])
    keyed = {row["element"] for *_x, row in pairs if row["element"]}
    for uid in uids:
        if uid in keyed:  # a keyed row is its own sandbox's, so no uid reads another's decision
            assert joined[uid]["joined"] in ("yes", "pinned"), (seed, uid)
        else:  # a null row, a failed write or a root the show lacks joins no uid
            assert joined[uid]["joined"] == "unknown_kind", (seed, uid)
    _check_the_held_tokens(runs, pairs, seed)
    lines = forced_auth_summary(read_rows(shim.log), None, flat, roots)
    forced = {tracer._row_label(row) for *_x, row in pairs if row.get("forced_by")}
    assert {line.split(" forced to ")[0].split(": ", 1)[1] for line in lines if line.startswith("Jobserver")} == forced


def _check_the_held_tokens(runs, pairs, seed):
    """A name is credited to the element its one invocation's copied row names; two invocations, a null or no row withhold it."""
    invocations = defaultdict(list)
    for index, (element, _wrote) in enumerate(runs):
        invocations[_spelling(element)].append(str(index))
    rows = [dict(row, pid=index) for index, _e, row in pairs]
    invocations_held = {name: {"tokens_held_max": 1} for name in invocations}
    kept, _withheld = _credit_held(invocations_held, invocations, rows)
    keyed = {str(row["pid"]): row["element"] for row in rows}
    expected = {keyed[ids[0]] for ids in invocations.values() if len(ids) == 1 and keyed.get(ids[0])}
    assert set(kept) == expected, (seed, sorted(kept), sorted(expected))
    for name, ids in invocations.items():
        if len(ids) == 1 and keyed.get(ids[0]):
            assert kept[keyed[ids[0]]] is invocations_held[name], (seed, name)


def read_rows(path):
    return [json.loads(line) for line in open(path).read().splitlines() if line.strip()]


def test_a_rootless_row_is_counted_apart_and_a_sandbox_written_owner_list_is_dropped():
    roots = {"buildstream/b/pkgs/zlib.bst": ["j:pkgs/zlib.bst"]}
    forged = _row(candidates=["evil.bst"], dir_tag="evil.bst")
    out, counts = qualify_decisions([forged, _row(build_root=None, candidates=["evil.bst"])], roots)
    assert out[0]["element"] == "j:pkgs/zlib.bst" and "candidates" not in out[0]
    assert out[0]["dir_tag"] == "pkgs/zlib.bst" and out[1]["candidates"] == []
    assert counts["rootless"] == 1 and counts["missing"] == 0


def test_a_pid_two_rows_carry_credits_no_one_and_a_failed_ledger_read_does_not_crash(tmp_path, monkeypatch):
    held = {"z": {"tokens_held_max": 2}}
    rows = [{"pid": 7, "element": "j:z"}, {"pid": 7, "element": "k:z"}]
    assert _credit_held(held, {"z": ["7"]}, rows) == ({}, 1)
    path = tmp_path / "ledger.jsonl"
    path.write_text("")
    monkeypatch.setattr(ledger, "summarize_jobserver_tokens_by_element", lambda *a: (None, None))
    capture = dict.fromkeys(("jobserver_status_path", "plan_path", "broker_status_path"))
    capture |= {"jobserver": 4, "jobserver_seed": 3, "jobserver_auth": "fd", "jobserver_pool_mode": "fixed"}
    capture |= {"capacity": 4, "jobserver_ledger_path": str(path), "element_kinds_present": True}
    capture |= {"jobserver_decisions_path": None, "jobserver_wrappers": [], "held_invocations": {"z": ["7"]}}
    block = report_block(capture)
    assert block["jobserver_tokens_by_element"] is None and "jobserver_tokens_withheld" not in block


def test_an_annotation_read_through_the_show_warns_for_neither_spelling():
    roots = {"buildstream/lib/zlib.bst": ["lib.bst:zlib.bst"]}
    auth = tracer._with_short_names({"lib.bst:zlib.bst": "fifo"}, ["lib.bst:zlib.bst"])
    assert auth == {"lib.bst:zlib.bst": "fifo", "zlib.bst": "fifo"}
    rows = [{"element": "lib.bst:zlib.bst", "build_root": "buildstream/lib/zlib.bst", "forced_by": "annotation"}]
    rows[0]["forced_style"] = "fifo"
    assert not [
        line
        for line in forced_auth_summary(rows, None, tracer.annotations_by_name(auth, ["lib.bst:zlib.bst"]), roots)
        if line.startswith("Warning")
    ]
    lone = [line for line in forced_auth_summary(rows, None, {"zlib.bst": "off"}, roots) if line[:8] == "Warning:"]
    assert lone == ["Warning: zlib.bst's jobserver-auth annotation cannot apply: its sandbox has no build directory"]


def _warnings(show, rows, glob=None):
    _, _, auth, deps, roots = show
    lines = forced_auth_summary(rows, glob, tracer.annotations_by_name(auth, deps), roots, False)
    return [line for line in lines if line.startswith("Warning")]


def test_annotated_twins_read_through_the_show_warn_once_for_the_one_with_no_build_directory():
    twins = _show(
        _record("j.bst:zlib.bst", root="/buildstream/lib/zlib.bst", public=FD),
        _record("zlib.bst", kind="stack", public=FD),
    )
    forced = [{"element": "zlib.bst", "build_root": "buildstream/lib/zlib.bst", "forced_by": "annotation"}]
    forced[0]["forced_style"] = "fd"
    no_dir = "Warning: {}'s jobserver-auth annotation cannot apply: its sandbox has no build directory"
    assert _warnings(twins, forced) == [no_dir.format("zlib.bst")]  # the top-level twin's own annotation
    rootless = _show(_record("j.bst:zlib.bst", kind="stack", public=FD), _record("app.bst", root="/buildstream/app"))
    assert _warnings(rootless, []) == [no_dir.format("j.bst:zlib.bst")]  # never again as its short alias


def test_with_no_roots_a_sandbox_written_dir_tag_matches_no_glob():
    rows = [{"element": "app.bst", "pid": 7, "decision": "pinned", "dir_tag": "forged"}]
    lines = forced_auth_summary(rows, "fifo:forg*", None, {})
    assert lines == ["Warning: --jobserver-auth-override glob 'forg*' matched no element in this build"]


def test_the_capture_hands_the_summary_every_element_the_show_named(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(tracer, "forced_auth_summary", lambda *args: calls.append(args) or [])
    roots, deps = {"buildstream/p/z.bst": ["j.bst:z.bst"]}, {"j.bst:z.bst": [], "y.bst": []}
    copies = []
    monkeypatch.setattr(tracer, "write_decisions_with_sandbox_make", lambda *args: copies.append(args))
    auth = {"j.bst:z.bst": "off", "z.bst": "off", "y.bst": "fd"}
    dest = str(tmp_path / "decisions.jsonl")
    _composed_env(tmp_path, monkeypatch, roots, auth, deps=deps, no_inject=True, jobserver_decisions_path=dest)
    assert calls[0][2] == {"j.bst:z.bst": "off", "y.bst": "fd"} and calls[0][3:] == (roots, True)  # no shim alias
    assert copies[0][1] == dest and copies[0][3:] == (roots, {"x.bst": "cmake"})


def test_two_names_keyed_to_one_element_are_both_withheld_in_either_order():
    held = {"m": {"tokens_held_max": 1}, "n": {"tokens_held_max": 2}}
    rows = [{"pid": 1, "element": "j:z"}, {"pid": 2, "element": "j:z"}]
    for order in (held, dict(reversed(held.items()))):
        assert _credit_held(order, {"m": ["1"], "n": ["2"]}, rows) == ({}, 2)


def test_the_report_credits_a_held_name_to_its_rows_element(tmp_path, monkeypatch):
    path, decisions = tmp_path / "ledger.jsonl", tmp_path / "decisions.jsonl"
    path.write_text("")
    decisions.write_text(json.dumps({"pid": 5, "element": "j.bst:z.bst"}) + "\n")
    monkeypatch.setattr(ledger, "summarize_jobserver_tokens_by_element", lambda *a: ({"z.bst": {"n": 3}}, 0))
    capture = dict.fromkeys(("jobserver_status_path", "plan_path", "broker_status_path"))
    capture |= {"jobserver": 4, "jobserver_seed": 3, "jobserver_auth": "fd", "jobserver_pool_mode": "fixed"}
    capture |= {"capacity": 4, "jobserver_ledger_path": str(path), "element_kinds_present": True}
    capture |= {
        "jobserver_decisions_path": str(decisions),
        "jobserver_wrappers": [],
        "held_invocations": {"z.bst": ["5"]},
    }
    block = report_block(capture)
    assert block["jobserver_tokens_by_element"] == {"j.bst:z.bst": {"n": 3}} and block["jobserver_tokens_withheld"] == 0
