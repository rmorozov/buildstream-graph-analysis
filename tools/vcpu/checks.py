"""The scenario lab's invariant checkers C1-C4 over one modelled capture, with C5 and C6 read beside (UX-2276).

C1 conserved, C2 no wider than the pool, C3 no leak, C4 no hang: each reckons from raw rows (the controller's
ledger, the hook's START/END, the meter's records, the vault's FIONREAD at close) and prints the product's own
verdict as `product_says`; a disagreement fails. C5a, C5b (`lab.c5a`, `lab.c5b`) and C6 (the lab's reap) are not
redone: `bounded` and `summarize` put each verdict's k-of-k bound and "what C5 cannot see" beside them.

Under `fixed` (no controller) C1 and C3 judge the bind ledger and the close vault count, `no controller` beside;
only arm `off` has no pool, and a hook-off run is never judged. A fact that cannot be read is `unjudged`, never
a pass. Verdicts are per run and race-dependent: `summarize` reads "no failure in k of k runs", never "holds".
`CheckedLab` is the lab with all of this wired in; `render` prints its lab.json.
"""

import bisect
import contextlib
import datetime
import os
import re
from typing import TypeGuard

from tools.vcpu import ident, lab, topology, wrap

CHECKERS = ("C1", "C2", "C3", "C4")
POOL_ARMS = ("auto", "patched", "fixed")
HANG_S = 10.0
PER_ELEMENT_S = 0.0  # provisional until a reference run measures the per-element overhead
CONFIDENCE = 0.05
NO_CONTROLLER = "no controller"
_STAMP = re.compile(r"^\[[^\]]*\]\s*\[(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d,\d+)\]")
_SUMMARY = re.compile(r"Pipeline Summary|\bSUMMARY\b")
#: UX-2236: the controller's `_io._UNSEEN`, by value: the lab reads the ledger, never imports the jobserver (UX-901)
_UNSEEN = "a bst tree that did not end clean held pool tokens no ledger row names: lost unseen"


def k_bound(k: int) -> float:
    """The share of runs a race may fail in and still hide in k of k clean runs, at 95%."""
    return 1 - CONFIDENCE ** (1 / max(k, 1))


def reading(k: int, failed: int) -> dict:
    """`no failure in k of k runs` with its bound; never `holds`."""
    pct = f"{round(100 * k_bound(k))}%"
    line = f"no failure in {k} of {k} runs" if not failed else f"{failed} of {k} runs failed"
    return {
        "runs": k,
        "failed": failed,
        "reading": line,
        "bound": f"at 95% excludes only races failing in more than {pct} of runs (k {k})",
    }


def has_pool(arm: str) -> bool:
    return arm in POOL_ARMS


def _na(why: str) -> dict:
    return {"verdict": "not applicable", "why": why}


def _unjudged(why: str) -> dict:
    return {"verdict": "unjudged", "why": why}


def controller_of(arm: str) -> str:
    return NO_CONTROLLER if arm == "fixed" else "PoolController"


def final_row(ledger) -> dict:
    """The last `final` row: the broker's when one ran (it stops second), else the controller's."""
    rows = [r for r in ledger if isinstance(r, dict) and r.get("event") == "final"]
    return rows[-1] if rows else {}


def _int(value) -> TypeGuard[int]:
    return isinstance(value, int) and not isinstance(value, bool)


# --- C1 ---------------------------------------------------------------------------------------------------------


