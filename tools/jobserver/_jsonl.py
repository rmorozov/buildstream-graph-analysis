"""UX-901: one tolerant JSON-lines read for every ledger reader here."""

import errno
import json
import os
import stat
from collections.abc import Iterator
from typing import Optional


def regular_file(path, flags: int) -> int:
    """UX-1528 review: an `open` opener for a file a sandbox can replace (the trace dir is a rw bind) - a FIFO
    never blocks the open, a symlink or a directory never opens, anything but a regular file raises EINVAL."""
    fd = os.open(path, flags | os.O_NONBLOCK | os.O_NOFOLLOW | os.O_CLOEXEC, 0o666)
    if not stat.S_ISREG(os.fstat(fd).st_mode):
        os.close(fd)
        raise OSError(errno.EINVAL, "not a regular file", path)
    return fd


_DECODER = json.JSONDecoder()


def line_rows(line: bytes, ends: Optional[list] = None) -> list:
    """Each JSON value on one line, then None for a remainder that does not parse. Bytes, decoded per line with
    `surrogateescape`, so a writer's raw bytes (`token.c` writes an element's as they are) never make a written
    row unreadable and read as the str a Python writer escaped from the same bytes; values side by side are rows
    a split write put on one line (bash flushes a row's leading newline alone), each read (UX-1512 reviews 3-5).
    `ends` takes the byte each one ends at (UX-2730)."""
    text = line.decode("utf-8", "surrogateescape")
    rows: list = []
    at, end, told = 0, len(text), 0
    while True:
        while at < end and text[at] in " \t\r\n":
            at += 1
        if at == end:
            return rows
        try:
            row, at = _DECODER.raw_decode(text, at)
        except ValueError:
            return [*rows, None]
        rows.append(row)
        if ends is not None:
            ends.append((ends[-1] if ends else 0) + len(text[told:at].encode("utf-8", "surrogateescape")))
            told = at


def iter_jsonl_rows(path: Optional[str]) -> Iterator:
    """Each parsed line of `path`, one at a time; blank and malformed lines
    skipped, nothing when the path is absent, unreadable or not a regular file -
    an interrupted capture's truncated last line is the case this tolerates.
    UX-1462 review: a reduction streams this, never the whole ledger as a list."""
    if not path:
        return
    try:
        with open(path, "rb", opener=regular_file) as handle:
            for line in handle:
                yield from (row for row in line_rows(line) if row is not None)
    except OSError:
        return


def jsonl_rows(path: Optional[str]) -> list:
    """`iter_jsonl_rows` as a list, for a reader that publishes every row."""
    return list(iter_jsonl_rows(path))
