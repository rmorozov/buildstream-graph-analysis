"""`UX-2695`: a size-against-size clause a busy runner cannot red.

Both sizes are timed on this thread's own CPU, interleaved, for all `rounds`, and the ratio is of the two
minima. Noise only ever adds, so the minima settle on the code's own ratio. Stopping at the first round under the
bound would pass code just past it: a true 10 against a bound of 8 passed 6 of 25 beside load, and 0 of 25 whole.
"""

import time


def cpu(run):
    start = time.thread_time()
    run()
    return time.thread_time() - start


def ratio(small, large, rounds=12):
    """`(ratio, small_s, large_s)`; `small` and `large` each return one reading in seconds."""
    best = [float("inf"), float("inf")]
    for _ in range(rounds):
        best = [min(best[0], small()), min(best[1], large())]
    return best[1] / best[0], *best
