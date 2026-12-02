"""UX-901: the token ledger - the raw rows `PoolController`/`Broker`
write and the wrapper `acquire`/`release` rows beside them, reduced to
what a report reads. `report_block()` is the one crossing the boundary
back to `bst_native_build_tracer`: every `jobserver*` report key, built
from inputs the tracer already had to read (the wrapper probe, the raw
log's pid map) rather than re-read here - this module imports stdlib
only, never the tracer or `bga`.
"""

import json
import math
import os
import statistics
from collections.abc import Iterable
from typing import Optional

from ._jsonl import iter_jsonl_rows, jsonl_rows
from .pool import _PSI_CPU_PATH, _PSI_MEMORY_PATH, REVERSAL_TICKS

#: `UX-892`: how many points one element's width series may publish.
#: `UX-297`'s rule - the report carries reductions and the raw rows stay
#: in the ledger, which the snapshot keeps either way.
JOBSERVER_SERIES_CAP = 200


def read_jobserver_decisions(path: Optional[str]) -> list:
    """UX-842: the shim's `jobserver_decisions.jsonl` folded into a list
    of `{element, max_jobs, decision}` for the report. `[]` when the
    path is absent or unreadable, or a line is malformed - the same
    tolerant posture `read_host_samples` takes for an interrupted
    capture's truncated last line."""
    return jsonl_rows(path)


def read_jobserver_ledger(path: Optional[str]) -> list:
    """UX-847: the raw ledger, one dict per line. Two row shapes share this
    file - `PoolController.tick`'s (`action`, `pool`, `busy_cores`, ...) and
    UX-846's wrapper rows (`event`, `tool`, `pid`, `tokens`, `t`) - both kept
    unmodified. UX-1524: never published; `report_block` streams the file.
    Same tolerant posture as `read_jobserver_decisions`."""
    return jsonl_rows(path)


def _scalar(value: object, nullable: bool = False) -> bool:
    """A ledger id a dict key can hold: an int or a str, `None` too when `nullable`."""
    return (value is None and nullable) or (isinstance(value, (int, str)) and not isinstance(value, bool))


def _seconds(value: object) -> Optional[float]:
    """A row's `t` as finite seconds, 0.0 when absent or empty, `None` when it is not a finite number."""
    if value is None or value == "":
        return 0.0
    if isinstance(value, bool) or not isinstance(value, (int, float, str)):
        return None
    try:
        seconds = float(value)
    except (ValueError, OverflowError):
        return None
    return seconds if math.isfinite(seconds) else None


def _count(value: object) -> bool:
    """A row's `tokens` or `pool`: an int, never a bool."""
    return isinstance(value, int) and not isinstance(value, bool)


def _t_us(value: object) -> Optional[int]:
    """A row's `t` as integer microseconds, `None` when it is absent, empty, or not a finite number of them."""
    seconds = None if value is None or value == "" else _seconds(value)
    if seconds is None or not math.isfinite(seconds * 1_000_000):
        return None
    return int(seconds * 1_000_000)


def tokens_by_element(ledger_rows: Iterable, pid_to_element: dict) -> tuple:
    """UX-847: UX-846's wrapper `acquire` rows, joined to the element
    that owned the pid - `{element: [(event, holder, t, tokens), ...]}`,
    and the count of `acquire` rows no element owns (`unmapped`), for
    `jobserver_tokens_unmapped`.

    `UX-892`: `release` rows are kept, because a `release` closes an
    interval. UX-1451 review: a pid is unique only within its sandbox's
    namespace, so `holder` is `(pid, inv, pidns)` and the element is the
    row's own; the pid map joins only a row with no invocation (an older
    or host wrapper's). A malformed row is skipped, not raised on.
    """
    per_element: dict = {}
    unmapped = 0
    for row in ledger_rows or []:
        if not isinstance(row, dict):
            continue
        event = row.get("event")
        if event not in ("acquire", "release"):
            continue
        pid, tokens = row.get("pid"), row.get("tokens")
        if pid is None or tokens is None:
            continue
        if not _scalar(pid) or not _count(tokens) or not _scalar(row.get("element"), True):
            continue
        if _seconds(row.get("t")) is None:
            continue
        inv = str(row.get("inv") or "")
        element = row.get("element") or (None if inv else (pid_to_element or {}).get(pid))
        if element is None:
            if event == "acquire":
                unmapped += 1
            continue
        if not isinstance(element, str):  # the elements are sorted: one int among them raises
            continue
        holder = (pid, inv, str(row.get("pidns") or ""))
        per_element.setdefault(element, []).append((event, holder, row.get("t"), tokens))
    return per_element, unmapped


