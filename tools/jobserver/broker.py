"""UX-849: `Broker`, which moves vault tokens into the proxy of the running element with the least slack.
`pid_to_element_reader` is the tracer's raw-log reader, bound by `bind_pid_to_element_reader`.
"""

import collections
import itertools
import os
import statistics
import threading
import time
from typing import Optional

from ._io import (
    _CGROUP_ROOT,
    _DRAIN_CHUNK,
    _ERASED,
    _FORGOTTEN,
    _MEMINFO_PATH,
    _OUTLIVED,
    _SELF_CGROUP,
    _START,
    _STOP_GRACE_S,
    _UNCOUNTED,
    _UNREAD,
    _UNTAILED,
    JOBSERVER_BROKER_INTERVAL_S,
    _append_row,
    _count_tokens,
    _cut_short,
    _dead_and_live,
    _done_marker,
    _drain_vault,
    _fd_identity,
    _log_malformed,
    _put_tokens,
    _quiet_start,
    _read_rows,
    _read_tokens,
    _run_guarded,
    _send_home,
    _shortfall,
    _signals_held,
    _thread_exits,
)
from ._jsonl import decision_row
from .audit import (
    _closed_empty,
    _forgotten_fields,
    _gone_holders,
    _holder_fields,
    _holder_lives,
    _HolderTail,
    _namespace_unsure,
    _refills_by_cause,
    _shim_is_gone,
    _start_time,
)
from .memory import read_build_memory
from .shim_policy import JOBSERVER_PINNED

#: Bound by `bst_native_build_tracer` right after it defines its own
#: raw-log pid map reader - same reach-back as `cpu_sampler` above, for
#: `Broker`'s live refresh (`_maybe_refresh_pid_to_element`).
pid_to_element_reader = None


_CLAIM_READS = 1  # UX-1530 review: a sandbox's row is written before it runs - the first read after a drain has it


_UNREAD_POLLS = 10  # UX-1529 review: a decisions file unreadable this long no longer holds its markers' exits


_NO_POOL = "no controller final row: no pool to read the vault against"


class _Owed:
    """UX-1663: one cause of an element's exit debt as `_put_tokens`' owner - each landed write leaves it at once."""

    def __init__(self, owed: dict, cause: str):
        self.owed, self.cause = owed, cause

    @property
    def unsent(self) -> int:
        return self.owed.get(self.cause, 0)

    @unsent.setter
    def unsent(self, tokens: int) -> None:
        if tokens > 0:
            self.owed[self.cause] = tokens
        else:
            self.owed.pop(self.cause, None)


class _Look:
    """UX-2083: what the last drain of an exited element's proxy found."""

    def __init__(self) -> None:
        self.held: dict = {}  # a live holder's key: the proxy's tokens it holds
        self.kept = 0  # what those holders held or were giving back
        self.spare = 0  # the proxy's room none of them accounts for
        self.rows: Optional[tuple] = ()  # `_rows_of` at the look; None: its counts were not read, look again
        self.lent: frozenset = frozenset()  # holders whose tokens a claim lent on: no exit paid them


