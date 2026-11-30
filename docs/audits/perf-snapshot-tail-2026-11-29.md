# `bga snapshot`'s tail at three times freedesktop-sdk

Ruslan, 2026-11-29: the tail takes 10+ minutes after the build on a
project about three times freedesktop-sdk's size, with both planes, the
hook and the spine on. His project cannot be shared, so this measures a
fixture that keeps the real hook log's shape at that element count.
Measured on `de60350c`, then on the round's tree.

## Fixture

- **Graph.** `bga gen-synthetic $S --store --seed 1 --layers 33
  --width 101`: 3,335 elements, two snapshots.
- **Plane 2.** `genlog2.py` below rescales the first 4,000,000 bytes of
  a real capture's hook log (`native-trace.head.log` in
  `captures/fdsdk-cold-latest`, run 45353008659, opens on, per-sandbox
  dedup on) onto those elements. Processes per element follow a
  lognormal (sigma 1.3), and the streams are interleaved by timestamp.
  The spine adds a `src=spine` copy of every START/END. 1M processes are
  1.89 GB raw.
- **Scale.** The fdsdk libxml2 slice traced 1,082,560 processes for 126
  elements (`native-report.json`, same capture). A project three times
  the SDK is therefore near 10M processes. That is an estimate, not a
  reading.
- **Host.** 4 × Xeon 2.10 GHz, 15 GB, Python 3.13.18. Wall readings on
  this container spread up to ±12% between back-to-back runs, so a claim
  below is a pair of interleaved runs, not one run.

## The tail by phase, `de60350c`, 1M processes

`step.py` runs each phase as `bga snapshot` calls it. `analyze`, `slice`
and `compare` run the real flow, in which the slice reuses the analysis
and compare reuses both published `analyze.json`.

```text
phase                   wall      VmHWM    share
Plane 2 report          91.3 s    803 MB   74%
raw log gzip            20.6 s     38 MB   17%
analyze                 10.7 s    167 MB    9%
compare (reused)         1.4 s
element slice (reused)   0.0 s
store size               0.0 s
total                  124.0 s
```

`Plane 2 report` at 2M processes is 190.2 s / 1,490 MB, 2.08x the 1M
reading for 2x the processes. Linear, so near 10M processes it is about
16 minutes and 7 GB before any `bst` call. That matches the report from
the field.

Not measured here: `run directory` (`bst show`) and the `bst artifact
list-contents` calls of declared-vs-used. Both need BuildStream, and
`tail.json`'s `calls` rows on the owner's project are the reading
(`UX-1433`).

## Where the report goes (cProfile, 1M, 290 s under the profiler)

```text
stream_trace_events + _parse_event_head_fast   76 s   26%
the fold's add() over every record             98 s   34%
merged / _merge_plan (the start-ordered join)  45 s   15%
parse_open_lines (the opens pass)              18 s    6%
report / finish                                14 s    5%
posixpath.basename, 12,329,036 calls           19 s    7%   (UX-1431)
```

No single hot spot remains, and every line above is per record on one
core. The cost that is left is the shape of the work, not one function
in it (`UX-1432`).

## What this round changed

```text
change                                       before                 after
UX-1430 gzip on a thread beside the report   20.6 s in series       0.3-0.9 s left to wait
UX-1431 basename-free binary reads, 248,545  26.9 / 26.9 / 27.0 s   24.0 / 24.0 / 23.0 s
        1M, interleaved                      113.9 / 103.2 s        88.3 / 92.2 s
report + gzip, 248,545 processes             31.9 s                 23.4-23.8 s
UX-1432 pid shards, four cores, 248,545     26.0 s                 15.5 s
        1M                                   88.3-92.2 s            59.6 s (110 s of CPU)
        2M                                   190.2 s                122.1 s
UX-1433 list-contents at 3,335 elements      17 calls               1 call; <= 17 after one bad name, was 201
UX-1434 raw log out of the scratch           2.21 / 1.30 s, untimed 1.39 / 1.27 s in place, phase `raw log copy-out`
```

Reports are byte-identical, by sorted-key sha256: `e541fac6468c9a6e` at
248,545, `0e1cf8b8055fc3cc` at 1M, `0f1963acf2f0ec8b` at 2M. The `.gz` unpacks to the same bytes as the plain log.

## Ranked, what is left