def admission_wait_by_element(ledger_rows: list) -> dict:
    """UX-1005 track B: `{element: wait_us}`, summed across every
    `admission_wait` row - the shim's own record of time blocked on a
    real token before `bwrap` started (`bwrap_shim.run_admitted`). Keyed
    by `element` directly - unlike `tokens_by_element`'s wrapper rows,
    the shim always knows which element it is admitting, so no pid map
    is needed. A malformed row is skipped, the same posture every other
    ledger reader here takes."""
    totals: dict = {}
    for row in ledger_rows or []:
        if not isinstance(row, dict) or row.get("event") != "admission_wait":
            continue
        element, wait_us = row.get("element"), row.get("wait_us")
        if not isinstance(element, str) or not _count(wait_us):
            continue
        totals[element] = totals.get(element, 0) + wait_us
    return totals


def _number(value: object) -> Optional[float]:
    """A finite int or float as itself, else `None` (a bool is not a number here)."""
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        return None
    return value


def ledger_reductions(ledger_rows: Iterable, capacity: Optional[int]) -> dict:
    """UX-1524: what plane2.json publishes in place of the raw ledger, in one pass - `jobserver_shares`
    (`bga.correlate.compute_jobserver_shares` over the `action` rows), `jobserver_admission_wait_by_element`
    (`admission_wait_by_element`) and `jobserver_pool_series`: `[t_us, pool]` at the first tick, each tick
    whose pool differs from the last point, and the last tick. A malformed row is skipped."""
    ticks = idle = starved = 0
    waits: dict = {}
    series: list = []
    tail = None
    for row in ledger_rows or ():
        if not isinstance(row, dict):
            continue
        if row.get("event") == "admission_wait":
            element, wait_us = row.get("element"), row.get("wait_us")
            if isinstance(element, str) and _count(wait_us):
                waits[element] = waits.get(element, 0) + wait_us
            continue
        if "action" not in row:
            continue
        ticks += 1
        busy, level = _number(row.get("busy_cores")), _number(row.get("pool"))
        if capacity and busy is not None and level is not None and busy < capacity - 1:
            idle, starved = idle + (level > 0), starved + (level == 0)
        pool = row.get("pool")
        if not _count(pool) or _number(row.get("t_us")) is None:
            continue
        if series and series[-1][1] == pool:
            tail = [row["t_us"], pool]
        else:
            series.append([row["t_us"], pool])
            tail = None
    shared = bool(ticks and capacity)
    return {
        "jobserver_shares": {
            "tokens_idle_share": idle / ticks if shared else 0.0,
            "tokens_starved_share": starved / ticks if shared else 0.0,
            "ticks": ticks,
        },
        "jobserver_admission_wait_by_element": waits,
        "jobserver_pool_series": series + ([tail] if tail else []),
    }


def _width_series(events: list, end_us: Optional[int] = None) -> tuple:
    """`UX-892`: one element's held-token width over time, and how many
    intervals never closed.

    A step function, not a sample: an `acquire` opens an interval at the
    count it read and a `release` closes it, so the published point is
    the element's total holding *after* that event. A `release` with no
    paired `acquire` is skipped rather than driving the sum negative; a
    wrapper killed before its trap (`UX-852`'s leak) never releases, so
    its interval is closed at the element's span end when one is known
    and counted as open either way.
    """
    timed = [(t_us, event, holder, tokens) for event, holder, t, tokens in events if (t_us := _t_us(t)) is not None]
    ordered = sorted(timed, key=lambda row: row[0])
    held: dict = {}
    series: list = []
    for t_us, event, holder, tokens in ordered:
        if event == "acquire":
            held[holder] = tokens
        elif holder in held:
            del held[holder]
        else:
            continue
        series.append([t_us, sum(held.values())])
    open_intervals = len(held)
    if held and end_us is not None:
        series.append([int(end_us), 0])
    return series, open_intervals