def c1(ledger, arm: str, *, seed, vault_close=None, killed=False) -> dict:
    """Every token home: the declared seed plus the control rows' adds less withdraws, against the vault read at close.

    `ledger` None is a missing file; `seed` None one the capture did not declare: both `unjudged`. UX-2236: on a
    landed kill (`killed`), the product's null `_UNSEEN` with `unseen` == pool - vault is `lost_unseen`, no finding."""
    if not has_pool(arm):
        return _na("arm off runs no jobserver pool")
    if ledger is None:
        return _unjudged("no ledger file was copied out")
    if not _int(seed):
        return _unjudged("the capture declares no seed")
    if not ledger or (arm != "fixed" and not (final_row(ledger) or any(r.get("action") for r in ledger))):
        return _unjudged("the ledger holds no control row and no final row")
    adds = sum(1 for r in ledger if r.get("action") == "add")
    withdraws = sum(1 for r in ledger if r.get("action") == "withdraw")
    pool = seed + adds - withdraws
    final = final_row(ledger)
    vault, source = (vault_close, "vault_close") if _int(vault_close) else (final.get("vault"), "final row")
    says = {"balanced": final.get("balanced"), "unknown": final.get("unknown"), "pool": final.get("pool")}
    out = {
        "controller": controller_of(arm),
        "seed": seed,
        "adds": adds,
        "withdraws": withdraws,
        "pool": pool,
        "vault": vault,
        "vault_source": source,
        "product_says": says,
        "findings": [],
    }
    if not _int(vault):
        return {**out, **_unjudged("the vault count was not read at close (vault_unread)")}
    out |= _home(final, pool, vault, killed, out["findings"])
    if says["balanced"] is False and vault == pool:
        out["findings"].append("disagreement: the product says unbalanced, the reckoning is home")
    if says["balanced"] is True and vault != pool:
        out["findings"].append("disagreement: the product says balanced, the reckoning is not")
    if _int(says["pool"]) and says["pool"] != pool:
        out["findings"].append(f"disagreement: the product's pool {says['pool']}, the reckoning {pool}")
    return {**out, "verdict": "fail" if out["findings"] else "pass"}


def _home(final: dict, pool: int, vault: int, killed: bool, findings: list) -> dict:
    """Tokens not home are a finding; UX-2236: `lost_unseen` instead when a landed kill's null `unseen` is them."""
    short, unseen = pool - vault, final.get("unknown") == _UNSEEN
    if unseen and not killed:
        findings.append("the product says lost unseen on a run with no landed kill")
    elif unseen and final.get("unseen") == short:
        return {"lost_unseen": short}
    elif unseen:
        findings.append(f"the product's unseen {final.get('unseen')} != pool - vault {short}")
    if short:
        findings.append(f"vault {vault} != pool {pool}: {short} tokens not home")
    return {}


# --- C3 ---------------------------------------------------------------------------------------------------------


def _holder(row: dict) -> tuple:
    """The ledger plane's holder, tools/jobserver/audit.py's: the client's getpid with its start, else inv and pidns."""
    start = row.get("start")
    tail = (start,) if _int(start) and start > 0 else (row.get("inv") or "", row.get("pidns") or "")
    return (row.get("pid"), *tail)


def _pay(owed: list, give) -> None:
    """`give` tokens off `owed`'s newest holds first; None closes the newest acquire alone."""
    while owed and (give is None or give > 0):
        take = owed[-1][0] if give is None else min(owed[-1][0], give)
        owed[-1][0] -= take
        give = None if give is None else give - take
        if owed[-1][0] <= 0:
            owed.pop()
        if give is None:
            return


def _closing(holds: dict, row: dict) -> None:
    """A release, leaked or closed row against the holders it names (a broker's refund names the pid alone)."""
    pid_only = not {"inv", "pidns", "start"} & row.keys()
    relay = "subpool" in row or row.get("tool") == "dtlto"
    tokens = row.get("tokens")
    give = tokens if _int(tokens) and (relay or row["event"] != "release") else None
    for key in [k for k in holds if k[0] == row["pid"] and (pid_only or k == _holder(row))]:
        _pay(holds[key], give)
        if not holds[key]:
            del holds[key]


def unpaired(ledger) -> dict:
    """`{holder: {"tokens", "tool", "element"}}`: acquires no release or refund row paid, per holder."""
    holds: dict = {}
    for row in ledger:
        event, tokens = row.get("event"), row.get("tokens")
        if event == "acquire" and _int(tokens) and tokens > 0:
            holds.setdefault(_holder(row), []).append(
                [tokens, row.get("tool"), row.get("element"), ident.proc_key(row)]
            )
        elif event in ("release", "leaked", "closed") and _int(row.get("pid")):
            _closing(holds, row)
        elif event == "closed" and row.get("element"):  # a sandbox-exit refund (pid null) pays its element's holds
            for key in [k for k, v in holds.items() if all(h[2] == row["element"] for h in v)]:
                del holds[key]
    return {
        k: {"tokens": sum(h[0] for h in v), "tool": v[-1][1], "element": v[-1][2], "proc": v[-1][3]}
        for k, v in holds.items()
        if v
    }


