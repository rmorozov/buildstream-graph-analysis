"""UX-3702, UX-3703: an unknown command lists every command, and `--format json` never fails with an empty stdout."""

import json
import os
import pathlib
import subprocess
import sys

import pytest

from bga import cli, exceptions, needs, refusal, schemas, tools_dispatch

REPO = pathlib.Path(__file__).resolve().parents[2]
GOLDEN = str(REPO / "tests/fixtures/golden/mixed_task_kinds")
MACRO = str(REPO / "tests/fixtures/macro_micro/run")
GONE = "/nonexistent/run"

#: One way to fail per kind of command and of failure, with the exit code it leaves with.
REFUSED = {
    "native, wrong path": (["analyze", GONE], 1),
    "native, a store name with no store": (["whatif", "@last", "--element", "a.bst"], 2),
    "native, usage": (["sweep", GOLDEN, "--no-such-flag"], 1),
    "a name that is not there": (["cutoff", GONE, GONE], None),
    "a tool that replaces its streams": (["snapshot", "--list", "--project", GONE], 2),
    "a tool": (["cache-logs", GONE], 1),
    "a tool's usage": (["view", GONE, "--no-such-flag"], 2),
    "unknown command": (["analyse", GONE], 1),
}


def _leaves(argv):
    try:
        return cli.main(argv)
    except SystemExit as stop:
        return stop.code


def _shell(argv, stdout, unbuffered=""):
    env = {**os.environ, "PYTHONPATH": str(REPO), "PYTHONUNBUFFERED": unbuffered}
    return subprocess.run([sys.executable, "-m", "bga.cli", *argv], stdout=stdout, stderr=subprocess.PIPE, env=env)


class TestAnUnknownCommand:
    def test_the_list_is_every_command(self, capsys):
        assert _leaves(["frobnicate"]) == exceptions.EXIT_CODES["general error"]
        said = capsys.readouterr().err
        [listed] = [line for line in said.splitlines() if line.startswith("Commands: ")]
        assert listed.removeprefix("Commands: ").split(", ") == sorted(needs.NEEDS)
        assert "Did you mean" not in said

    @pytest.mark.parametrize("typed, meant", [("snapsot", "snapshot"), ("analyse", "analyze"), ("veiw", "view")])
    def test_a_near_name_is_offered(self, capsys, typed, meant):
        _leaves([typed])
        assert f"Did you mean `bga {meant}`" in capsys.readouterr().err

    @pytest.mark.parametrize("command", [*needs.NEEDS, *needs.RENAMED])
    def test_a_known_name_is_not_refused(self, command):
        cli._refuse_unknown_command(cli.create_parser(), [command])


class TestJsonThatCannotAnswer:
    @pytest.mark.parametrize("kind", REFUSED)
    def test_says_why_on_stdout(self, capsys, tmp_path, monkeypatch, kind):
        monkeypatch.chdir(tmp_path)
        argv, expected = REFUSED[kind]
        code = _leaves([*argv, "--format", "json"])
        said = capsys.readouterr()
        document = json.loads(said.out)
        assert set(document) == {"schema", *schemas.schema(schemas.REFUSAL)["required"]}
        assert document["schema"] == schemas.REFUSAL
        assert document["exit_code"] == code and code == (expected or code) and code
        assert document["refused"] == ("general_error" if "usage" in kind else refusal.CODES[code])
        assert document["reason"] and document["reason"] in said.err
        assert "usage:" not in document["reason"]

    def test_the_reason_leaves_out_what_was_read(self, capsys):
        assert _leaves(["compare", GOLDEN, MACRO, "--format", "json"]) == 6
        said = capsys.readouterr()
        assert said.err.startswith("Plane 2: ")
        document = json.loads(said.out)
        assert document["refused"] == "mismatched_runs" and document["reason"].startswith("Refusing to compare")

    @pytest.mark.parametrize("kind", REFUSED)
    def test_text_stays_text(self, capsys, tmp_path, monkeypatch, kind):
        monkeypatch.chdir(tmp_path)
        assert _leaves(REFUSED[kind][0])
        assert capsys.readouterr().out == ""

    def test_a_document_is_never_followed_by_a_refusal(self, capsys):
        """`blast` on a name that is not there exits 2 and its own document says so."""
        code = _leaves(["blast", "no-such.bst", GOLDEN, "--format", "json"])
        assert code == 2
        assert json.loads(capsys.readouterr().out)["schema"] == schemas.BLAST

    @pytest.mark.parametrize(
        "argv, asked",
        [
            (["analyze", "r", "--format", "json"], True),
            (["analyze", "r", "--format=json"], True),
            (["cache-logs", "r", "-f", "json"], True),
            (["analyze", "r", "-df", "json"], True),
            (["analyze", "r", "-qfjson"], True),
            (["analyze", "r", "--form", "json"], True),
            (["analyze", "r", "--forma=json"], True),
            (["analyze", "r", "-f", "json", "-o/tmp/f"], False),
            (["analyze", "r", "-f", "json", "--out", "f"], False),
            (["analyze", "r", "--format", "text"], False),
            (["analyze", "r", "--format=text", "json"], False),
            (["analyze", "json"], False),
            (["analyze", "r", "-f", "json", "-o", "f"], False),
            (["analyze", "r", "-f", "json", "--output=f"], False),
            (["snapshot", "--format", "json", "--", "bst", "build"], False),
            (["wrap", ".", "log", "--", "mine", "--format", "json"], False),
        ],
    )
    def test_when_stdout_is_a_json_document(self, argv, asked):
        """With `-o` the document goes to the file; after `--` stdout is the wrapped build's."""
        assert refusal.asked(argv) is asked