def _holder_key(row: dict) -> tuple:
    return (row.get("pid"), str(row.get("inv") or ""), str(row.get("pidns") or ""))


def _hold_stats(group: dict) -> dict:
    """`spans` are `(start, end)` seconds of holds a `release` closed; p95 is nearest-rank, peak the most spans open at once."""
    spans = group["spans"]
    seconds = sorted(end - start for start, end in spans)
    edges = sorted([(end, 0) for _start, end in spans] + [(start, 1) for start, _end in spans])
    live = peak = 0
    for _t, opens in edges:
        live += 1 if opens else -1
        peak = max(peak, live)
    return {
        "holds": len(spans),
        "p50_s": round(statistics.median(seconds), 6) if seconds else None,
        "p95_s": round(seconds[math.ceil(0.95 * len(seconds)) - 1], 6) if seconds else None,
        "max_s": round(seconds[-1], 6) if seconds else None,
        "peak_holders": peak,
        "untimed": group["untimed"],
        "audited": group["audited"],
        "audited_lower_bound_s": _longest(group["audited_s"]),
        "open": group["open"],
        "open_lower_bound_s": _longest(group["open_s"]),
    }


def _longest(seconds: list) -> Optional[float]:
    return round(max(seconds), 6) if seconds else None


def _hold_rows(ledger_rows: Iterable) -> tuple:
    """`(rows, malformed, last_t)`: the rows that open or close a holder in `t` order (an untimed row keeps its file position), the rows skipped as malformed, the latest `t` read."""
    rows, last, malformed, latest = [], 0.0, 0, 0.0
    for row in ledger_rows or []:
        if not isinstance(row, dict):
            malformed += 1
            continue
        if row.get("pid") is None or row.get("event") not in ("acquire", "release", "leaked", "closed"):
            continue
        t, wrapper = _seconds(row.get("t")), row["event"] in ("acquire", "release")
        if (
            t is None
            or not _scalar(row["pid"])
            or not isinstance(row.get("tool"), (str, type(None)))
            or not isinstance(row.get("element"), (str, type(None)))
            or (wrapper and not _count(row.get("tokens")))
        ):
            malformed += 1
            continue
        if wrapper and not row["tokens"]:
            continue  # a helper that took no token writes `acquire 0` and `release 0`: neither opens nor closes
        latest = max(latest, t)
        last = t or last
        rows.append((last, len(rows), row))
    return [row for _t, _n, row in sorted(rows, key=lambda item: item[:2])], malformed, latest


def _holder_names(acquire: dict, pid_to_element: Optional[dict]) -> tuple:
    inv = str(acquire.get("inv") or "")
    element = acquire.get("element") or (None if inv else (pid_to_element or {}).get(acquire.get("pid")))
    return (("by_tool", acquire.get("tool")), ("by_element", element))


def _group(groups: dict, kind: str, name: str) -> dict:
    return groups[kind].setdefault(
        name, {"spans": [], "untimed": 0, "audited": 0, "audited_s": [], "open": 0, "open_s": []}
    )


def _book_hold(
    groups: dict, acquire: dict, end_row: Optional[dict], last_t: float, pid_to_element: Optional[dict]
) -> None:
    """`end_row` None books a hold still held at the ledger's last `t`, a lower bound."""
    start = float(acquire.get("t") or 0)
    end = last_t if end_row is None else float(end_row.get("t") or 0)
    for kind, name in _holder_names(acquire, pid_to_element):
        if name is None:
            continue
        group = _group(groups, kind, name)
        if end_row is None:
            group["open"] += 1
            group["open_s"].extend([max(0.0, end - start)] if start > 0 else [])
        elif end_row["event"] != "release":
            group["audited"] += 1
            group["audited_s"].extend([max(0.0, end - start)] if start > 0 and end > 0 else [])
        elif start <= 0 or end <= 0:
            group["untimed"] += 1
        else:
            group["spans"].append((start, end))


