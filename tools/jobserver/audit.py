"""UX-1519: the wrapper-holder audit - the ledger tail of open `acquire` rows and whether a holder's
process is gone, read from `/proc` in its own pid namespace.
"""

import os
from typing import Callable, Optional, Union

from ._io import _TAIL_MAX, _json_objects, _landed_rows
from ._jsonl import iter_jsonl_rows, regular_file

#: UX-1462 review 2: `_HolderTail` reads a backlog this much at a time, never whole.
_TAIL_CHUNK = 1 << 18


_ROW_KEEP = 8192  # token.c's ROW_MAX: a whole row, since a relay's rows share their last 64 bytes
_LINE_MAX = 1 << 20  # UX-1541: a newline-free run past this is one malformed line, dropped, never held


class _HolderTail:
    """UX-852: `outstanding` is `{(pid, inv, pidns): (tool, tokens, element)}`
    for every wrapper `acquire` row not yet closed by a `release`, `leaked`
    or `closed` row; other rows are skipped. UX-1451: a pid is only unique
    within its sandbox's pid namespace, so the key carries both; `element`
    is the sandbox's own `BST_TRACE_ELEMENT`, empty on a host wrapper.
    UX-1459: `refresh` reads only the complete rows past `offset`, carrying
    the state, and starts over on a file that is not the one it read.
    UX-1528: a read that fails answers None, never the tail it read last."""

    def __init__(self, path: str):
        self.path = path
        self.offset = 0
        self.inode: Optional[int] = None
        self.seen = False  # UX-1528: the path existed at some open, read or not
        self.last_line = b""  # the last row read, up to `_ROW_KEEP` bytes of it, ending at `last_end`
        self.last_end = 0
        self.outstanding: dict[tuple, tuple[str, int, str]] = {}
        self._prior: dict[tuple, int] = {}  # UX-1532: a reused key's tokens its earlier, unclosed holders owe
        self.malformed = 0  # UX-1541: lines lost, a run past `_LINE_MAX` among them
        self._dropping = False  # inside a line past `_LINE_MAX`, read up to its newline and dropped
        self.forgotten: dict[tuple, dict] = {}  # UX-1642: per holder, open when a replaced ledger restarted the tail
        self.torn = False  # UX-1536 review: the last read ended inside a line, which a stop's own row would glue
        self.restarts = 0  # UX-1642 review: every start over - a row landed after the last read is lost with it

    def refresh(self) -> Optional[dict[tuple, tuple[str, int, str]]]:
        try:
            with open(self.path, "rb", opener=regular_file) as handle:
                stat = os.fstat(handle.fileno())  # UX-1646: one look, the identity checked is the one recorded
                if not self._same_file(handle, stat):
                    self._restart()
                check, before = (self.last_end, self.last_line), self._state()
                left = self._read(handle, stat)
                if check[1] and os.pread(handle.fileno(), len(check[1]), check[0] - len(check[1])) != check[1]:
                    self._restore(before)  # UX-1646 review: replaced between the check and the read - read it whole
                    self._restart()
                    left = self._read(handle, os.fstat(handle.fileno()))
                if left > _TAIL_MAX:  # UX-1528 review: the rest is read by the next refresh; this one is unread
                    self.seen = True
                    return None
        except FileNotFoundError:
            return None if self.seen else self.outstanding  # a ledger never written holds no acquire
        except OSError:
            self.seen = True  # a path that failed to open exists: deleted later, it is not a never-written one
            return None
        self.seen = True
        return self.outstanding

    def _read(self, handle, stat: os.stat_result) -> int:
        """Apply the rows from `offset` to the size `stat` gave; the bytes left past `offset` then."""
        self.inode, left = stat.st_ino, stat.st_size - self.offset
        handle.seek(self.offset)
        carry: list[bytes] = []
        budget = min(left, _TAIL_MAX)
        while budget > 0 and (chunk := handle.read(min(_TAIL_CHUNK, budget))):  # UX-1462 review 2: bounded
            budget -= len(chunk)
            self._take(carry, chunk)
        if last := _landed_rows(b"".join(carry)):  # UX-1512 review 2: landed through its `}`
            for row in last:
                self._apply(row)
            self._advance(b"".join(carry))
        self.torn = any(carry) and not last
        return left

    def _restart(self) -> None:
        self._forget()
        self.offset, self.last_line, self.last_end, self.outstanding, self._prior = 0, b"", 0, {}, {}
        self._dropping = False

    def _state(self) -> tuple:
        return (self.offset, self.last_line, self.last_end, dict(self.outstanding), dict(self._prior), self.malformed)

    def _restore(self, state: tuple) -> None:
        self.offset, self.last_line, self.last_end, self.outstanding, self._prior, self.malformed = state

    def _take(self, carry: list[bytes], chunk: bytes) -> None:
        """Apply the complete rows of `carry` and `chunk`; a half-written last row waits for its newline in `carry`.
        UX-1541: only `chunk` is searched, and `carry` joined once a line completes, so a refresh is linear."""
        if self._dropping:
            end = chunk.find(b"\n") + 1
            self._advance(chunk[: end or len(chunk)])
            if not end:
                return
            self._dropping, chunk = False, chunk[end:]
        complete = chunk.rfind(b"\n") + 1
        if not complete:
            if sum(map(len, carry)) + len(chunk) > _LINE_MAX:  # the run is one malformed line: dropped, counted once
                self.malformed, self._dropping = self.malformed + 1, True
                for piece in carry + [chunk]:
                    self._advance(piece)
                carry.clear()
            else:
                carry.append(chunk)
            return
        read = b"".join(carry + [chunk[:complete]])
        for line in read.splitlines():
            for row in _json_objects(line):
                self.malformed += row is None  # UX-1536: named at stop; a malformed line is never resynced
                self._apply(row)
        self._advance(read)
        carry[:] = [chunk[complete:]] if complete < len(chunk) else []

    @property
    def lost(self) -> int:
        """UX-1536: ledger lines lost - the malformed ones, and a torn last line, read as one at stop."""
        return self.malformed + self.torn

    def _forget(self) -> None:
        """UX-1642: a replaced ledger's rows are not the ones read; the holders read are named, never refilled."""
        self.restarts += 1
        for key, (tool, tokens, element) in self.outstanding.items():
            self.forgotten[key] = {
                "pid": key[0],
                **_holder_fields(key),
                "tool": tool,
                "tokens": tokens,
                "element": element,
            }

    def _advance(self, read: bytes) -> None:
        self.offset += len(read)
        text = read.rstrip(b"\n")
        if text:  # blank lines are framing: the last row read stays the check
            self.last_line, self.last_end = (
                text.rsplit(b"\n", 1)[-1][-_ROW_KEEP:],
                self.offset - (len(read) - len(text)),
            )

    def _same_file(self, handle, stat: os.stat_result) -> bool:
        """The inode read before, at least `offset` long, still holding the last row read where it was."""
        if (self.inode is not None and stat.st_ino != self.inode) or stat.st_size < self.offset:
            return False
        if not self.last_line:
            return True
        handle.seek(self.last_end - len(self.last_line))
        return handle.read(len(self.last_line)) == self.last_line

    def _apply(self, row: Optional[dict]) -> None:
        if row is None:  # a malformed row moves no holder
            return
        try:
            event = row["event"]
            key = (int(row["pid"]), str(row.get("inv") or ""), str(row.get("pidns") or ""))
            if "subpool" in row and event in ("acquire", "release"):  # UX-1543: a relay's rows are one token each
                held = self.outstanding.pop(key, None)
                tokens = (held[1] if held else 0) + (1 if event == "acquire" else -1) * int(row["tokens"])
                if tokens > 0:
                    self.outstanding[key] = (row["tool"], tokens, str(row.get("element") or ""))
            elif event == "acquire":
                earlier = None if key[1] else self.outstanding.get(key)  # a sandbox's exit refund repays its own
                self._prior[key] = earlier[1] if earlier else 0  # UX-1532: a reused host pid's dead holder still owes
                tokens = int(row["tokens"]) + self._prior[key]
                self.outstanding[key] = (row["tool"], tokens, str(row.get("element") or ""))
            elif event in ("release", "leaked", "closed"):
                held, prior = self.outstanding.pop(key, None), self._prior.pop(key, 0)
                if held and prior and event == "release":  # a release closes the newest acquire alone
                    self.outstanding[key] = (held[0], prior, held[2])
                short = row.get("shortfall") if event == "leaked" else None
                if held and isinstance(short, int) and short > 0:  # UX-1457: a partial refill still owes the rest
                    self.outstanding[key] = (held[0], short, held[2])
        except (ValueError, KeyError, TypeError, AttributeError):  # UX-1455: a sandbox-exit row has `pid: null`
            return

    def settle(self, key: tuple, tool: str, owed: int, landed: int) -> None:
        """A refill closes its key at once, or leaves it owed the rest, whether or not its row lands."""
        held = self.outstanding.pop(key, None)
        if landed < owed:
            self.outstanding[key] = (tool, owed - landed, held[2] if held else "")