| rank | where | expected at 10M |
|---|---|---|
| 1 | the fold, `Plane2Fold.add` over `merged()`, one core in the parent: 64% of its profile at 248,545 | ~10 min by the 2M line (122 s), was ~16 |
| 2 | a reader during the build, so only the fold is left after it (`UX-1432`'s first shape, unfiled) | the parse's share, at one core during the build |
| - | analyze, 10.7 s at 3,335 elements | scales with elements, not processes |

## Recipe

```bash
S=/tmp/tail; git fetch origin captures/fdsdk-cold-latest
git archive FETCH_HEAD | tar x -C $S; tar xzf $S/capture.tar.gz -C $S/x
bga gen-synthetic $S/seed --store --seed 1 --layers 33 --width 101
d=$(ls -d $S/seed/.bga/runs/* | tail -1)
python3 genlog2.py $d $S/x/native-trace.head.log $S/p1m.log 1000000 1
cp -r $S/seed $S/big
for st in report gzip analyze slice compare weigh; do python3 step.py $S/big $S/p1m.log $st; done
```

`genlog2.py` (args: a seed snapshot, the template log, output, processes,
spine 0|1):

```python
import gzip, heapq, random, re, sys

snap, template, out_path, total = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4])
spine = len(sys.argv) > 5 and sys.argv[5] == "1"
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
            text = text.replace("element=buildstream-build", f"element={el}").replace("element=unknown", f"element={el}")
            text = re.sub(r" inv=\S+", f" inv={inv}", text, count=1)
            text = PID.sub(lambda m: f"{m.group(1)}={int(m.group(2)) + pid_off}", text, count=2)
            if t is not None:
                text = TS.sub(f" ts={nt:.9f}", text, count=1)
            yield (nt, idx, text)
            if spine and text.startswith(("START ", "END ")):
                first, rest = text.split(" cmd=", 1)
                if first.startswith("END "):
                    first = first.split(" utime=", 1)[0] + " exit=0"
                yield (nt, idx, f"{first} src=spine cmd={rest}")
        emitted += take
        seg += 1


streams = [stream(i, el, c) for i, (el, c) in enumerate(zip(elements, counts))]
with open(out_path, "w", encoding="utf-8") as out:
    for _, _, text in heapq.merge(*streams, key=lambda x: (x[0], x[1])):
        out.write(text)
```

`step.py` (args: store, raw log, step; `REPO` picks the tree; `report`
must run before the others, and `analyze` on the older snapshot before
`compare`):

```python
import contextlib, cProfile, io, json, os, sys, time

sys.path.insert(0, os.environ.get("REPO", "/home/user/buildstream-graph-analysis"))
from tools import bga_snapshot as s
from tools import bst_native_build_tracer as t

store, raw, step = sys.argv[1], sys.argv[2], sys.argv[3]
prof = sys.argv[4] if len(sys.argv) > 4 else None
runs = os.path.join(store, ".bga/runs")
snaps = sorted(os.path.join(runs, d) for d in os.listdir(runs))
cur, prev = snaps[-1], snaps[-2]


def run():
    if step == "report":
        from bga import progress

        progress.reset_ledger()
        with progress.timed("Plane 2 report"):
            report = t.load_and_summarize(raw, plane1_log_path=os.path.join(cur, "build.log"))
        for p in progress.ledger()["phases"][0].get("parts", []):
            print(f"  {p['name']}: {p['wall_us'] / 1e6:.1f}s {p.get('workers', '')} {p.get('shard_records_max_share', '')}", file=sys.stderr)
        with open(os.path.join(cur, "plane2.json"), "w") as f:
            json.dump(report, f, indent=2)
        from bga.run_store import RESOURCE_NAME, write_resource_profile

        write_resource_profile(os.path.join(cur, RESOURCE_NAME), report)
    elif step == "overlap":
        import shutil
        shutil.copyfile(raw, os.path.join(cur, "plane2.log"))
        raw2 = os.path.join(cur, "plane2.log")
        t0 = time.monotonic()
        c = s.RawLogCompressor(cur); c.start()
        report = t.load_and_summarize(raw2, plane1_log_path=os.path.join(cur, "build.log"))
        r = time.monotonic() - t0
        ok = c.finish()
        print(f"  (report {r:.1f}s, then gzip wait {time.monotonic() - t0 - r:.1f}s, ok={ok})", file=sys.stderr)
    elif step == "gzip":
        import shutil

        shutil.copyfile(raw, os.path.join(cur, "plane2.log"))
        t0 = time.monotonic()
        s._compress_raw_log(cur)
        print(f"  (gzip alone {time.monotonic() - t0:.1f}s)", file=sys.stderr)
    elif step == "analyze":
        s._analyze(os.path.join(cur, "run"), os.path.join(cur, "plane2.json"), publish_to=os.path.join(cur, "analyze.json"))
    elif step == "slice":
        s.write_element_slice(cur, os.path.join(cur, "run"))
    elif step == "compare":
        s._compare(prev, cur)
    elif step == "weigh":
        s._say_what_it_weighs(cur, store)
        s._warn_if_large(store)


t0 = time.monotonic()
with contextlib.redirect_stdout(io.StringIO()):
    if prof:
        cProfile.run("run()", prof)
    else:
        run()
hwm = [l for l in open("/proc/self/status") if l.startswith("VmHWM")][0].split()[1]
print(f"{step}\t{time.monotonic() - t0:.1f}s\tVmHWM={int(hwm) // 1024}MB", flush=True)
```