class TestTheStreamStaysWhatItWas:
    @pytest.mark.parametrize("unbuffered", ["", "1"])
    @pytest.mark.parametrize(
        "argv, code",
        [
            (["snapshot", "--list", "--project", GONE], 2),
            (["analyze", GONE], 1),
            (["sweep", GOLDEN, "--no-such-flag"], 1),
            (["view", GONE, "--no-such-flag"], 2),
        ],
    )
    def test_a_reader_that_left_does_not_turn_a_refusal_into_success(self, argv, code, unbuffered):
        read, write = os.pipe()
        os.close(read)
        try:
            done = _shell([*argv, "--format", "json"], write, unbuffered)
        finally:
            os.close(write)
        assert done.returncode == code
        assert b"Traceback" not in done.stderr and b"BrokenPipe" not in done.stderr

    def test_doctor_keeps_its_verdict_when_the_reader_left(self, tmp_path):
        """Its exit code is the answer; `verdict` is what keeps it."""
        read, write = os.pipe()
        os.close(read)
        try:
            text, asked = (_shell(["doctor", *more], write).returncode for more in ([], ["--format", "json"]))
        finally:
            os.close(write)
        assert asked == text

    def test_a_taken_descriptor_counts_as_written(self):
        """A command that hands stdout's descriptor to a child is not followed by a second document."""
        with open(os.devnull, "w") as sink:
            stream = refusal._Watched(sink)
            assert not stream.wrote
            stream.fileno()
            assert stream.wrote

    @pytest.mark.parametrize("unbuffered", ["", "1"])
    def test_a_full_disk_leaves_the_code_text_leaves(self, unbuffered):
        """The answer is larger than the stream's buffer, so the command itself meets the error."""
        codes = []
        for form in ("text", "json"):
            with open("/dev/full", "wb") as full:
                codes.append(_shell(["analyze", MACRO, "--format", form], full, unbuffered).returncode)
        assert codes == [2, 2]

    @pytest.mark.parametrize("unbuffered", ["", "1"])
    @pytest.mark.parametrize("argv, code", [(["whatif", GOLDEN], 1), (["snapshot", "--list", "--project", GONE], 2)])
    def test_a_full_disk_is_named(self, argv, code, unbuffered):
        with open("/dev/full", "wb") as full:
            done = _shell([*argv, "--format", "json"], full, unbuffered)
        assert done.returncode == code
        assert b"standard output refused a write" in done.stderr and b"Traceback" not in done.stderr


def test_the_guide_names_each_code():
    """UX-1792, UX-1900: a script can look up what `refused` may say."""
    guide = (REPO / "docs/guides/json-contracts.md").read_text(encoding="utf-8")
    section = guide.split("### `refusal/v1`", 1)[1].split("\n#", 1)[0]
    source = (REPO / "bga/cli.py").read_text(encoding="utf-8")
    own = {part.split('"', 1)[0] for part in source.split('refusal.document("')[1:]}
    assert own == {"no_plane2_report"}
    for code in {*own, *refusal.CODES.values()} - {"interrupted"}:
        assert f"`{code}`" in section, code
    assert set(tools_dispatch.TOOL_ALIASES)  # the tools print it too