def summarize_jobserver_holds(ledger_rows: Iterable, pid_to_element: Optional[dict] = None) -> dict:
    """UX-1514: hold seconds per tool and per element, `{"by_tool": {...}, "by_element": {...}, "unpaired": n, "malformed": n}`.

    An `acquire` pairs with the next `release` of the same `(pid, inv, pidns)` in `t` order, first in
    first out, so a reused pid keeps both holds; p50/p95/max are completed holds only. A hold a `leaked`
    or `closed` row ended is `audited`, one never ended is `open`; each reports its longest as a
    `_lower_bound_s` (acquire to the audit row's `t`, or to the ledger's last `t`). A hold with `t` 0 or
    absent at either end is `untimed` (a sandbox without coreutils writes 0). A `release` with nothing
    open (a clock step put it before its acquire) is `unpaired`; a row with a non-numeric or non-finite
    `t`, an unhashable pid, a tool or element not a string, or an `acquire`/`release` whose `tokens` is not an
    int, is `malformed` and skipped; a zero-token `acquire` or `release` is neither."""
    rows, malformed, last_t = _hold_rows(ledger_rows)
    open_holds: dict = {}
    groups: dict = {"by_tool": {}, "by_element": {}}
    unpaired = 0
    for row in rows:
        key = _holder_key(row)
        if row["event"] == "acquire":
            open_holds.setdefault(key, []).append(row)
        elif open_holds.get(key):
            _book_hold(groups, open_holds[key].pop(0), row, last_t, pid_to_element)
        elif row["event"] == "release":
            unpaired += 1
    for acquires in open_holds.values():
        for acquire in acquires:
            _book_hold(groups, acquire, None, last_t, pid_to_element)
    return {
        **{kind: {name: _hold_stats(group) for name, group in named.items()} for kind, named in groups.items()},
        "unpaired": unpaired,
        "malformed": malformed,
    }


def summarize_jobserver_tokens_by_element(
    ledger_rows: Iterable,
    pid_to_element: dict,
    tool_pids_by_element: Optional[dict] = None,
    element_end_us: Optional[dict] = None,
) -> tuple:
    """UX-847: `tokens_by_element`'s raw rows, reduced to what
    `analyze/v6`'s per-element table reads - `({element: {...}},
    unmapped)`, the shape `report["jobserver_tokens_by_element"]`
    publishes.

    `UX-892` adds the width series beside the two scalars, and the
    share of this element's token-holding tools that wrote the rows it
    is built from. Only wrapped tools write them: a real `make` reads
    the jobserver pipe itself and holds tokens nobody logs, so the
    series covers the wrapped share and says which - never a series
    that reads as the whole element.

    `tool_pids_by_element` is `{element: {pid, ...}}` over
    `JOBSERVER_TOOLS` (the denominator); `element_end_us` is
    `{element: t_us}` for closing a leaked interval. Both optional: the
    share is `None` without the first, which is the honest answer, not
    1.0.
    """
    raw, unmapped = tokens_by_element(ledger_rows, pid_to_element)
    tool_pids = tool_pids_by_element or {}
    by_element: dict = {}
    for element in sorted(set(raw) | set(tool_pids)):
        events = raw.get(element) or []
        acquired = [tokens for event, _pid, _t, tokens in events if event == "acquire"]
        wrapped_pids = {holder[0] for event, holder, _t, _tokens in events if event == "acquire"}
        tools = tool_pids.get(element)
        record: dict = {
            "tokens_held_p50": statistics.median(acquired) if acquired else None,
            "tokens_held_max": max(acquired) if acquired else None,
            # The wrapped share, as a number, the way `UX-891` publishes
            # `lb_cpu_coverage`. `None` where the tools are unknown.
            "tokens_series_coverage": (len(wrapped_pids & tools) / len(tools) if tools else None),
        }
        series, open_intervals = _width_series(events, (element_end_us or {}).get(element))
        # Absent rather than empty: a zero-width series reads as an
        # element that held nothing, and a row with no `t` at all is a
        # row this series cannot be built from - the scalars above
        # still stand.
        if series:
            record["tokens_held_series"] = series[:JOBSERVER_SERIES_CAP]
            record["tokens_series_truncated"] = len(series) > JOBSERVER_SERIES_CAP
            record["tokens_series_open"] = open_intervals
        by_element[element] = record
    return by_element, unmapped