def _outstanding_wrapper_holders(ledger_path: str) -> dict[tuple, tuple[str, int, str]]:
    """`_HolderTail`'s holders, read once from the start of `ledger_path`."""
    return _HolderTail(ledger_path).refresh() or {}


def _forgotten_fields(holders: _HolderTail) -> dict:
    """UX-1642: a final row's `restarted` and `forgotten` once the tail started over, else nothing."""
    if not holders.restarts:
        return {}
    return {"restarted": holders.restarts, "forgotten": list(holders.forgotten.values())}


def _holder_fields(key: tuple) -> dict:
    """UX-1451: the `inv`/`pidns` a `leaked` row repeats so it closes the
    same key; absent on rows from a wrapper that ran on the host."""
    _, inv, pidns = key
    return {name: value for name, value in (("inv", inv), ("pidns", pidns)) if value}


def _nspid(path: str) -> list[int]:
    """A process's pids, outermost namespace first; `[]` for a zombie, which holds no fd and so no token."""
    with open(path, encoding="utf-8") as status:
        fields = dict(line.split(":", 1) for line in status if ":" in line)
    if fields.get("State", "").strip().startswith("Z"):
        return []
    return [int(field) for field in fields["NSpid"].split()]


def _scan_one(entry: str, uid: int, host: str, depth: int) -> Optional[tuple[str, Optional[int]]]:
    """One /proc entry for `_pid_namespace_members`: `(ns, innermost pid)` for a member, `(ns or "*", None)`
    when it cannot be inventoried, `None` when it is no sandbox member of ours."""
    try:
        if uid != 0 and os.stat(entry).st_uid != uid:
            return None
        ns: Optional[str] = os.readlink(f"{entry}/ns/pid")
    except (FileNotFoundError, ProcessLookupError):
        return None
    except OSError:
        ns = None
    if ns == host:
        return None
    try:
        nspid = _nspid(f"{entry}/status")
    except (FileNotFoundError, ProcessLookupError):
        return None
    except (OSError, KeyError):  # UX-1523: a status without NSpid vouches for no namespace either
        return (ns or "*", None)
    if not nspid or len(nspid) <= depth:
        return None
    return (ns, nspid[-1]) if ns else ("*", None)


