"""UX-845: `PoolController`, the jobserver as a client of its own FIFO. `cpu_sampler` is the tracer's
`/proc/stat` reader, bound by `tools.jobserver.bind_cpu_sampler` rather than imported.
"""

import contextlib
import errno
import os
import select
import threading
import time
from typing import Optional

from ._io import (
    _ACQUIRES,
    _CGROUP_ROOT,
    _ERASED,
    _FORGOTTEN,
    _MEMINFO_PATH,
    _OUTLIVED,
    _PSI_CPU_PATH,
    _PSI_MEMORY_PATH,
    _SELF_CGROUP,
    _STOP_GRACE_S,
    _UNARMED,
    _UNCOUNTABLE,
    _UNCOUNTED,
    _UNREAD,
    _UNSEEN,
    _UNTAILED,
    _acquires_landed,
    _append_row,
    _count_tokens,
    _cut_short,
    _dead_and_live,
    _log_malformed,
    _put_tokens,
    _quiet_start,
    _run_guarded,
    _shortfall,
    _thread_exits,
    read_psi_some_avg10,
)
from ._jsonl import regular_file
from .audit import (
    _UNVOUCHED,
    _closed_empty,
    _erased,
    _forgotten_fields,
    _gone_holders,
    _holder_fields,
    _HolderTail,
    _judged_at_read,
    _refills_by_cause,
)
from .memory import SLOT_BYTES, MemoryGate, _proc_table, joined_load, read_build_memory

#: Bound by `bst_native_build_tracer` right after it defines its own
#: `/proc/stat` reader - `None` until then, which only matters to a
#: caller that never sets it (a guard scripts `_sample_busy_cores`
#: directly instead, the same way it always has).
cpu_sampler = None


#: UX-2220: `bst_scheduler.TOOL`, spelled here: that module runs in bst's interpreter, never a worker's.
SCHEDULER_TOOL = "bst-scheduler"


#: UX-1515: the closed set of `cause` values a control row carries, one per reason the controller has.
CONTROLLER_CAUSES = (
    "no_sample",
    "in_band",
    "pool_floor",
    "streak",
    "tokens_idle",
    "rss_unsettled",
    "rss_over",
    "vault_full",
    "vault_refused",
    "underload",
    "memory_psi",
    "cpu_psi",
    "busy_over",
    "rss_over_width",
    "outside_load",
    "own_demand",
)


#: UX-1543: the causes that are the memory gate's own; any of them, or the gate withholding, writes the gate file red.
MEMORY_CAUSES = frozenset({"rss_unsettled", "rss_over", "rss_over_width", "memory_psi"})


#: UX-1515: a move against the previous move's direction within this many control rows (1 s) is a reversal.
REVERSAL_TICKS = 4


#: UX-2140: own_demand's quiet window after a memory event doubles from `REVERSAL_TICKS` up to this many ticks.
QUIET_MAX_TICKS = 64


#: UX-845 / Direction 20 argument 2: how often the pool is reconsidered -
#: an order of magnitude faster than `make -l`'s one-minute EMA, read
#: only at job start.
JOBSERVER_POOL_INTERVAL_S = 0.25


#: `some avg10` above this is "the machine is suffering", not just busy.
JOBSERVER_POOL_PSI_BOUND = 10.0


#: UX-850: memory's own bound, same reading, same threshold - a second
#: axis the CPU one says nothing about.
JOBSERVER_POOL_MEMORY_PSI_BOUND = 10.0


#: UX-852: how often outstanding wrapper tokens are audited against the
#: process table - decoupled from the pool's own 250ms cadence, since a
#: `kill(pid, 0)` sweep is a different concern at a different price.
JOBSERVER_AUDIT_INTERVAL_S = 1.0


#: UX-1462 review 3: a null verdict always names why.
_BROKERS_VERDICT = "a broker owns the audit: its final row carries the verdict"


try:
    _TICKS_PER_S = float(os.sysconf("SC_CLK_TCK"))
except (ValueError, OSError, AttributeError):  # pragma: no cover
    _TICKS_PER_S = 100.0


#: The shortest interval over which "cores busy" is a reading rather
#: than noise: one tick, the same derivation `read_cpu_sample`'s own
#: caller uses (`bst_native_build_tracer._CPU_MIN_INTERVAL_S`) -
#: computed again here from the same `os.sysconf` call rather than
#: imported, since this module never reaches the tracer.
_CPU_MIN_INTERVAL_S = 1.0 / _TICKS_PER_S


def _affine_cpus() -> int:
    """The CPUs the process may run on, as `usable_cpus()` reads them before its cgroup quota; not `os.cpu_count()`."""
    try:
        return max(1, len(os.sched_getaffinity(0)))
    except (AttributeError, OSError):
        return os.cpu_count() or 1


def _read_usage_s(path: str) -> Optional[float]:
    """A cgroup's CPU seconds since it was made: v1 `cpuacct.usage` (ns), v2 `cpu.stat`'s `usage_usec`."""
    try:
        with open(path, encoding="ascii", opener=regular_file) as handle:
            text = handle.read()
        if path.endswith("cpuacct.usage"):
            return int(text) / 1e9
        return next(int(line.split()[1]) for line in text.splitlines() if line.startswith("usage_usec ")) / 1e6
    except (OSError, ValueError, IndexError, StopIteration, UnicodeDecodeError):
        return None


#: UX-2666: how long a due memory withdraw waits in its tick for a token some make returns.
TOKEN_WAIT_S = 0.1
NO_RETURN_S = 120.0  # UX-2658: twice the minute a taken token comes back in (`RECENT_S`); then bst's floor is back


