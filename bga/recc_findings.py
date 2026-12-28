"""What a report's `recc` blocks say: the compiles that left the sandbox (UX-1813) and what the cache was worth (UX-3272)."""

from . import needs
from . import shown as qty
from .plural import plural
from .units import human_bytes

#: UX-1813: why a recc block carries no metrics, as the bound's own next step.
_RECC_NO_METRICS = {
    'off': "RECC_ENABLE_METRICS is unset: set it",
    'stderr': "recc wrote its metrics to stderr: set RECC_METRICS_FILE",
    'udp': "recc sends its metrics to a UDP server the capture cannot read: use RECC_METRICS_FILE instead",
    'partial': "recc's metrics file was cut short or some compiles wrote theirs elsewhere: free space for the capture, run again",
    'missing': "the capture asked recc for a metrics file and none came: read the element's log for recc's own error",
    'not-collected': "the capture did not ask recc for a metrics file: capture with --recc-metrics redirect, and set RECC_ENABLE_METRICS",
    'unattributed': "a metrics file was written that no element could be attributed to",
}


def _lent(report: dict) -> set:
    """UX-3392: the `recc` elements whose compiles lent their token to a build farm. The report names the ones built whole
    there, and the ones where no compile lent, a link's backends sent or not (UX-3180)."""
    farm = (report.get('jobserver_pool') or {}).get('farm') or {}
    if not farm.get('lent'):
        return set()
    rest = {
        *(farm.get('lent_nothing') or ()),
        *(farm.get('seats_alone') or ()),
        *(one.get('element') for one in farm.get('whole') or ()),
    }
    return set(report.get('recc') or {}) - rest


def _recc_compiled_elsewhere_finding(report: dict) -> list[dict]:
    """UX-1813: compiles recc's metrics say ran in casd's execution pool; with no metrics, a bound, never a count.
    UX-3392: an element whose compiles were lent to a farm is told so, with no advice."""
    from .findings import SEVERITY_INFO, SEVERITY_MEDIUM, _finding, _none, _step

    counted, bounded, farmed, lent = [], [], [], _lent(report)
    for element, block in sorted((report.get('recc') or {}).items()):
        m_only = block.get('m_only') or 0
        metrics = block.get('metrics')
        if element in lent:
            sent = m_only if metrics is None else metrics.get('execute_remote') or 0
            if sent:
                farmed.append((element, sent, metrics is not None))
        elif metrics is not None:
            if (metrics.get('execute_remote') or 0) > 0:
                counted.append((element, metrics['execute_remote'], m_only - (metrics.get('hits') or 0)))
        elif m_only > 0:
            bounded.append((element, m_only, block.get('metrics_reason')))
    if not counted and not bounded and not farmed:
        return []
    detail = [
        f"    {element}: {plural(remote, 'compile')} ran in casd's execution pool (recc's execute_remote); "
        f"-M-only runs that were not hits: {gap}"
        for element, remote, gap in counted
    ]
    detail += [
        f"    {element}: up to {plural(m_only, 'compile')}, hit or escaped (no count: "
        f"{_RECC_NO_METRICS.get(reason) or 'recc metrics unavailable'})"
        for element, m_only, reason in bounded
    ]
    detail += [
        f"    {element}: {'' if exact else 'up to '}{plural(sent, 'compile')}{'' if exact else ', hit or'} "
        "ran on the build farm, on purpose; its CPU here lacks them"
        for element, sent, exact in farmed
    ]
    total = sum(remote for _e, remote, _g in counted)
    if not counted and not bounded:
        floor = "" if all(exact for _e, _s, exact in farmed) else "Up to "
        title = (
            f"{floor}{plural(sum(sent for _e, sent, _x in farmed), 'compile')} in {plural(len(farmed), 'element')} "
            "ran on the build farm, and the CPU these elements used here lacks them"
        )
        step = _none("--jobserver-farm sends compiles away on purpose; Plane 2 cannot see a farm's CPU.")
        severity = SEVERITY_INFO
    elif counted:
        title = (
            f"{plural(total, 'compile')} in {plural(len(counted), 'element')} ran in buildbox-casd's execution pool, "
            "outside the sandbox Plane 2 hooks"
        )
        step = _step(
            "Set RECC_CACHE_ONLY and RECC_CACHE_UPLOAD_LOCAL_BUILD so recc compiles in the sandbox, where Plane 2 reads it."
        )
        severity = SEVERITY_MEDIUM
    else:
        title = (
            f"{plural(len(bounded), 'element')} may have compiled in buildbox-casd's execution pool: "
            f"up to {sum(m for _e, m, _r in bounded):,} compiles, hit or escaped"
        )
        step = _step("Read recc's metrics: the process tree shows a hit and an escaped compile alike.")
        severity = SEVERITY_INFO
    return [
        _finding(
            'recc-compiled-elsewhere',
            severity,
            title,
            detail=detail,
            elements=[e for e, _r, _g in counted] + [e for e, _m, _r in bounded] + [e for e, _s, _x in farmed],
            evidence={
                'escaped': total if counted else None,
                'counted': {e: {'execute_remote': r, 'm_only_not_hits': g} for e, r, g in counted},
                'bounded': {e: {'up_to': m, 'metrics_reason': r} for e, m, r in bounded},
                **({'farm': {e: {'compiles': s, 'exact': x} for e, s, x in farmed}} if farmed else {}),
            },
            step=step,
        )
    ]


