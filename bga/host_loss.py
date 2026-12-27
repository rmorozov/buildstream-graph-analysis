"""UX-3744: the cores a host lost while it built - withheld by its hypervisor, or idle on a disk - and when that is worth saying."""

#: UX-3744: the least share of the core time asked for, and the least cores on average, that a loss is stated at.
LOSS_SHARE_FLOOR = 0.05
LOSS_CORES_FLOOR = 0.05
#: Below it an idle core that owes an answer owes it to something other than a disk (io_uring on a pipe reads as iowait).
DISK_ACTIVE_SHARE = 0.1
#: The share of the disks' traffic from which swapping is the thing to stop first. A page is at least this long.
SWAP_SHARE_FLOOR = 0.1
PAGE_BYTES = 4096


def swapped_bytes(samples: list) -> "int | None":
    """What went to and came from swap over the series; its counters run from the host's boot."""
    seen = [s["pswpin"] + s["pswpout"] for s in samples if s.get("pswpin") is not None and s.get("pswpout") is not None]
    return PAGE_BYTES * max(0, seen[-1] - seen[0]) if len(seen) > 1 else None


def swaps(envelope: dict) -> bool:
    """Whether swapping is a large part of what the disks did; more than they moved went to memory (zram)."""
    moved = (envelope.get("disk_read_bytes") or 0) + (envelope.get("disk_write_bytes") or 0)
    return max(1, SWAP_SHARE_FLOOR * moved) <= (envelope.get("swapped_bytes") or 0) <= moved


def losses(samples: list, windows: list) -> dict:
    """UX-3744: the cores the hypervisor kept, the cores idle on a disk, and what the disks moved; null where not measured.

    Shares are of the core time the host's work asked for: busy, which holds the stolen time, and idle on a disk.
    """
    from .store_aggregate import percentile  # it reaches this module through `provenance`

    def over(rows, cores):
        spent = sum(row["duration_us"] for row in rows)
        lost = sum(cores(row) * row["duration_us"] for row in rows)
        asked = sum((row["busy_cores"] + (row["iowait_cores"] or 0)) * row["duration_us"] for row in rows)
        if not spent:
            return None, None
        return round(lost / spent, 3), round(lost / asked, 3) if asked else 0.0

    def on_disk(row):
        return row["iowait_cores"] if row["disk_busy_share"] >= DISK_ACTIVE_SHARE else 0

    stolen, stolen_share = over([w for w in windows if w["stolen_cores"] is not None], lambda row: row["stolen_cores"])
    seen = [w for w in windows if w["iowait_cores"] is not None and w["disk_busy_share"] is not None]
    waited, waited_share = over(seen, on_disk)
    moved = next((s for s in reversed(samples) if "disk_write_bytes" in s and "disk_read_bytes" in s), {})
    return {
        "stolen_cores": stolen,
        "stolen_share": stolen_share,
        "disk_wait_cores": waited,
        "disk_wait_share": waited_share,
        "disk_busy_share_p95": percentile([w["disk_busy_share"] for w in seen], 95) if seen else None,
        "disk_read_bytes": moved.get("disk_read_bytes"),
        "disk_write_bytes": moved.get("disk_write_bytes"),
        "swapped_bytes": swapped_bytes(samples),
    }


def matters(envelope: dict, loss: str) -> bool:
    """Whether `stolen` or `disk_wait` is large enough to state."""
    return (envelope.get(f"{loss}_share") or 0) >= LOSS_SHARE_FLOOR and (
        envelope.get(f"{loss}_cores") or 0
    ) >= LOSS_CORES_FLOOR


def said(envelope: dict) -> str:
    text = ""
    if matters(envelope, "stolen"):
        text += f" The hypervisor withheld {100 * envelope['stolen_share']:.1f}% of the CPU time asked for, counted as busy."
    if matters(envelope, "disk_wait"):
        text += f" At least {100 * envelope['disk_wait_share']:.1f}% of the core time asked for was idle on a disk."
    return text
