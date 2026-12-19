"""One process identity across the lab's planes, and one meter lifetime across its records (UX-2275..2277).

`proc_key(row)` is `(sandbox, pid, start)` for the namespace planes: a hook START/END row (`pid=` in the hook's
pid namespace, the sandbox its `inv=` or else its element), a meter charge row (the peer's innermost NSpid, its
`peer_inv` or element, `peer_start`) and a jobserver ledger row (the client's getpid, its `inv` or element).
`start` is the process's boot ticks on the initial time namespace: an exec keeps it, a reused pid does not.
A None part was not read and matches any value (`same`); `ProcSet` holds keys and answers `in` by `same`.
`host_join` is the acct plane's separate identity: a host pid and a wall start, joined within a tolerance.
`meter_rows` takes one meter lifetime out of a records.jsonl that several lifetimes appended to.
"""

import re
from collections.abc import Iterable
from typing import Optional, Union

from tools import bst_native_build_tracer as tracer

_START = re.compile(r" start=(\d+)(?= |$)")


def trace_fields(line: str) -> dict:
    """A hook or spine START/END line's identity fields: `inv` ("" for none) and `start` (None when unread)."""
    head = line.partition(" cmd=")[0]
    found = _START.search(head)
    return {"inv": tracer._sandbox_of(line) or "", "start": int(found[1]) if found and int(found[1]) > 0 else None}


def _start(value) -> Optional[int]:
    return value if isinstance(value, int) and not isinstance(value, bool) and value > 0 else None


def proc_key(row: Union[dict, int]) -> tuple:
    """`(sandbox, pid, start)` of a hook, meter-charge or ledger row; an int is a bare pid, every other part unread."""
    if isinstance(row, int):
        return (None, row, None)
    if row.get("row") == "charge":
        nspid = row.get("peer_nspid") or [row.get("peer_pid")]
        inv = row.get("peer_inv")
        box = None if inv is None else inv or row.get("element") or None  # "" read: no invocation, the element
        return (box, nspid[-1], _start(row.get("peer_start")))
    return (row.get("inv") or row.get("element") or None, row.get("pid"), _start(row.get("start")))


def same(a: tuple, b: tuple) -> bool:
    """One process: the pids equal, and each other part equal or unread on either side."""
    return a[1] == b[1] and all(x is None or y is None or x == y for x, y in zip(a[::2], b[::2]))


class ProcSet:
    """Keys indexed by pid; `key in s` is `same` against any of them."""

    def __init__(self, keys: Iterable = ()):
        self.by: dict = {}
        for key in keys:
            key = proc_key(key) if isinstance(key, (int, dict)) else key
            self.by.setdefault(key[1], []).append(key)

    def __contains__(self, key) -> bool:
        key = proc_key(key) if isinstance(key, (int, dict)) else key
        return any(same(key, k) for k in self.by.get(key[1], ()))

    def __bool__(self) -> bool:
        return bool(self.by)


def host_join(pid_a: int, start_a: float, pid_b: int, start_b: float, tol: float) -> bool:
    """The acct plane: the same host pid with wall starts within `tol` s (acct's btime against a sampled start)."""
    return pid_a == pid_b and abs(start_a - start_b) < tol


def meter_rows(rows: list, life: Optional[str]) -> list:
    """The rows one meter lifetime wrote (its manifest's `life`); all of them when the lifetime is unknown."""
    return rows if life is None else [r for r in rows if r.get("life") == life]
