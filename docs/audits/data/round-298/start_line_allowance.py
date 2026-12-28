"""UX-3426: random schedules printed on BuildStream's 1 s tick, and what each start allowance names.

python3 docs/audits/data/round-298/start_line_allowance.py .
"""

import math
import random
import sys

sys.path.insert(0, sys.argv[1])
import tools.bst_native_build_tracer as t


def run(allow, seed, shared, hand):
    r = random.Random(seed)
    inv = []
    spans = []
    dig = {}
    truth = {}
    dur = {}
    phase = r.random()
    tick = lambda x: math.ceil(x - phase) + phase + r.uniform(0, hand)
    now = [0.0] * 4
    for n in range(12):
        s = min(range(4), key=now.__getitem__)
        a = now[s] + r.uniform(0, 0.3)
        run_at = a + r.uniform(0.05, 0.5)
        d = r.choice([0.3, 1, 3, 8]) * r.uniform(0.8, 1.2)
        now[s] = run_at + d + 0.1
        e = f"e{n}"
        g = f"d{r.randrange(4) if shared else n}"
        spans.append({"element": e, "start": tick(a), "end": tick(now[s])})
        dig.setdefault(g, []).append(e)
        inv.append({"invocation_id": str(n), "started_at": run_at, "commands_digest": g})
        dur[str(n)] = d
        truth[str(n)] = e
    t.START_LINE_TOLERANCE_S = allow
    got = t.correlate_invocations(inv, spans, durations=dur, command_digests=dig, settled=set(truth.values()))[
        "resolved"
    ]
    return sum(got.get(k) == v for k, v in truth.items()), sum(got[k] != truth[k] for k in got)


for shared in (0, 1):
    for hand in (0.2, 0.46):
        for allow in (1.0, 1.5, 2.0, 3.0):
            x = [run(allow, s, shared, hand) for s in range(1500)]
            print(
                "shared" if shared else "unique",
                "reader lag <=",
                hand,
                "allow",
                allow,
                "right",
                sum(a for a, _ in x),
                "wrong",
                sum(b for _, b in x),
                "of",
                12 * 1500,
            )