class PoolController:
    """UX-845: the jobserver as a client of its own FIFO.

    Every `INTERVAL_S`, `tick()` samples `cpu_busy_cores` (the same
    `/proc/stat` jiffy delta `HostSampler._to_cores` computes, :883-904)
    and, where `/proc/pressure/cpu` exists, PSI's `some avg10`, and moves
    the pool by at most one token: two consecutive samples below
    `capacity - 1` write a `+`; a sample above `capacity`, or PSI above
    `JOBSERVER_POOL_PSI_BOUND`, reads one token back - non-blocking, so a
    tick where every token is held records `withdraw_held`, and the pool
    shrinks on whichever later tick finds a token to read; patched, it
    posts a ticket (UX-2221), and a memory one waits for a token (UX-2666). `busy_cores`/`psi_some10` passed to `tick()` let a caller
    (the guard) script the series directly instead of reading `/proc`.

    UX-852: `start()` also runs `audit_leaks()` on its own
    `JOBSERVER_AUDIT_INTERVAL_S` cadence - a wrapper `SIGKILL`ed between
    its own `acquire` row and its trap's `release` never returns its
    tokens on its own; see `audit_leaks` for the liveness test.
    """

    surplus_max = 0  # UX-1454: the highest vault reading above the pool so far
    clock = staticmethod(time.monotonic)  # UX-1463: a guard scripts it
    idle_token_s = vault_empty_s = sampled_s = 0.0  # UX-1463: estimated from the vault's readable count
    _vault_at = None  # UX-1463: (clock, readable) at the last sample
    _sampled = None  # UX-3742: that sample, for the next row
    _unaudited = False  # UX-1723: `stop`'s audit read no ledger, so no holder in it was judged
    _budget = None  # UX-1937: `cpu_budget`, re-read when the affinity moves; `None` keeps the capacity given
    _budget_ids: Optional[tuple] = None  # the affinity the capacity was last resolved for
    _usage: Optional[str] = None  # UX-1936: the binding quota's own usage file; busy is read there
    _quota = 1.0  # UX-1936: that quota in CPUs, unrounded

    def __init__(
        self,
        fd: int,
        ceiling: int,
        capacity: Optional[int] = None,
        ledger_path: Optional[str] = None,
        psi_paths: Optional[dict] = None,
    ):
        """`psi_paths` (UX-850's own arg-count cap, `Broker`'s `scratch`
        one class up): `{"cpu": path, "memory": path}`, both optional -
        `None`/absent resolves to the real `/proc/pressure/*` file, so a
        guard scripts either or both away from the host's own.
        `trace_log`/`decisions` (UX-1134, with `meminfo`/`proc_root`/`cgroup_root`/`self_cgroup`
        optional) arm the no-plan `MemoryGate`.
        `psi_paths["broker_owns_audit"]` (UX-854's verifier, same cap):
        `True` when a `Broker` exists for this same ledger/FIFO - one
        auditor per capture, so `audit_leaks` is a no-op and `start`
        never spins its thread, rather than the two racing the same
        ledger unlocked. `psi_paths["seed"]` (UX-858, same cap): where
        the pool starts - `ceiling - 1` when absent, matching
        `open_jobserver`'s own default seed. `psi_paths["gate"]` (UX-1543):
        the file each tick writes `green` or `red` to, the memory gate a relay reads;
        `psi_paths["gate_rss"]` (`trace_log`, `decisions`, `peak_rss`) arms that file's own
        measured gate on a `--plan` build, the plan's peaks its finished ones."""
        psi_paths = psi_paths or {}
        self.broker_owns_audit = bool(psi_paths.get("broker_owns_audit"))
        self.fd = fd
        self.ceiling = ceiling
        self.capacity = capacity if capacity is not None else _affine_cpus()
        self._budget = psi_paths.get("cpu_budget")
        # Resolved at call time so a guard can point it away from the
        # host's own file - CI's runner has PSI, this box does not.
        self.psi_path = psi_paths.get("cpu") or _PSI_CPU_PATH
        self.psi_present = os.path.exists(self.psi_path)
        self.psi_memory_path = psi_paths.get("memory") or _PSI_MEMORY_PATH
        self.psi_memory_present = os.path.exists(self.psi_memory_path)
        self.memory_psi_withdraws = 0
        self.memory_rss_withdraws = 0
        self.interval_s = JOBSERVER_POOL_INTERVAL_S
        self.psi_bound = JOBSERVER_POOL_PSI_BOUND
        self.memory_psi_bound = JOBSERVER_POOL_MEMORY_PSI_BOUND
        # Matches what `open_jobserver` already seeded, and this is that
        # same count kept host-side - never below zero, never above
        # `ceiling - 1` (UX-858: the seed, not necessarily `ceiling - 1`).
        seed = psi_paths.get("seed")
        # UX-858's verifier: clamped, not refused - a hand-typed
        # --jobserver-seed above the ceiling must not start the pool
        # past the invariant every other guard holds (pool < ceiling).
        self.pool = ceiling - 1 if seed is None else min(seed, ceiling - 1)
        # UX-1134: with no plan, measured RSS gates each `+` (`trace_log`/`decisions` given only then).
        meminfo = psi_paths.get("meminfo") or _MEMINFO_PATH
        cgroup = (psi_paths.get("cgroup_root") or _CGROUP_ROOT, psi_paths.get("self_cgroup") or _SELF_CGROUP)
        patched = bool(psi_paths.get("patched"))
        self.memory_gate = (
            MemoryGate(
                psi_paths["trace_log"],
                psi_paths["decisions"],
                lambda: read_build_memory(meminfo, *cgroup, active=patched)[0],
                psi_paths.get("proc_root") or "/proc",
                patched=patched,
                opened=self.pool,
                slot_bytes=psi_paths.get("slot_bytes") or SLOT_BYTES,
            )
            if psi_paths.get("trace_log") and psi_paths.get("decisions")
            else None
        )
        self.gate_path = psi_paths.get("gate")
        self.gate_memory = self.memory_gate
        planned = psi_paths.get("gate_rss")
        self._init_rule(psi_paths, planned or {})
        if self.gate_memory is None and planned:
            self.gate_memory = MemoryGate(
                planned["trace_log"],
                planned["decisions"],
                lambda: read_build_memory(meminfo, *cgroup)[0],
                psi_paths.get("proc_root") or "/proc",
            )
            self.gate_memory.finished_peak.update(planned.get("peak_rss") or {})
        self.moves = 0
        self._below_streak = 0
        self._cpu = None  # (busy, total, t, cpu set) - own delta state
        self._stop = threading.Event()
        self._thread = None
        self._audit_thread = None
        # A controller that never `start()`s is trivially stopped -
        # `fixed` mode's report reads this without ever constructing one.
        self.stopped = True
        self.ledger_path = ledger_path
        self._holders = _HolderTail(ledger_path) if ledger_path else None
        self._dead_unpaid: dict = {}  # UX-1462 review 4: the last audit's verified-dead holders it could not refund
        self._latches: list = []  # UX-2220: [fd, "pending" | "drained" | "never"], one per keeper so far
        if ledger_path:
            open(ledger_path, "w", encoding="utf-8", opener=regular_file).close()  # UX-1664: a planted FIFO/link raises
            open(ledger_path + _ACQUIRES, "w", encoding="utf-8", opener=regular_file).close()  # UX-1643: from 0
            with contextlib.suppress(FileNotFoundError):  # another controller on this ledger unlinked it first
                os.unlink(ledger_path + _ACQUIRES)  # UX-1665: absent until a row is counted
        if self._holders is not None:
            self._holders.refresh()  # UX-1643: the tail knows the inode from its start, so a rotate is a cut
        os.set_blocking(fd, False)  # a withdrawal must never block on a client

    def _init_rule(self, psi_paths: dict, planned: dict) -> None:
        """UX-2140: own and target - patched, pool + 1 against capacity; else the live unpinned decision rows."""
        self.patched = bool(psi_paths.get("patched"))
        self.lender = psi_paths.get("lender")  # UX-3182: with a farm alone
        self._decisions = psi_paths.get("decisions") or planned.get("decisions")
        self._proc_root = psi_paths.get("proc_root") or "/proc"
        self.own: Optional[int] = None
        self.target: Optional[int] = None
        self._streak, self._checked = 0, False  # own_demand's ticks in a row; this tick reached its check
        self.tickets: Optional[int] = psi_paths.get("tickets")  # UX-2221: the withdraw-ticket FIFO, patched only
        self._posted: Optional[tuple[str, str]] = None  # (cause, reason) of the one ticket out
        self._posted_beside: dict = {}  # and `_beside` as it was posted
        self.tickets_booked = 0
        self.scarce: Optional[int] = psi_paths.get("scarce")  # UX-2670: the byte bst reads
        self._scarce = False  # what it said last
        self._before_memory = 0  # UX-2670: the pool before memory took from it, until it is that wide again
        #: UX-2658: the widest it has been since, how long only builds were wanting for more, the last tick's clock
        self._regrown: Optional[tuple[int, float, float]] = None
        self._ticketed = self.tickets is not None  # UX-2356: a final row's count is None when no ticket FIFO was opened
        if self.tickets is not None:
            os.set_blocking(self.tickets, False)
        self._quiet, self._since_memory, self._since_add = REVERSAL_TICKS, REVERSAL_TICKS, None

    def _sample_busy_cores(self) -> Optional[float]:
        sample = cpu_sampler() if cpu_sampler else None
        if not sample or "cpu_busy_jiffies" not in sample:
            return None
        ids = tuple(sample.get("affine_ids") or ())
        if self._budget is not None and ids != self._budget_ids:
            self._budget_ids = ids
            self.capacity, self._usage, quota = self._budget()
            self._quota = quota or float(self.capacity)
        if self._usage:
            return self._sample_quota_cores(self._usage)
        key = "affine" if sample.get("affine_cores") else "cpu"  # UX-1662: the set capacity counts
        busy, total = sample[f"{key}_busy_jiffies"], sample[f"{key}_total_jiffies"]
        cores = sample.get(f"{key}_cores" if key == "affine" else "cores", self.capacity)
        t = time.monotonic()
        which = (key, tuple(sample.get("affine_ids") or ()))  # the CPU set both ends of a delta must share
        was_busy, was_total, at, was_which = self._cpu or (None, None, None, which)
        self._cpu = (busy, total, t, which)
        if was_which != which:
            return None  # the set moved (or affine <-> host-wide): re-baseline, no delta spans two sets
        elapsed = t - at if at is not None else 0.0
        window = total - was_total if was_total is not None else 0
        if was_busy is None or elapsed < _CPU_MIN_INTERVAL_S or window <= 0:
            return None
        return round((busy - was_busy) * cores / window, 3)

    def _sample_quota_cores(self, usage: str) -> Optional[float]:
        """UX-1936: busy as the quota charges it - the cgroup's own CPU time over the wall, scaled to the capacity."""
        used, t, which = _read_usage_s(usage), time.monotonic(), ("quota", usage)
        prev, self._cpu = self._cpu, (used, None, t, which)
        if used is None or prev is None or prev[0] is None or prev[3] != which:
            return None  # a first reading, or one that crosses from the affinity to the quota, is a new baseline
        was_used, elapsed = prev[0], t - prev[2]
        if elapsed < _CPU_MIN_INTERVAL_S:
            return None
        return round(max(0.0, used - was_used) / elapsed * self.capacity / self._quota, 3)

    def _try_withdraw(self) -> bool:
        try:
            return bool(os.read(self.fd, 1))
        except BlockingIOError:
            return False
        except OSError as exc:
            if exc.errno == errno.EAGAIN:
                return False
            raise

    def _handle_overload(
        self,
        busy_cores: Optional[float],
        psi_some10: Optional[float],
        psi_over: bool,
        psi_mem10: Optional[float] = None,
        psi_mem_over: bool = False,
    ) -> tuple[str, str, str]:
        """`busy_cores`/PSI is over the bound - withdraw one token, unless
        the pool is already empty (the verifier's floor edge: nothing to
        read, so no attempt is made and no move is counted). UX-850:
        memory PSI is checked first so its reason - `_handle_overload`'s
        `memory psi` text - survives even when CPU is also over."""
        self._below_streak = 0
        if not psi_mem_over and self.own is not None and self.target is not None and self.own <= self.target:
            return self._own_demand(psi_mem10) or ("hold", "outside_load", f"own {self.own}<=target {self.target}")
        if self.pool == 0:
            return "hold", "pool_floor", "pool at floor"
        action = "withdraw_held"
        if psi_mem_over:
            cause, reason = "memory_psi", f"memory psi {psi_mem10}>{self.memory_psi_bound}"
        elif psi_over:
            cause, reason = "cpu_psi", f"psi {psi_some10}>{self.psi_bound}"
        else:
            cause, reason = "busy_over", f"busy {busy_cores}>capacity {self.capacity}"
        if self._try_withdraw():
            self.pool -= 1
            action = "withdraw"
        else:
            self._post(cause, reason)
            if psi_mem_over and self._await_token():
                action = "withdraw"
        return action, cause, reason

    def _await_token(self) -> bool:
        """UX-2666: patched, a memory withdraw with nothing unread waits `TOKEN_WAIT_S` for a make's returned token, which
        another make retakes before a tick can see it. The ticket stays out: the next tick reads it back or books it."""
        end, ready = time.monotonic() + TOKEN_WAIT_S, select.poll()
        ready.register(self.fd, select.POLLIN)
        while self.tickets is not None and (left := end - time.monotonic()) > 0:
            if ready.poll(left * 1000) and self._try_withdraw():
                self.pool -= 1
                return True
        return False

    def _post(self, cause: str, reason: str) -> None:
        """UX-2221: a due withdraw the vault could not pay asks the scheduler's next release for its token."""
        if self.tickets is None or self._posted is not None or self.pool < 1:
            return
        if cause != "memory_psi" and self.own is None:  # a CPU cause never posts on an unknown own
            return
        try:
            os.write(self.tickets, b"w")
        except OSError:
            return
        self._posted, self._posted_beside = (cause, reason), self._beside(cause)

    def _read_back(self) -> Optional[tuple[str, str]]:
        """UX-2221: the ticket posted last: read back, unspent; EAGAIN, the scheduler spent it - one token fewer."""
        posted, self._posted = self._posted, None
        if posted is None or self.tickets is None:
            return None
        try:
            return None if os.read(self.tickets, 1) else posted
        except BlockingIOError:
            return posted
        except OSError:  # unknown from here: tickets off, at most one token unbooked, never a mint
            self.tickets = None
            return None

    def _spent(self, spent: tuple[str, str]) -> dict:
        """The scheduler's release paid `spent`'s withdraw: pool - 1, booked with its posting cause and reason."""
        self.pool -= 1
        self.tickets_booked += 1
        self._count_move("withdraw", *spent)
        reason = f"{spent[1]}; the scheduler's release"
        row = {"t_us": int(time.time() * 1_000_000), "pool": self.pool, "action": "withdraw", "cause": spent[0]}
        return row | {"reason": reason, "from": "ticket"} | self._posted_beside

    def _own(self) -> tuple[Optional[int], Optional[int]]:
        """UX-2140: `(own, target)`, `(None, None)` unknown. The tick's one /proc scan is lent to the memory gates."""
        if self.patched:  # each job the pool's clients run is a pool token or bst's one floating slot
            return self.pool + 1, self.capacity
        if not self._decisions:
            return None, None
        starts: dict = {}
        table = _proc_table(self._proc_root, starts)
        for gate in (self.memory_gate, self.gate_memory):
            if gate is not None:
                gate.tick_table, gate.tick_starts = table, starts
        load = joined_load(self._decisions, starts, self.capacity)
        return (None, None) if load is None else (self.pool + len(load), min(self.capacity, sum(load)))

    def _age_quiet(self, memory_over: bool) -> None:
        """UX-2140: ticks since a memory event; the quiet window halves after a full one with none."""
        self._since_add = None if self._since_add is None else self._since_add + 1
        if memory_over:
            self._since_memory = 0
            return
        self._since_memory += 1
        if self._since_memory % self._quiet == 0:
            self._quiet = max(REVERSAL_TICKS, self._quiet // 2)

    def _memory_withdrew(self) -> None:
        """A memory withdraw within the quiet window after an own_demand add doubles the window."""
        if self._since_add is not None and self._since_add <= self._quiet:
            self._quiet, self._since_add = min(2 * self._quiet, QUIET_MAX_TICKS), None
        self._since_memory = 0
        self._before_memory, self._regrown = max(self._before_memory, self.pool + 1), None

    def _own_demand(self, psi_mem10: Optional[float]) -> Optional[tuple[str, str, str]]:
        """UX-2140: own < target, an empty vault, 2 ticks in a row, the quiet window past, the gate: one token in."""
        self._checked = True
        quiet = self._since_memory >= self._quiet and not (psi_mem10 is not None and psi_mem10 > self.memory_psi_bound)
        if (
            self.broker_owns_audit
            or self.memory_gate is None
            or self.own is None
            or self.target is None
            or self.own >= self.target
            or self.pool >= self.ceiling - 1
            or not quiet
            or _count_tokens(self.fd) != 0
        ):
            self._streak = 0
            return None
        self._streak += 1
        if self._streak < 2:
            return None
        withheld = self.memory_gate.withhold(self.pool)
        if withheld:
            return "hold", withheld[0], withheld[1]
        put = _put_tokens(self.fd, 1)
        if put.unsent:
            if put.error is None:
                return "hold", "vault_full", "vault full"
            return "hold", "vault_refused", f"vault refused: {put.error.strerror}"
        self.pool += 1
        self._since_add = 0
        return "add", "own_demand", f"own {self.own}<target {self.target}"

    def _over_width(self) -> str:
        """UX-3040: `rss_over_width`'s reason, naming the job the sum was made of."""
        blamed = self._beside("rss_over_width")
        return "rss over width" + (": {beside} job {job_bytes}".format(**blamed) if blamed else "")

    def _beside(self, cause: str) -> dict:
        """UX-3040: the row's `beside` and `job_bytes`, on a row of the gate's own sums."""
        blamed = self.memory_gate and self.memory_gate.blamed.get(cause)
        return {"beside": blamed[0][:512], "job_bytes": blamed[1]} if blamed else {}

    def _withdraw_over_width(self) -> Optional[bool]:
        """UX-1339: the width already out does not fit the memory - read one unread token back. UX-2660: under the
        patch with none unread, ask the scheduler's next release for its token. True: withdrawn; False: due and held; None: nothing to do."""
        gate = self.memory_gate
        if not (gate and self.pool > 0 and (due := gate.over(self.pool))):
            return None
        if due == "unread" and self.scarce is not None and not self._scarce:
            return None  # UX-2670: until bst has read that memory binds, the token may rest for a ready build
        if (_count_tokens(self.fd) or 0) > 0 and self._try_withdraw():
            self.pool -= 1
            return True
        if self.tickets is None or due == "unread":
            return None
        self._post("rss_over_width", self._over_width())
        return self._await_token()

    def _handle_underload(self, busy_cores: float) -> tuple[str, str, str]:
        """Below `capacity - 1` - the two-sample hysteresis before a
        `+` lands, gated by the ceiling."""
        self._below_streak += 1
        if self._below_streak >= 2 and self.pool < self.ceiling - 1:
            # UX-1134: a `+` while tokens sit unread widens the pool before the phase that will use it is measured.
            idle = (_count_tokens(self.fd) or 0) if self.memory_gate else 0
            if idle:
                return "hold", "tokens_idle", f"tokens idle {idle}"
            withheld = self.memory_gate.withhold(self.pool) if self.memory_gate else None
            if withheld:
                return "hold", withheld[0], withheld[1]
            put = _put_tokens(self.fd, 1)
            if put.unsent:
                if put.error is None:
                    return "hold", "vault_full", "vault full"
                return "hold", "vault_refused", f"vault refused: {put.error.strerror}"
            self.pool += 1
            return "add", "underload", f"busy {busy_cores}<capacity-1, streak 2"
        return "hold", "streak", f"busy {busy_cores}<capacity-1, streak {self._below_streak}"

    def _handle_in_band(self, busy_cores: float, psi_mem10: Optional[float]) -> tuple[str, str, str]:
        return self._own_demand(psi_mem10) or ("hold", "in_band", f"busy {busy_cores} within band")

    def tick(
        self, busy_cores: Optional[float] = None, psi_some10: Optional[float] = None, psi_mem10: Optional[float] = None
    ) -> dict:
        """One control step - the whole decision, callable directly by
        the guard with a scripted `(busy_cores, psi_some10, psi_mem10)`
        triple, or by `run()` with all three left `None` to read `/proc`."""
        if busy_cores is None:
            busy_cores = self._sample_busy_cores()
        if psi_some10 is None and self.psi_present:
            psi_some10 = read_psi_some_avg10(self.psi_path)
        if psi_mem10 is None and self.psi_memory_present:
            psi_mem10 = read_psi_some_avg10(self.psi_memory_path)
        psi_over = psi_some10 is not None and psi_some10 > self.psi_bound
        psi_mem_over = psi_mem10 is not None and psi_mem10 > self.memory_psi_bound
        self._checked = False
        #: UX-2658: a tick that asks the gate nothing, as one under pressure, counts nothing
        if self.memory_gate is not None:
            self.memory_gate.lacks_builds, self.memory_gate.blamed = False, {}
        self._age_quiet(psi_mem_over)
        # before the pool's own move
        self._lending("tick", busy_cores, (self.capacity, self.pool), lambda: psi_mem_over or self._no_memory())
        spent = self._read_back()
        booked = self._spent(spent) if spent is not None else None
        self.own, self.target = self._own()  # after the booking
        if booked is not None:  # the tick's one move
            booked |= {"busy_cores": busy_cores, "psi_some10": psi_some10, "psi_mem10": psi_mem10}
            return self._close_tick(booked | {"own": self.own, "target": self.target}, psi_mem10)
        action, cause, reason = "hold", "no_sample", "no sample yet"
        if psi_over or psi_mem_over or (busy_cores is not None and busy_cores > self.capacity):
            # UX-1938: PSI withdraws on a tick with no busy reading too
            action, cause, reason = self._handle_overload(busy_cores, psi_some10, psi_over, psi_mem10, psi_mem_over)
        elif busy_cores is not None and busy_cores < self.capacity - 1:
            action, cause, reason = self._handle_underload(busy_cores)
        elif busy_cores is not None:
            self._below_streak = 0
            action, cause, reason = self._handle_in_band(busy_cores, psi_mem10)
        if action == "hold" and (taken := self._withdraw_over_width()) is not None:
            action, cause = "withdraw" if taken else "withdraw_held", "rss_over_width"
            reason = self._over_width()
        self._count_move(action, cause, reason)
        row = {
            "t_us": int(time.time() * 1_000_000),
            "busy_cores": busy_cores,
            "psi_some10": psi_some10,
            "psi_mem10": psi_mem10,
            "pool": self.pool,
            "action": action,
            "cause": cause,
            "reason": reason,
            "own": self.own,
            "target": self.target,
        } | self._beside(cause)
        return self._close_tick(row, psi_mem10)

    def _count_move(self, action: str, cause: str, reason: str) -> None:
        if action == "withdraw" and cause in MEMORY_CAUSES:
            self._memory_withdrew()
        if action in ("add", "withdraw"):
            self.moves += 1
            self.memory_rss_withdraws += cause == "rss_over_width"
            self.memory_psi_withdraws += reason.startswith("memory psi") and action == "withdraw"

    def _close_tick(self, row: dict, psi_mem10: Optional[float]) -> dict:
        """The row, the gate, the vault's sample and surplus; own_demand's count resets on a tick that skipped it."""
        self._streak = self._streak if self._checked else 0
        self._say_scarce(row, psi_mem10)
        for gate in (self.memory_gate, self.gate_memory):
            if gate is not None:
                gate.tick_table = None
        row |= self._lent_out()
        _append_row(self.ledger_path, row | (self._sampled or {}))
        self._write_gate(row["cause"], psi_mem10)
        self._sample_vault()
        at, readable = self._vault_at or (time.monotonic(), None)
        out = None if readable is None else self.pool + sum(self._lent_out().values()) - readable
        self._sampled = {"mono_s": round(at, 6), "vault": readable, "out": out}  # UX-3742: in the next tick's row
        self._note_surplus()
        return row

    def _say_scarce(self, row: dict, psi_mem10: Optional[float]) -> None:
        """UX-2670: `1` while memory binds the pool, and from a memory withdraw until it is as wide again as before it, or
        for `NO_RETURN_S` only builds were wanting for a return (UX-2658: they may never come); else `0`. bst keeps its
        floor of builds only at `0`: past it a freed token widens a make."""
        if self.scarce is None or self.memory_gate is None:
            return
        now = self.memory_gate.clock()
        widest, waited, at = self._regrown or (self.pool, 0.0, now)
        waited = 0.0 if self.pool > widest else waited + (now - at) * self.memory_gate.lacks_builds
        self._regrown = (max(self.pool, widest), waited, now)
        if self.pool >= self._before_memory or waited > NO_RETURN_S:
            self._before_memory = 0
        binds = self.memory_gate.binds(psi_mem10 is not None and psi_mem10 > self.memory_psi_bound)
        self._scarce = row["scarce"] = binds or self._before_memory > 0
        with contextlib.suppress(OSError):
            os.pwrite(self.scarce, b"1" if self._scarce else b"0", 0)

    def _write_gate(self, cause: str, psi_mem10: Optional[float]) -> None:
        """UX-1543: `red` when this tick's cause is the gate's, memory PSI is over, or one more job would not fit."""
        if not self.gate_path:
            return
        red = cause in MEMORY_CAUSES or (psi_mem10 is not None and psi_mem10 > self.memory_psi_bound)
        red = red or bool(self.gate_memory and self.gate_memory.withhold(self.pool))
        try:
            with open(f"{self.gate_path}.tmp", "w", encoding="utf-8", opener=regular_file) as handle:
                handle.write("red\n" if red else "green\n")
            os.replace(f"{self.gate_path}.tmp", self.gate_path)
        except OSError:
            pass

    def _sample_vault(self) -> None:
        """UX-1463: idle counts tokens unread at both ends of an interval, vault_empty one with none at either end.
        Endpoint estimates: the time between two samples is unobserved, so neither bounds the true figure."""
        now, readable = self.clock(), _count_tokens(self.fd)
        if self._vault_at is not None and readable is not None and self._vault_at[1] is not None:  # UX-1494
            dt, was = now - self._vault_at[0], self._vault_at[1]
            idle = min(readable, was)
            self.idle_token_s += idle * dt
            self.vault_empty_s += dt if readable == 0 and was == 0 else 0.0
            self.sampled_s += dt
        self._vault_at = (now, readable)

    def _note_surplus(self) -> None:
        """UX-1454: the vault never holds more than the pool lent out; more was minted - named once per growth, never absorbed."""
        with self._loans() as beyond:
            readable = _count_tokens(self.fd)
            surplus = (
                None if readable is None else readable - self.pool - beyond
            )  # UX-1494: an uncounted vault names none
        if surplus is None or surplus <= self.surplus_max:
            return
        self.surplus_max = surplus
        if self.ledger_path:
            _append_row(self.ledger_path, {"event": "surplus", "tokens": surplus, "pool": self.pool, "t": time.time()})

    @contextlib.contextmanager
    def _loans(self):
        """UX-3182: the tokens past `pool` that the lender put in, held still for the block; 0 without a farm."""
        if self.lender is None:
            yield 0
            return
        with self.lender.lock:
            yield self.lender.beyond()

    def _no_memory(self) -> bool:
        """UX-3182: one more job does not fit now. Not `_scarce`: that outlives its shortage, and a deadlock with it."""
        withheld = self.gate_memory.withhold(self.pool) if self.gate_memory else None
        return withheld is not None and withheld[0] == "rss_over"

    def _lending(self, step: str, *args):
        """UX-3182: a step of the lender's; None without a farm."""
        return None if self.lender is None else getattr(self.lender, step)(*args)

    @property
    def _lend_thread(self) -> Optional[threading.Thread]:
        return None if self.lender is None else self.lender.thread

    cut_short = False  # UX-2654: a signal ended the build
    _unwitnessed = 0  # UX-2236: scheduler-key tokens whose refund the vault's count did not see land as reported
    _uncountable = 0  # UX-2236: scheduler-key tokens refunded where a count around the write failed

    def hold_scheduler(self, fd: int) -> None:
        """UX-2220: one more keeper's latch pipe; a bst-scheduler refund waits until every one so far has read."""
        os.set_blocking(fd, False)
        self._latches.append([fd, "pending"])

    def _drained(self) -> bool:
        """Each pending latch read once: `D` drained, `K` killed, `N` unarmed, anything else or EOF never, nothing yet
        pending; open when every latch is drained, killed or unarmed. One reader: the audit thread, or `stop`'s."""
        for latch in list(self._latches):
            if latch[1] != "pending":
                continue
            try:
                data = os.read(latch[0], 1)
            except OSError:  # EAGAIN: the keeper is still draining
                continue
            latch[1] = {b"D": "drained", b"K": "killed", b"N": "unarmed"}.get(data, "never")
        return all(latch[1] in ("drained", "killed", "unarmed") for latch in self._latches)

    def audit_leaks(self, final: bool = False) -> list[dict]:
        """UX-852: outstanding wrapper tokens vs. the process table.

        A wrapper `acquire` row is outstanding until a `release` or a
        `leaked` row closes it; UX-1459: a refill closes it in
        `_HolderTail` at once, so a `leaked` row the disk refused never
        refills twice. `_holder_is_gone` is the liveness test. Returns the `leaked`
        rows this call wrote. A no-op when `broker_owns_audit` - the
        `Broker` this ledger also belongs to is the sole auditor. UX-2236: a bst-scheduler key refunds only at
        `final` (stop()'s call after both joins), between two vault counts: a delta != landed is `unwitnessed`.
        """
        holders = self._holders
        if holders is None or self.broker_owns_audit:
            return []
        leaked_rows, self._dead_unpaid = [], {}
        gone = _gone_holders(holders)
        drained = self._drained()  # UX-2220: after the tail's second refresh, so every bst in it has its latch
        for key, tool, tokens, own in gone:  # UX-1552: each element's holds on a key apart
            if tool == SCHEDULER_TOOL and not (drained and final):
                continue
            pid = key[0]
            if not tokens:  # UX-1657: nothing to refund, but the hold is closed
                _append_row(self.ledger_path, _closed_empty(holders, key, tool, own) | {"t": time.time()})
                continue
            witness = tool == SCHEDULER_TOOL
            before = _count_tokens(self.fd) if witness else None
            landed = _put_tokens(self.fd, tokens).landed
            if witness:
                after = _count_tokens(self.fd)
                if before is None or after is None:  # a count that cannot be read is unknown, not a mismatch
                    self._uncountable += tokens
                elif after - before != landed:
                    self._unwitnessed += tokens
            if landed < tokens:  # UX-1462 review 4: verified dead, owed the rest
                self._dead_unpaid[key] = self._dead_unpaid.get(key, 0) + tokens - landed
            if not landed:
                continue
            closes = holders.settle(key, tool, tokens, landed, own)
            row = {
                "event": "leaked",
                "tool": tool,
                "pid": pid,
                "tokens": landed,
                "t": time.time(),
                **_holder_fields(key),
                **closes,
                **_shortfall(tokens, landed),
            }
            _append_row(self.ledger_path, row)
            leaked_rows.append(row)
        return leaked_rows

    def _run(self) -> None:
        try:
            _run_guarded(self, self.tick, self.interval_s, "pool")
        finally:
            _thread_exits()

    def _run_audit(self) -> None:
        try:
            _run_guarded(self, self.audit_leaks, JOBSERVER_AUDIT_INTERVAL_S, "audit")
        finally:
            _thread_exits()

    def start(self) -> None:
        if self.lender is not None:
            self.lender.stopping = self._stop
        self._started("_thread", self._run)
        if not self.broker_owns_audit:
            self._started("_audit_thread", self._run_audit)

    def _started(self, name: str, target) -> None:
        setattr(self, name, threading.Thread(target=target, daemon=True))
        try:
            _quiet_start(getattr(self, name))
        except (RuntimeError, MemoryError):  # UX-3779: the host refused it, so `stop` has none to join
            setattr(self, name, None)
            raise

    def _log(self, row: dict) -> None:
        _append_row(self.ledger_path, row)

    def stop(self) -> None:
        if not self._stop.is_set():  # UX-1701: set before the step; `set` takes the lock an interrupt strands
            self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=self.interval_s + _STOP_GRACE_S)
            if self._thread.is_alive():
                # UX-845's verifier: the first join can be outlived by a
                # tick already in flight - `close_jobserver` removing the
                # FIFO under it is the hazard, so wait once more rather
                # than trust the first timeout.
                self._thread.join(timeout=2 * _STOP_GRACE_S)
            self.stopped = not self._thread.is_alive()
        if self._audit_thread is not None:
            # UX-852's verifier: the audit writes the same fd, so it too
            # must be caught up before `close_jobserver` - two joins,
            # and its liveness folds into `stopped`.
            self._audit_thread.join(timeout=JOBSERVER_AUDIT_INTERVAL_S + 2.0)
            if self._audit_thread.is_alive():
                self._audit_thread.join(timeout=2.0)
            self.stopped = self.stopped and not self._audit_thread.is_alive()
        self.stopped = self._lending("ended", 2 * _STOP_GRACE_S) is not False and self.stopped
        if self._thread is None or not self._thread.is_alive():  # UX-2221: the one reader of the tickets left
            spent = self._read_back()
            if spent is not None:
                _append_row(self.ledger_path, self._spent(spent))
        if self.stopped:  # UX-1462 review 3: a worker still running owns the tokens
            self.audit_leaks(
                final=True
            )  # UX-1462: a holder killed after the last audit is refilled before the books close
            self._unaudited = self._holders is not None and not self.broker_owns_audit and self._holders.unread
            self._lending("settle", self.pool)  # after the audit: a dead relay's refund can be a lent token
        self._write_final()

    def _write_final(self) -> None:
        """UX-1462: the books at stop, vault + outstanding == pool; a broker's later row balances what it lent."""
        self._sample_vault()
        if not self.ledger_path or self._holders is None:
            return
        vault = _count_tokens(self.fd) if self.stopped else None
        landed = _acquires_landed(self.ledger_path)  # UX-1643: before the tail, so every byte counted is a row it reads
        holders = None if vault is None else self._holders.refresh()  # a refill whose row was refused stays closed
        if not self.broker_owns_audit:  # UX-1536: the verdict's owner names the ledger lines it lost
            _log_malformed(self, "ledger", self._holders.lost)
        if vault is None or ((holders is None or self._unaudited) and not self.broker_owns_audit):
            row = {"event": "final", "source": "controller", "ceiling": self.ceiling} | _UNREAD
            row["tickets_booked"] = self.tickets_booked if self._ticketed else None
            unknown = _UNCOUNTED if self.stopped else _OUTLIVED
            unknown = _UNTAILED if vault is not None else unknown
            row |= {"balanced": None, "unknown": unknown, "t": time.time()} | self._lent_out()
            _append_row(self.ledger_path, row | ({"unwitnessed": self._unwitnessed} if self._unwitnessed else {}))
            return
        # UX-1528 review: a broker owns the verdict and reads the ledger itself; its holders here are informational
        gone, unsure = {}, False
        if holders is not None and not self.broker_owns_audit:  # UX-1822: judged after the count, not at the audit
            withheld = frozenset() if self._drained() else frozenset({SCHEDULER_TOOL})  # UX-2220
            gone, unsure = _judged_at_read(holders, withheld)
        dead = {key: max(tokens, self._dead_unpaid.get(key, 0)) for key, tokens in gone.items()}
        debt, outstanding = (None, None) if holders is None else _dead_and_live(holders, self._dead_unpaid | dead)
        owes = self.pool + sum(self._lent_out().values())  # UX-3182: what the lender could not take back at the stop
        surplus = max(self.surplus_max, vault - owes)  # UX-1512 review: a vault read above the pool is a mint
        forgotten = _forgotten_fields(self._holders)  # UX-1642: a restart's forgotten holders leave the books unread
        erased = {} if holders is None else _erased(self._holders, landed)  # a tail read short counts no erasure
        row = {
            "event": "final",
            "source": "controller",
            "ceiling": self.ceiling,
            "pool": self.pool,
            "vault": vault,
            "lent": 0,
            "debt": debt,
            "holders": None if holders is None else len(holders),
            "outstanding": outstanding,
            "refills": _refills_by_cause(self.ledger_path)[0],
            "surplus": surplus,
            "balanced": None
            if outstanding is None or self.broker_owns_audit or forgotten or erased or unsure
            else vault + outstanding == owes and not surplus and not debt,
            "unknown": _BROKERS_VERDICT
            if self.broker_owns_audit
            else _FORGOTTEN
            if forgotten
            else _ERASED
            if erased
            else _UNVOUCHED
            if unsure
            else None,
            **forgotten,
            **erased,
            "tickets_booked": self.tickets_booked if self._ticketed else None,
            "idle_token_s": round(self.idle_token_s, 3),
            "vault_empty_s": round(self.vault_empty_s, 3),
            "sampled_s": round(self.sampled_s, 3),
            "t": time.time(),
        } | self._lent_out()
        row |= self._unseen(row)
        if self.lender is not None and self.lender.unread:
            row |= {"balanced": None, "unknown": self.lender.unread}
        _append_row(self.ledger_path, row)

    def _lent_out(self) -> dict:
        """UX-3182: `loans`, `extra` and `gone` for a final row; nothing where no farm was used."""
        if self.lender is None or not self.lender.live:
            return {}
        with self.lender.lock:
            return self.lender.counts()

    def _unseen(self, row: dict) -> dict:
        """UX-2236: an unwitnessed scheduler refund reads False, an uncountable one null; a loss under a latch not
        drained reads null. An `unwitnessed` count rides every row, another null's included."""
        if self._unwitnessed:
            return {"unwitnessed": self._unwitnessed} | ({"balanced": False} if row["balanced"] is not None else {})
        if self._uncountable and row["balanced"] is not None:
            return {"balanced": None, "unknown": _UNCOUNTABLE, "uncountable": self._uncountable}
        if self.cut_short and not self._latches:
            return _cut_short(row)
        states = {latch[1] for latch in self._latches}
        unseen = self.pool + sum(self._lent_out().values()) - row["vault"] - (row["outstanding"] or 0)
        if row["balanced"] is not False or not states - {"drained"} or unseen <= 0 or row["surplus"] or row["debt"]:
            return {}
        why = _UNARMED if "unarmed" in states and "killed" not in states else _UNSEEN
        return {"balanced": None, "unknown": why, "unseen": unseen}
