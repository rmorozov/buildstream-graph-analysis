"""The proxy FIFOs hold one fd per element per set, open for the whole build."""

import resource

#: Headroom for the vault, ledgers, logs and threads the controller also opens.
SPARE_FDS = 128


def fit_proxies_under_fd_limit(elements: int, sets: int = 1) -> None:
    """Raise the soft `RLIMIT_NOFILE` just far enough for `sets` proxy sets
    of `elements` fds (never past the hard limit) and raise `ValueError`
    naming both numbers when even that cannot fit - before any FIFO exists."""
    need = elements * sets + SPARE_FDS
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
