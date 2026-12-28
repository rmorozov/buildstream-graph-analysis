#!/usr/bin/env python3
"""UX-4183: one byte written to a FIFO and read back, over and over, beside one writer that syncs a disk.

    python3 a_token_waits_for_the_disk.py DIR DISK SECONDS   # the FIFO in DIR, the writer in DISK

A FIFO's write sets its mtime and its read its atime, so on ext4 either may wait for the journal; on a tmpfs neither does.
"""

import os
import subprocess
import sys
import tempfile
import time

where, disk_dir, seconds = sys.argv[1], sys.argv[2], float(sys.argv[3])
load = """
import ctypes, os
fd = os.open("load", os.O_CREAT | os.O_WRONLY)
while True:
    os.pwrite(fd, bytes(1 << 16), 0)
    ctypes.CDLL(None).syncfs(fd)
"""
with tempfile.TemporaryDirectory(dir=where) as fifos, tempfile.TemporaryDirectory(dir=disk_dir) as disk:
    path = os.path.join(fifos, "pool")
    os.mkfifo(path)
    fd = os.open(path, os.O_RDWR)
    writer = subprocess.Popen([sys.executable, "-c", load], cwd=disk)
    took = {"write": [], "read": []}
    try:
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            for name, call in (("write", lambda: os.write(fd, b"+")), ("read", lambda: os.read(fd, 1))):
                at = time.monotonic()
                call()
                took[name].append(time.monotonic() - at)
            time.sleep(0.001)
    finally:
        writer.kill()
        writer.wait()
for name, each in took.items():
    slow = sum(t > 0.010 for t in each)
    print(f"{where} {name}: {slow} of {len(each)} over 10 ms, the longest {max(each) * 1000:.1f} ms")