def jobserver_auth_style(requested: str, make_version_output: Optional[str] = None) -> str:
    """`requested` is `fd`, `fifo`, or `auto`; returns `fd` or `fifo`.

    UX-876: `auto` is always `fd` - no host `make --version` probe. A
    mixed toolchain's recipe can invoke a sandbox-built make below 4.4
    by absolute path (`UX-876`'s cmake element), and there is no way to
    know that ahead of the build; `fd` is accepted by every GNU Make
    from 4.2 up. `fifo` stays available as an explicit opt-in for an
    operator whose whole sandbox toolchain is known to be >= 4.4
    (`bwrap_shim.style_for_make_version`, UX-874, narrows an explicit
    `fifo` to `fd` per element when the sandbox make is older).
    `make_version_output` is unused by `auto` now; kept so an explicit
    `fd`/`fifo` caller (and existing tests) can still pass it.
    """
    if requested != "auto":
        return requested
    return "fd"


def summarize_jobserver_ledger(path: str, ceiling: int) -> tuple[int, int, int]:
    """`(moves, pool_min, pool_max)` from a `PoolController` ledger.

    `moves` counts only `add`/`withdraw` - `hold` and `withdraw_held`
    changed nothing. A ledger with no rows (the build was shorter than
    one tick) reports the pool it started at, `ceiling - 1`.

    UX-846: a wrapper's own `acquire`/`release` rows share this same
    file (`event`/`tool`/`pid` keys, no `pool`) - skipped per-row rather
    than aborting the whole read, which the previous single `try` around
    the loop did on the first row missing `"pool"`.
    """
    moves, pool_min, pool_max = 0, ceiling - 1, ceiling - 1
    seen = False
    for row in iter_jsonl_rows(path):
        if not isinstance(row, dict) or not _count(row.get("pool")) or "action" not in row:
            continue
        pool, action = row["pool"], row["action"]
        pool_min = pool if not seen else min(pool_min, pool)
        pool_max = pool if not seen else max(pool_max, pool)
        seen = True
        if action in ("add", "withdraw"):
            moves += 1
    return moves, pool_min, pool_max


def summarize_jobserver_decisions(path: Optional[str]) -> dict:
    """UX-1515: the control rows by `(action, cause)`, and how often the pool reversed.

    A reversal is a move (`add`/`withdraw`) against the previous move's direction within
    `REVERSAL_TICKS` control rows; `hold` and `withdraw_held` move nothing and are not counted."""
    counts: dict = {}
    reversals, last_move = 0, None
    for index, row in enumerate(
        r
        for r in iter_jsonl_rows(path)
        if isinstance(r, dict) and isinstance(r.get("action"), str) and _count(r.get("pool"))
    ):
        action = row["action"]
        if isinstance(row.get("cause"), str):  # a cause of another type cannot be sorted beside the rest
            counts[(action, row["cause"])] = counts.get((action, row["cause"]), 0) + 1
        if action not in ("add", "withdraw"):
            continue
        if last_move and last_move[1] != action and index - last_move[0] <= REVERSAL_TICKS:
            reversals += 1
        last_move = (index, action)
    return {
        "by_cause": [{"action": a, "cause": c, "count": n} for (a, c), n in sorted(counts.items())],
        "reversals": reversals,
        "rule": f"a move against the previous move's direction within {REVERSAL_TICKS} control rows; hold and withdraw_held are not moves",
    }


