"""The proxy FIFOs hold one fd per element per set, open for the whole build."""

import os
import resource

#: Headroom for the vault, ledgers, logs and threads the controller also opens.
SPARE_FDS = 128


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


def fit_proxies_under_fd_limit(elements: int, sets: int = 1) -> None:
    """Raise the soft `RLIMIT_NOFILE` just far enough for the descriptors
    already open plus `sets` proxy sets of `elements` fds (never past the hard
    limit) and raise `ValueError` naming both numbers when even that cannot
    fit - before any FIFO exists."""
    need = elements * sets + SPARE_FDS + open_fd_count()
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
