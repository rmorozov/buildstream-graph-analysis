"""UX-3703: `--format json` that ends with no document on stdout says why there, as `refusal/v1`.

One place for every command: what stderr said is the reason, so the two cannot differ.
"""

import contextlib
import json
import re
import sys

from . import schemas
from .exceptions import EXIT_CODES
from .tools_dispatch import TOOL_ALIASES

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
    return any(
        (_spells(word, "--format") or re.fullmatch(r"-[A-Za-z]*f(=?json)?", word))
        and (word.endswith("json") or ("=" not in word and value == "json"))
        for word, value in zip(words, [*words[1:], ""])
    )


def _spells(word: str, flag: str) -> bool:
    """Whether argparse reads `word` as `flag`, which it also does for a shortened one."""
    name = word.partition("=")[0]
    return len(name) > 2 and flag.startswith(name)


class _Watched:
    """A stream that knows whether it was written to; one whose descriptor was taken counts as written.

    It has no `buffer`, so `tools/stdio_sink.py` leaves it in place instead of writing past it, and like that
    layer it goes quiet once its disk refuses (`quiet`): `refused` holds the error. A reader that left raises, unless
    `verdict`. A command that has no such layer sees the error itself, in `met`, and answers it as it does in text.
    """

    def __init__(self, stream, said=None, verdict=False, quiet=True):
        self._verdict, self._quiet = verdict, quiet
        self._stream, self._said, self.wrote, self.refused = stream, said, False, None
        self.met = None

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
        self.wrote = self.wrote or bool(text)
        self._quietly(self._stream.write, text)
        return len(text)

    def keep_quiet(self):
        self._quiet = True

    def writelines(self, lines):
        for line in lines:
            self.write(line)

    def flush(self):
        self._quietly(self._stream.flush)

    def __getattr__(self, name):
        if name in ("buffer", "detach"):
            raise AttributeError(name)
        if name == "fileno":
            self.wrote = True
        return getattr(self._stream, name)


def _reason(said: str) -> str:
    """From the last line that states the refusal on; warnings and the usage block above it are left out."""
    lines = [line for line in said.strip().splitlines() if not line.startswith("Plane 2: ")]
    starts = [at for at, line in enumerate(lines) if line.startswith("Error: ") or ": error: " in line]
    return "\n".join(lines[starts[-1] :] if starts else lines).removeprefix("Error: ")


def _print(code, out, said: list) -> None:
    # `raise SystemExit("why")` says why on stderr after this, and exits 1.
    why, number = ("".join(said), code) if isinstance(code, int) else (str(code), 1)
    # A reader that left ends an answer with exit 0; a refusal keeps its own code.
    refused = "general_error" if _USAGE.search(why) else CODES.get(number, "error")
    out.keep_quiet()
    try:
        print(json.dumps(document(refused, _reason(why), number), indent=2))
        out.flush()
    except BrokenPipeError as error:
        out.refused = error


def run(argv: list, command, closed) -> int:
    """`command()`'s exit code, its refusal printed; `closed` drops what a stream that failed still holds."""
    if not asked(argv):
        return command()
    said: list = []
    # `doctor`'s exit code is its answer, so it survives a reader that left; the others exit 0 then (`UX-575`).
    out = _Watched(sys.stdout, verdict=argv[:1] == ["doctor"], quiet=argv[0] in TOOL_ALIASES)
    err = _Watched(sys.stderr, said)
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
        if isinstance(out.refused, BrokenPipeError):
            return code
        why = out.refused.strerror
        print(f"bga: standard output refused a write ({why}): what is printed there is cut short.", file=sys.stderr)
        return code or EXIT_CODES["general error"]
