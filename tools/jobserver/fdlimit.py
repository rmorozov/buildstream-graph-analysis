"""The proxy FIFOs hold one fd per element, open for the whole build; a lender holds one per waiting compile."""

import os
import re
import resource
from pathlib import Path
from typing import Optional

#: Headroom for the vault, ledgers, logs and threads the controller also opens.
SPARE_FDS = 128
#: The relay whose `#define SUBPOOL_FD` the doctor reads (UX-1942).
TOKEN_C = Path(__file__).resolve().parent / "client" / "token.c"


def subpool_fd(path: Optional[Path] = None) -> tuple:
    """(the fd a relay's `fifo:` sub-pool takes, None), or (None, why) when token.c names no decimal one."""
    path = Path(path or TOKEN_C)
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as error:
        return None, f"{path} unread: {error.strerror}"
    found = re.search(r"^#define SUBPOOL_FD[ \t]+(\S+)", text, re.M)
    if found is None:
        return None, f"{path} has no `#define SUBPOOL_FD`"
    if not found.group(1).isdigit():
        return None, f"{path}'s SUBPOOL_FD is `{found.group(1)}`, not a number"
    return int(found.group(1)), None


def open_fd_count(limit: int = 65536) -> int:
    """Descriptors this process holds now, counting the one the listing uses."""
    for directory in ("/proc/self/fd", "/dev/fd"):
        try:
            return len(os.listdir(directory))
        except OSError:
            continue
    count = 0
    for fd in range(limit):  # no fd directory: probe each slot
        try:
            os.fstat(fd)
        except OSError:
            continue
        count += 1
    return count


def fit_proxies_under_fd_limit(elements: int) -> None:
    """Raise the soft `RLIMIT_NOFILE` just far enough for the descriptors
    already open plus one proxy per element (never past the hard
    limit) and raise `ValueError` naming both numbers when even that cannot
    fit - before any FIFO exists."""
    need = elements + SPARE_FDS + open_fd_count()
    soft, hard = resource.getrlimit(resource.RLIMIT_NOFILE)
    if soft == resource.RLIM_INFINITY or soft >= need:
        return
    try:
        resource.setrlimit(resource.RLIMIT_NOFILE, (need, hard))
    except (ValueError, OSError) as error:
        raise ValueError(
            f"{elements} elements need {need} open files for their jobserver proxies "
            f"but the open-file limit is {soft} (hard {hard}) and cannot be raised: {error}; "
            "raise it with `ulimit -n` or capture fewer elements"
        ) from error


def room_for(connections: int) -> int:
    """UX-3182: how many of `connections` descriptors fit, the soft limit raised just far enough for them all."""
    used = SPARE_FDS + open_fd_count()
    soft, hard = resource.getrlimit(resource.RLIMIT_NOFILE)
    want = used + connections
    if soft != resource.RLIM_INFINITY and soft < want:
        soft = want if hard == resource.RLIM_INFINITY else min(want, hard)
        try:
            resource.setrlimit(resource.RLIMIT_NOFILE, (soft, hard))
        except (ValueError, OSError):
            soft = resource.getrlimit(resource.RLIMIT_NOFILE)[0]
    return connections if soft == resource.RLIM_INFINITY else max(0, min(connections, soft - used))