def c3(ledger, arm: str, *, exited=(), **facts) -> dict:
    """Every raw acquire paired with a release or refund per holder (pid, start); each unpaired holder's exit named.

    `exited`: the hook's END rows (or bare pids, any sandbox): a holder exited when one is its `ident.proc_key`;
    `facts`: acquires_landed, product (the capture's leaks_by_cause), books ((declared seed, vault_close)).
    With no acquire row (plain make takes tokens off the pipe unrecorded) C3 reads the vault at close against the
    seed and the moves, C1's reckoning: a token not home is one a client still held (UX-2335)."""
    if not has_pool(arm):
        return _na("arm off runs no jobserver pool")
    if ledger is None:
        return _unjudged("no ledger file was copied out")
    rows = [r for r in ledger if r.get("event") == "acquire"]
    left, ended = unpaired(ledger), ident.ProcSet(exited)
    holders = [
        {"pid": k[0], "key": list(k[1:]), **v, "exited": (v.pop("proc") in ended) or None}
        for k, v in sorted(left.items(), key=str)
    ]
    out = {
        "controller": controller_of(arm),
        "acquire_rows": len(rows),
        "unpaired": holders,
        "product_says": {"leaks_by_cause": facts.get("product")},
        "findings": [],
    }
    for h in holders:
        gone = "exited" if h["exited"] else "exit unseen"
        out["findings"].append(f"pid {h['pid']} ({h['tool']}, {h['element']}) holds {h['tokens']} unreleased: {gone}")
    acquires_landed = facts.get("acquires_landed")
    if _int(acquires_landed) and acquires_landed > len(rows):
        out["findings"].append(f"{acquires_landed} acquires landed, {len(rows)} rows: a landed acquire has no row")
    if not rows and not out["findings"]:
        return {**out, **held_at_close(ledger, arm, *facts.get("books", (None, None)))}
    return {**out, "verdict": "fail" if out["findings"] else "pass"}


def held_at_close(ledger, arm: str, seed, vault_close) -> dict:
    """C3 with no acquire rows: `pass` when every token is home at close, `fail` naming the ones held, else unjudged."""
    books = c1(ledger, arm, seed=seed, vault_close=vault_close)
    if books["verdict"] not in ("pass", "fail"):
        return _unjudged(f"no acquire rows, and the vault cannot stand in: {books['why']}")
    held = books["pool"] - books["vault"]
    out = {"plane": "vault at close (no acquire rows)", "pool": books["pool"], "vault": books["vault"]}
    if held > 0:
        return {**out, "verdict": "fail", "findings": [f"{held} tokens held at close by clients that write no rows"]}
    if held < 0:
        return {
            **out,
            "verdict": "fail",
            "findings": [f"vault {books['vault']} > pool {books['pool']}: a token minted"],
        }
    return {**out, "verdict": "pass", "findings": []}


# --- C2 ---------------------------------------------------------------------------------------------------------


def pool_at(ledger, offset, window):
    """`([(mono, pool)], None)` after each control row, else `(None, why)`.

    `offset` is wall less mono, `window` the meter's (mark, drop) monos every row must land inside."""
    rows = [r for r in ledger if r.get("action") and _int(r.get("pool"))]
    if not rows:
        return [], None
    if any(not isinstance(r.get("t_us"), (int, float)) for r in rows):
        return None, "a control row carries no t_us"
    if offset is None or window is None:
        return None, "control rows cannot be placed on the meter's clock (tick wall - mono spread, or no mark and drop)"
    placed = [(r["t_us"] / 1e6 - offset, r["pool"]) for r in rows]
    if any(not window[0] <= t <= window[1] for t, _ in placed):
        return None, "a control row lands outside the meter's window: the clock join is off"
    return placed, None


