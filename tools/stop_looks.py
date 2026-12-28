"""UX-3773: what a stop looks at, each on positive evidence: a step that lost the SIGINT, a terminal that is gone, and a
`bst` that does nothing."""

import contextlib
import os
import stat
import time
from collections.abc import Iterator
from typing import NamedTuple, Optional

from . import process_tree, stdio_sink

EXEC_S = 0.1  # a step that lost the signal runs its program well within it: 1 ms on an idle host
SEND_S = 0.0001  # a signal that took longer may have ended a step, whose script has begun its cleanup
LOOKS = (
    20  # the kernel's exec changes the program, the flag and the handlers one after another: one look can fall between
)
QUIET_S = 20  # looks a second apart; `bst` itself waits 15 s for a sandbox, then for its daemon, and one of them ends
QUIET_TICKS = 5
_FORKED = 0x40  # PF_FORKNOEXEC


class _Stat(NamedTuple):
    state: str
    ppid: int
    group: int
    flags: int
    ticks: int
    start: int


def _shell(pid: int) -> str:
    with contextlib.suppress(OSError):
        return os.path.basename(os.readlink(f"/proc/{pid}/exe"))
    return ""


def _never_heard(pid: int, sig: int) -> bool:
    """Whether `sig` would end `pid` and none waits: alive so, it got none, or its own handler has gone back to that."""
    with contextlib.suppress(OSError), open(f"/proc/{pid}/status", "rb") as handle:
        masks = [
            int(line.split()[1], 16) for line in handle if line.startswith((b"Sig", b"Shd")) and line[:4] != b"SigQ"
        ]
        return bool(masks) and not any(mask >> (sig - 1) & 1 for mask in masks)
    return False


def _stat(pid: int) -> Optional[_Stat]:
    try:
        with open(f"/proc/{pid}/stat", "rb") as handle:
            word = handle.read().rpartition(b")")[2].split()
    except OSError:
        return None
    state = word[0].decode()
    return (
        None
        if state in "ZX"
        else _Stat(state, int(word[1]), int(word[2]), int(word[6]), sum(map(int, word[11:15])), int(word[19]))
    )


class Starting:
    """`UX-2804`: the steps of a dash script between their fork and their program at the instant of the SIGINT: dash's own
    handler takes it there, and the program never hears. Made just before the signal, which `sent` sends."""

    def __init__(self, group: int):
        self.group, self.pids = group, os.open("/proc/loadavg", os.O_RDONLY | os.O_CLOEXEC)
        last = self._last_pid()
        rows = {int(name): _stat(int(name)) for name in os.listdir("/proc") if name.isdigit()}
        self.members, self.began, parents = set(), set(), {row.ppid for row in rows.values() if row}
        self._add(pid for pid in rows if pid not in parents)
        self.last = self._last_pid()
        self._add(range(last + 1, self.last + 1))

    def _add(self, pids, sent: int = 0) -> None:
        """Those of `pids` before their program; after the signal `sent`, those too that began it since and never heard."""
        for pid in pids:
            for _ in range(LOOKS if sent else 1):
                row = _stat(pid)
                if row is None or row.group != self.group:
                    break
                if row.flags & _FORKED:
                    if _shell(pid) == "dash":
                        self.members.add((pid, row.start))
                        break
                elif not sent or _shell(row.ppid) != "dash":
                    break
                elif _never_heard(pid, sent):
                    self.began.add((pid, row.start))
                    break

    def _last_pid(self) -> int:
        return int(os.pread(self.pids, 99, 0).split()[-1])

    def sent(self, sig: int) -> None:
        """The signal to the group. What was forked by the time it was out is looked at too: a cleanup begins later."""
        before, began = self._last_pid(), time.perf_counter()
        with contextlib.suppress(OSError):
            os.killpg(self.group, sig)
        after = self._last_pid()
        took = time.perf_counter() - began
        os.close(self.pids)
        self._add(range(self.last + 1, (after if took < SEND_S else before) + 1), sig)

    def _ours(self, member: tuple) -> bool:
        row = _stat(member[0])
        return row is not None and (row.start, row.group) == (member[1], self.group)

    def lost(self) -> Iterator[tuple]:
        """Each that runs a program now, as it is seen to. One that heard is dead, or is its shell's still."""
        yield from (member for member in self.began if self._ours(member))
        until = time.monotonic() + EXEC_S
        while self.members and time.monotonic() < until:
            for member in tuple(self.members):
                row = _stat(member[0])
                if row is None or row.start != member[1] or not row.flags & _FORKED:
                    self.members.discard(member)
                    if row and row.start == member[1] and row.group == self.group:
                        yield member
            time.sleep(0.001)


def _outputs(pid: int) -> list:
    """The device of `pid`'s stdout and of its stderr; None for one that is no device."""
    found = []
    for fd in (1, 2):
        with contextlib.suppress(OSError):
            info = os.stat(f"/proc/{pid}/fd/{fd}")
            found.append(info.st_rdev if stat.S_ISCHR(info.st_mode) else None)
    return found


def gone_terminals() -> set:
    """The device of each terminal this process has that is gone: nobody answers on it."""
    return {os.fstat(fd).st_rdev for fd in range(3) if stdio_sink.is_terminal(fd) and not os.isatty(fd)}


def lost_its_terminal(pid: int) -> bool:
    """`UX-3520`: whether both outputs of `pid` are on a terminal of ours that is gone."""
    gone = gone_terminals()
    return bool(gone) and len(found := _outputs(pid)) == 2 and gone.issuperset(found)


def may_ask(pid: int) -> bool:
    """Whether `pid` is a `bst` that answers SIGINT with a question: it does with both outputs on terminals."""
    found = _outputs(pid)
    on = len(found) == 2 and all(rdev and os.major(rdev) in (4, 5, *range(136, 144)) for rdev in found)
    return on and b"--no-interactive" not in process_tree.words(pid)


def _done(works: dict) -> dict:
    return {member: work and work[0] for member, work in works.items()}


class Quiet:
    """`UX-2430`: whether some processes did nothing at all for `QUIET_S` looks: the same ones each time, none of them
    running, in a disk wait or stopped, not a byte read or written, and under `QUIET_TICKS` of CPU between them. What a
    socket's own calls move is not in `io`; `bst` waits for no socket longer than `QUIET_S` once it stops."""

    def __init__(self):
        self.looks, self.at, self.base, self.ticks = 0, float("-inf"), {}, 0

    def due(self) -> bool:
        return time.monotonic() - self.at >= 1

    def look(self, members: set) -> bool:
        self.at, now = time.monotonic(), {member: self._work(member) for member in members}
        if self._same(now) and sum(work[1] for work in now.values() if work) < self.ticks + QUIET_TICKS:
            self.looks += 1
        else:
            self.looks, self.base, self.ticks = 0, now, sum(work[1] for work in now.values() if work)
        return self.looks >= QUIET_S

    def _same(self, now: dict) -> bool:
        """The same processes, each with what it had read and written then, and all of them idle at both looks."""
        return bool(now) and None not in now.values() and _done(now) == _done(self.base)

    @staticmethod
    def _work(member: tuple) -> Optional[tuple]:
        """What `member` read and wrote, and its ticks; None for one at work or not to be read."""
        row = _stat(member[0])
        if row is None or row.start != member[1] or row.state in "RDTt":
            return None
        try:
            with open(f"/proc/{member[0]}/io", "rb") as handle:
                return handle.read(), row.ticks
        except OSError:
            return None
