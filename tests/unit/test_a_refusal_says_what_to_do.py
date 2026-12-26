"""UX-3702, UX-3703: an unknown command lists every command, and `--format json` never fails with an empty stdout."""

import contextlib
import fcntl
import io
import json
import os
import pathlib
import select
import signal
import socket
import subprocess
import sys
import time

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
            (["analyze", "r", "--format", "json-brief"], True),
            (["analyze", "r", "-fjson-brief"], True),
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
            (["snapshot", "--format", "json", "--", "prune"], False),
            (["snapshot", "--format", "json", "--"], True),
            (["snapshot", "--list", "--format", "json", "--", "x"], True),
            (["analyze", "--format", "json", "--", "r"], True),
            (["analyze", "--format", "json", "--", "-o"], True),
            (["analyze", "--", "r", "--format", "json"], False),
            (["capture", "run", "--format", "json", "--", "bst"], False),
            (["wrap", ".", "log", "--", "mine", "--format", "json"], False),
        ],
    )
    def test_when_stdout_is_a_json_document(self, argv, asked):
        """With `-o` the document goes to the file; only the options before a `--` count."""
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

    def test_a_look_at_the_descriptor_is_no_answer(self, capfd, monkeypatch):
        """Python 3.14's argparse asks each stream's descriptor whether to colour, so every refusal lost its document."""

        def looks():
            return sys.stdout.fileno() and 2

        assert refusal.run(["analyze", "--format", "json"], looks, lambda: None) == 2
        assert json.loads(capfd.readouterr().out)["exit_code"] == 2

    @pytest.mark.parametrize("unbuffered", ["", "1"])
    def test_a_full_disk_leaves_the_code_text_leaves(self, unbuffered):
        """The answer is larger than the stream's buffer, so the command itself meets the error; 3.14's holds the text."""
        codes = []
        for form in ("text", "json"):
            with open("/dev/full", "wb") as full:
                codes.append(_shell(["analyze", MACRO, "--format", form], full, unbuffered).returncode)
        held = not unbuffered and io.DEFAULT_BUFFER_SIZE > 65_536
        assert codes == [120 if held else 2, 2]

    @pytest.mark.parametrize("unbuffered", ["", "1"])
    @pytest.mark.parametrize(
        "argv, code", [(["whatif", GOLDEN, "--element", "base.bst"], 1), (["snapshot", "--list", "--project", GONE], 2)]
    )
    def test_a_full_disk_is_named(self, argv, code, unbuffered):
        with open("/dev/full", "wb") as full:
            done = _shell([*argv, "--format", "json"], full, unbuffered)
        assert done.returncode == code
        assert b"standard output refused a write" in done.stderr and b"Traceback" not in done.stderr

    @pytest.mark.parametrize("listed, apart", [(600, False), (600, True), (0, False)])
    def test_an_interrupt_ends_a_wait_for_a_reader_that_stopped(self, tmp_path, listed, apart):
        """Codex on PR 550: 600 runs fill the pipe with the list; with none, stderr fills it and nothing follows it."""
        (tmp_path / "project.conf").write_text("name: x\n")
        for at in range(listed):
            (tmp_path / f".bga/runs/20260101T{at // 60:04d}{at % 60:02d}Z/run").mkdir(parents=True)
        words = ["snapshot", "--list", "--format", "json"]
        loud = (
            "" if listed else "import tools.bga_snapshot as s; s.why_the_project_is_not_one = lambda *_: 'x' * 99999;"
        )
        program = f"import sys; from bga.cli import main; {loud} sys.exit(main({words}))"
        reader, writer = os.pipe()
        try:
            run = subprocess.Popen(
                [sys.executable, "-c", program],
                cwd=tmp_path,
                env={**os.environ, "PYTHONPATH": str(REPO)},
                stdout=writer,
                stderr=subprocess.PIPE if apart else writer,
            )
            try:
                poll = select.poll()
                poll.register(writer, select.POLLOUT)
                end = time.monotonic() + 30
                while poll.poll(0) and time.monotonic() < end:
                    time.sleep(0.05)
                assert not poll.poll(0) and run.poll() is None, "the pipe never filled"
                run.send_signal(signal.SIGINT)
                with contextlib.suppress(subprocess.TimeoutExpired):
                    run.wait(4)  # past the second in which a further signal is dropped
                run.send_signal(signal.SIGINT)
                assert run.wait(5) == 130
                assert not apart or b"(its reader stopped reading)" in run.stderr.read()
            finally:
                run.kill()
                run.wait()
        finally:
            os.close(reader)
            os.close(writer)

    def test_a_signal_gets_no_document(self, tmp_path):
        """The guide says so, and a write after the capture gave its signals back could hang or end in a traceback."""
        (tmp_path / "project.conf").write_text("name: x\n")
        loud = "import os, signal, time, tools.bga_snapshot as s; s.why_the_project_is_not_one = lambda *_: os.kill(os.getpid(), signal.SIGINT) or time.sleep(9)"
        program = (
            f"import sys; from bga.cli import main; {loud}; sys.exit(main(['snapshot', '--list', '--format', 'json']))"
        )
        env = {**os.environ, "PYTHONPATH": str(REPO)}
        done = subprocess.run([sys.executable, "-c", program], cwd=tmp_path, env=env, capture_output=True, timeout=60)
        assert (done.returncode, done.stdout) == (130, b"") and b"Traceback" not in done.stderr

    def test_one_full_disk_under_both_streams_leaves_the_code(self, tmp_path):
        env = {name: value for name, value in os.environ.items() if name != "PYTHONUNBUFFERED"}
        words = [sys.executable, "-m", "bga.cli", "snapshot", "--list", "--project", GONE, "--format", "json"]
        with open("/dev/full", "wb") as full:
            done = subprocess.run(
                words, cwd=tmp_path, env={**env, "PYTHONPATH": str(REPO)}, stdout=full, stderr=full, timeout=60
            )
        assert done.returncode == 2

    @pytest.mark.parametrize(
        "argv, said",
        [
            (["snapshot", "--format", "json", "sh", "-c", "exit 3"], False),
            (["snapshot", "sh", "--format", "json"], False),
            (["wrap", "sh", "--format", "json"], False),
            (["reuse", "sh", "--format", "json"], False),
            (["capture", "run", "sh", "--format", "json"], False),
            (["snapshot", "--format", "json", "prune"], True),
            (["snapshot", "--format", "json", "--no-such-flag"], True),
            (["snapshot", "--format", "json"], True),
            (["snapshot", "--list", "--format", "json"], True),
            (["snapshot", "--list", "--format", "json", "extra"], True),
            (["snapshot", "--aggregate", "--format", "json", "extra"], True),
            (["snapshot", "--capacity", "1", "--format", "json", "extra"], True),
            (["snapshot", "--prune", "--format", "json", "extra"], True),
            (["snapshot", "--bundles", "", "--format", "json", "extra"], True),
        ],
        ids=lambda value: " ".join(value) if isinstance(value, list) else "",
    )
    def test_a_build_spelled_without_a_dash_dash_keeps_its_stdout(self, argv, said, capsys):
        assert refusal.asked(argv) == said and capsys.readouterr() == ("", "")

    def test_a_capture_that_printed_its_answer_gets_no_second_document(self, tmp_path):
        """The watch sees what goes through the capture's layer: here an answer, then exit 2."""
        (tmp_path / "project.conf").write_text("name: x\n")
        loud = "import tools.bga_snapshot as s; s.why_the_project_is_not_one = lambda *_: print('{}') or 'no'"
        program = (
            f"import sys; from bga.cli import main; {loud}; sys.exit(main(['snapshot', '--list', '--format', 'json']))"
        )
        env = {**os.environ, "PYTHONPATH": str(REPO)}
        done = subprocess.run([sys.executable, "-c", program], cwd=tmp_path, env=env, capture_output=True, timeout=60)
        assert (done.returncode, done.stdout, done.stderr) == (2, b"{}\n", b"no\n")


