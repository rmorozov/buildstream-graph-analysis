"""UX-3310: every reading command opens a snapshot folder, its `run/` or a bundle file, with no project."""

import contextlib
import gzip
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import threading
import urllib.request

import pytest

from bga import bundle, run_store
from bga.cli import main

MACRO_MICRO = os.path.join(os.path.dirname(__file__), "..", "fixtures", "macro_micro")
FORMS = ("bundle", "folder", "run")

#: `A` and `B` are two captures with every member but a Plane 2 report; `P` has one.
READERS = [
    *([command, "P"] for command in ("analyze", "graph", "floors", "replay", "utilisation", "diagnostics")),
    ["analyze", "P", "-f", "json"],
    ["correlate", "P"],
    ["correlate", "P", "P"],
    ["whatif", "P", "--element", "core.bst"],
    ["whatif", "P"],
    ["sweep", "P"],
    ["blast", "core.bst", "P"],
    ["blast", "core.bst", "P", "--no-cost"],
    ["compare", "A", "B"],
    ["compare", "A", "B", "-f", "json"],
    ["cutoff", "A", "B"],
    ["cutoff", "A", "B", "-f", "json"],
    ["variant-cost", "A", "B"],
    ["cache-trend", "A", "B"],
    ["floors", "A", "--cold", "--history-dir", "B"],
    ["view", "P", "--export", "page.html"],
    ["timeline", "A"],
    ["timeline", "A", "--format", "chrome"],
    ["timeline", "A", "--planes", "1"],
    ["log-to-chrome", "A", "out.json"],
    ["run-context", "A", "out.json"],
    ["native-to-chrome", "standalone", "A", "out.json"],
    ["rebuild-set", "P", "--cut", "core.bst"],
]


def _run(argv):
    said = io.StringIO()
    with contextlib.redirect_stdout(said), contextlib.redirect_stderr(said):
        try:
            code = main(argv)
        except SystemExit as stop:
            code = stop.code
    return code or 0, said.getvalue()


@pytest.fixture(scope="module")
def captures(tmp_path_factory):
    """`{form: {letter: path}}`, in a directory with no `project.conf` above it."""
    root = tmp_path_factory.mktemp("captures")
    store = tmp_path_factory.mktemp("store") / "demo"
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        main(["gen-synthetic", "--store", str(store)])
    first, second = run_store.list_runs(str(store))
    shutil.copytree(first, root / "A")
    (root / "A" / run_store.PLANE2_NAME).unlink()  # A is the capture without a Plane 2 report
    shutil.copytree(second, root / "B")
    (root / "P").mkdir()
    shutil.copytree(os.path.join(MACRO_MICRO, "run"), root / "P" / "run")
    shutil.copy(os.path.join(MACRO_MICRO, run_store.PLANE2_NAME), root / "P" / run_store.PLANE2_NAME)
    for letter in "ABP":
        bundle.export(str(root / letter), str(root / f"{letter}.tgz"))
    return {
        "bundle": {letter: str(root / f"{letter}.tgz") for letter in "ABP"},
        "folder": {letter: str(root / letter) for letter in "ABP"},
        "run": {letter: str(root / letter / "run") for letter in "ABP"},
    }


