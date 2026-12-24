"""UX-3272: what recc's cache cost an element on the network, and the CPU it saved.

`network` publishes the lookups, those that failed and the milliseconds recc waited; `None` where a sidecar older than
UX-3272 did not read them, or a line of the file did not parse. `priced` is the CPU of the compiles the hits stood for, less what recc and its `-M` runs
spent. An element with no compile of its own is priced from an earlier report the reader names, else unpriced: never 0.
UX-3273: `server_reading` is the run's, from the file `tools/cache_watch.py` left: how many hits this machine did not hold.
"""

import argparse
import json
import os
from typing import Optional

from .recc_statsd import NETWORK


def network(metrics: Optional[dict]) -> Optional[dict]:
    if metrics is None or metrics.get("unparsed_lines") or any(metrics.get(key) is None for key in NETWORK):
        return None
    failed = metrics["lookups"] - metrics["hits"] - metrics["misses"]
    return {**{key: metrics[key] for key in NETWORK}, "lookup_failed": max(0, failed)}


def priced(block: dict, compile_cpu_us: int, compiles: int, by: str) -> dict:
    """`block`'s hits at `compile_cpu_us / compiles` each; unpriced with no hit counted or no compile to price from."""
    hits = (block.get("metrics") or {}).get("hits")
    if hits is None or (hits and not compiles):
        return {"avoided_cpu_us": None, "saved_cpu_us": None, "priced_by": None}
    avoided = hits and hits * compile_cpu_us // compiles
    return {
        "avoided_cpu_us": avoided,
        "saved_cpu_us": avoided - block["recc_cpu_us"] - block["deps_cpu_us"],
        "priced_by": by,
    }


def earlier_blocks(path: str) -> dict:
    """The `recc` blocks of the Plane 2 report at `path`; an argparse `type`, so a wrong file is a usage error."""
    try:
        with open(path, encoding="utf-8") as handle:
            blocks = json.load(handle).get("recc")
    except (OSError, ValueError, AttributeError, RecursionError) as error:
        raise argparse.ArgumentTypeError(f"{path} is no Plane 2 report: {error}") from error
    if not isinstance(blocks, dict):
        raise argparse.ArgumentTypeError(f"{path} has no `recc` block: recc ran nowhere in that build")
    priced_by = ("compile_cpu_us", "compile_runs")
    if not all(
        isinstance(block, dict) and all(_count(block.get(key)) for key in priced_by) for block in blocks.values()
    ):
        raise argparse.ArgumentTypeError(f"{path} has a `recc` block with no count of its compiles")
    return blocks


def price_from(report: dict, earlier: Optional[dict]) -> None:
    """The unpriced elements of `report` that hit, priced from the compiles an earlier build ran."""
    for name, block in (report.get("recc") or {}).items():
        was = (earlier or {}).get(name)
        if (
            was
            and isinstance(block, dict)
            and (block.get("metrics") or {}).get("hits")
            and block.get("avoided_cpu_us") is None
        ):
            block.update(
                priced(block, was["compile_cpu_us"], was["compile_runs"] * bool(was["compile_cpu_us"]), "earlier")
            )


_COUNTED = ("other_builds", "stall_ms", "stalled_compiles")
_MAYBE = ("new_results", "gone_results", "host_rx_bytes", "host_tx_bytes")
SERVER_FILE = "server.json"  # in the capture's own directory, which no sandbox is given


def server_rows(metrics_dir: str) -> list:
    """The sidecar's one row of the run's server, or none: no server is configured, or its watch did not end."""
    try:
        with open(os.path.join(metrics_dir, SERVER_FILE), encoding="utf-8") as handle:
            return [{"server": json.load(handle)}]
    except (OSError, ValueError):
        return []


def _count(value) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and 0 <= value < 1 << 63


def is_server_row(row) -> bool:
    """A row `tools/cache_watch.py` could have written, and nothing beside it."""
    server = row.get("server") if isinstance(row, dict) and len(row) == 1 else None
    if not isinstance(server, dict) or set(server) != {"addresses", "elsewhere", *_COUNTED, *_MAYBE}:
        return False
    named = isinstance(server["addresses"], list) and all(isinstance(at, str) for at in server["addresses"])
    counted = all(_count(server[key]) for key in _COUNTED)
    return named and counted and all(server[key] is None or _count(server[key]) for key in _MAYBE)


def _unread(server: dict, files: list, blocks: dict) -> Optional[str]:
    if server["elsewhere"]:
        return "the build used another cache, or another configuration, than the one read here"
    if server["new_results"] is None:
        return "the results in BuildStream's cache could not be listed"
    if server["other_builds"]:
        return "another build used this BuildStream cache at the same time"
    if server["gone_results"]:
        return f"{server['gone_results']} results left BuildStream's cache during the build"
    counted = all(_count(file.get(key)) for file in files for key in ("hits", "uploads", "execute_remote"))
    if not counted or any(block["network"] is None for block in blocks.values()):
        return "recc's metrics are not whole: capture with --recc-metrics redirect, and set RECC_ENABLE_METRICS"
    return None


def server_reading(server: Optional[dict], files: list, blocks: dict) -> Optional[dict]:
    """`server` with `shared_hits`, the new results recc did not make here, or with `unread`, why that is not known.

    It takes recc for the only writer of action results; the finding says so. Two reccs that compiled one action at once
    uploaded it twice under one name, so with several uploads the figure is `at_least`, unless it is every hit."""
    if server is None:
        return None
    unread, shared, at_least = _unread(server, files, blocks), None, False
    if unread is None:
        hits = sum(file["hits"] for file in files)
        stored = sum(file["uploads"] + file["execute_remote"] for file in files)
        shared = server["new_results"] - stored
        at_least = stored > 1 and shared < hits
        if not 0 <= shared <= hits:
            unread = f"{server['new_results']} new results do not fit recc's {hits} hits and what it uploaded"
            shared, at_least = None, False
    return {**server, "shared_hits": shared, "at_least": at_least, "unread": unread}
