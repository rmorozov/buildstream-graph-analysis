"""`UX-2695`: a size-against-size clause a busy runner cannot red.

Both sizes are timed on this thread's own CPU, interleaved, and the ratio of the running minima is read after
each round until it is under `bound` or `rounds` are spent. Noise only ever adds, so more rounds bring linear
code down to its own ratio, while a quadratic's floor (the size ratio squared) is over the bound on every round.
"""

import time


def cpu(run):
    start = time.thread_time()
    run()
    return time.thread_time() - start


def ratio(small, large, bound, rounds=12, floor=3):
    """`(ratio, small_s, large_s)`; `small` and `large` each return one reading in seconds."""
    best = [float("inf"), float("inf")]
    for turn in range(1, rounds + 1):
        best = [min(best[0], small()), min(best[1], large())]
        if turn >= floor and best[1] < bound * best[0]:
            break
    return best[1] / best[0], *best
