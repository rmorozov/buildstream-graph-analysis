"""The interrupt lands between two polls of a full pipe (argv 1: outside) or in the poll (inside)."""

import os, signal, sys, time, types

sys.path.insert(0, os.getcwd())
from tools import stdio_sink

r, w = os.pipe()
os.set_blocking(w, False)
try:
    while True:
        os.write(w, b"z" * 512)
except BlockingIOError:
    pass
os.set_blocking(w, True)
q = stdio_sink.Quiet(w)
if sys.argv[1] == "outside":

    def clock():
        signal.raise_signal(signal.SIGINT)
        return time.monotonic()

    stdio_sink.time = types.SimpleNamespace(monotonic=clock, sleep=time.sleep)
else:
    signal.signal(signal.SIGALRM, signal.default_int_handler)
    signal.setitimer(signal.ITIMER_REAL, 0.1)
try:
    q.write(b"r" * 9000)
except KeyboardInterrupt:
    print(sys.argv[1], "cut =", q.cut, "interrupted =", q.interrupted, "muted =", q._muted())
