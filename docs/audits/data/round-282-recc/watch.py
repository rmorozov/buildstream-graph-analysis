"""watch.py OUT: 20 Hz samples of /proc, host-wide: running compilers, those casd is running, and recc processes."""

import os
import sys
import time


def ancestors(table, pid):
    while pid in table:
        name, pid = table[pid]
        yield name


out = open(sys.argv[1], "w")
while True:
    table = {}
    for pid in filter(str.isdigit, os.listdir("/proc")):
        try:
            stat = open(f"/proc/{pid}/stat").read()
        except OSError:
            continue
        table[int(pid)] = stat[stat.index("(") + 1 : stat.rindex(")")], int(stat[stat.rindex(")") + 2 :].split()[1])

    compilers = [set(ancestors(table, pid)) for pid, (name, _) in table.items() if name.startswith("cc1")]
    in_casd = sum(any("casd" in name for name in names) and "make" not in names for names in compilers)
    print(len(compilers), in_casd, sum("recc" in name for name, _ in table.values()), file=out, flush=True)
    time.sleep(0.05)
