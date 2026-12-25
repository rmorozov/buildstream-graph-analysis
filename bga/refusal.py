"""UX-3703: `--format json` that ends with no document on stdout says why there, as `refusal/v1`.

One place for every command: what stderr said is the reason, so the two cannot differ.
"""

import contextlib
import fcntl
import io
import json
import os
import re
import select
import stat
import struct
import sys
import termios
import types

from . import schemas
from .exceptions import EXIT_CODES
from .tools_dispatch import TOOL_ALIASES, _import_tool

#: Exit code -> the reason code, where the command names none of its own.
CODES = {code: name.replace(" ", "_") for name, code in EXIT_CODES.items() if code}


#: What argparse prints for a usage error, which it exits 1 or 2 with by command.
_USAGE = re.compile(r"^usage: .*^bga[^\n]*: error: ", re.M | re.S)


def document(refused: str, reason: str, exit_code: int) -> dict:
    return schemas.stamp({"refused": refused, "reason": reason, "exit_code": exit_code}, schemas.REFUSAL)


def asked(argv: list) -> bool:
    """Whether `argv` asks for JSON on stdout; never with a `--`, where stdout is the wrapped build's."""
    words = list(argv)
    if "--" in words or any(_spells(word, "--output") or re.match(r"-o", word) for word in words):
        return False
    wanted = any(
        (_spells(word, "--format") or re.fullmatch(r"-[A-Za-z]*f(=?json)?", word))
        and (word.endswith("json") or ("=" not in word and value == "json"))
        for word, value in zip(words, [*words[1:], ""])
    )
    return wanted and not _runs_a_command(words)


def _runs_a_command(argv: list) -> bool:
    """Whether `argv` runs a build it spelled without a `--`: what follows it is that build's, and so is stdout."""
    if argv[:1] in (["wrap"], ["reuse"]) or argv[:2] == ["capture", "run"]:
        return True
    if argv[:1] != ["snapshot"]:
        return False
    try:
        parser = _import_tool(TOOL_ALIASES["snapshot"][0]).create_parser()
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            args = parser.parse_args(argv[1:])
    except (ImportError, SystemExit):
        return False  # said by the command itself
    reads = args.list or args.aggregate or args.capacity is not None or args.bundles or args.prune
    return bool(args.cmd) and not reads and args.cmd[0] != "prune"


def _spells(word: str, flag: str) -> bool:
    """Whether argparse reads `word` as `flag`, which it also does for a shortened one."""
    name = word.partition("=")[0]
    return len(name) > 2 and flag.startswith(name)


class _Watched:
    """A stream that knows whether it was written to; one whose descriptor was taken counts as written.

    `tools/stdio_sink.py` puts its layer under it (`around`), so what a capture prints is seen here and still waits
    for no reader that a signal gave up on. Where that layer is not in use this goes quiet as it does once its disk refuses (`quiet`): `refused` holds the error. A reader that left raises, unless
    `verdict`. A command that has no such layer sees the error itself, in `met`, and answers it as it does in text.
    """

    def __init__(self, stream, said=None, verdict=False, quiet=True):
        self._verdict, self._quiet = verdict, quiet
        self.beneath, self._said, self.wrote, self.refused = stream, said, False, None
        self.met = None
        self._head = self

    def around(self, stream):
        """The same watch over `stream`, a layer that owns this one's descriptor for a while."""
        over = _Watched(stream, self._said, self._verdict, self._quiet)
        over._head = self._head
        return over

    def _quietly(self, act, *args):
        if self.refused is None:
            try:
                return act(*args)
            except OSError as error:
                if not (self._verdict if isinstance(error, BrokenPipeError) else self._quiet):
                    self.met = error
                    raise
                self.refused = error
        return None

    def write(self, text):
        if self._said is not None:
            self._said.append(text)
        self._head.wrote = self._head.wrote or bool(text)
        self._quietly(self.beneath.write, text)
        return len(text)

    def keep_quiet(self):
        self._quiet = True

    def writelines(self, lines):
        for line in lines:
            self.write(line)

    def flush(self):
        self._quietly(self.beneath.flush)

    def __getattr__(self, name):
        if name in ("buffer", "detach"):
            raise AttributeError(name)
        if name == "fileno":
            self._head.wrote = True
        return getattr(self.beneath, name)


