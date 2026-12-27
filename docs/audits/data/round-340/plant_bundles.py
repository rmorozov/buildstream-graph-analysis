"""UX-4001: plant_bundles.py STORE OUT - the store's last 300 captures as bundles, from the tree to be read.

OUT/lean holds them without Plane 2, OUT/whole40 the last 40 with a 29 MB raw log and a 6 MB report.
"""

import os
import random
import shutil
import sys

sys.path.insert(0, os.getcwd())
from bga import bundle  # noqa: E402

runs, out = os.path.join(sys.argv[1], ".bga", "runs"), sys.argv[2]
stamps = sorted(os.listdir(runs))[-300:]
raw, report = os.path.join(out, "raw"), os.path.join(out, "report")
os.makedirs(out)
with open(raw, "wb") as handle:
    handle.write(random.Random(1).randbytes(29_000_000))
with open(report, "w") as handle:
    handle.write('{"x":"' + "ab cd " * 1_000_000 + '"}')
for stamp in stamps:
    copy = os.path.join(out, "copies", stamp)
    shutil.copytree(os.path.join(runs, stamp), copy)
    os.makedirs(os.path.join(out, "lean", stamp))
    bundle.export(copy, os.path.join(out, "lean", stamp, f"{stamp}.bga-bundle.tar.gz"))
    if stamp in stamps[-40:]:
        os.link(raw, os.path.join(copy, "plane2.log.gz"))
        os.link(report, os.path.join(copy, "plane2.json"))
        os.makedirs(os.path.join(out, "whole40", stamp))
        bundle.export(copy, os.path.join(out, "whole40", stamp, f"{stamp}.bga-bundle.tar.gz"))