class Broker:
    """UX-849: `PoolController`'s sibling - it never resizes the global
    pool, it only moves tokens already in it into the proxy of whichever
    *running* element has the least slack (`plan`, `{element: slack_us}`
    from `--plan`'s `analyze.json`). An element `plan` does not name gets
    the plan's own median slack, so an unplanned element is treated as
    "average", neither starved nor favoured. A tie is broken by name -
    deterministic, not insertion order.

    `note_running`/`note_done` are the broker's view of which sandboxes
    are alive, fed by the caller from the shim's own decision rows and
    `.done` markers (never `/proc`). `tick()` is the distribution step,
    callable directly by a guard exactly like `PoolController.tick()`;
    `poll()` is what `_run()` calls, folding the decisions-file/`.done`
    scan in front of it for the real capture.
    """

    surplus = 0  # UX-1454: tokens clients returned beyond their grant, kept out of the vault
    _peer_unknown: Optional[str] = None  # UX-1462 review 4: set by `stop`
    clock = staticmethod(time.monotonic)  # UX-1517: a guard scripts it
    cut_short = False  # UX-2654: a signal ended the build

    def __init__(
        self,
        global_fd: int,
        proxy_fds: dict,
        plan: dict,
        ledger_path: Optional[str] = None,
        scratch: Optional[dict] = None,
    ):
        """`scratch` (UX-849's own arg-count cap, the `kind_context`
        shape `_resolve_kind_and_probe` already uses one module over):
        `{"decisions": path, "proxies_dir": path, "peak_rss": {element:
        bytes}, "meminfo_path": path, "cgroup_root": path, "self_cgroup": path,
        "raw_log_path": path}` - UX-850
        added the peak-RSS pair, UX-854 the raw log path `poll()` rereads
        for `pid_to_element` once a second; all optional (`{}`/the real
        file) for a guard driving `tick()`/`note_running`/`note_done`
        directly."""
        scratch = scratch or {}
        self.global_fd = global_fd
        self.proxy_fds = dict(proxy_fds)
        self._fifo_of, self._vault_id = self._identities()  # UX-1721
        self.plan = dict(plan)
        self.median_slack = statistics.median(self.plan.values()) if self.plan else 0
        self.element_max_jobs: dict = {}
        self.running: set = set()
        self.granted = dict.fromkeys(self.proxy_fds, 0)
        self.grants = self.drains = 0
        # UX-854: leaks refilled at `note_done` (the proxy's remainder, to the vault) or on `tick()` (a dead wrapper
        # holder's tokens, back to its running element's proxy).
        self.leaks = self.tokens_refilled = 0
        self.debt: dict[str, dict[str, int]] = {}  # UX-1462 review: exit refunds unpaid, by cause
        self.unsent = 0  # UX-1462 review 3: read from the vault, refused on the way back
        self.ledger_path = ledger_path
        self._holders = _HolderTail(ledger_path) if ledger_path else None
        self._dead_unpaid: dict = {}  # UX-1462 review 4: the last audit's verified-dead holders it could not refund
        #: UX-1528: exits a failed read left open. UX-2730: to the ledger's size then (None, all of it): what was taken
        #: since is another sandbox's
        self._unclosed: dict[str, Optional[tuple[int, int]]] = {}
        self._exited: set = set()  # UX-1832: every exit, ever
        self._cuts, self._doubted = 0, set()  # UX-2613: `_doubt`
        self.decisions_path = scratch.get("decisions")
        self.proxies_dir = scratch.get("proxies_dir")
        # UX-850: memory is a second resource the pool reads - withheld
        # when granting would push an element's held tokens past what
        # its own planned peak RSS leaves room for.
        self.peak_rss = dict(scratch.get("peak_rss") or {})
        self.meminfo_path = scratch.get("meminfo_path") or _MEMINFO_PATH
        self.cgroup_paths = (scratch.get("cgroup_root") or _CGROUP_ROOT, scratch.get("self_cgroup") or _SELF_CGROUP)
        self.memory_withheld = 0
        self.raw_log_path = scratch.get("raw_log_path")
        self.pid_to_element: dict = {}
        self._pid_map_interval_s = 1.0
        self._pid_map_read_at = 0.0
        self._decisions_read, self._decisions_at = 0, _START  # complete rows; where the last ended
        self._done_seen: set = set()  # (element, nonce): a sandbox already exited
        self._live: dict[str, dict] = {}  # UX-1530: element -> {nonce: shim pid} of sandboxes not yet exited
        self._unread_polls = 0  # UX-1529 review: polls in a row the decisions file could not be read
        self._good_reads = 0  # UX-1530 review: decisions reads that succeeded
        self._unclaimed_at: dict[str, int] = {}  # element -> `_good_reads` when its unclaimed tokens were drained
        self._deferred: set = set()  # UX-1663: exited elements whose holds close when their refund commits
        self._looks: dict[str, _Look] = collections.defaultdict(_Look)
        self._lent_in: dict[str, int] = {}  # UX-1663: element -> tokens written into its proxy, ever
        self._drained: dict[str, int] = {}  # UX-1663: element -> bytes read back out of it, ever
        self._stopping = False
        self._done_lock = threading.Lock()
        self._booked: set = set()  # (element, cause): an exit debt's incident row already written
        self.interval_s = JOBSERVER_BROKER_INTERVAL_S
        self.proxy_empty_s: dict = {}  # UX-1517: per running element, estimated as the vault's `vault_empty_s`
        self._proxy_at: dict = {}  # element -> (clock, readable) after the last tick's grants
        self._stop = threading.Event()
        self._thread = None
        self.stopped = True
        os.set_blocking(global_fd, False)

    def slack_for(self, element: str):
        return self.plan.get(element, self.median_slack)

    def _peak_for(self, element: str, median_peak) -> int:
        """The element's own planned peak, or `median_peak` (the plan's
        median, over `self.peak_rss`'s own values) for one `note_running`
        named but `--plan` did not (UX-853)."""
        peak = self.peak_rss.get(element)
        return median_peak if peak is None else peak

    def _memory_gate(self, element: str, grant_n: int, mem_available: Optional[int]) -> int:
        """UX-850/853: `grant_n` if granting it still fits under
        `MemAvailable` once every *running* element's own peak RSS times
        its held tokens (`reserved`) is set aside first, else 0 and a
        ledger row carrying `reserved`. Whole-or-nothing per tick - a
        shrunk grant is still a decision this tick's later elements
        would have to re-derive room for. `reserved` is read fresh each
        call, so an element already granted earlier this tick counts at
        its new total, not its start-of-tick one."""
        if not self.peak_rss or mem_available is None:
            return grant_n
        median_peak = statistics.median(self.peak_rss.values())
        candidate_peak = self._peak_for(element, median_peak)
        reserved = sum(
            self._peak_for(running, median_peak) * (1 + self.granted[running]) for running in self.running
        )  # +1 each: implicit
        if mem_available - reserved - candidate_peak * grant_n >= 0:
            return grant_n
        self.memory_withheld += 1
        self._log(
            {
                "event": "memory_withheld",
                "element": element,
                "tokens": grant_n,
                "mem_available": mem_available,
                "peak_rss": candidate_peak,
                "reserved": reserved,
                "t": time.time(),
            }
        )
        return 0

    def _cap_for(self, element: str) -> Optional[int]:
        max_jobs = self.element_max_jobs.get(element)
        return None if max_jobs is None else max(0, max_jobs - 1)

    def _log(self, row: dict) -> None:
        _append_row(self.ledger_path, row)

    def note_running(self, element: str, max_jobs: Optional[int] = None) -> None:
        """A sandbox for `element` started (the shim's own decision row)."""
        if element not in self.proxy_fds:
            return  # no proxy was pre-created for it - nothing to grant
        self._doubt(element)  # before it runs: every row of a sandbox started after the cut is read
        self.running.add(element)
        if max_jobs is not None:
            self.element_max_jobs[element] = max_jobs

    def note_done(self, element: str) -> None:
        """`element`'s sandbox exited - drain its proxy back to the
        global FIFO, non-blocking, in bulk reads (UX-1485). UX-854:
        whatever `granted` still exceeds the drained bytes was held by a
        wrapper holder now gone with the sandbox - written back to the
        global FIFO too, as a `leaked` row (`pid: null`, the holders are
        gone or unknown) rather than left to shrink the pool."""
        self.running.discard(element)
        fd = self.proxy_fds.get(element)
        if fd is None:
            return
        self._looks[element].lent = frozenset()
        # UX-1462 review 2: owed in full before any I/O; the drain re-tags only what it reads.
        owed, self.granted[element] = self.granted[element], 0
        self._owe(element, "undrained", owed)
        self._drain_proxy(element, fd)
        if element in self.debt:
            self._repay(element)
        unread = "undrained" in self.debt.get(element, {})  # its drain failed: no look says who lives yet
        if element in self._unclaimed_at or (unread or self._decisions_at.restarts) and not self._stopping:
            self._deferred.add(element)  # UX-1663: a live sandbox's row may be lost - closed as its refund commits
        else:
            self._close_holders_of(element)

    def _ledger_cut(self) -> bool:
        return self._holders is not None and self._holders.restarts > 0

    def _doubt(self, element: str) -> bool:
        """UX-2613: whether `element` had tokens out when the ledger was cut: a row that went may name their holder, so
        the tail's silence is no evidence that there is none. Until each is home."""
        if self._holders is not None and self._holders.restarts != self._cuts:
            self._cuts = self._holders.restarts
            self._doubted |= self.running | self.debt.keys() | {e for e, out in self.granted.items() if out}
        return element in self._doubted

    def _drain_proxy(self, element: str, fd: int) -> None:
        """UX-1462 review 2: each byte read retires one `undrained` token as `drain_back`; a clean empty
        proxy leaves the rest to a holder gone with the sandbox (`sandbox_exit`). A failing read keeps
        it `undrained`, re-read on the next tick and at stop - never refunded from nothing. UX-1663: a byte past
        the proxy's room is a mint whatever it would retire; within it, `unclaimed` goes home as `drain_back`.
        UX-2083: what a live holder of this proxy still holds stays `unclaimed` until it releases or dies."""
        took = self._counts(element)  # acquire rows before the first byte: each row lands after its bytes left
        looked = self._rows_of(element)
        lives, flying = self._living(element)  # before the read: a holder gone by now wrote its last byte before it
        got, failed, gave = 0, False, None
        try:
            while True:
                try:
                    read = len(_read_tokens(fd, _DRAIN_CHUNK))  # UX-1485: bulk; UX-1494: a transient EIO is read again
                except OSError:
                    failed = True
                    break
                if not read:
                    break
                got += read
            parked = self.debt.get(element, {}).get("undecided", 0)
            # release rows after the last byte: each lands first
            gave = self._counts(element) if got or parked else took
        finally:
            self._book_drain(element, got, took, gave)  # an interrupt after a read books its bytes, on the safe side
        if failed:
            self._looks[element].rows = None  # some bytes may be read, but nothing was seen: look again before paying
            return
        room = self._room(element, took, gave)
        look = self._looks[element]
        uncounted = room is None and self._holders is not None and not self._holders.restarts
        look.held, look.rows = {} if self._stopping else lives, None if uncounted else looked  # stop pays them all
        flying = flying if room is None else min(flying, room)
        look.kept, look.spare = sum(lives.values()) + flying, room - flying if room else 0
        missing = self.debt.get(element, {}).get("undrained", 0)
        if self._stopping:
            self._pay_gone(element, "undrained", missing)
        elif missing:  # UX-1530 review: a sibling may hold them
            self._move(element, "undrained", "unclaimed", missing)
            self._unclaimed_at[element] = self._good_reads
            if not self.decisions_path:
                self._expire(element)
        elif element not in self._unclaimed_at and not self._decisions_at.restarts:
            self._close_deferred(element, read=False)  # the drain that failed at its exit found every byte home

    def _pay_gone(self, element: str, source: str, tokens: int) -> None:
        """An exit's refund of what no live process holds. The room its last drain left past a live holder's own is
        a token no row names: its payment closes that room to a later mint."""
        if tokens:
            look = self._looks[element]
            self._drained[element] = self._drained.get(element, 0) + min(tokens, look.spare)
            look.spare = 0
            self._move(element, source, "sandbox_exit", tokens)

    def _drawn(self, element: str, key: tuple, holds) -> int:
        """The tokens of `key`'s open `holds` that left `element`'s proxy."""
        return sum(hold[1] for hold in holds if self._source(hold[4], hold[3], key)[1] == element)

    def _room(self, element: str, took: Optional[tuple], gave: Optional[tuple]) -> Optional[int]:
        """UX-1663: the bytes `element`'s proxy may still give back; None with either count unknown."""
        if took is None or gave is None or took[1] != gave[1]:
            return None
        return max(0, gave[2] - max(took[0], gave[0]) - self._drained.get(element, 0))  # review 2: held tokens

    def _book_drain(self, element: str, got: int, took: Optional[tuple], gave: Optional[tuple]) -> None:
        """UX-1663: `got` bytes retire `undrained` first; past it, `unclaimed` only within the proxy's room - lent in,
        less acquired, plus released, less drained - and with either count unknown, none. The rest is surplus."""
        owed = self.debt.get(element, {})
        back = min(got, owed.get("undrained", 0))
        self._move(element, "undrained", "drain_back", back)
        self._drained[element] = self._drained.get(element, 0) + back
        rest, parked = got - back, owed.get("undecided", 0)
        # UX-2613: past a cut nobody can count the room, so a byte within what is owed is that token, never a mint
        room = rest + parked if self._ledger_cut() else self._room(element, took, gave) or 0
        if (took is None or gave is None) and self._holders is not None and not self._holders.restarts:
            held = min(rest, owed.get("unclaimed", 0))
            self._move(element, "unclaimed", "undecided", held)  # UX-1831: booked by the next good read
            self._note_surplus_of(element, rest - held)
            return
        decided = min(parked, room)
        given_back = min(rest, room - decided, owed.get("unclaimed", 0))
        self._move(element, "undecided", "drain_back", decided)
        self._move(element, "unclaimed", "drain_back", given_back)
        self._drained[element] += decided + given_back  # a mint's bytes were never its
        self._mint_undecided(element)
        self._note_surplus_of(element, rest - given_back)  # UX-1454: more than was granted is a client's mint

    def _mint_undecided(self, element: str) -> None:
        """UX-1831: bytes no good read placed in the proxy's room are a mint; the tokens they stood for are still out."""
        minted = self.debt.get(element, {}).get("undecided", 0)
        if minted:
            self._move(element, "undecided", "unclaimed", minted)
            self._unclaimed_at.setdefault(element, self._good_reads)
            self._note_surplus_of(element, minted)

    def _living(self, element: str) -> tuple[dict, int]:
        """UX-2083: `({key: tokens}, flying)` of the holders of `element`'s proxy whose process, of this pid namespace,
        lives: the tail's open holds, and what released ones may still be writing back - a release row lands before
        its bytes. A tail that started over lost rows: there, what the last look found still counts."""
        holders = self._holders
        if holders is None:
            return {}, 0
        found = dict(self._looks[element].held) if holders.restarts else {}
        for key, holds in holders.holds.items():
            if tokens := self._drawn(element, key, holds):
                found[key] = max(tokens, found.get(key, 0))
        gone = {}
        for key, counts in holders.let_go.items():
            gone[key] = sum(n for (own, fifo), n in counts.items() if self._source(fifo, own, key)[1] == element)
        either = found | {key: back for key, back in gone.items() if back}  # in row order, never a set's
        lives = [key for key in either if _holder_lives(key)]
        return {key: found.get(key, 0) for key in lives}, sum(gone.get(key, 0) for key in lives)

    def _counts(self, element: str) -> Optional[tuple]:
        """UX-1663: `(acquired, restarts, lent in + released)` for `element`'s proxy, the tail read first; None when the
        tail started over - its counts are not this proxy's - or the read booked no ledger: a row past it is unread."""
        holders = self._holders
        if holders is None:
            return None
        holders.refresh()
        if holders.restarts or holders.unread:
            return None
        took = self._of(holders.acquired, element)
        return took, holders.restarts, self._lent_in.get(element, 0) + self._of(holders.released, element)

    def _of(self, counts: dict, element: str) -> int:
        """UX-1721: the tokens of `counts` that left `element`'s proxy - its FIFO, else (no FIFO) its own row."""
        return sum(tokens for (own, fifo), tokens in counts.items() if self._source(fifo, own)[1:] == (element,))

    def _move(self, element: str, source: str, cause: str, tokens: int = 1) -> None:
        if tokens > 0:
            owed = self.debt[element]
            owed[source] -= tokens
            if not owed[source]:
                del owed[source]
            self._owe(element, cause, tokens)

    def _note_surplus_of(self, element: str, surplus: int) -> None:
        if surplus:
            self.surplus += surplus
            self._log({"event": "surplus", "element": element, "tokens": surplus, "t": time.time()})

    def _owe(self, element: str, cause: str, tokens: int) -> None:
        """UX-1462 review 2: the refund `element`'s exit owes the vault, by cause - `drain_back` the
        proxy's own bytes, `sandbox_exit` those a holder gone with the sandbox took."""
        if tokens > 0:
            owed = self.debt.setdefault(element, {})
            owed[cause] = owed.get(cause, 0) + tokens

    def _repay(self, element: str) -> None:
        """UX-1462 review: an exited element's refund is a debt until the vault takes it, retried every tick.
        Review 2: a cause's first attempt is the incident - a `drain` row, and one `leaked` row for a
        holder's tokens; a later landing is a `repaid` row naming its cause, never a second incident.
        `undrained` tokens are still in the proxy: never refunded, only re-read (`_settle`). UX-1663: a cause is
        owed until its write lands, booked per write."""
        debt = self.debt.get(element, {})
        for cause, owed in sorted(debt.items()):
            if cause in ("undrained", "unclaimed", "undecided"):
                continue
            first = (element, cause) not in self._booked
            self._booked.add((element, cause))
            with _signals_held():  # UX-1650: the write and its booking are one step
                landed = _put_tokens(self.global_fd, owed, _Owed(debt, cause)).landed
            self.tokens_refilled += landed if cause == "sandbox_exit" else 0
            row = {"element": element, "tokens": landed, "t": time.time()}
            if first and cause == "drain_back":
                self.drains += 1
                self._log({"event": "drain"} | row | _shortfall(owed, landed))
            elif first:
                self.leaks += 1
                self._log({"event": "leaked", "pid": None} | row | _shortfall(owed, landed))
            elif landed:
                self._log({"event": "repaid", "cause": cause} | row)
        if element in self.debt and not debt:
            del self.debt[element]
            if element not in self.running and not self.granted.get(element):
                self._doubted.discard(element)

    def _settle(self) -> None:
        """Every exit debt, each tick and at stop: a proxy a failing read left `undrained` is re-read first."""
        _send_home(self)
        for element in list(self.debt):
            if element not in self.running and self._stale(element):
                self._drain_proxy(element, self.proxy_fds[element])
            if element in self._unclaimed_at and element not in self.running and not self.decisions_path:
                self._expire(element)
            self._repay(element)

    def _stale(self, element: str) -> bool:
        """Whether an exited element's proxy is worth another drain: something undecided, or a live holder moved."""
        look = self._looks[element]
        if self.debt[element].keys() & {"undrained", "undecided"}:
            return True
        if element in self._unclaimed_at and look.rows != self._rows_of(element):  # held by others since
            return True
        if element in self._unclaimed_at and self._ledger_cut() and _count_tokens(self.proxy_fds[element]) != 0:
            return True  # UX-2613: a holder no row names gave back
        held = look.held
        return bool(held) and (_count_tokens(self.proxy_fds[element]) != 0 or not all(map(_holder_lives, held)))

    def _rows_of(self, element: str) -> tuple:
        """What the tail as last read says left and came back to `element`'s proxy."""
        holders = self._holders
        return () if holders is None else (self._of(holders.acquired, element), self._of(holders.released, element))

    @staticmethod
    def _holder_element(key: tuple, element: str, pid_to_element: dict) -> Optional[str]:
        """UX-1451 review: the sandbox a holder belongs to - its own row's
        element, else the trace's pid map for a host pid only; a
        namespaced pid's map entry may be another sandbox's same number."""
        if element:
            return element
        return None if _namespace_unsure(key) else pid_to_element.get(key[0])

    def _identities(self) -> tuple:
        """`({dev:ino: element}, vault's dev:ino)`, read once; an unread vault is None - any other FIFO reads as it."""
        named = {f"{i[0]}:{i[1]}": e for e, fd in self.proxy_fds.items() if (i := _fd_identity(fd))}
        vault = _fd_identity(self.global_fd)
        return named, f"{vault[0]}:{vault[1]}" if vault else None

    def _source(self, fifo: str, own: str, key: Optional[tuple] = None, pid_map: Optional[dict] = None) -> tuple:
        """`(kind, element)` of the pool a hold drew from: its row's `fifo` decides - `proxy` (its element), `vault`,
        or `foreign` (no pool of ours); a row without one is `element`: its own, else (a key given) the pid map's."""
        if fifo:
            if fifo in self._fifo_of:
                return "proxy", self._fifo_of[fifo]
            return ("vault", None) if self._vault_id in (None, fifo) else ("foreign", None)
        if own or key is None:
            return "element", own or None
        return "element", self._holder_element(key, "", self.pid_to_element if pid_map is None else pid_map)

    def _runs(self, key: tuple, held: list, pid_map: Optional[dict] = None) -> list:
        """One scope's holds, oldest first, in runs of one `_source`; a zero-token hold rides the run after it (else
        the one before) - `ledger._Pairing` never opens one, so no row may close it alone."""
        runs: list = []
        zeros: list = []
        for hold in held:
            if not hold[1]:
                zeros.append(hold)
                continue
            source = self._source(hold[4], hold[3], key, pid_map)
            if runs and runs[-1][0] == source:
                runs[-1][1].extend(zeros + [hold])
            else:
                runs.append((source, zeros + [hold]))
            zeros = []
        if zeros and runs:
            runs[-1][1].extend(zeros)
        return runs

    def _untagged(self, holders: _HolderTail, key: tuple) -> list:
        """UX-1721: the key's untagged holds in leading runs of one source each exiting sandbox's - every reader closes
        an `of ""` row's holds oldest first, so none closes behind another source's."""
        held = next((group for group in holders.scopes(key) if not group[-1][3]), [])
        runs = [(source[1], run) for source, run in self._runs(key, held)]
        found = []
        for src, run in itertools.takewhile(lambda run: run[0] in self._unclosed, runs):
            if mine := self._before_exit(src, run):
                found.append((src, mine))
            if len(mine) < len(run):
                break
        return found

    def _before_exit(self, element: str, holds: list) -> list:
        """UX-2730: those of `holds` whose acquire row was in the ledger when `element`'s pending exit came."""
        mark = self._unclosed[element]
        through = None if mark is None or self._holders is None else self._holders.marks.get(mark, 0)
        return [hold for hold in holds if through is None or hold[0] <= through]

    def _tagged(self, element: str, holds) -> list:
        """`element`'s own-tagged `holds` its exit closes: none drawn from the vault, but one before the last it paid - a
        `closed` row takes the oldest first, so every reader would close that one."""
        mine = self._before_exit(element, [hold for hold in holds if hold[3] == element])
        while mine and self._source(mine[-1][4], element)[0] == "vault":
            mine.pop()
        return mine

    def _close_group(self, holders: _HolderTail, key: tuple, element: str, group: list) -> None:
        tokens = sum(hold[1] for hold in group)
        closes = holders.close(key, group)  # closed whether or not its row lands (UX-1459)
        self._log(
            {"event": "closed", "element": element, "tool": group[-1][2], "pid": key[0], "tokens": tokens}
            | {"cause": "sandbox_exit", "t": time.time()}
            | _holder_fields(key)
            | closes
        )

    def _close_holders_of(self, element: str, read: bool = True) -> None:
        """UX-1455 review: the exit refund above already paid every token
        this sandbox's holders took, so their acquires close here with no
        refund - the audit must never pay them a second time. UX-1528: a failed
        read leaves `element` in `_unclosed`, closed by the next good read."""
        self._exited.add(element)
        if self._holders is not None:
            self._unclosed[element] = None
            if self._closed_tail(read) is None:
                self._unclosed[element] = self._holders.mark()

    def _closed_tail(self, read: bool = True) -> Optional[dict]:
        """UX-1528: the tail, read once (`read` off: just now, by `_expire`), each `_unclosed` sandbox's holders closed from it; None on a failed read."""
        holders = self._holders
        tail = None if holders is None else holders.refresh() if read else holders.outstanding
        if holders is None or tail is None:
            return None
        for key, holds in list(holders.holds.items()):
            for element in sorted(self._unclosed):  # UX-1552: a reused key's holds each close with their own sandbox
                mine = [] if key in self._looks[element].held else self._tagged(element, holds)
                for own in dict.fromkeys(hold[3] for hold in mine):  # one row per acquire `element`: its `of`
                    self._close_group(holders, key, element, [hold for hold in mine if hold[3] == own])
            for element, group in self._untagged(holders, key):
                if key in self._looks[element].held:  # UX-2083: its tokens are still owed, not paid
                    break
                self._close_group(holders, key, element, group)
        self._unclosed.clear()
        holders.marks.clear()
        return tail

    def _audit_wrapper_leaks(self, pid_to_element: dict) -> None:
        """UX-854's verifier (point 1): when a `Broker` exists, it is the
        *sole* auditor of wrapper holders on this ledger -
        `PoolController.audit_leaks` stays off (`broker_owns_audit`), so
        the two never race the same file unlocked. A gone holder's run of
        tokens drawn from a *running* element's proxy goes back to it (UX-1832: while
        that element has never exited); one from the vault, or a proxy
        whose element is not running, goes back to the global FIFO with
        `PoolController.audit_leaks`'s own row shape plus `element:
        null`; one an exit already paid, or from no pool of ours, is
        closed unrefunded. A pid this call already closed with a `leaked` row does
        not resurface: the next read of `ledger_path` pops it."""
        holders = self._holders
        if holders is None or (self._unclosed and self._closed_tail() is None):  # UX-1528: closed before any audit
            return
        self._dead_unpaid = {}
        for key, tool, tokens, own in _gone_holders(holders):
            if not tokens:  # UX-1657: nothing to refund, but the hold is closed
                self._log(_closed_empty(holders, key, tool, own) | {"element": own or None, "t": time.time()})
                continue
            group = next((group for group in holders.scopes(key) if group[-1][3] == own), [])
            for (kind, src), run in self._runs(key, group, pid_to_element):  # each leading run, oldest first
                owed, tool = sum(hold[1] for hold in run), run[-1][2]
                unsure = kind == "element" and src is None and not own and _namespace_unsure(key)
                pending = kind in ("element", "proxy") and src in self._deferred  # the exit refund (UX-1663)
                if unsure or pending and not (src and self._pay_dead(src, owed)):
                    break  # ownership unsure (UX-1451 review), or what the exit still owes
                lent = bool(src) and src in self.running and key in self._looks[src].lent
                paid = not own and src in self._exited and not lent or kind == "proxy" and src not in self.running
                paid = paid or pending
                if kind == "foreign" or kind != "vault" and paid:
                    closes = holders.close(key, run)  # no pool of ours, or its element's exit paid it: never refunded
                    self._log(
                        {"event": "closed", "element": src, "tool": tool, "pid": key[0], "tokens": owed}
                        | {"cause": "foreign_fifo" if kind == "foreign" else "sandbox_exit", "t": time.time()}
                        | _holder_fields(key)
                        | closes
                    )
                    continue
                element = src if kind != "vault" and src in self.running and src in self.proxy_fds else None
                if element is not None:
                    landed = _put_tokens(self.proxy_fds[element], owed).landed  # UX-1457: a full proxy owes the rest
                    self._lent_in[element] = self._lent_in.get(element, 0) + landed
                else:
                    landed = _put_tokens(self.global_fd, owed).landed
                self._note_unpaid(key, owed - landed)
                if not landed:
                    break
                closes = holders.settle_run(key, tool, owed, landed, run)
                self.leaks += 1
                self.tokens_refilled += landed
                self._log(
                    {"event": "leaked", "pid": key[0], "tokens": landed, "t": time.time()}
                    | ({"element": element} if element else {"tool": tool, "element": None})
                    | _holder_fields(key)
                    | closes
                    | _shortfall(owed, landed)
                )
                if landed < owed:
                    break

    def _note_unpaid(self, key: tuple, owed: int) -> None:
        if owed > 0:
            self._dead_unpaid[key] = self._dead_unpaid.get(key, 0) + owed  # UX-1462 review 4: dead, owed the rest

    def tick(self, pid_to_element: Optional[dict] = None) -> None:
        """One control step: whatever is readable on the global FIFO
        right now is handed to the running element with the least slack
        first, filling it to its own cap before moving to the next -
        never round-robin, so the element that most needs a core gets
        every token it can use before the next one sees any. UX-854's
        wrapper-leak audit runs every call, independent of whether the
        global FIFO had anything to distribute this tick."""
        self._settle()
        self._audit_wrapper_leaks(pid_to_element or {})
        carried = self.unsent
        if not _drain_vault(self):
            self._sample_proxies()
            return
        order = sorted((self.running & self.proxy_fds.keys()), key=lambda element: (self.slack_for(element), element))
        # UX-850: read once per tick, not per element - `MemAvailable`
        # moves on the host's own clock, not the broker's ordering.
        mem_available = read_build_memory(self.meminfo_path, *self.cgroup_paths)[0] if self.peak_rss else None
        for element in order:
            if self.unsent <= 0:
                break
            cap = self._cap_for(element)
            room = self.unsent if cap is None else max(0, cap - self.granted[element])
            grant_n = min(self.unsent, room)
            if grant_n <= 0:
                continue
            grant_n = self._memory_gate(element, grant_n, mem_available)
            if grant_n > 0:
                grant_n = _put_tokens(self.proxy_fds[element], grant_n).landed
            if grant_n <= 0:
                continue
            self.granted[element] += grant_n
            self._lent_in[element] = self._lent_in.get(element, 0) + grant_n
            self.unsent -= grant_n
            self.grants += 1
            self._log({"event": "grant", "element": element, "tokens": grant_n, "t": time.time()})
        # No running element in the plan could take the rest (every proxy at its cap, or nothing
        # running yet) - hand it back rather than let it sit lost in this tick's own read.
        _send_home(self, carried)
        self._sample_proxies()

    def _sample_proxies(self) -> None:
        """UX-1517: a running element's proxy empty after the grants at both ends of an interval counts it in
        `proxy_empty_s`. An endpoint estimate, as `vault_empty_s`: who waited is the client's `wait_s`."""
        now = self.clock()
        for element in sorted(self.running & self.proxy_fds.keys()):
            readable = _count_tokens(self.proxy_fds[element])
            was_at, was = self._proxy_at.get(element, (now, None))
            empty = was == 0 and readable == 0
            self.proxy_empty_s[element] = self.proxy_empty_s.get(element, 0.0) + (now - was_at if empty else 0.0)
            self._proxy_at[element] = (now, readable)
        for element in self._proxy_at.keys() - self.running:
            del self._proxy_at[element]

    def _scan_decisions(self) -> bool:
        """False when the decisions file could not be read: a listed marker's row may be unread."""
        if not self.decisions_path:
            return True
        read = _read_rows(self.decisions_path, self._decisions_at)
        if read is None:
            return False
        rows, self._decisions_at = [decision_row(row) for row in read[0]], read[1]  # UX-3087: a sandbox can write one
        self._good_reads += 1
        _log_malformed(self, "decisions", rows)
        for row in rows:
            element, decision = (row.get("element"), row.get("decision")) if row else (None, None)
            if row and element and decision and decision != JOBSERVER_PINNED:
                pid, start = row.get("pid"), row.get("start")
                if not isinstance(start, int) or isinstance(start, bool):  # an older shim's row: read it now
                    start = _start_time(pid) if isinstance(pid, int) else None
                with self._done_lock:  # UX-1530: a sandbox is its (element, nonce); the pid is for liveness
                    self._live.setdefault(element, {})[row.get("nonce")] = (pid, start)
                self.note_running(element, row.get("max_jobs"))
                self._claim(element)
        self._decisions_read += len(rows)
        return True

    def _claim(self, element: str) -> None:
        """UX-1530 review: tokens a drain found missing are lent again to the sandbox started since. UX-1831: parked
        bytes get one more read first; still unread, they wait for this sandbox's exit."""
        if self.debt.get(element, {}).keys() & {"undrained", "undecided"} and not self.granted[element]:
            self._drain_proxy(element, self.proxy_fds[element])
        tokens = self.debt.get(element, {}).pop("unclaimed", 0)
        self._unclaimed_at.pop(element, None)
        self._deferred.discard(element)  # UX-1663: lent again, its holds close with the sandbox started since
        if tokens:
            self._looks[element].lent = self._lent_on(element, tokens)
            self.granted[element] += tokens
            self._log({"event": "claimed", "element": element, "tokens": tokens, "t": time.time()})
        if element in self.debt and not self.debt[element]:
            del self.debt[element]

    def _lent_on(self, element: str, tokens: int) -> frozenset:
        """The holders whose `tokens` a claim lends on; none when their rows name more: an exit paid one of them."""
        if self._holders is None or self._holders.refresh() is None:
            return frozenset()
        drawn = {key: self._drawn(element, key, holds) for key, holds in self._holders.holds.items()}
        return frozenset(key for key, held in drawn.items() if held) if sum(drawn.values()) <= tokens else frozenset()

    def _expire_unclaimed(self) -> None:
        """Unclaimed `_CLAIM_READS` reads after their drain, with no sandbox of the element live: a holder's, gone.
        UX-1656: once the decisions file started over, a live sandbox's row may be lost - nothing expires before stop."""
        if self._decisions_at.restarts:
            return
        for element, mark in list(self._unclaimed_at.items()):
            if self._good_reads - mark >= _CLAIM_READS and not self._live.get(element):
                self._expire(element)

    def _expire(self, element: str) -> None:
        """UX-2083: `unclaimed` tokens are a gone holder's, less those the last drain's look found a live holder of the
        proxy with: they wait for its release or its death, its hold open. UX-1831: nothing is paid unread, nor while a byte is undecided: that look counted nothing."""
        owed, look = self.debt.get(element, {}).get("unclaimed", 0), self._looks[element]
        if 0 < owed <= look.kept or self._holders is not None and self._holders.refresh() is None:
            return
        if self._doubt(element) and not self._stopping:  # UX-2613: whoever holds it may be a row that went
            return
        if look.rows != self._rows_of(element):  # a late row: its holder, or its byte, is unseen; `_stale` looks again
            return
        kept = min(owed, look.kept)
        self._pay_gone(element, "unclaimed", owed - kept)
        if not kept:
            look.held = {}
            del self._unclaimed_at[element]
            self._close_deferred(element, read=False)
        elif owed > kept:
            self._close_holders_of(element, read=False)

    def _pay_dead(self, element: str, owed: int) -> bool:
        """UX-2083: a gone holder's `owed` tokens of an exited element's proxy, its row read and its process gone: paid
        of what no live holder's row names, however busy that proxy is. False while its bytes are not placed."""
        debt = self.debt.get(element, {})
        if debt.keys() & {"undrained", "undecided"}:
            return False
        living = sum(self._living(element)[0].values())
        self._move(element, "unclaimed", "sandbox_exit", min(owed, debt.get("unclaimed", 0) - living))
        self._repay(element)
        return True

    def _close_deferred(self, element: str, read: bool = True) -> None:
        """UX-1663: a deferred exit's holds close once its refund commits as `sandbox_exit`."""
        if element in self._deferred:
            self._deferred.discard(element)
            self._close_holders_of(element, read)

    def _list_done(self) -> list:
        if not self.proxies_dir:
            return []
        try:
            names = os.listdir(self.proxies_dir)
        except OSError:
            return []
        return [marker for marker in map(_done_marker, names) if marker]

    def _scan_done(self, listed: Optional[list] = None) -> None:
        for element, nonce in self._list_done() if listed is None else listed:
            self._exit_once(element, nonce)

    def _exit_once(self, element: str, nonce: Optional[str]) -> None:
        """UX-1530: the proxy is shared by an element's sandboxes - drained once none of them is live."""
        with self._done_lock:  # UX-1462 review 2: a poll thread past its join and stop() scan at once
            if (element, nonce) in self._done_seen:
                return
            self._done_seen.add((element, nonce))
            live = self._live.get(element, {})
            live.pop(nonce, None)
            if live:
                return
        self.note_done(element)

    def _dead_shims(self) -> list:
        """UX-1530 review: sandboxes whose shim is gone, marker or not (killed, its write refused) - the audit's
        liveness test, taken before the decisions read so a sandbox started since is known when they exit."""
        return [
            (element, nonce)
            for element, live in list(self._live.items())
            for nonce, (pid, start) in list(live.items())
            if isinstance(pid, int) and _shim_is_gone(pid, start)
        ]

    def _exit_dead_shims(self, dead: list) -> None:
        for element, nonce in dead:
            live = self._live.get(element, {})
            with self._done_lock:  # its marker may have been applied before its row was read
                self._done_seen.add((element, nonce))
                if live.pop(nonce, False) is False or live:
                    continue
            self.note_done(element)

    def _maybe_refresh_pid_to_element(self) -> None:
        """UX-854: the tracer's own `read_pid_to_element` re-streams the
        whole raw log - once a second, not once a 100ms tick, is the cap
        the task set. Bound as `pid_to_element_reader` at import time
        (this module never reaches the tracer for it directly)."""
        if not self.raw_log_path or not pid_to_element_reader:
            return
        now = time.monotonic()
        if now - self._pid_map_read_at < self._pid_map_interval_s:
            return
        self._pid_map_read_at = now
        self.pid_to_element = pid_to_element_reader(self.raw_log_path)

    def poll(self) -> None:
        """`_run()`'s own step: learn who is running or done, then
        distribute. Split from `tick()` so a guard can drive the
        distribution directly against a scripted population instead of
        real decision/`.done` files."""
        done = self._list_done()  # UX-1529: listed first - a marker's decision row was written before it
        dead = self._dead_shims()
        self._unread_polls = 0 if self._scan_decisions() else self._unread_polls + 1
        if self._unread_polls == _UNREAD_POLLS:
            self._log({"event": "decisions_unread", "polls": _UNREAD_POLLS, "markers": len(done), "t": time.time()})
        if self._unread_polls == 0 or self._unread_polls >= _UNREAD_POLLS:
            self._scan_done(done)
        self._exit_dead_shims(dead)
        self._expire_unclaimed()
        self._maybe_refresh_pid_to_element()
        self.tick(self.pid_to_element)

    def _run(self) -> None:
        try:
            _run_guarded(self, self.poll, self.interval_s, "broker")
        finally:
            _thread_exits()

    def start(self) -> None:
        self._thread = threading.Thread(target=self._run, daemon=True)
        try:
            _quiet_start(self._thread)
        except (RuntimeError, MemoryError):  # UX-3779: the host refused it, so `stop` has none to join
            self._thread = None
            raise

    def stop(self, peer_unknown: Optional[str] = None) -> None:
        """UX-1462 review 4: `peer_unknown` why another vault writer may still move tokens."""
        if not self._stop.is_set():  # UX-1701: set before the step; `set` takes the lock an interrupt strands
            self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=self.interval_s + _STOP_GRACE_S)
            if self._thread.is_alive():
                self._thread.join(timeout=2 * _STOP_GRACE_S)
            self.stopped = not self._thread.is_alive()
        self._peer_unknown = peer_unknown
        if not self.stopped or peer_unknown:  # UX-1462 review 3: a writer may be mid-move - touch nothing
            self._write_final()
            return
        self._stopping = True  # UX-1530 review: no sandbox runs after stop - nothing is left to claim
        for look in self._looks.values():
            look.held = {}  # every hold's token is paid below: each closes
        self._scan_done()  # UX-1462 review 2: a sandbox that exited after the last poll drains before the books
        again = self.running & self.debt.keys()  # running again, its last exit still owed: a claim whose reads failed
        for element in [element for element, tokens in self.granted.items() if tokens or element in again]:
            self._live.pop(element, None)  # bst has exited by stop: a proxy still lent, its marker never written
            self.note_done(element)
        for element, fd in self.proxy_fds.items():  # UX-1462 review 3: a `+` after an exit refund is a second copy
            self._drain_proxy(element, fd)
        for element in [element for element, owed in self.debt.items() if owed.get("undecided")]:
            self._drain_proxy(element, self.proxy_fds[element])
            self._mint_undecided(element)
        for element in list(self._unclaimed_at):
            self._move(element, "unclaimed", "sandbox_exit", self.debt.get(element, {}).get("unclaimed", 0))
        self._unclosed = dict.fromkeys(
            sorted(self._exited | self._deferred | self._unclosed.keys())
        )  # paid, each one: no hold of theirs outlasts the stop
        self._deferred.clear()
        self._closed_tail()
        self._settle()
        self._audit_wrapper_leaks(self.pid_to_element)  # UX-1462: the same last audit, the broker's own
        self._write_final()

    def _write_final(self) -> None:
        """UX-1462: vault == the controller's pool, read once both stopped. An unpaid exit refund is `debt`
        (UX-1462 review), a token still lent at the final row `lent`: either one reads unbalanced (review 2)."""
        if not self.ledger_path or self._holders is None:
            return
        refills, controller = _refills_by_cause(self.ledger_path)
        peer = controller.get("unknown") if controller.get("vault") is None else None  # its counts withheld
        reason = self._peer_unknown or peer if self.stopped else _OUTLIVED
        vault = None if reason else _count_tokens(self.global_fd)
        holders = None if reason or vault is None else self._closed_tail()  # a refused refill row stays closed
        _log_malformed(self, "ledger", self._holders.lost)  # UX-1536: the ledger lines the tail lost
        if holders is None:
            row = controller | {"event": "final", "source": "broker"} | _UNREAD | {"balanced": None}
            unknown = reason or (_UNCOUNTED if vault is None else _UNTAILED)
            row |= {"unknown": unknown, "proxy_empty_s": self._proxy_empty(), "t": time.time()}
            _append_row(self.ledger_path, row)
            return
        lent, pool = sum(self.granted.values()), controller.get("pool")
        dead, outstanding = _dead_and_live(holders, self._dead_unpaid)
        debt = sum(sum(owed.values()) for owed in self.debt.values()) + self.unsent + dead
        surplus = controller.get("surplus", 0) + self.surplus  # UX-1462 review 3: a minted token never balances
        surplus = surplus if pool is None else max(surplus, vault - pool)  # UX-1512 review: what it read
        forgotten = _forgotten_fields(self._holders)  # UX-1642: a restart's forgotten holders leave the books unread
        cut = forgotten or "restarted" in controller  # UX-1643: a cut the controller's tail saw, and this one read past
        erased = "erased" in controller  # UX-1643: the controller's count, read before its tail; its row carries it
        # UX-1586 review: vault + outstanding past the pool books a paid hold outstanding (True already needs lent and
        # debt 0) - never balanced
        over = isinstance(pool, int) and not isinstance(pool, bool) and (vault or 0) + outstanding > pool
        row = controller | {
            "event": "final",
            "source": "broker",
            "vault": vault,
            "lent": lent,
            "debt": debt,
            "holders": len(holders),
            "outstanding": outstanding,
            "refills": refills,
            "surplus": surplus,
            "balanced": None
            if pool is None or cut or erased
            else vault == pool and not lent and not debt and not surplus and not over,
            "unknown": _NO_POOL if pool is None else _FORGOTTEN if cut else _ERASED if erased else None,
            **forgotten,
            "proxy_empty_s": self._proxy_empty(),
            "t": time.time(),
        }
        _append_row(self.ledger_path, row | (_cut_short(row) if self.cut_short else {}))

    def _proxy_empty(self) -> dict:
        return {element: round(seconds, 3) for element, seconds in sorted(self.proxy_empty_s.items())}