def _joined(decisions, element) -> bool:
    if not decisions:
        return True
    rows = sorted((d for d in decisions if isinstance(d, dict)), key=lambda d: bool(d.get("build_root")))
    kinds = {
        d.get("element"): d.get("decision") for d in rows
    }  # UX-3940: an integration sandbox's row does not speak last
    return kinds.get(element, "joined") in ("joined", "capped_pending")


def _hook_row(r: dict, live: dict, kinds: dict, ctx) -> int:
    """One START or END into the live sandboxes and processes; returns the change in live work."""
    decisions, tools = ctx
    el = r["element"]
    key = ident.proc_key(r)  # as pair_events: a pid is per sandbox
    box, held = (key[0], el), kinds.get(key[:2])
    delta = 0
    # a START replaces the pid's process (an exec keeps its start; a reuse means it is gone); an END only its own
    if held and (r["event"] == "START" or ident.same(key, held[0])):
        del kinds[key[:2]]
        live[held[1]] -= 1
        delta -= held[2]
    if r["event"] == "START":
        kinds[key[:2]] = (key, box, r["tool"] in tools and _joined(decisions, el))
        live[box] = live.get(box, 0) + 1
        delta += kinds[key[:2]][2]
    return delta


def _widest(trace, steps, arm: str, seed: int, ctx) -> dict:
    """The instant work most exceeded pool + running sandboxes (`{"excess": 0}` when none did); `ctx` is
    (ceiling, decisions, work tools)."""
    ceiling, decisions, tools = ctx
    # a control row is an instant too: a pool that shrinks and regrows between hook rows is read at its low
    events = [(r["ts"], int(r["event"] != "END"), r) for r in trace] + [(t, 2, {"pool": p}) for t, p in steps]
    times = [t for t, _ in steps]
    live: dict = {}
    kinds: dict = {}
    work, peak = 0, {"excess": 0}
    for ts, _, r in sorted(events, key=lambda e: e[:2]):
        if "event" in r:
            work += _hook_row(r, live, kinds, (decisions, tools))
        sandboxes = sum(1 for (_, e), n in live.items() if n > 0 and e and _joined(decisions, e))
        at = bisect.bisect_right(times, ts)
        cur = r["pool"] if "pool" in r else steps[at - 1][1] if at else seed
        bound = (ceiling if arm == "patched" and _int(ceiling) else cur) + sandboxes
        if work - bound > peak["excess"]:
            peak = {"excess": work - bound, "work": work, "bound": bound, "pool": cur, "sandboxes": sandboxes}
    return peak


def c2(trace, ledger, arm: str, **facts) -> dict:
    """At every instant: concurrent work processes in joined sandboxes <= pool + one implicit slot per running sandbox.

    `facts`: seed, offset (wall less mono), window (the meter's mark and drop), decisions, escapes (`jobserver_escapes`, None unread), ceiling, tools."""
    if not has_pool(arm):
        return _na("arm off runs no jobserver pool")
    seed, ceiling, escapes = facts["seed"], facts.get("ceiling"), facts.get("escapes")
    decisions, tools = facts.get("decisions") or (), facts.get("tools")
    if ledger is None:
        return _unjudged("no ledger file was copied out")
    if not _int(seed):
        return _unjudged("the capture declares no seed")
    if not any(r["event"] == "START" for r in trace):
        return _unjudged("the hook wrote no START row")
    steps, why = pool_at(ledger, facts.get("offset"), facts.get("window"))
    if steps is None:
        return _unjudged(str(why))
    peak = _widest(trace, steps, arm, seed, (ceiling, decisions, set(tools or lab.TOOL_STARTS)))
    escaped = {e: rows for e, rows in (escapes or {}).items() if rows} if isinstance(escapes, dict) else None
    out = {"controller": controller_of(arm), "work_peak_excess": peak["excess"], "worst": peak, "findings": []}
    if peak["excess"] > 0:
        out["findings"].append(
            f"{peak['work']} work processes at {peak['bound']} (pool {peak['pool']} + {peak['sandboxes']})"
        )
    if escaped:
        out["findings"].append(f"jobserver_escapes names {sorted(escaped)}")
    out["escapes"] = "unread" if escaped is None else sorted(escaped)
    if not out["findings"] and escaped is None:
        return {**out, **_unjudged("jobserver_escapes unread (no jsauth in any START)")}
    return {**out, "verdict": "fail" if out["findings"] else "pass"}