def summarize_jobserver_leaks(path: str) -> tuple[int, int]:
    """`(leaks, tokens_refilled)` from a `PoolController` ledger's own
    `leaked` rows (UX-852) - the same skip-per-row tolerance as
    `summarize_jobserver_ledger` for the shapes this file shares. UX-1462
    review 2: a `repaid` row refills a leak already counted, never a new one."""
    leaks, tokens_refilled = 0, 0
    for row in iter_jsonl_rows(path):
        try:
            if row["event"] == "repaid" and isinstance(row["cause"], str) and row["cause"] != "drain_back":
                tokens_refilled += int(row["tokens"])
            if row["event"] != "leaked":
                continue
            tokens_refilled += int(row["tokens"])
        except (ValueError, KeyError, TypeError, OverflowError):
            continue
        leaks += 1
    return leaks, tokens_refilled


def count_rss_withheld(path: str) -> int:
    """UX-1134: `hold` rows the no-plan `MemoryGate` caused (`rss ...` reason)."""
    return sum(
        1
        for row in iter_jsonl_rows(path)
        if isinstance(row, dict) and row.get("action") == "hold" and str(row.get("reason", "")).startswith("rss ")
    )


#: UX-1462: the `final` row's fields `jobserver_pool.conservation` publishes.
CONSERVATION_KEYS = (
    "balanced",
    "unknown",
    "ceiling",
    "pool",
    "vault",
    "lent",
    "debt",
    "holders",
    "outstanding",
    "surplus",
)


def summarize_jobserver_books(path: Optional[str]) -> dict:
    """UX-1462: the last `final` row (the broker's when one ran, it stops second) as
    `conservation` and `leaks_by_cause`; UX-1463's `token_seconds` beside them; all `None` with no row."""
    final = None
    for row in iter_jsonl_rows(path):
        if isinstance(row, dict) and row.get("event") == "final":
            final = row
    if final is None:
        return {"conservation": None, "leaks_by_cause": None, "token_seconds": None}
    return {
        "conservation": {key: final.get(key) for key in CONSERVATION_KEYS},
        "leaks_by_cause": final.get("refills"),
        "token_seconds": {
            "idle_token_s": final.get("idle_token_s"),
            "vault_empty_s": final.get("vault_empty_s"),
            "sampled_s": final.get("sampled_s"),
        },
    }


def _admission_pool_block(admission_status_path: Optional[str]) -> Optional[dict]:
    """UX-1005 track C: the admission pool's own size and the total wait
    it produced - `None` when the pool was never created (`--jobserver
    off`, `admission_status_path` unwritten). Split out of `report_block`
    (`PLR0913`'s statement-count sibling, `PLR0915`) rather than inlined."""
    if not admission_status_path or not os.path.exists(admission_status_path):
        return None
    with open(admission_status_path, encoding="utf-8") as handle:
        return json.load(handle)


