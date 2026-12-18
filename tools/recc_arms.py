"""UX-1812: read the five arms of `graviton_arms.sh recc` as one reading.

Arms: `js` (recc off, jobserver auto), `recc-cold`/`recc-warm` (recc on, jobserver off) and
`both-cold`/`both-warm` (recc on, auto). Peak width and the core count are the signal, never the
wall. The table prints each repeat's giant and neighbour peak width and work count, recc's hit
rate (UX-1808's `recc` block) and the ledger's idle and starved shares. The reader refuses what
is not an arm: a cold arm with hits, a warm arm without, a recc arm with no block or no counters,
a `js` arm with a block, and a report whose jobserver mode is not its label's.

    python3 -m tools.recc_arms OUT_DIR      # OUT_DIR/<arm>-<repeat>.json
"""

import json
import re
import sys
from pathlib import Path

# arm -> (recc on, jobserver on, warm)
MODES = {
    "js": (False, True, False),
    "recc-cold": (True, False, False),
    "recc-warm": (True, False, True),
    "both-cold": (True, True, False),
    "both-warm": (True, True, True),
}
GIANT, NEIGHBOUR = "giant.bst", "neighbour.bst"
_FILE = re.compile(r"^(" + "|".join(map(re.escape, MODES)) + r")-([0-9]+)\.json$")  # UX-1991: ASCII ids only


def _counters(report):
    """`(hits, misses)` summed over the recc blocks; None when a block carries no counters."""
    hits = misses = 0
    if not report.get("recc"):
        return None
    for block in report["recc"].values():
        metrics = block.get("metrics") if isinstance(block, dict) else None
        if not isinstance(metrics, dict):
            return None
        hits += metrics.get("hits") or 0
        misses += metrics.get("misses") or 0
    return hits, misses


def _shares(report):
    if not report.get("jobserver"):
        return None
    from bga.plane2 import jobserver_reductions

    shares = jobserver_reductions(report)["jobserver_shares"]
    return shares["tokens_idle_share"], shares["tokens_starved_share"]


def check(arm, report):
    """The reasons `report` is not a reading of `arm`, empty when it is."""
    if arm not in MODES:
        return [f"{arm}: not one of {', '.join(MODES)}"]
    recc, jobserver, warm = MODES[arm]
    problems = []
    if bool(report.get("jobserver")) != jobserver:
        problems.append(
            f"{arm}: jobserver {'ran' if report.get('jobserver') else 'did not run'}, the arm wants it {'on' if jobserver else 'off'}"
        )
    block = report.get("recc")
    if not recc:
        if block:
            problems.append(f"{arm}: recc off but the report carries a recc block")
        return problems
    if not block:
        return problems + [f"{arm}: recc on but the report carries no recc block"]
    return problems + _counter_problems(arm, block, _counters(report), warm)


def _counter_problems(arm, block, counters, warm):
    """Why a recc arm's counters are not its reading: unread, incomplete (UX-1989), or the wrong cache state."""
    if counters is None:
        reasons = sorted(
            {str(b.get("metrics_reason")) for b in block.values() if isinstance(b, dict) and not b.get("metrics")}
        )
        return [f"{arm}: a recc block has no counters (metrics_reason: {', '.join(reasons)}), hits are unread"]
    disagree = sorted(
        e for e, b in block.items() if isinstance(b, dict) and b.get("metrics") and b.get("metrics_reason")
    )
    if disagree:
        return [f"{arm}: tree and metrics disagree on {', '.join(disagree)}, so the counters are not the whole run"]
    if warm and counters[0] == 0:
        return [f"{arm}: warm arm with 0 hits"]
    if warm and counters[1] > 0:
        return [f"{arm}: warm arm with {counters[1]} misses, so a cold compile leaked into it"]
    if not warm and counters[0] > 0:
        return [f"{arm}: cold arm with {counters[0]} hits"]
    return []


def _sum(report, key):
    """The recc blocks' `key` summed; None when the report has no block or any block's value is None."""
    total = 0
    blocks = [b for b in (report.get("recc") or {}).values() if isinstance(b, dict)]
    for block in blocks:
        value = block.get(key)
        if value is None:
            return None
        total += value
    return total if blocks else None


def _seconds(us):
    return None if us is None else us / 1e6


def _cost_us(report):
    """What recc cost the build: its own CPU and the deps runs'."""
    own, deps = _sum(report, "recc_cpu_us"), _sum(report, "deps_cpu_us")
    return None if own is None or deps is None else own + deps


def _avoided_us(cold, warm):
    """The compile CPU a warm arm's hits skipped, priced from its cold pass: cold CPU per compile x warm hits."""
    cpu, runs, counters = _sum(cold, "compile_cpu_us"), _sum(cold, "compile_runs"), _counters(warm)
    if cpu is None or not runs or counters is None:
        return None
    return cpu * counters[0] / runs