def _pid_namespace_members(proc: str = "/proc") -> tuple[dict[str, set[int]], set[str]]:
    """UX-1451: `{ns/pid link: innermost pids}` for the processes in a pid
    namespace below this one's, and the namespaces that inventory cannot
    vouch for: one holding a process whose status was unreadable, or `*`
    when a process's namespace and depth were both unreadable. A process
    that vanished mid-scan, at this one's depth or above, of another uid
    (when not root), or a zombie, is no member of a sandbox of ours."""
    members: dict[str, set[int]] = {}
    unknown: set[str] = set()
    try:
        depth = len(_nspid(f"{proc}/self/status"))
    except (OSError, KeyError):
        depth = 1
    uid, host = os.getuid(), _host_pid_namespace()
    for entry in filter(str.isdigit, os.listdir(proc)):
        seen = _scan_one(f"{proc}/{entry}", uid, host, depth)
        if seen is None:
            continue
        if seen[1] is None:
            unknown.add(seen[0])
        else:
            members.setdefault(seen[0], set()).add(seen[1])
    return members, unknown


def _host_pid_namespace() -> str:
    try:
        return os.readlink("/proc/self/ns/pid")
    except OSError:
        return ""


def _holder_is_gone(
    pid: int, inv: str = "", pidns: str = "", members: Union[Callable[[], tuple], tuple, None] = None
) -> bool:
    """UX-852: `kill(pid, 0)` raising `ProcessLookupError` is the
    liveness test - any other outcome (alive, or a signal this process
    may not send) is treated as "cannot tell", not as gone.
    UX-1451: a holder in another pid namespace (`--unshare-pid`) names
    a pid the host cannot signal: it is gone when its sandbox
    invocation is, or when its namespace was fully inventoried with
    members and none of them is that pid; otherwise "cannot tell". A
    sandbox with no `readlink` records no namespace: its invocation
    alone decides."""
    host_ns = _host_pid_namespace() or pidns
    sandbox_gone = inv.isdigit() and _holder_is_gone(int(inv))
    if pidns and pidns != host_ns:
        if sandbox_gone:
            return True
        walked = members() if callable(members) else members or _pid_namespace_members()  # UX-1459: walked on need
        table, unknown = walked
        if pidns in unknown or "*" in unknown:
            return False
        in_ns = table.get(pidns)
        return bool(in_ns) and pid not in in_ns
    if inv.isdigit() and not pidns:
        return sandbox_gone
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return True
    except OSError:
        return False
    return _is_zombie(pid)