def _reason(said: str) -> str:
    """From the last line that states the refusal on; warnings and the usage block above it are left out."""
    lines = [line for line in said.strip().splitlines() if not line.startswith("Plane 2: ")]
    starts = [at for at, line in enumerate(lines) if line.startswith("Error: ") or ": error: " in line]
    return "\n".join(lines[starts[-1] :] if starts else lines).removeprefix("Error: ")


def _print(code, out, said: list) -> None:
    # `raise SystemExit("why")` says why on stderr after this, and exits 1.
    why, number = ("".join(said), code) if isinstance(code, int) else (str(code), 1)
    if number > 128:
        return  # a signal ended it, and the status says so
    # A reader that left ends an answer with exit 0; a refusal keeps its own code.
    refused = "general_error" if _USAGE.search(why) else CODES.get(number, "error")
    out.keep_quiet()
    text = json.dumps(document(refused, _reason(why), number), indent=2) + "\n"
    try:
        if not _handed_over(out, text):
            out.write(text)
            out.flush()
    except (BrokenPipeError, KeyboardInterrupt) as error:
        out.refused = error  # a reader that left, or that nobody waits for any longer


#: `tools/stdio_sink.py` takes this for a capture that is ending: a reader that stopped gets 2 s and no more.
_ENDING = {"stopping": False, "building": False, "first": 0, "presses": 0, "stops": 0, "hurried": True, "owed": ()}


def _handed_over(out, text: str) -> bool:
    """Whether stdout is a pipe or a terminal, which got `text` or, with no room for it now, nothing: the code is enough."""
    try:
        fd = out.beneath.fileno()
        pipe = stat.S_ISFIFO(os.fstat(fd).st_mode)
        if not pipe and not os.isatty(fd):
            return False
    except (AttributeError, OSError, ValueError):
        return False
    poll = select.poll()
    poll.register(fd, select.POLLOUT)
    if not poll.poll(0) or (pipe and _crowded(fd, len(text))):
        return True
    owner = types.SimpleNamespace(**_ENDING, stalled={}, ending=lambda: True)
    sink = _import_tool("tools.stdio_sink").Quiet(fd, owner)
    try:
        sink.write(text.encode())
    finally:
        sink.release()
    return True


def _crowded(fd: int, size: int) -> bool:
    """A pipe that holds something unread beside which `size` bytes do not fit."""
    held = struct.unpack("i", fcntl.ioctl(fd, termios.FIONREAD, bytes(4)))[0]
    room = fcntl.fcntl(fd, fcntl.F_GETPIPE_SZ) - held
    return held > 0 and size + select.PIPE_BUF > room


def _say_what_was_cut(out, err, closed) -> None:
    why = out.refused.strerror
    with contextlib.suppress(OSError):
        print(f"bga: standard output refused a write ({why}): what is printed there is cut short.", file=sys.stderr)
    failed = err.refused or err.met
    if failed and not isinstance(failed, BlockingIOError):
        closed(sys.stderr)  # one file with stdout, or a reader that left: it would fail the exit flush too


def run(argv: list, command, closed) -> int:
    """`command()`'s exit code, its refusal printed; `closed` drops what a stream that failed still holds."""
    if not asked(argv):
        return command()
    said: list = []
    # `doctor`'s exit code is its answer, so it survives a reader that left; the others exit 0 then (`UX-575`).
    # A closed stream is `None`, and `print` would send what is for one to the other.
    out = _Watched(sys.stdout or io.StringIO(), verdict=argv[:1] == ["doctor"], quiet=argv[0] in TOOL_ALIASES)
    err = _Watched(sys.stderr or io.StringIO(), said)
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            code = command()
            if code and not out.wrote:
                _print(code, out, said)
        except SystemExit as stop:
            if stop.code and not out.wrote:
                _print(stop.code, out, said)
                if out.refused is not None:
                    closed()  # else the interpreter's own flush at exit meets the error again
            raise
        except OSError as error:
            if error is not out.met or isinstance(error, BrokenPipeError):
                raise
            out.refused, code = error, EXIT_CODES["general error"]
        out.keep_quiet()
        out.flush()
        if out.refused is None:
            return code
        closed()
        if isinstance(out.refused, (BrokenPipeError, KeyboardInterrupt)):
            return code
        _say_what_was_cut(out, err, closed)
        return code or EXIT_CODES["general error"]
