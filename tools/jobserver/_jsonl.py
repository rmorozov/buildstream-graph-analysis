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
                line = line.strip()
                if not line:
                    continue
                try:  # bytes, decoded per line: a row torn inside a UTF-8 character is one malformed row
                    yield json.loads(line)
                except ValueError:
                    continue
    except OSError:
        return


def jsonl_rows(path: Optional[str]) -> list:
    """`iter_jsonl_rows` as a list, for a reader that publishes every row."""
    return list(iter_jsonl_rows(path))
