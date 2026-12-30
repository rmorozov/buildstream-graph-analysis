"""Each second stored bundle as a hook that reads forks would have written it: 60% of the missed CPU, at least 20% of its own, in forks."""
import io, json, sys, tarfile, pathlib
src, dst = map(pathlib.Path, sys.argv[1:3]); n = {}
for at, path in enumerate(sorted(src.rglob('*.bga-bundle.tar.gz'))):
    out = dst / path.relative_to(src); out.parent.mkdir(parents=True, exist_ok=True)
    with tarfile.open(path) as t, tarfile.open(out, 'w:gz') as o:
        for m in t.getmembers():
            data = t.extractfile(m).read() if m.isfile() else None
            if data is not None and m.name.endswith('plane2.json') and at % 2:
                r = json.loads(data)
                for uid, row in ((r.get('cpu_time') or {}).get('per_element') or {}).items():
                    if not row.get('measured'): continue
                    f = max(int((row.get('missed_cpu_us') or 0) * .6), int(row['cpu_us'] * .2))
                    row['cpu_us'] += f; row['forks_cpu_us'] = f
                    if row.get('kernel_cpu_us') is not None:
                        row['kernel_cpu_us'] = max(row['kernel_cpu_us'], row['cpu_us'] - f + (row['missed_cpu_us'] or 0))
                        row['missed_cpu_us'] = max(0, row['kernel_cpu_us'] - row['cpu_us'])
                    for b in ((r.get('binary_cost') or {}).get(uid) or {}).get('binaries') or [][:1]:
                        b['cpu_us'] += f; b['forks_cpu_us'] = f; break
                n[at] = 1
                data = json.dumps(r).encode(); m.size = len(data)
            o.addfile(m, io.BytesIO(data) if data is not None else None)
print(len(n), 'of', at + 1)