@pytest.fixture
def elsewhere(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert run_store.project_root() is None
    return tmp_path


@pytest.mark.parametrize("form", FORMS)
@pytest.mark.parametrize("argv", READERS, ids=" ".join)
def test_the_command_reads_every_form(captures, elsewhere, form, argv):
    code, said = _run([captures[form].get(word, word) for word in argv])
    assert code == (2 if argv == ["whatif", "P"] else 0), said
    assert " Run it in " not in said
    # An unpacked copy is gone when the command ends, so nothing printed or written may name it.
    page = elsewhere / "page.html"
    assert "bga-bundle-" not in said + (page.read_text(encoding="utf-8") if page.exists() else "")


def test_a_bundle_is_read_as_the_folder_it_was_packed_from(captures, elsewhere):
    documents = [
        json.loads(_run(["whatif", captures[f]["P"], "--element", "core.bst", "-f", "json"])[1]) for f in FORMS
    ]
    # A step names the capture as it was typed (`UX-2906`).
    for form, document in zip(FORMS, documents):
        [step] = document.pop("next_steps")
        assert step["argv"] == ["bga", "blast", "core.bst", captures["run" if form == "folder" else form]["P"]]
    assert documents[0] == documents[1] == documents[2]


def test_a_printed_step_names_the_bundle_and_runs(captures, elsewhere):
    path = captures["bundle"]["P"]
    _code, said = _run(["analyze", path])
    steps = [line.split() for line in said.split("\nNext:")[1].splitlines() if line.strip().startswith("bga ")]
    assert steps and all(path in step for step in steps), said
    for step in steps:
        code, answer = _run(step[1:])
        assert code == 0, f"{step}: {answer}"


def test_the_timeline_of_a_bundle_lands_where_the_reader_is(captures, elsewhere):
    _run(["timeline", captures["bundle"]["A"]])
    assert [p.name for p in elsewhere.iterdir()] == ["A-timeline.perfetto-trace.gz"]


def test_one_bundle_named_twice_is_the_same_run(captures, elsewhere):
    path = captures["bundle"]["A"]
    code, said = _run(["compare", path, path])
    assert code != 0 and f"are the same run ({path})" in said


def test_the_unpacked_copy_is_deleted_at_exit(captures, elsewhere, monkeypatch):
    scratch = elsewhere / "scratch"
    scratch.mkdir()
    done = subprocess.run(
        [sys.executable, "-m", "bga.cli", "floors", captures["bundle"]["P"]],
        env={**os.environ, "TMPDIR": str(scratch), "PYTHONPATH": os.path.join(os.path.dirname(__file__), "..", "..")},
        capture_output=True,
        text=True,
    )
    assert done.returncode == 0, done.stderr
    assert list(scratch.iterdir()) == []


class TestWhatIsNotACaptureIsLeftAlone:
    def test_a_path_that_names_no_capture_is_returned_untouched(self, tmp_path):
        (tmp_path / "graph.json").write_text("{}")
        (tmp_path / "run").mkdir()
        for path in (str(tmp_path), str(tmp_path / "graph.json"), str(tmp_path / "absent"), "./x/../y"):
            assert run_store.resolve(path) == path
            assert run_store.resolve_plane2(path) == path
            assert run_store.snapshot_at(path) == path

    def test_a_gzipped_log_and_another_archive_are_no_bundle(self, captures, tmp_path):
        with tarfile.open(tmp_path / "other.tgz", "w:gz") as archive:
            archive.add(os.path.join(captures["folder"]["A"], "run", "graph.json"), "graph.json")
        assert not bundle.is_bundle(str(tmp_path / "other.tgz"))
        assert not bundle.is_bundle(os.path.join(captures["folder"]["A"], run_store.RAW_LOG_NAME))
        assert bundle.is_bundle(captures["bundle"]["A"])

    @pytest.mark.parametrize("kept", [20, 900])
    @pytest.mark.parametrize("command", ["analyze", "whatif", "view", "timeline", "correlate"])
    def test_a_cut_bundle_is_refused_by_name(self, captures, elsewhere, command, kept):
        cut = elsewhere / "cut.bga-bundle.tar.gz"
        with open(captures["bundle"]["A"], "rb") as whole:
            cut.write_bytes(whole.read()[:kept])
        code, said = _run([command, str(cut)])
        assert code == 2 and "cut.bga-bundle.tar.gz is " in said, said

    def test_a_bundle_that_escapes_is_refused(self, elsewhere):
        body = json.dumps({"schema": bundle.SCHEMA, "stamp": "s", "members": [{"path": "../x"}]}).encode()
        with tarfile.open(elsewhere / "bad.tgz", "w:gz") as archive:
            for name, data in ((bundle.MANIFEST_NAME, body), ("capture/../x", b"")):
                info = tarfile.TarInfo(name)
                info.size = len(data)
                archive.addfile(info, io.BytesIO(data))
        code, said = _run(["analyze", "bad.tgz"])
        assert code == 2 and "escapes the snapshot directory" in said

    @pytest.mark.parametrize("argv", [["whatif", "."], ["variant-cost", ".", "."]])
    def test_a_folder_that_is_no_run_gets_a_sentence(self, elsewhere, argv):
        code, said = _run(argv)
        assert code == 2 and "could not be read as a run" in said


def test_a_member_the_capture_never_kept_is_named(captures, elsewhere):
    for form in FORMS:
        code, said = _run(["correlate", captures[form]["A"], captures[form]["A"]])
        assert code == 2 and re.search(r"A(\.tgz|/run)? resolves to A, which has no plane2\.json", said), said


def test_a_member_that_cannot_be_read_is_named_in_the_bundle(captures, elsewhere):
    broken = elsewhere / "broken"
    shutil.copytree(captures["folder"]["P"], broken)
    (broken / run_store.PLANE2_NAME).write_text("{")
    (broken / "run" / "trace.json").write_text("{")
    bundle.export(str(broken), "broken.tgz")
    for argv in (
        ["analyze"],
        ["correlate"],
        ["whatif"],
        ["cutoff", "broken.tgz"],
        ["timeline"],
        ["view", "--export", "x"],
    ):
        code, said = _run([argv[0], "broken.tgz", *argv[1:]])
        assert code != 0 and "broken.tgz" in said and "bga-bundle-" not in said, said
    for argv in (
        ["compare", "broken.tgz", captures["bundle"]["A"]],
        ["compare", "short.tgz", "short2.tgz"],
        ["analyze", "short.tgz"],
    ):
        if not os.path.exists("short.tgz"):
            os.remove(broken / "run" / "trace.json")
            for name in ("short.tgz", "short2.tgz"):
                bundle.export(str(broken), name)
        code, said = _run(argv)
        assert code != 0 and re.search(r"(broken|short)\.tgz \(run/", said) and "bga-bundle-" not in said, said
    (broken / "run" / "trace.json").write_bytes(
        (elsewhere.__class__(captures["folder"]["P"]) / "run" / "trace.json").read_bytes()
    )
    bundle.export(str(broken), "half.tgz")
    code, said = _run(["analyze", "half.tgz"])
    assert code == 0 and "--plane2 half.tgz (plane2.json) could not be read" in said, said


def test_a_bundle_with_a_flipped_byte_is_refused(captures, elsewhere):
    whole = bytearray(open(captures["bundle"]["P"], "rb").read())
    whole[-8] ^= 1  # the stored CRC: the archive still unpacks
    (elsewhere / "flipped.tgz").write_bytes(whole)
    code, said = _run(["analyze", "flipped.tgz"])
    assert code == 2 and "flipped.tgz is truncated or corrupt" in said, said


def test_a_bundle_is_not_packed_again(captures, elsewhere):
    code, said = _run(["bundle", "--export", captures["bundle"]["P"]])
    assert code == 2 and "is a bundle already" in said


def test_a_bundle_with_no_run_says_so(captures, elsewhere):
    (elsewhere / "husk").mkdir()
    shutil.copy(os.path.join(captures["folder"]["P"], run_store.PLANE2_NAME), "husk")
    bundle.export("husk", "husk.tgz")
    code, said = _run(["analyze", "husk.tgz"])
    assert code == 2 and "husk.tgz holds no run/" in said


def test_churn_prices_from_a_bundle_and_names_it(captures, elsewhere, monkeypatch):
    for name in [name for name in os.environ if name.startswith("GIT_")]:
        monkeypatch.delenv(name)
    (elsewhere / "project.conf").write_text("name: demo\nmin-version: 2.0\nelement-path: .\n")
    (elsewhere / "core.bst").write_text("kind: manual\n")
    git = ["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid"]
    for step in (["init", "-q"], ["add", "project.conf", "core.bst"], ["commit", "-qm", "one"]):
        subprocess.run([*git, *step], check=True)
    code, said = _run(["churn", "--run", captures["bundle"]["P"], "-f", "json"])
    assert code == 0 and "bga-bundle-" not in said and captures["bundle"]["P"] in said, said


def test_a_refusal_for_what_a_bundle_lacks_names_the_bundle(captures, elsewhere):
    odd = elsewhere / "odd"
    shutil.copytree(captures["folder"]["P"], odd)
    (odd / run_store.PLANE2_NAME).write_text("{}")
    (odd / run_store.RAW_LOG_NAME).write_bytes(gzip.compress(b"no trace line\n"))
    bundle.export(str(odd), "odd.tgz")
    (odd / run_store.PLANE2_NAME).unlink()
    (odd / "run" / "graph.json").unlink()
    bundle.export(str(odd), "less.tgz")
    for argv in (
        ["correlate", "odd.tgz"],
        ["correlate", captures["bundle"]["A"]],
        ["blast", "core.bst", "less.tgz"],
        ["native-to-chrome", "standalone", "odd.tgz", "o.json"],
    ):
        code, said = _run(argv)
        assert code != 0 and ".tgz" in said and "bga-bundle-" not in said, said


def test_a_served_page_names_the_bundle(captures, elsewhere, monkeypatch):
    path, got = captures["bundle"]["P"], []

    def one_request(httpd):
        threading.Thread(target=httpd.handle_request, daemon=True).start()
        with urllib.request.urlopen(f"http://127.0.0.1:{httpd.server_port}/run.json", timeout=30) as answer:
            got.append(json.loads(answer.read()))
        raise KeyboardInterrupt

    monkeypatch.setattr("socketserver.BaseServer.serve_forever", one_request)
    _code, said = _run(["view", path, "--no-browser"])
    assert f"Serving {path} at" in said and got[0]["run"] == path, (said, got)


def test_loading_with_no_project_says_the_bundle_opens_without_one(captures, elsewhere):
    path = captures["bundle"]["A"]
    code, said = _run(["bundle", "--load", path])
    assert code == 2 and f"bga analyze {path}" in said
