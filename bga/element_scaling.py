"""UX-1572/UX-1576: what 8, 16 and 32 logical cores would buy an element that keeps its host busy.

`serial + (CPU - serial CPU) / N`, a lower bound: ninja's own chain is not modelled and the
serial CPU is taken at the sampling line (an upper bound on it), so the bound only falls.
"""

from typing import Optional

from . import hostinfo
from . import shown as qty
from .units import GIB, MIB

PROJECTED_CORES = (8, 16, 32)
# An element is host-bound at this share of the host's logical cores or more.
HOST_BOUND_SHARE = 0.9
# The element is the build when it is longer than this share of Plane 1's wall.
LONG_WALL_SHARE = 0.5
# 0.9 x 13 is 11.700000000000001, above a measured 11.7: the line is met within this.
_FLOAT_SLACK = 1e-9


def projected_wall_us(cpu_us, serial_wall_us, serial_cores, cores) -> float:
    """The element's wall on `cores` logical cores: its serial stretch, then the rest of its CPU spread over them."""
    return serial_wall_us + max(cpu_us - serial_wall_us * serial_cores, 0) / cores


def project(
    row: dict,
    plane1_wall_us,
    host_logical,
    host_physical=None,
    host_memory_bytes=None,
) -> Optional[dict]:
    """One `_plane2_view` row's projection, or None where the element is not over half the Plane 1 wall.

    `host_bound` False or an unknown serial stretch carries no projection; `memory` at the current jobs stands alone.
    """
    wall_us, cpu_us, busy = row.get('wall_span_us'), row.get('cpu_us'), row.get('cores_busy')
    if not (plane1_wall_us and wall_us and cpu_us and busy is not None and host_logical):
        return None
    if wall_us <= plane1_wall_us * LONG_WALL_SHARE:
        return None
    out = {
        'host_bound': busy >= host_logical * HOST_BOUND_SHARE - _FLOAT_SLACK,
        'wall_us': wall_us,
        'cpu_us': cpu_us,
        'cores_busy': busy,
        'host_cores': host_logical,
        'host_physical_cores': host_physical,
        'projections': [],
    }
    stretch = row.get('serial_stretch') or {}
    if out['host_bound'] and stretch.get('known') and stretch.get('cores_line'):
        serial_us, line = stretch['wall_us'], stretch['cores_line']
        out |= {'serial_wall_us': serial_us, 'serial_cores': line, 'serial_cpu_us': round(serial_us * line)}
        out['projections'] = [
            {'cores': n, 'wall_us': round(projected_wall_us(cpu_us, serial_us, line, n))}
            for n in PROJECTED_CORES
            if n > host_logical
        ]
        out['smt'] = bool(host_physical and host_physical < host_logical)
    out['memory'] = _memory(row, out['projections'], host_memory_bytes)
    return out


def _memory(row: dict, projections: list, host_memory_bytes) -> Optional[dict]:
    """Jobs x the element's largest process: one process per job, so no bound (UX-1576)."""
    jobs = row.get('resolved_jobs') or row.get('requested_jobs')
    peak = row.get('peak_rss_bytes')
    if not jobs or not peak:
        return None
    return {
        'peak_rss_bytes': peak,
        'host_memory_bytes': host_memory_bytes,
        'at': [{'jobs': n, 'bytes': n * peak} for n in [jobs, *(p['cores'] for p in projections)]],
    }


def memory_sentence(memory: Optional[dict]) -> Optional[str]:
    """One process per job at the element's largest peak, against host memory; the line says it is no bound."""
    if not memory:
        return None
    host = memory.get('host_memory_bytes')
    first, *rest = memory['at']
    jobs, size = first['jobs'], first['bytes'] / GIB
    text = f"if each of {jobs} jobs held one process at its largest peak ({memory['peak_rss_bytes'] / MIB:.0f} MiB): "
    text += f"{size:.1f} GiB of {host / GIB:.1f} GiB host memory at -j{jobs}" if host else f"{size:.1f} GiB at -j{jobs}"
    text += "" if host else " (the capture recorded no host memory)"
    if rest:
        text += "; " + ", ".join(f"-j{r['jobs']} {r['bytes'] / GIB:.1f} GiB" for r in rest)
    return text + " — not a bound: a job can run several processes at once"


def _walls(projections: list) -> str:
    return ", ".join(f"{qty.duration(p['wall_us'])} on {p['cores']}" for p in projections)


def scaling_sentence(p: dict, starved: Optional[dict] = None, waited_us: Optional[int] = None) -> Optional[str]:
    """The correlate row: the figures behind the projection, its label, and the SMT caveat where it applies.

    `starved`, the measured starved reading: other work held the cores, so what more would buy is unknown (UX-1571).
    `waited_us`: the hook's measured wait for a core, which says the same without a sample (UX-2570).
    """
    host = hostinfo.core_denominators(p['host_cores'], p['host_physical_cores'])
    if not p['host_bound']:
        head = f"not host-bound at {p['cores_busy']:.2f} of {p['host_cores']} logical cores busy"
        if starved:
            return (
                f"{head}, but contended: other work held the cores it lacked for {qty.duration(starved['wall_us'])} "
                f"of its {qty.duration(starved['span_us'])} — what more cores would buy is unknown"
            )
        if waited_us:
            waited = qty.duration(waited_us)
            return f"{head}, but its processes waited {waited} for a free core — what more cores would buy is unknown"
        return f"{head} — more cores would not shorten it much"
    if 'serial_wall_us' not in p:
        return None  # host-bound, serial stretch unknown: nothing to project from
    if not p['projections']:
        return f"keeps {p['cores_busy']:.2f} of {host} cores busy, already past the largest host projected"
    text = (
        f"keeps {p['cores_busy']:.2f} of {host} cores busy: {qty.duration(p['cpu_us'])} CPU, "
        f"{qty.duration(p['serial_wall_us'])} of it serial (at {p['serial_cores']:g} cores); on more logical cores "
        f"no less than {_walls(p['projections'])} (from {qty.duration(p['wall_us'])} here) — a lower bound: "
        "ninja's own critical path is not modelled"
    )
    if p['smt']:
        text += (
            f"; logical cores here are hardware threads ({p['host_physical_cores']} physical), and the figures "
            "assume the host keeps that ratio"
        )
    return text