#: The elements a finding spells out; the rest are counted.
_ELEMENTS_SHOWN = 10


def _worth_line(element: str, block: dict) -> str:
    net, metrics = block['network'], block['metrics']
    saved = block.get('saved_cpu_us')
    waited = f"{net['lookup_ms'] / 1000:.1f} s in lookups, {net['fetch_ms'] / 1000:.1f} s in fetches"
    if net['uploads']:
        waited += f", {net['upload_ms'] / 1000:.1f} s in uploads"
    failed = f", {net['lookup_failed']} failed" if net['lookup_failed'] else ""
    worth = "" if not metrics['hits'] else "; CPU saved: " + ("unpriced" if saved is None else qty.duration(saved))
    return f"    {element}: {metrics['hits']} of {plural(net['lookups'], 'lookup')} hit{failed}; recc waited {waited}{worth}"


def _worth_words(asked: dict, lookups: int, hits: int) -> tuple:
    """`(title, saved_cpu_us or None, unpriced elements)`: the saving is the priced elements' own."""
    unpriced = sorted(e for e, b in asked.items() if b.get('saved_cpu_us') is None)
    title = f"recc's cache answered {hits:,} of {plural(lookups, 'lookup')}"
    if len(unpriced) == len(asked):
        return f"{title}, with no compile to price the hits from", None, unpriced
    saved = sum(b['saved_cpu_us'] for e, b in asked.items() if e not in unpriced)
    if saved < 0:
        title += f" and cost {qty.duration(-saved)} more CPU than it saved"
    else:
        title += f" and saved {qty.duration(saved)} of CPU"
    return title + (" where it could be priced" if unpriced else ""), saved, unpriced


def _server_lines(server: dict) -> list:
    """UX-3273: which hits this machine did not hold, and the host's own bytes."""
    if not server:
        return []
    at = " and ".join(server['addresses'])
    if server['unread']:
        lines = [f"    from the server at {at}: not known, {server['unread']}"]
    else:
        floor = "at least " if server['at_least'] else ""
        lines = [
            f"    from the server at {at}: {floor}{plural(server['shared_hits'], 'hit')} this machine did not hold, "
            "if only recc writes results to it"
        ]
    if server['host_rx_bytes'] is not None and server['host_tx_bytes'] is not None:
        moved = f"{human_bytes(server['host_rx_bytes'])} in, {human_bytes(server['host_tx_bytes'])} out"
        lines.append(f"    this host's network during the build, every program's: {moved}")
    return lines


def recc_cache_worth_finding(report: dict) -> list[dict]:
    """The lookups that hit and failed, recc's wait on its cache, and the CPU saved; an unpriced element is named, never 0."""
    from .findings import SEVERITY_INFO, SEVERITY_MEDIUM, _finding, _step

    asked = {e: b for e, b in (report.get('recc') or {}).items() if (b.get('network') or {}).get('lookups')}
    server = report.get('recc_server') or {}
    stall_ms = server.get('stall_ms') or 0
    if not asked and not stall_ms:
        return []
    order = sorted(asked, key=lambda e: (-asked[e]['network']['lookup_failed'], -asked[e]['network']['lookups'], e))
    lookups, failed = (sum(b['network'][key] for b in asked.values()) for key in ('lookups', 'lookup_failed'))
    hits = sum(b['metrics']['hits'] for b in asked.values())
    title, saved, unpriced = _worth_words(asked, lookups, hits)
    step = "Compare two captures, with the cache and without, for the wall time: this is CPU alone."
    if unpriced:
        step = "Price the hits: give `bga capture report --recc-price-from` the report of a build that compiled them."
    if failed:
        known = server and not server['elsewhere']  # else the build asked a server this capture did not read
        where = f" at {' and '.join(server['addresses'])}" if known else ""
        title = f"{failed:,} of {plural(lookups, 'recc cache lookup')} failed, neither hit nor miss: no cache answered{where}"
        step = "Check the cache server and the one behind it: `bga doctor` connects to each one BuildStream names."
        if not known:
            step = "This capture knows no server the build asked: read buildbox-casd's own errors in BuildStream's log directory."
    if stall_ms:
        waited = f"{plural(server['stalled_compiles'], 'compile')} waited {qty.duration(1000 * stall_ms)}"
        title = f"Nothing compiled while {waited} for the cache at {' and '.join(server['addresses'])}"
        step = (
            f"Put a health check between this machine and the shared server: {needs.DOCS}guides/shared-recc-cache.md."
        )
    detail = [_worth_line(element, asked[element]) for element in order[:_ELEMENTS_SHOWN]]
    if len(order) > _ELEMENTS_SHOWN:
        detail.append(f"    and {plural(len(order) - _ELEMENTS_SHOWN, 'more element')}")
    evidence = {'lookups': lookups, 'hits': hits, 'lookup_failed': failed, 'saved_cpu_us': saved, 'unpriced': unpriced}
    return [
        _finding(
            'recc-cache-worth',
            SEVERITY_MEDIUM if failed or stall_ms else SEVERITY_INFO,
            title,
            detail=detail + _server_lines(server),
            elements=order,
            evidence={**evidence, 'shared_hits': server.get('shared_hits'), 'stall_ms': stall_ms},
            step=_step(step),
        )
    ]
