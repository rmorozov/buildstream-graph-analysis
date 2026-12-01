"""UX-901: one tolerant JSON-lines read for every ledger reader here."""

import json
from collections.abc import Iterator
from typing import Optional


def iter_jsonl_rows(path: Optional[str]) -> Iterator:
    """Each parsed line of `path`, one at a time; blank and malformed lines
    skipped, nothing when the path is absent or unreadable - an interrupted
    capture's truncated last line is the case this tolerates. UX-1462
    review: a reduction streams this, never the whole ledger as a list."""
    if not path:
        return
    try:
        with open(path, encoding="utf-8") as handle:
            for line in handle:
                line = line.strip()
                if not line:
                    continue
                try:
                    yield json.loads(line)
                except ValueError:
                    continue
    except OSError:
        return


def jsonl_rows(path: Optional[str]) -> list:
    """`iter_jsonl_rows` as a list, for a reader that publishes every row."""
    return list(iter_jsonl_rows(path))