# --- C4 ---------------------------------------------------------------------------------------------------------


def cp_elements(topo: dict) -> int:
    """Elements on the critical path (the longest path of per-element durations at the topology's cp_jobs)."""
    done, prev = {}, {}
    for el in topo["elements"]:
        before = max(el["deps"], key=lambda d: done[d], default=None)
        done[el["name"]] = done.get(before, 0.0) + topology._duration(el, topo["steps"][el["name"]], topo["cp_jobs"])
        prev[el["name"]] = before
    node, count = max(done, key=lambda k: done[k], default=None), 0
    while node is not None:
        node, count = prev[node], count + 1
    return count


def parse_bst_log(path) -> tuple:
    """`([epoch seconds of every stamped line], the summary line's epoch or None)` of a wrapped bst log."""
    stamps, summary = [], None
    with contextlib.suppress(OSError), open(path, encoding="utf-8", errors="replace") as handle:
        for line in handle:
            found = _STAMP.match(line)
            if found:
                when = datetime.datetime.strptime(found[1], "%Y-%m-%d %H:%M:%S,%f").replace(
                    tzinfo=datetime.timezone.utc
                )
                stamps.append(when.timestamp())
                if summary is None and _SUMMARY.search(line):
                    summary = stamps[-1]
    return stamps, summary


CLOCK_SPREAD_S = 0.05


