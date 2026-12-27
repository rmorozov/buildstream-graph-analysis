"""hold.py POINT -- argv : one `bga snapshot`, stopped (SIGSTOP) at POINT; `none` runs through."""

import os
import pathlib
import signal
import sys

sys.path.insert(0, os.environ["TREE"])
point, argv = sys.argv[1], sys.argv[3:]


def stop():
    os.kill(os.getpid(), signal.SIGSTOP)


real = pathlib.Path.write_text


def write_text(self, *a, **k):
    out = real(self, *a, **k)
    if point == "after:" + self.name and self.parent.name == "run":
        stop()
    return out


pathlib.Path.write_text = write_text
from tools import bga_snapshot as b

if point == "before:analyze":
    analyze = b._analyze
    b._analyze = lambda *a, **k: (stop(), analyze(*a, **k))[1]
sys.exit(b.main(argv))
