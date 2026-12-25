"""UX-3182, the breaker's fourth pass: compiles here that hold every token for a minute or two while farm loans wait.

    [TREE=DIR] python3 docs/audits/data/round-297-recc/farm/hold.py MINUTES FARM_SHARE [scarce]

A virtual clock over the real `Lender` with no thread of its own: three makes with an endless queue, 3 tokens and a make's own slot
each, 4 cores that slow what shares them. A compile here takes 30 to 120 s of a core, one on the farm 2 to 10 s.
"""

import os
import random
import select
import shutil
import socket
import sys
import tempfile
import types

sys.path.insert(0, os.environ.get("TREE") or os.path.abspath(__file__).rsplit("/docs/", 1)[0])
from tools.jobserver import lender

STEP, CORES, POOL = 0.05, 4, 3
minutes, share, scarce = float(sys.argv[1]), float(sys.argv[2]), "scarce" in sys.argv
rng, scratch = random.Random(1), tempfile.mkdtemp(prefix="ux3182-")
os.mkfifo(scratch + "/v")
vault = os.open(scratch + "/v", os.O_RDWR | os.O_NONBLOCK)
os.write(vault, b"+" * POOL)
one = lender.Lender((vault, vault), 24, 4, scratch, scratch + "/ledger")
one.thread, one.room = types.SimpleNamespace(is_alive=lambda: True), 500
poller = types.SimpleNamespace(register=lambda *_: None, unregister=lambda *_: None)
own, jobs, now = [True] * 3, [], 0.0  # a make's own slot is free; [make, had a token, socket or None, state, end]


def serve():
    while ready := [fd for fd, conn in one._conns.items() if select.select([conn], [], [], 0)[0]]:
        for fd in ready:
            one._hear(fd, poller)
        one._grant()
        one._pay()
    one._pay()


def start(make, token, farm):
    ends, conn = now + (rng.uniform(2, 10) if farm else rng.uniform(30, 120)), None
    if farm:
        conn, bga = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
        conn.setblocking(False)
        bga.setblocking(False)
        one._conns[bga.fileno()] = bga
        conn.send(b"Lx\t1")
    jobs.append([make, token, conn, "farm" if farm else "here", ends])


def step(more):
    global now
    here = sum(job[3] == "here" for job in jobs)
    for job in list(jobs):
        make, token, conn, state, ends = job
        if state == "here":
            job[4] = ends = ends + STEP * (1 - min(1, CORES / here))
        done = state == "here" and now >= ends
        if state == "farm" and now >= ends:
            conn.send(b"R")
            job[3] = "waits"
        elif state == "waits" and select.select([conn], [], [], 0)[0]:
            done = conn.recv(1) == b"r"  # `a`, it was heard, comes first
            if done:
                conn.close()
        if done:
            jobs.remove(job)
            if token:
                os.write(vault, b"+")
            else:
                own[make] = True
    serve()
    moved = more
    while moved:
        moved = False
        for make in range(3):
            token = not own[make] and lender._read_tokens(vault, 1)
            if own[make] or token:
                own[make], moved = False, True
                start(make, bool(token), now > 0 and rng.random() < share)
        serve()
    now += STEP
    if round(now / STEP) % 5 == 0:
        one.tick(float(min(CORES, sum(job[3] == "here" for job in jobs))), (CORES, POOL), lambda: scarce)
        serve()
    return sum(job[3] == "here" for job in jobs)


peak, extra = 0, []
while now < minutes * 60:
    peak = max(peak, step(True))
    if round(now / STEP) % 1200 == 0:
        extra.append(one.extra)
ended = now
while (one.extra or one._out) and now - ended < 7200:
    step(False)
every = max(1, len(extra) // 10)
print(
    f"{sys.argv[1:]} most compiles here {peak}; extra by the minute {extra[::every]}; none {now - ended:.0f} s after the last start"
)
shutil.rmtree(scratch)