SAYS_NO = ["snapshot", "--list", "--project", GONE]
PAIR = [str(REPO / "tests/fixtures/cutoff_pair" / name) for name in ("before", "comment")]


class TestEveryPairOfStreams:
    """The breaker's second pass: the exit code is the command's own, and a good answer arrives, whatever either stream is."""

    @staticmethod
    @contextlib.contextmanager
    def _stream(kind):
        """What a command is given as one stream; `None` is a closed one."""
        if kind in ("closed", "/dev/full", "/dev/null"):
            with contextlib.nullcontext() if kind == "closed" else open(kind, "wb") as there:
                yield there
            return
        reader, writer = os.pipe()
        if kind == "no reader":
            os.close(reader)
        else:
            os.set_blocking(writer, False)
            with contextlib.suppress(BlockingIOError):
                while True:
                    os.write(writer, b"#" * 4096)
            os.set_blocking(writer, True)
        yield writer
        os.close(writer)
        if kind != "no reader":
            os.close(reader)

    def _left(self, words, stdout, stderr, unbuffered=""):
        def close():
            for fd, given in ((1, stdout), (2, stderr)):
                if given is None:
                    os.close(fd)

        words = [sys.executable, "-m", "bga.cli", *words, "--format", "json"]
        env = {**os.environ, "PYTHONPATH": str(REPO), "PYTHONUNBUFFERED": unbuffered}
        return subprocess.run(words, env=env, stdout=stdout, stderr=stderr, preexec_fn=close, timeout=30).returncode

    @pytest.mark.parametrize("err", ["/dev/null", "closed", "/dev/full", "no reader"])
    @pytest.mark.parametrize("out", ["/dev/null", "/dev/full", "nobody reads", "no reader"])
    def test_a_refusal_keeps_its_code_and_waits_for_nobody(self, out, err):
        with self._stream(out) as stdout, self._stream(err) as stderr:
            assert [self._left(SAYS_NO, stdout, stderr, unbuffered) for unbuffered in ("", "1")] == [2, 2]

    @pytest.mark.parametrize("out", ["/dev/full", "nobody reads", "no reader"])
    def test_so_does_one_with_both_on_one_file(self, out):
        """A native command too; there a stderr nobody reads holds it as it holds text."""
        with self._stream(out) as both:
            if out != "nobody reads":
                assert self._left(SAYS_NO, both, both) == 2
            if out == "/dev/full":
                assert self._left(["compare", *PAIR], both, both) == 6

    # Buffered, a full disk under stderr fails the interpreter's own flush at exit: 120, as for text.
    @pytest.mark.parametrize("err, unbuffered", [("closed", ""), ("closed", "1"), ("/dev/full", "1")])
    def test_a_good_answer_outlives_its_stderr(self, tmp_path, err, unbuffered):
        with self._stream(err) as stderr, open(tmp_path / "answer", "wb") as answer:
            assert self._left(["analyze", MACRO], answer, stderr, unbuffered) == 0
        assert json.loads((tmp_path / "answer").read_bytes())["schema"] == schemas.ANALYZE

    @pytest.mark.parametrize("unread, arrives", [(0, True), (9, True), (None, False)])
    @pytest.mark.parametrize("kind", ["pipe", "socket", "terminal"])
    def test_it_waits_for_nobody_and_arrives_whole_or_not_at_all(self, kind, unread, arrives):
        if kind == "socket":
            near, far = (end.detach() for end in socket.socketpair())
        else:
            near, far = os.pipe() if kind == "pipe" else os.openpty()
        os.set_blocking(far, False)
        if arrives:
            os.write(far, b"#" * unread)
        else:
            room = select.poll()
            room.register(far, select.POLLOUT)
            while room.poll(300):  # the kernel makes room in a terminal again a moment after it was full
                with contextlib.suppress(BlockingIOError):
                    os.write(far, b"#" * 512)
        os.set_blocking(far, True)
        with os.fdopen(far, "w") as stream:
            out, start = refusal._Watched(stream), time.monotonic()
            refusal._print(2, out, ["Error: " + "why " * 9])
            assert time.monotonic() - start < 1
            os.set_blocking(near, False)
            got = b""
            with contextlib.suppress(BlockingIOError):
                while True:
                    got += os.read(near, 65_536)
        os.close(near)
        assert b"refusal/v1" in got if arrives else set(got) == set(b"#"), got[-300:]
        if arrives:
            assert json.loads(got[unread:])["exit_code"] == 2

    @pytest.mark.parametrize("said", ["short", "x" * 99_999, "\N{GRINNING FACE}" * 9_999, '"\\\n' * 5_000])
    def test_a_document_fits_one_write_of_a_pipe(self, said):
        text = refusal._fitting("general_error", said, 1)
        reason = json.loads(text)["reason"]
        assert len(text.encode()) <= select.PIPE_BUF and text.endswith("}\n")
        if said == "short":
            assert reason == said
        else:
            assert reason.endswith(" ...") and said.startswith(reason[:-4]) and len(text) > 4_000

    def test_it_follows_what_the_caller_printed_and_goes_through_its_stream(self, capsys, monkeypatch):
        """The breaker's third pass: a write past Python's stream overtook its buffer and skipped a caller's tee."""
        reader, writer = os.pipe()

        class Tee(io.TextIOWrapper):
            seen = ""

            def write(self, text):
                self.seen += text
                return super().write(text)

        with Tee(os.fdopen(writer, "wb")) as tee:
            tee.write("before\n")
            refusal._print(2, refusal._Watched(tee), ["Error: why"])
            tee.write("after\n")
        with os.fdopen(reader) as there:
            got = there.read()
        assert got == tee.seen and got.startswith("before\n{") and got.endswith("}\nafter\n")

    @pytest.mark.parametrize("small", [False, True])
    def test_what_a_caller_printed_before_it_takes_its_room(self, small):
        reader, writer = os.pipe()
        if small:  # UX-3828: what Linux gives a user whose pipes have spent the quota
            fcntl.fcntl(writer, fcntl.F_SETPIPE_SZ, 8192)
        filler = "#" * (fcntl.fcntl(writer, fcntl.F_GETPIPE_SZ) - 4096)
        os.write(writer, filler.encode())
        with os.fdopen(writer, "w") as stream:
            stream.write("." * 4000)
            start = time.monotonic()
            refusal._print(2, refusal._Watched(stream), ["Error: " + "x" * 9000])
            assert time.monotonic() - start < 1
        with os.fdopen(reader) as there:
            assert there.read() == filler + "." * 4000

    def test_where_poll_is_missing_it_is_written(self, monkeypatch, tmp_path):
        monkeypatch.delattr(select, "poll")
        with open(tmp_path / "out", "w") as stream:
            refusal._print(2, refusal._Watched(stream), ["Error: why"])
        assert json.loads((tmp_path / "out").read_text())["refused"] == "ingestion_failure"

    @pytest.mark.parametrize("during", ["_has_room", "_fitting"])
    def test_an_interrupt_during_the_document_leaves_the_commands_own_code(self, during, monkeypatch, capsys):
        def interrupted(*_):
            raise KeyboardInterrupt

        monkeypatch.setattr(refusal, during, interrupted)
        dropped = []
        assert refusal.run(["analyze", "--format", "json"], lambda: 2, lambda: dropped.append(1)) == 2 and dropped

    def test_a_stderr_that_was_only_full_for_a_moment_is_kept(self, monkeypatch):
        class Full(io.StringIO):
            def write(self, _text):
                raise BlockingIOError

        err = refusal._Watched(Full())
        monkeypatch.setattr(sys, "stderr", err)
        dropped = []
        out = refusal._Watched(io.StringIO())
        out.refused = OSError(28, "No space left on device")
        refusal._say_what_was_cut(out, err, lambda *stream: dropped.append(stream))
        assert isinstance(err.refused, BlockingIOError) and not dropped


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
