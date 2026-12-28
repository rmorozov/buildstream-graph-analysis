"""UX-3703: `--format json` that ends with no document on stdout says why there, as `refusal/v1`.

One place for every command: what stderr said is the reason, so the two cannot differ.
"""

import contextlib
import io
import json
import os
import re
import select
import socket
import stat
import sys

from . import schemas
from .exceptions import EXIT_CODES
from .tools_dispatch import TOOL_ALIASES, _import_tool

#: Exit code -> the reason code, where the command names none of its own.
CODES = {code: name.replace(" ", "_") for name, code in EXIT_CODES.items() if code}


#: The formats that put a document on stdout.
JSON = ("json", "json-brief")

#: What argparse prints for a usage error, which it exits 1 or 2 with by command.
_USAGE = re.compile(r"^usage: .*^bga[^\n]*: error: ", re.M | re.S)


def document(refused: str, reason: str, exit_code: int) -> dict:
    return schemas.stamp({"refused": refused, "reason": reason, "exit_code": exit_code}, schemas.REFUSAL)


def asked(argv: list) -> bool:
    """Whether `argv` asks for JSON on stdout, in the options before a `--`; never where stdout is a build's."""
    words = argv[: argv.index("--")] if "--" in argv else argv
    if any(_spells(word, "--output") or re.match(r"-o", word) for word in words):
        return False
    wanted = any(
        (_spells(word, "--format") or re.fullmatch(r"-[A-Za-z]*f(=?json(-brief)?)?", word))
        and (word.endswith(JSON) or ("=" not in word and value in JSON))
        for word, value in zip(words, [*words[1:], ""])
    )
    return wanted and not _runs_a_command(argv)


def _runs_a_command(argv: list) -> bool:
    """Whether `argv` runs a build, with a `--` before it or not: what follows it is that build's, and so is stdout."""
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
    reads = args.list or args.aggregate or args.capacity is not None or args.bundles is not None or args.prune
    return args.cmd not in ([], ["--"]) and not reads and args.cmd[0] != "prune"


def _spells(word: str, flag: str) -> bool:
    """Whether argparse reads `word` as `flag`, which it also does for a shortened one."""
    name = word.partition("=")[0]
    return len(name) > 2 and flag.startswith(name)


class _Watched:
    """A stream that knows whether it was written to. Who takes its descriptor says nothing: 3.14's argparse does.

    `tools/stdio_sink.py` puts its layer under it (`around`), so what a capture prints is seen here and still waits
    for no reader that a signal gave up on. Where that layer is not in use this goes quiet as it does once its disk
    refuses (`quiet`): `refused` holds the error. A reader that left raises, unless `verdict`. A command that has no
    such layer sees the error itself, in `met`, and answers it as it does in text.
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
    try:
        out.flush()  # what a caller had printed takes room too
        if not _has_room(out):
            return  # nobody has read what is there: the code says enough, and this waits for no one
        text = _fitting(refused, _reason(why), number, getattr(out, "encoding", None) or "utf-8")
        if not _at_once(out, text):
            out.write(text)
            out.flush()
    except (OSError, KeyboardInterrupt) as error:
        out.refused = error  # a reader that left or that nobody waits for any longer, or a stream that takes nothing


#: What a pipe that `poll` calls writable takes whole and at once (Linux's PIPE_BUF), so no reader gets half a document.
WHOLE = 4096


def _fitting(refused: str, reason: str, number: int, encoding: str = "utf-8") -> str:
    """The document's text, its reason cut at the end where the whole would pass `WHOLE` bytes in `encoding`."""
    kept = min(len(reason), WHOLE)
    while True:
        said = reason if kept == len(reason) else reason[:kept] + " ..."
        text = json.dumps(document(refused, said, number), indent=2) + "\n"
        over = len(text.encode(encoding)) - WHOLE
        if over <= 0:
            return text
        kept -= max(1, over // 48)  # one character is at most 12 of JSON, and one of those at most 4 bytes


def _at_once(out, text: str) -> bool:
    """Whether stdout is Python's own stream over one that can keep a write waiting. Then `text` went to it without a wait: whole or not at all
    into a pipe, and as far as there was room into a terminal or a socket (UX-3772)."""
    if type(out.beneath) is not io.TextIOWrapper:  # a caller's own has to see what goes through it
        return False
    try:
        fd = out.beneath.fileno()
        mode = os.fstat(fd).st_mode
    except (AttributeError, OSError, ValueError):
        return False
    data = text.encode(getattr(out, "encoding", None) or "utf-8")
    with contextlib.suppress(BlockingIOError):
        if stat.S_ISSOCK(mode):
            with socket.socket(fileno=os.dup(fd)) as to:
                while data:
                    data = data[to.send(data, socket.MSG_DONTWAIT) :]
            return True
        own = _import_tool("tools.stdio_sink").own_description(fd)
        if own == fd:
            return False
        try:
            while data:
                data = data[os.write(own, data) :]
        finally:
            os.close(own)
    return True


def _has_room(out) -> bool:
    """Whether stdout takes a write now; a reader in the middle of the lines before it gets a tenth of a second."""
    try:
        poll = select.poll()
        poll.register(out.beneath.fileno(), select.POLLOUT)
    except (AttributeError, OSError, ValueError):
        return True  # no descriptor, or no `poll` here
    return bool(poll.poll(100))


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