def _jobserver_pool_block(capture: dict) -> Optional[dict]:
    """`report_block`'s own `jobserver_pool` value, split out for the
    same `PLR0915` reason `_admission_pool_block` is - `None` when the
    mode itself is off."""
    jobserver = capture["jobserver"]
    if not jobserver:
        return None
    jobserver_seed = capture["jobserver_seed"]
    jobserver_ledger_path = capture["jobserver_ledger_path"]
    jobserver_status_path = capture["jobserver_status_path"]
    plan_path = capture["plan_path"]
    broker_status_path = capture["broker_status_path"]
    psi_withdraw_counter = capture.get("psi_withdraw_counter")
    controller_stopped = True
    leaks, tokens_refilled = 0, 0
    psi_memory_withdraws, memory_withheld, rss_withheld = 0, 0, 0
    decisions = None
    if capture["jobserver_pool_mode"] == "dynamic" and jobserver_ledger_path:
        moves, pool_min, pool_max = summarize_jobserver_ledger(jobserver_ledger_path, jobserver)
        if os.path.exists(jobserver_ledger_path):
            leaks, tokens_refilled = summarize_jobserver_leaks(jobserver_ledger_path)
            rss_withheld = count_rss_withheld(jobserver_ledger_path)
            decisions = summarize_jobserver_decisions(jobserver_ledger_path)
        if psi_withdraw_counter:
            psi_memory_withdraws = psi_withdraw_counter(jobserver_ledger_path)
        if jobserver_status_path and os.path.exists(jobserver_status_path):
            with open(jobserver_status_path, encoding="utf-8") as handle:
                controller_stopped = json.load(handle)["controller_stopped"]
        else:
            controller_stopped = False
    else:
        moves, pool_min, pool_max = 0, jobserver_seed, jobserver_seed
    pool = {
        "mode": capture["jobserver_pool_mode"],
        "ceiling": jobserver,
        "seed": jobserver_seed,
        "capacity": capture["capacity"],
        "moves": moves,
        "pool_min": pool_min,
        "pool_max": pool_max,
        "psi_present": os.path.exists(_PSI_CPU_PATH),
        "controller_stopped": controller_stopped,
        "leaks": leaks,
        "tokens_refilled": tokens_refilled,
        "decisions": decisions,
        **summarize_jobserver_books(jobserver_ledger_path if capture["jobserver_pool_mode"] == "dynamic" else None),
    }
    if plan_path and broker_status_path and os.path.exists(broker_status_path):
        with open(broker_status_path, encoding="utf-8") as handle:
            broker_status = json.load(handle)
        memory_withheld = broker_status.get("memory_withheld", 0)
        pool["broker"] = {"plan": plan_path, **broker_status}
    pool["memory"] = {
        "withheld": memory_withheld,
        "psi_memory_present": os.path.exists(_PSI_MEMORY_PATH),
        "psi_memory_withdraws": psi_memory_withdraws,
        "rss_withheld": rss_withheld,
    }
    return pool


def report_block(capture: dict) -> dict:
    """UX-901: the tracer's own `jobserver*` report keys (`analyze/v6`),
    formerly nine bare `report[...] =` lines at the capture's call site -
    `cache_key_set` and `project_max_jobs` are not `jobserver*` and stay
    there. One dict argument (`PLR0913`, the same `scratch`/`psi_paths`
    shape `Broker`/`PoolController` already take), keyed: `jobserver`,
    `jobserver_seed`, `jobserver_auth`, `jobserver_pool_mode`, `capacity`,
    `jobserver_ledger_path`, `jobserver_status_path`, `plan_path`,
    `broker_status_path`, `element_kinds_present`,
    `jobserver_decisions_path`, `jobserver_wrappers`, `pid_to_element`,
    `tool_pids`, `element_ends`, `psi_withdraw_counter`,
    `admission_status_path` - the last five optional. Everything this
    module cannot read itself (the wrapper probe, the raw log's pid/tool
    maps, the memory-PSI withdraw count) is passed in already read,
    since this module never reaches the tracer or `bga` for them."""
    jobserver = capture["jobserver"]
    jobserver_ledger_path = capture["jobserver_ledger_path"]
    block = {
        "jobserver": jobserver,
        "jobserver_seed": capture["jobserver_seed"],
        "jobserver_auth": capture["jobserver_auth"],
        "jobserver_pool": _jobserver_pool_block(capture),
        "jobserver_admission_pool": _admission_pool_block(capture.get("admission_status_path")),
        "jobserver_kinds_read": (capture["element_kinds_present"] if jobserver else None),
        "jobserver_decisions": read_jobserver_decisions(capture["jobserver_decisions_path"]),
        "jobserver_wrappers": capture["jobserver_wrappers"],
    }
    if jobserver and jobserver_ledger_path:
        # UX-1524: each reduction streams the file; the raw rows stay in the ledger, never in plane2.json.
        block.update(ledger_reductions(iter_jsonl_rows(jobserver_ledger_path), capture["capacity"]))
        by_element, unmapped = summarize_jobserver_tokens_by_element(
            iter_jsonl_rows(jobserver_ledger_path),
            capture.get("pid_to_element") or {},
            capture.get("tool_pids"),
            capture.get("element_ends"),
        )
        block["jobserver_tokens_by_element"] = by_element
        block["jobserver_tokens_unmapped"] = unmapped
        block["jobserver_holds"] = summarize_jobserver_holds(
            iter_jsonl_rows(jobserver_ledger_path), capture.get("pid_to_element")
        )
    return block