def _peak(report, element):
    for row in report.get("per_element_parallelism") or []:
        if row.get("element") == element:
            return row.get("peak_work_concurrency"), row.get("work_process_count")
    return None, None


def read(reports):
    """`reports`: `{arm: [report, ...]}`. The reading's rows and the problems that make it not one."""
    problems = [f"{arm}: no report" for arm in MODES if not reports.get(arm)]
    rows = []
    for arm in MODES:
        for repeat, report in _by_repeat(reports.get(arm)).items():
            if isinstance(report, list):  # UX-1991: `load` keeps every file that names one repeat id, never the last
                problems.append(f"{arm}: {len(report)} files name repeat {repeat}")
                continue
            problems += [f"{p} (repeat {repeat})" for p in check(arm, report)]
            counters = _counters(report)
            hits, misses = counters if counters else (None, None)
            rate = hits / (hits + misses) if hits is not None and misses is not None and hits + misses else None
            shares = _shares(report)
            cold = _by_repeat(reports.get(arm.replace("warm", "cold"))).get(repeat) if MODES[arm][2] else None
            if MODES[arm][2] and cold is None:  # UX-1983: priced only by its own repeat id, never by position
                problems.append(f"{arm}: no {arm.replace('warm', 'cold')} repeat {repeat} to price it")
            cold = None if isinstance(cold, list) else cold  # UX-1991: a duplicated cold id prices nothing
            rows.append(
                {
                    "arm": arm,
                    "repeat": repeat,
                    "giant": _peak(report, GIANT),
                    "neighbour": _peak(report, NEIGHBOUR),
                    "hits": hits,
                    "misses": misses,
                    "rate": rate,
                    "idle": shares[0] if shares else None,
                    "starved": shares[1] if shares else None,
                    "wall_s": report.get("wall_span_s"),
                    "cost_s": _seconds(_cost_us(report)),
                    "avoided_s": _seconds(_avoided_us(cold, report)) if cold else None,
                }
            )
    return {"rows": rows, "problems": problems}


def _cell(value, spec="{}"):
    return "-" if value is None else spec.format(value)


def render(reading):
    head = f"{'arm':<10} {'rep':>3} {'giant pk/work':>13} {'neigh pk/work':>13} {'hits':>5} {'miss':>5} {'rate':>5} {'idle':>5} {'starved':>7} {'wall s':>7} {'cost s':>7} {'avoid s*':>8}"
    out = [head]
    for r in reading["rows"]:
        g, n = (f"{_cell(p)}/{_cell(w)}" for p, w in (r["giant"], r["neighbour"]))
        out.append(
            f"{r['arm']:<10} {r['repeat']:>3} {g:>13} {n:>13} {_cell(r['hits']):>5} {_cell(r['misses']):>5}"
            f" {_cell(r['rate'], '{:.2f}'):>5} {_cell(r['idle'], '{:.2f}'):>5} {_cell(r['starved'], '{:.2f}'):>7}"
            f" {_cell(r['wall_s'], '{:.0f}'):>7} {_cell(r['cost_s'], '{:.1f}'):>7} {_cell(r['avoided_s'], '{:.1f}'):>8}"
        )
    for arm in MODES:
        peaks = [r["neighbour"][0] for r in reading["rows"] if r["arm"] == arm and r["neighbour"][0] is not None]
        if len(peaks) > 1:
            out.append(f"neighbour peak {arm}: {min(peaks)}..{max(peaks)} over {len(peaks)} repeats")
    out.append("* priced from the arm's cold pass: cold compile CPU / compile runs x warm hits; cost = recc + deps CPU")
    out.extend(f"NOT AN ARM: {p}" for p in reading["problems"])
    return "\n".join(out)


def _by_repeat(reports) -> dict:
    """`{repeat: report}`: a list is repeats 1..n, a dict (what `load` returns) keeps the files' own ids."""
    return dict(reports) if isinstance(reports, dict) else dict(enumerate(reports or [], 1))


def load(directory):
    """`{arm: {repeat: report}}` from `<arm>-<repeat>.json` files, repeats in numeric order."""
    found: dict = {}
    for path in sorted(Path(directory).iterdir()):
        match = _FILE.match(path.name)
        if match:
            found.setdefault(match[1], {}).setdefault(int(match[2]), []).append(path)
    return {
        arm: {
            n: _one_or_all([json.loads(p.read_text(encoding="utf-8")) for p in paths])
            for n, paths in sorted(ids.items())
        }
        for arm, ids in found.items()
    }


def _one_or_all(reports: list):
    return reports[0] if len(reports) == 1 else reports


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) != 1:
        print("usage: python3 -m tools.recc_arms OUT_DIR", file=sys.stderr)
        return 2
    reading = read(load(argv[0]))
    print(render(reading))
    return 1 if reading["problems"] else 0


if __name__ == "__main__":
    sys.exit(main())
