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
UX-1436 one merged walk, 2M, invocation log  205.0 / 159.3 s        121.0 / 119.8 s (parent CPU 102-104 -> 56-57 s)
        2M, no invocation log                146.9 / 122.9 s        125.5 / 117.3 s (VmHWM 1.5 GB -> 0.98 GB)
UX-1439 the fold in sandbox shards, 2M, log  121.0 / 129.0 s        84.6 / 83.8 s (parent CPU 58.5-58.9 -> 5.8-5.9 s)
        248,545, invocation log              17.2 / 16.6 s          13.5 / 12.1 s
```

Reports are byte-identical, by sorted-key sha256: `e541fac6468c9a6e` at
248,545, `0e1cf8b8055fc3cc` at 1M, `0f1963acf2f0ec8b` at 2M. The
report moved at `81dafadd`, the merge of main's #354, which adds six
`starved_*` fields to all 3,295 `per_element_parallelism` entries; #355's
own `5efa1b30`, `26763072` and `97378d8b` all read `e541fac6468c9a6e`
(the UX-1436 verifier). Against `46463db6`, `UX-1436` keeps
`2038bb2a44afa309` at 248,545 and `a9911b201972074f` at 2M, and with the
invocation log `c99e90f0f33e9d9e` and `eb7a8beef5ca2bd8`. The `.gz` unpacks to the same bytes as the plain log.

**Re-baseline (`UX-1439`, Ruslan 2026-11-30, once).** Running seconds
are summed in integer nanoseconds and finish-time sums with `math.fsum`. On
the 248,545 and 2M logs that moved the last digits of summed seconds only; it
can also move a rounded figure across its boundary (`binary_cost.*.by_cpu[].wall_s`
33.1 -> 33.0 on UX-1437's pinned fixture) and flip `worst_element` where two
elements' exact sums tie, the first seen now winning (lit0 and lit1 at
7,300,000,000 ns), which reorders a ranked list among the tied. The sorted-key
sha256 now reads `457aa26224673c64` at 248,545 and `3d130fe8824af3a0` at
2M with the invocation log, `357efdb8014aa64e` and `c180bc68ca77cb78`
without it. The shas above stay as history; from here
the identity is the serial report equal to every shard count's.

## Ranked, what is left

| rank | where | expected at 10M |
|---|---|---|
| 1 | the fold, `Plane2Fold.add` over `merged()`, one core in the parent: 64% of its profile at 248,545 | ~10 min by the 2M line (122 s), was ~16 |
| 2 | a reader during the build, so only the fold is left after it (`UX-1432`'s first shape, unfiled) | the parse's share, at one core during the build |
| - | analyze, 10.7 s at 3,335 elements | scales with elements, not processes |

## Round 178

The combined reading of `670810d6` (UX-1436..1440 merged) against `46463db6`,
four cores, each step run alone on a quiet host. `step.py <store> <log> report`;
`JOBSERVER=1` adds `bga snapshot --jobserver`'s readers.

```text
log (processes) | base report | new report | base --jobserver | new --jobserver | VmHWM base -> new
p250k (248,545) | 19.3 / 19.2 s | 11.2 / 10.4 s | 40.1 / 41.1 s | 10.8 / 10.4 s | 248 -> 201 MB
p1m (998,352)   | 72.9 / 74.1 s | 35.1 / 36.0 s | 164.4 / 157.0 s | 38.8 / 40.0 s | 796 -> 400 MB
p2m             | 149.3 / 153.6 s | 72.6 / 75.4 s | 300.8 / 300.9 s | 78.4 / 77.7 s | 1551 -> 647 MB
```

Parent CPU at 2M: 105.7 s base, 6.1 s new. The report's sorted-key sha256 is
`457aa26224673c64`, `dd4a0b7e01ba8062`, `3d130fe8824af3a0` at the three sizes:
UX-1439's one re-baseline, with and without `--jobserver`. Base was
`c99e90f0f33e9d9e`, `3bbe39b4ffa17533`, `eb7a8beef5ca2bd8`. The jobserver answers
are equal to base: `d1446843a85bb652`, `33fac6d3f434fe7c`, `39b1c8d97f2ad629`.
Without the invocation log, 2M, one run: 63.0 s, sha `c180bc68ca77cb78`.

## Recipe

```bash
S=/tmp/tail; git fetch origin captures/fdsdk-cold-latest
git archive FETCH_HEAD | tar x -C $S; tar xzf $S/capture.tar.gz -C $S/x
bga gen-synthetic $S/seed --store --seed 1 --layers 33 --width 101
d=$(ls -d $S/seed/.bga/runs/* | tail -1)
python3 genlog2.py $d $S/x/native-trace.head.log $S/p1m.log 1000000 1
cp -r $S/seed $S/big
for st in report gzip analyze slice compare weigh; do python3 step.py $S/big $S/p1m.log $st; done
NOINV=1 python3 step.py $S/big $S/p1m.log report   # without the invocation log
```

`genlog2.py` (args: a seed snapshot, the template log, output, processes,
spine 0|1, optionally `--distinct`). Beside the log it writes what `bga
snapshot` reads with it (`UX-1436`): `.invocations.jsonl`, one sandbox per
element with its `commands_digest`; `.build.log`, Plane 1 wrapped around
each sandbox; `.logs/`, each element's build log. The correlation resolves
3,335 of 3,335 sandboxes. `--distinct` gives each element its own
`/buildstream-build/<element>/` paths, so compile signatures stop
repeating 3,335-fold:

```python
import datetime, gzip, hashlib, heapq, json, os, random, re, sys

snap, template, out_path, total = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4])
spine = len(sys.argv) > 5 and sys.argv[5] == "1"
distinct = "--distinct" in sys.argv[6:]  # one build-root path token per element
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
            if distinct:
                text = text.replace("/buildstream-build/", f"/buildstream-build/{el}/")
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


# the sandboxes as the shim logs them, Plane 1 wrapped around them, and each element's build log
def stamp(ts):
    return datetime.datetime.fromtimestamp(ts, datetime.timezone.utc).strftime("%Y-%m-%d %H:%M:%S,%f")[:-3]


plane1, logs = [], out_path + ".logs"
with open(out_path + ".invocations.jsonl", "w", encoding="utf-8") as inv_out:
    for idx, el in enumerate(elements):
        lo, hi = spans[el]
        hi = max(hi, lo + 30.0)
        command = f"make -C {el}"
        inv_out.write(json.dumps({"dir_tag": "buildstream-build", "invocation_id": f"inv{idx}", "spine_traced": spine,
                                  "started_at": lo, "commands_digest": hashlib.sha256(command.encode()).hexdigest()}) + "\n")
        rel = f"proj/{idx:05d}-build.log"
        os.makedirs(os.path.dirname(os.path.join(logs, rel)), exist_ok=True)
        with open(os.path.join(logs, rel), "w", encoding="utf-8") as log:
            log.write(f"[--:--:--] START   {el}: Running commands\n\n    {command}\n\n[00:00:01] SUCCESS {el}: Build\n")
        tag = f"[--:--:--][{idx:08x}][build:{el}]"
        plane1.append((lo - 0.5, f"[wrapper][{stamp(lo - 0.5)}] INFO: {tag} START   {rel}\n"))
        plane1.append((hi + 0.5, f"[wrapper][{stamp(hi + 0.5)}] INFO: {tag} SUCCESS {rel}\n"))
with open(out_path + ".build.log", "w", encoding="utf-8") as wrapped:
    wrapped.writelines(text for _, text in sorted(plane1))
```

`step.py` (args: store, raw log, step; `REPO` picks the tree; `report`
must run before the others, and `analyze` on the older snapshot before
`compare`). `report` passes the invocation log, the wrapped log and the
element logs as `bga snapshot` does, unless `NOINV=1`; it prints the
report's sorted-key sha256, the sandboxes resolved and the parent's and
workers' CPU, and with `COUNT=1` the parent's `PackedRecords.record` calls.
`JOBSERVER=1` adds `bga snapshot --jobserver`'s `jobserver readers` part (`UX-1440`):
the two readers on a tree that has them, the shards' reads on one that
carries them, and a sha of the three answers:

```python
import contextlib, cProfile, hashlib, io, json, os, resource, sys, time

sys.path.insert(0, os.environ.get("REPO", "/home/user/buildstream-graph-analysis"))
from tools import bga_snapshot as s
from tools import bst_native_build_tracer as t

store, raw, step = sys.argv[1], sys.argv[2], sys.argv[3]
prof = sys.argv[4] if len(sys.argv) > 4 else None
runs = os.path.join(store, ".bga/runs")
snaps = sorted(os.path.join(runs, d) for d in os.listdir(runs))
cur, prev = snaps[-1], snaps[-2]


calls = []
if os.environ.get("COUNT"):  # the parent's decodes; a worker's are its own
    calls, decode = [0], t.PackedRecords.record
    t.PackedRecords.record = lambda self, i: (calls.__setitem__(0, calls[0] + 1), decode(self, i))[1]


def run():
    if step == "report":
        inv = raw + ".invocations.jsonl"  # genlog2's; NOINV=1 measures without it
        if os.path.exists(inv) and not os.environ.get("NOINV"):
            seen = dict(invocation_log_path=inv, plane1_log_path=raw + ".build.log", element_logs_dir=raw + ".logs")
        else:
            seen = dict(plane1_log_path=os.path.join(cur, "build.log"))
        from bga import progress

        progress.reset_ledger()
        jobserver = bool(os.environ.get("JOBSERVER"))  # main's `jobserver readers` part, timed with the report
        reads = t.JobserverReads() if jobserver and hasattr(t, "JobserverReads") else None
        with progress.timed("Plane 2 report"):
            report = t.load_and_summarize(raw, **seen, **({"jobserver_reads": reads} if reads is not None else {}))
            if jobserver:
                with progress.part("jobserver readers"):
                    got = reads.finish() if reads is not None else (*t.read_jobserver_tool_pids(raw), t.read_pid_to_element(raw))
        for p in progress.ledger()["phases"][0].get("parts", []):
            print(f"  {p['name']}: {p['wall_us'] / 1e6:.1f}s {p.get('workers', '')} {p.get('shard_records_max_share', '')}", file=sys.stderr)
        if jobserver:
            tool_pids, ends, pids = got
            body = [{k: sorted(v) for k, v in tool_pids.items()}, ends, {str(k): v for k, v in pids.items()}]
            print(f"  (jobserver sha {hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()[:16]}, {len(pids)} pids)", file=sys.stderr)
        if calls:
            print(f"  (PackedRecords.record {calls[0]} for {report['process_count']} processes)", file=sys.stderr)
        sha = hashlib.sha256(json.dumps(report, sort_keys=True).encode()).hexdigest()[:16]
        corr = report.get("invocation_correlation") or {}
        print(f"  (sha {sha}, resolved {len(corr.get('resolved', ()))} of {len(open(inv).readlines()) if 'invocation_log_path' in seen else 0})", file=sys.stderr)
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
cpu = [sum(resource.getrusage(who)[:2]) for who in (resource.RUSAGE_SELF, resource.RUSAGE_CHILDREN)]
worker_hwm = resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss // 1024
print(f"{step}\t{time.monotonic() - t0:.1f}s\tVmHWM={int(hwm) // 1024}MB\tworker max {worker_hwm}MB\tCPU parent {cpu[0]:.1f}s workers {cpu[1]:.1f}s", flush=True)
```

### The skewed case (review of #358)

Beside the many-sandbox logs, one sandbox doing all the work: 80,000 distinct
pids, one `inv`, one START/END pair each, a repeated `as` command, no
invocation sidecar - 70,217,796 bytes, over the 64 MiB threshold. Sandbox
shards cannot split it, so `parallel_workers` samples 64 windows of 64 KiB and
stays serial when one shard would hold more than two thirds of the STARTs
(`UX-1439`). `genskew.py` (args: output, pids, the command's padding):

```python
"""One sandbox, `n` distinct pids, one START/END pair each, a repeated `as` command; no invocation sidecar."""
import sys

out_path, n = sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 80_000
pad = int(sys.argv[3]) if len(sys.argv) > 3 else 330
cmd = "as --64 -o obj/unit.o " + " ".join(["-I/usr/include/x86_64-linux-gnu"] * 64)[:pad]
head = "pid={} ppid=1 ts={:.9f} element=buildstream-build inv=inv-only"
with open(out_path, "w", encoding="utf-8") as out:
    for pid in range(2, n + 2):
        t = 1000.0 + pid * 0.001
        out.write(f"START {head.format(pid, t)} cmd={cmd}\n")
        out.write(f"END {head.format(pid, t + 0.0005)} utime=0.01 stime=0.0 maxrss_kb=2048 cmd={cmd}\n")
```

```bash
python3 genskew.py $S/skew.log 80000 315
REPO=<tree> BGA_NO_PROGRESS=1 python3 timeit.py $S/skew.log   # SHARDS=n forces n; INV=1 passes the sidecars
```

`timeit.py` times `load_and_summarize` alone and prints the sorted-key sha256
and the `records` / `fold` parts with their `workers`:

```python
"""`load_and_summarize` on a log, `REPO` the tree: wall, sha of the sorted-key report, the records/fold parts."""
import hashlib, json, os, sys, time

sys.path.insert(0, os.environ["REPO"])
from bga import progress
from tools import bst_native_build_tracer as t

if os.environ.get("SHARDS"):
    t.parallel_workers = lambda path, n=int(os.environ["SHARDS"]): n
raw = sys.argv[1]
seen = {}
if os.environ.get("INV"):  # the sidecars `bga snapshot` passes, as step.py does
    seen = dict(invocation_log_path=raw + ".invocations.jsonl", plane1_log_path=raw + ".build.log", element_logs_dir=raw + ".logs")
progress.reset_ledger()
t0 = time.monotonic()
with progress.timed("Plane 2 report"):
    report = t.load_and_summarize(raw, **seen)
wall = time.monotonic() - t0
parts = {p["name"]: (round(p["wall_us"] / 1e6, 2), p.get("workers")) for p in progress.ledger()["phases"][0].get("parts", [])}
sha = hashlib.sha256(json.dumps(report, sort_keys=True).encode()).hexdigest()[:16]
print(f"{wall:.3f}s sha {sha} records {parts.get('records')} fold {parts.get('fold')}")
```

Reading, four cores, interleaved base / head / fix, `uptime` before each run
(load 0.55-1.24); `base` is `bba757ae`, `head` `b6ed2a27`, `fix` the review's
fix. Six runs each, median and range:

```text
skew (70.2 MB)    base 2.616 s (2.269-2.969)   head 3.302 s (3.041-3.364)   fix 2.489 s (2.327-2.702)
  records | fold  -                             1.75-2.16 | 1.17-1.32, 4     1.01-1.36 | 1.24-1.45, 1
p250k, 3 pairs    base 19.284 s (18.838-20.878) fix 10.089 s (9.686-10.510), records 4 workers
p2m, once         fix 67.729 s, records 51.15 s | fold 13.59 s, 4 workers (Round 178: 72.6 / 75.4 s)
```

Sorted-key sha256: skew `c88b6c1920fc8484` at base, head, fix and forced 4
shards; p250k `457aa26224673c64` sharded and at `SHARDS=1`; p2m
`3d130fe8824af3a0`, as in Round 178. The threshold, from `genmix.py`'s share
`f` in one sandbox among 200 (same 80,000 pids), three pairs at 1 / 4 shards:
sample share 0.554 -> 2.21-2.51 / 1.91-2.16 s; 0.694 -> 2.39-2.52 / 2.54-2.57
s; 0.811 -> 2.15-2.43 / 2.68-2.95 s. Sharding stops paying near two thirds.

`genmix.py` (args: output, pids, `f`):

```python
"""genskew's shape, with a share `f` of the pids in one sandbox and the rest over 200 others, interleaved."""
import random, sys

out_path, n, f = sys.argv[1], int(sys.argv[2]), float(sys.argv[3])
cmd = "as --64 -o obj/unit.o " + " ".join(["-I/usr/include/x86_64-linux-gnu"] * 64)[:315]
rnd = random.Random(5)
with open(out_path, "w", encoding="utf-8") as out:
    for pid in range(2, n + 2):
        box = "inv-big" if rnd.random() < f else f"inv-{rnd.randrange(200)}"
        head = "pid={} ppid=1 ts={:.9f} element=buildstream-build inv=" + box
        t = 1000.0 + pid * 0.001
        out.write(f"START {head.format(pid, t)} cmd={cmd}\n")
        out.write(f"END {head.format(pid, t + 0.0005)} utime=0.01 stime=0.0 maxrss_kb=2048 cmd={cmd}\n")
```

#### Compressed (second review of #358)

A snapshot keeps its trace as gzip, and a gzip cannot be sampled in place, so
the sample read 0.0 and the skewed `.gz` still got four workers, each
inflating the whole capture. When the log is gzipped and big enough for
workers, `load_and_summarize` now inflates it once into the shard scratch
beside the log. It samples that copy, and every reader uses it. The scratch is
removed at `close`. If the inflation fails, the readers inflate their own
copies as before. `genskewgz.py` (args: output, pids, path width;
`565` gives 111,177,796 bytes, 70,026,998 at `gzip -6`):

```python
"""genskew's shape with one varied path per line, for a gzip that stays over 64 MiB; one sandbox."""
import random, sys

out_path, n, width = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]) if len(sys.argv) > 3 else 585
rnd = random.Random(11)
alphabet = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-"
head = "pid={} ppid=1 ts={:.9f} element=buildstream-build inv=inv-only"
with open(out_path, "w", encoding="utf-8") as out:
    for pid in range(2, n + 2):
        t = 1000.0 + pid * 0.001
        for kind, at, extra in (("START", t, ""), ("END", t + 0.0005, " utime=0.01 stime=0.0 maxrss_kb=2048")):
            path = "".join(rnd.choices(alphabet, k=width))
            out.write(f"{kind} {head.format(pid, at)}{extra} cmd=as --64 -o obj/unit.o src/{path}.s\n")
```

Four cores, interleaved base / head / fix, `uptime` before each (load
1.43-3.19). The `p*` logs are `gzip -6` of the audit's, with the sidecars
(`INV=1`):

```text
skewgz.gz (70.0 MB), 5 runs   base 3.254 s (3.013-3.444)  head 4.210 s (4.173-4.367)  fix 3.130 s (2.894-3.182)
p1m.gz (155.5 MB), 2 runs     base 72.1 / 70.4 s          head 36.8 / 36.3 s          fix 34.5 / 34.9 s
p2m.gz (303.1 MB), once       base 147.3 s                head 72.0 s                 fix 67.7 s
p250k.gz (40.0 MB), once      base 28.3 s                 head 24.6 s                 fix 26.3 s   (under 64 MiB: serial in all three)
```

Sorted-key sha256: skewgz `c88b6c1920fc8484` at all three trees and at fix
`SHARDS=1`; p1m `dd4a0b7e01ba8062`, p2m `3d130fe8824af3a0` and p250k
`457aa26224673c64` at head and fix, the plain logs' shas in Round 178. Base
gives the pre-re-baseline shas. The serial gz report is not slower at head than
at base: under cProfile at `SHARDS=1`, both take 10.98 s, with 20,637,954
and 20,318,527 calls and 0.82 / 0.85 s in `zlib` across two inflations.
Base's 2.159 s in the review is UX-1432's pid shards, which split the one
sandbox. Inflating once also drops the serial path's second inflation for the
opens: `opens wait` goes from 0.49 to 0.06 s.

## Round 326 (2026-12-26)

The 2M log rebuilt with the same `genlog2.py`, both trees on one host, alone, interleaved: `2a97919a1` (round 178's merge) reads 61.6 / 69.1 s and 648 MB, main `e9256cf33`
98.6 / 110.3 s and 1,846 MB. In an earlier run on that host `46463db6` read 120.2 / 127.9 s and 1,510 / 1,577 MB. Part of the lost time is back (`UX-3780`); with `--jobserver` a
second pass over the log adds 5.8 s at 248,545 (`UX-3781`), and the memory has a row of its own (`UX-3782`).