def _is_zombie(pid: int) -> bool:
    """UX-1462 review 4: a killed, unreaped holder (state `Z`) still answers `kill(pid, 0)` - it is gone."""
    try:
        with open(f"/proc/{pid}/stat", encoding="utf-8", errors="replace") as handle:
            stat = handle.read()
    except OSError:
        return False
    return stat.rpartition(")")[2].split()[:1] == ["Z"]


def _start_time(pid: int) -> Optional[int]:
    """UX-1530 review: `/proc/<pid>/stat`'s starttime (field 22); None when unreadable."""
    try:
        with open(f"/proc/{pid}/stat", encoding="utf-8", errors="replace") as handle:
            return int(handle.read().rpartition(")")[2].split()[19])
    except (OSError, IndexError, ValueError):
        return None


def _shim_is_gone(pid: int, start: Optional[int]) -> bool:
    """UX-1530 review: `_holder_is_gone`, or a pid started since it was first seen - another process's now."""
    return _holder_is_gone(pid) or start is not None and _start_time(pid) not in (start, None)


def _gone_holders(holders: _HolderTail) -> list[tuple[tuple, str, int, str]]:
    """UX-1451: the outstanding holders judged gone, as `(key, tool, tokens,
    element)`, with at most one /proc scan shared by every namespaced
    holder of this audit. UX-1451 review: only an acquire the tail still
    holds, unchanged, after the liveness test is returned."""
    walked: list[tuple] = []

    def members() -> tuple:
        if not walked:
            walked.append(_pid_namespace_members())
        return walked[0]

    judged, tail = [], holders.refresh()
    for key, held in list((tail or {}).items()):
        if _holder_is_gone(key[0], key[1], key[2], members):
            judged.append((key, held))
    if not judged or holders.refresh() is None:  # a dead process wrote its last row before it died
        return []
    if holders.restarts:  # UX-1642 review 3: after a restart the books are unknown; a refund on them can mint
        return []
    return [(key, *held) for key, held in judged if holders.outstanding.get(key) is held]


def _namespace_unsure(key: tuple) -> bool:
    """UX-1451 review: a holder whose pid may be another namespace's - a foreign
    `pidns`, or an invocation that recorded none - cannot be joined on the pid."""
    _, inv, pidns = key
    return bool(pidns and pidns != _host_pid_namespace()) or bool(inv and not pidns)


#: UX-1460 review 2: set in the sandbox only when an audit refunds wrapper holders - the wrapper's
#: refused `release` withholds its tokens for that refund, and pays them back itself with none.
AUDITED_ENV = "BST_TRACE_JOBSERVER_AUDITED"


def wrapper_audit_owned(controller, broker) -> bool:
    """Whether a wrapper holder's open `acquire` will be audited: a broker, or a controller auditing itself."""
    return broker is not None or (controller is not None and not controller.broker_owns_audit)


def _refills_by_cause(path: str) -> tuple[dict, dict]:
    """UX-1462: tokens written back, by what returned them; `surplus` is a mint, never a refill.
    Beside them the last `final` row, `{}` with none - one streamed pass (UX-1462 review)."""
    causes = {"sandbox_exit": 0, "wrapper_audit": 0, "drain_back": 0}
    final: dict = {}
    for row in iter_jsonl_rows(path):
        if not isinstance(row, dict):
            continue
        if row.get("event") == "final":
            final = row
        tokens = row.get("tokens")
        if not isinstance(tokens, int):
            continue
        if row.get("event") == "drain":
            causes["drain_back"] += tokens
        elif row.get("event") == "repaid" and str(row.get("cause")) in causes:  # UX-1462 review 2: a late refill
            causes[str(row["cause"])] += tokens
        elif row.get("event") == "leaked":
            causes["sandbox_exit" if row.get("pid") is None else "wrapper_audit"] += tokens
    return causes, final