def clock_offset(rec) -> object:
    """Wall less mono, the median over the meter's tick rows; None with none or a p1-p99 spread of 50 ms or more.

    A tick preempted between its two clock reads is one outlier, not a clock that disagrees (UX-2450)."""
    diffs = sorted(r["wall"] - r["mono"] for r in rec if r.get("row") == "tick" and "wall" in r)
    cut = (len(diffs) - 1) // 100  # 1% off each end; under 101 ticks, none
    if not diffs or diffs[len(diffs) - 1 - cut] - diffs[cut] >= CLOCK_SPREAD_S:
        return None
    return diffs[len(diffs) // 2]


def window_of(rec):
    """The meter's (mark mono, drop mono) of this run, None when either row is missing."""
    mark = next((r for r in rec if r.get("row") == "mark"), None)
    drop = next((r for r in rec if r.get("row") in ("drop", "closing") and mark and r["mono"] >= mark["mono"]), None)
    return (mark["mono"], drop["mono"]) if mark and drop else None


def widest_gap(spans, start: float, end: float) -> float:
    """The longest stretch of [start, end] no (a, b) span covers."""
    reach, gap = start, 0.0
    for a, b in sorted(spans):
        gap, reach = max(gap, a - reach), max(reach, b)
    return max(gap, end - reach)


def c4(rec, trace, topo: dict, arm: str, n: int, **facts) -> dict:
    """C4: bst exits 0 inside 3 x (W/P + CP) + 120 s (+ per-element overhead on CP), no 10 s span with nothing live.

    `facts`: exit_code, offset, stamps (bst log, epoch), summary (its summary line), per_element_s, all_jobs, killed."""
    exit_code, offset, summary = facts["exit_code"], facts["offset"], facts.get("summary")
    stamps = facts.get("stamps") or ()
    per, all_jobs = facts.get("per_element_s", PER_ELEMENT_S), facts.get("all_jobs", False)
    overhead = per * cp_elements(topo)
    deadline = lab.deadline_s(topo, n, arm, all_jobs) + overhead
    window = window_of(rec)
    if window is None:
        return _unjudged("the meter's records hold no mark and drop for this run")
    if not any(r["event"] == "START" for r in trace):
        return _unjudged("the hook wrote no START row")
    if (stamps or summary is not None) and offset is None:
        return _unjudged("the bst log's stamps cannot be placed on the meter's clock")
    t0, t1 = window
    spans = [(r["ts"], r["ts"]) for r in trace]
    spans += [(c["arrive"], c.get(h, c["arrive"])) for c in rec if c.get("row") == "charge" for h in [_ended(c)]]
    if offset is not None:
        spans += [(s - offset, s - offset) for s in stamps]
    end = summary - offset if summary is not None and offset is not None else t1
    gap = widest_gap([s for s in spans if t0 <= s[1]], t0, min(end, t1))
    out = {
        "deadline_s": round(deadline, 3),
        "overhead_s": round(overhead, 3),
        "within_deadline": t1 - t0 <= deadline,
        "max_gap_s": round(gap, 3),
        "hang_s": HANG_S,
        "bst_log_stamps": len(stamps),
        "findings": [],
    }
    if exit_code != 0 and not facts.get("killed"):  # a kill run's bst was SIGKILLed by the lab (UX-2332)
        out["findings"].append(f"bst exited {exit_code!r}, not 0")
    if not out["within_deadline"]:
        out["findings"].append(f"bst outlived its deadline {out['deadline_s']} s")
    if gap >= HANG_S:
        out["findings"].append(f"a {gap:.1f} s span with no charge live, no hook row and no bst log line")
    return {**out, "verdict": "fail" if out["findings"] else "pass"}


def _ended(charge: dict) -> str:
    return next((h for h in ("done", "eof", "drop") if h in charge), "arrive")


# --- one run, and the k-of-k over runs ----------------------------------------------------------------------------


def unjudged(why: str) -> dict:
    return {name: _unjudged(why) for name in CHECKERS}


def read_run(topo: dict, s: dict, paths: dict, rec, trace, **facts) -> dict:
    """C1-C4 of one run from its files: `s` the plan's spec, `paths` the capture's, `rec` the meter's rows since the mark.

    `facts`: exit_code, exited (pids the hook or acct saw end), harness (the run's harness checks), killed (landed)."""
    expected = str(facts.get("harness", {}).get("exit", {}).get("label", "")).startswith("expected")
    if s["no_hook"] or expected:
        return {}
    try:
        stamp, capture = wrap.unwrap(paths["json"])
    except wrap.NotModelled as why:
        return unjudged(f"no modelled capture to read: {why}")
    ledger_path = paths["json"] + ".jobserver_ledger.jsonl"
    ledger = lab.read_jsonl(ledger_path) if os.path.isfile(ledger_path) else None
    pool = capture.get("jobserver_pool") or {}
    final = final_row(ledger or [])
    n, arm, offset = s["n"], s["arm"], clock_offset(rec)
    declared = pool.get("seed")
    seed = declared if _int(declared) else None
    stamps, summary = parse_bst_log(paths["wlog"])
    out = {
        "C1": c1(ledger, arm, seed=seed, vault_close=stamp.get("vault_close"), killed=bool(facts.get("killed"))),
        "C2": c2(
            trace,
            ledger,
            arm,
            seed=seed,
            offset=offset,
            window=window_of(rec),
            decisions=capture.get("jobserver_decisions") or [],
            escapes=capture.get("jobserver_escapes"),
            ceiling=final.get("ceiling") or pool.get("ceiling"),
            tools=set(lab.TOOL_STARTS) - ({"as"} if topo.get("as_folded") else set()),
        ),
        "C3": c3(
            ledger,
            arm,
            exited=[r for r in trace if r["event"] == "END"] + list(facts.get("exited", ())),
            acquires_landed=_landed(paths["json"] + ".jobserver_ledger.jsonl"),
            product=pool.get("leaks_by_cause"),
            books=(seed, stamp.get("vault_close")),
        ),
        "C4": c4(
            rec,
            trace,
            topo,
            arm,
            n,
            exit_code=facts["exit_code"],
            offset=offset,
            stamps=stamps,
            summary=summary,
            all_jobs=s.get("all_jobs", False),
            killed=s.get("kill_s") is not None,
        ),
    }
    return out


def _landed(ledger_path: str):
    """The `.acquires` file's byte count (one byte per landed acquire), None when it was not copied out."""
    with contextlib.suppress(OSError):
        return os.stat(ledger_path + ".acquires").st_size
    return None


def bounded(verdict: dict, k: int = 1) -> dict:
    """A C5 verdict with its k-of-k bound and what C5 cannot see beside it, never alone."""
    read = f"C5 read {k} run{'s' if k != 1 else ''}"
    return {**verdict, "k": k, "bound": f"{reading(k, 0)['bound']}; {read}", "cannot_see": lab.CANNOT_SEE}


def c5a_verdict(points, k: int = 1) -> dict:
    return bounded(lab.c5a(points), k)


def c5b_verdict(runs, online=None, k: int = 1) -> dict:
    return bounded(lab.c5b(runs, online), k)


def summarize(runs, c5=None) -> dict:
    """Per (N, arm), and per (N, arm) for kill runs: each checker's reading over the judged runs; hook-off left out."""
    groups: dict = {}
    for r in runs:
        if r.get("kind") in ("normal", "kill") and not r.get("no_hook") and "checks" in r:
            tail = ":kill" if r["kind"] == "kill" else ""  # a killed bst's books are read apart (UX-2332)
            groups.setdefault(f"N{r['n']}:{r['arm']}{tail}", []).append(r["checks"])
    out = {}
    for key, rows in sorted(groups.items()):
        out[key] = {}
        for name in (*CHECKERS, "C6"):
            seen = [c[name]["verdict"] for c in rows if name in c and c[name]["verdict"] in ("pass", "fail")]
            skipped = sorted({c[name]["verdict"] for c in rows if name in c} - {"pass", "fail"})
            out[key][name] = (
                {**reading(len(seen), seen.count("fail")), "not_judged": skipped}
                if seen
                else {
                    "runs": 0,
                    "reading": "not judged: " + (", ".join(skipped) or "no run"),
                }
            )
    for name, verdict in (c5 or {}).items():
        out[name] = bounded(verdict, verdict.get("k", 1))
    return out


class CheckedLab(lab.Lab):
    """`lab.Lab` judging C1-C4 on each run beside C6, and writing each C5 verdict and the summary with its bound."""

    def checks(self, s, gone, *judged) -> dict:
        """C6, then C1-C4 on a run whose harness passed; a hook-off run is never judged."""
        out = super().checks(s, gone)
        if s["no_hook"] or not judged:
            return out
        paths, harness, refused, (rec, code) = judged
        if refused:
            return out | unjudged(f"harness refused: {', '.join(refused)}")
        killed = s.get("kill_s") is not None and self.killed.get(self.run_id(s), {}).get("landed")
        trace = lab.parse_trace(paths["log"])
        return out | read_run(self.topo, s, paths, rec, trace, exit_code=code, harness=harness, killed=killed)

    def settle(self, meter) -> None:
        """A refusal the meter's close adds takes C1-C4 back to unjudged."""
        super().settle(meter)
        for run in self.runs:
            if run.get("_meter") is meter and run.get("refused") and "C1" in run.get("checks", {}):
                run["checks"].update(unjudged(f"harness refused: {', '.join(run['refused'])}"))

    def document(self) -> dict:
        doc = super().document()
        doc["c5"] = {name: bounded(v, len(v.get("seeds_read", []))) for name, v in doc["c5"].items()}
        doc["verdicts"] = summarize(doc["runs"])
        return doc


def render(doc: dict) -> str:
    """`lab.render`, then each summary reading and each C5 verdict with its bound and what it cannot see."""
    lines = [lab.render(doc | {"c5": {}})]
    for name, v in doc.get("verdicts", {}).items():
        lines += [f"{name} {c}: {r['reading']} ({r['bound']})" for c, r in v.items() if "bound" in r]
    for name, v in doc["c5"].items():
        lines.append(f"{name}: {v['verdict']} ({v['bound']}); cannot see: {v['cannot_see']}")
    return "\n".join(lines)
