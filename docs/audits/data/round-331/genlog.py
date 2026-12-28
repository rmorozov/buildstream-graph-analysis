"""Write a raw log of N processes in the hook's round-331 format from a real head. argv: run-dir head out N [1 --distinct|--each]"""
import datetime
import gzip
import hashlib
import heapq
import json
import os
import random
import re
import sys

snap, template, out_path, total = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4])
spine = len(sys.argv) > 5 and sys.argv[5] == "1"
each = "--each" in sys.argv[6:]  # one build-root path token per replay of the template
distinct = each or "--distinct" in sys.argv[6:]  # one build-root path token per element
rnd = random.Random(7)

# template records: (kind, ts or None, text) - text may span lines
recs = []
with open(template, encoding="utf-8", errors="replace") as f:
    for line in f:
        head = line[:6]
        if head.startswith(("START ", "END ", "OPENS ")):
            recs.append([line])
        elif recs:
            recs[-1].append(line)
recs = recs[: len(recs) - 50]  # drop the cut tail
starts = [i for i, r in enumerate(recs) if r[0].startswith("START ")]
TS = re.compile(r" ts=([0-9.]+)")
tts = []
for r in recs:
    m = TS.search(r[0])
    tts.append(float(m.group(1)) if m else None)
nproc_template = len(starts)

# elements and their windows from the synthetic log
spans = {}
with gzip.open(f"{snap}/plane2.log.gz", "rt") as f:
    for line in f:
        el = line.split(" element=", 1)[1].split(" ", 1)[0]
        ts = float(line.split(" ts=", 1)[1].split(" ", 1)[0])
        lo, hi = spans.get(el, (ts, ts))
        spans[el] = (min(lo, ts), max(hi, ts))
elements = sorted(spans)
# heavy tail: lognormal weights normalised to `total`
w = [rnd.lognormvariate(0, 1.3) for _ in elements]
scale = total / sum(w)
counts = [max(3, int(x * scale)) for x in w]
print(f"{len(elements)} elements, {sum(counts)} processes, max {max(counts)}", file=sys.stderr)

PID = re.compile(r"\b(pid|ppid)=(\d+)")


def stream(idx, el, n):
    lo, hi = spans[el]
    hi = max(hi, lo + 30.0)
    inv = f"inv{idx}"
    emitted = 0
    pid_base = 0
    seg = 0
    while emitted < n:
        k = rnd.randrange(len(starts))
        i = starts[k]
        take = min(n - emitted, nproc_template - k)
        j = starts[k + take] if k + take < len(starts) else len(recs)
        t0 = tts[i]
        t_end = max(t for t in tts[i:j] if t is not None) or t0 + 1
        span = max(t_end - t0, 1e-3)
        seg_lo = lo + (hi - lo) * emitted / n
        seg_hi = lo + (hi - lo) * (emitted + take) / n
        factor = (seg_hi - seg_lo) / span
        pid_off = pid_base
        pid_base += 200000
        last = seg_lo
        for r in range(i, j):
            text = "".join(recs[r])
            t = tts[r]
            nt = seg_lo + (t - t0) * factor if t is not None else last
            last = nt
            text = re.sub(r" element=\S+", f" element={el}", text, count=1)
            text = re.sub(r" inv=\S+", f" inv={inv}", text, count=1)
            if distinct:
                text = text.replace("/buildstream-build/", f"/buildstream-build/{el}/" + (f"r{seg}/" if each else ""))
            text = PID.sub(lambda m, off=pid_off: f"{m.group(1)}={int(m.group(2)) + off}", text, count=2)
            if each and text.startswith(("START ", "END ")):
                pid = int(PID.search(text).group(2))
                if pid * 2654435761 % 100 < 30:
                    text = text.rstrip("\n") + f" src/u{idx}/file{pid}.c\n"
            if t is not None:
                text = TS.sub(f" ts={nt:.9f}", text, count=1)
            yield (nt, idx, text)
            if spine and text.startswith(("START ", "END ")):
                first, rest = text.split(" cmd=", 1)
                if first.startswith("END "):
                    first = (
                        re.sub(
                            r" (?:cutime|cstime|cmaxrss_kb|nvcsw|nivcsw|run_ns|runq_ns|span_ns|life_runq_ns|start|argv|jsauth|exit)=\S+",
                            "",
                            first,
                        )
                        + " exit=0"
                    )
                first = re.sub(r" (?:argv|jsauth)=\S+", "", first)
                yield (nt, idx, f"{first} src=spine cmd={rest}")
        emitted += take
        seg += 1


streams = [stream(i, el, c) for i, (el, c) in enumerate(zip(elements, counts))]
with open(out_path, "w", encoding="utf-8") as out:
    for _, _, text in heapq.merge(*streams, key=lambda x: (x[0], x[1])):
        out.write(text)


# the sandboxes as the shim logs them, Plane 1 wrapped around them, and each element's build log
def stamp(ts):
    return datetime.datetime.fromtimestamp(ts, datetime.timezone.utc).strftime("%Y-%m-%d %H:%M:%S,%f")[:-3]


plane1, logs = [], out_path + ".logs"
with open(out_path + ".invocations.jsonl", "w", encoding="utf-8") as inv_out:
    for idx, el in enumerate(elements):
        lo, hi = spans[el]
        hi = max(hi, lo + 30.0)
        command = f"make -C {el}"
        inv_out.write(
            json.dumps(
                {
                    "dir_tag": "buildstream-build",
                    "invocation_id": f"inv{idx}",
                    "spine_traced": spine,
                    "started_at": lo,
                    "commands_digest": hashlib.sha256(command.encode()).hexdigest(),
                }
            )
            + "\n"
        )
        rel = f"proj/{idx:05d}-build.log"
        os.makedirs(os.path.dirname(os.path.join(logs, rel)), exist_ok=True)
        with open(os.path.join(logs, rel), "w", encoding="utf-8") as log:
            log.write(f"[--:--:--] START   {el}: Running commands\n\n    {command}\n\n[00:00:01] SUCCESS {el}: Build\n")
        tag = f"[--:--:--][{idx:08x}][build:{el}]"
        plane1.append((lo - 0.5, f"[wrapper][{stamp(lo - 0.5)}] INFO: {tag} START   {rel}\n"))
        plane1.append((hi + 0.5, f"[wrapper][{stamp(hi + 0.5)}] INFO: {tag} SUCCESS {rel}\n"))
with open(out_path + ".build.log", "w", encoding="utf-8") as wrapped:
    wrapped.writelines(text for _, text in sorted(plane1))
