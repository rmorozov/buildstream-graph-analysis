"""Per-commit blast on fdsdk history: which elements each commit re-keys (files -> elements), union blast per commit."""
import os, sys, json, subprocess, yaml, collections
root, gj = sys.argv[1], sys.argv[2]; since = sys.argv[3]
g = json.load(open(gj)); els = g['elements']; blast = g['blast']
class L(yaml.SafeLoader): pass
L.add_constructor(None, lambda l, n: None)
def load(p):
    try: return yaml.load(open(os.path.join(root, p)), Loader=L) or {}
    except Exception: return {}
def files_of(d, acc):
    if isinstance(d, dict):
        for k, v in d.items():
            if k == '(@)':
                for inc in (v if isinstance(v, list) else [v]):
                    if isinstance(inc, str) and ':' not in inc and inc not in acc:
                        acc.add(inc); files_of(load(inc), acc)
            elif k == 'sources':
                for s in v or []:
                    if isinstance(s, dict) and isinstance(s.get('path'), str): acc.update({s['path'].rstrip('/'), s['path'].rstrip('/') + '/'})
            else: files_of(v, acc)
    elif isinstance(d, list):
        for x in d: files_of(x, acc)
owners = collections.defaultdict(set)   # file or dir prefix -> elements
for n in els:
    acc = {'elements/' + n}; files_of(load('elements/' + n), acc)
    for f in acc: owners[f].add(n)
# trigger sets again for union
preds = {n: [(d, t) for d, t in v['deps'] if d in els] for n, v in els.items()}
import functools; sys.setrecursionlimit(10000)
@functools.lru_cache(None)
def A(n):
    s = set()
    for p, _ in preds[n]: s.add(p); s |= A(p)
    return frozenset(s)
down = collections.defaultdict(set)
for n in els:
    for p, ty in preds[n]:
        if ty in ('build', 'both'):
            for x in {p} | A(p): down[x].add(n)
log = subprocess.run(['git', '-C', root, 'log', '--since=' + since, '--no-merges', '--name-only', '--format=@@%H %s'], capture_output=True, text=True).stdout
commits = []; cur = None
for line in log.splitlines():
    if line.startswith('@@'): cur = [line[2:], []]; commits.append(cur)
    elif line.strip() and cur: cur[1].append(line.strip())
N = len(els); rows = []
cause = collections.Counter(); cause_n = collections.Counter(); hist = collections.Counter()
TREEWIDE = [c for c in commits if 'project.conf' in c[1] or len(c[1]) > 400]
print('tree-wide commits excluded (project.conf or >400 files):', len(TREEWIDE))
commits = [c for c in commits if c not in TREEWIDE]
for head, files in commits:
    hit = set(); proj = False
    for f in files:
        if f in ('project.conf',) or f.startswith('include/') and False: proj = True
        for k, es in owners.items():
            if f == k or (k.endswith('/') and f.startswith(k)): hit |= es
    if proj: hit = set(els)
    if not hit: continue
    reb = set(hit)
    for h in hit: reb |= down[h]
    share = len(reb) / N
    rows.append((len(reb), head[:70], len(hit)))
    bucket = 'world(>=50%)' if share >= .5 else 'wide(10-50%)' if share >= .1 else 'narrow(<10%)'
    hist[bucket] += 1
    # attribute to the hit element with the largest blast
    top = max(hit, key=lambda h: len(down[h]))
    if share >= .5: cause[top] += 1
    cause_n[top] += len(reb)
print('commits keying elements:', len(rows), 'of', len(commits), 'N=', N)
print(dict(hist))
print('total element rebuilds:', sum(r[0] for r in rows))
print('world rebuild commits by widest touched element:')
for k, v in cause.most_common(25): print(' ', v, k, len(down[k]))
print('rebuild volume by widest touched element (top 25):')
tot = sum(cause_n.values())
for k, v in cause_n.most_common(25): print(' ', v, f'{100*v/tot:.1f}%', k)
json.dump(rows, open(sys.argv[4], 'w'))
import re
def cls(n):
    b = n.split('/')[-1]
    if re.search(r'linux-headers|glibc|headers\.bst|libxcrypt', n): return 'interface (libc, kernel/uapi, *-headers)'
    if re.search(r'gcc|binutils|binary-seed|llvm|clang', n): return 'toolchain (gcc, binutils, llvm, seed)'
    if re.search(r'python3|meson|cmake|pkg-config|rsync|perl|m4|autoconf|automake|libtool|bison|flex|git-minimal|ninja|gettext|texinfo|help2man|gnu-config|bash|gawk|sed|grep|coreutils|make\.bst|buildsystem|bpf|xz|tar|gzip|bzip2|zstd|diffutils|findutils|patch', n): return 'build tools'
    return 'libraries and the rest'
cw = collections.Counter(); cv = collections.Counter()
for k, v in cause.items(): cw[cls(k)] += v
for k, v in cause_n.items(): cv[cls(k)] += v
print('class: world commits / rebuild volume share')
for c in cv: print(f'  {c}: {cw[c]} / {100*cv[c]/tot:.1f}%')
# what-if: early cutoff (rebuilt output byte-identical) for a class: a touched element of that class
# rebuilds itself and its direct build dependents; propagation stops there (ideal upper bound on savings).
@functools.lru_cache(None)
def RT(n):  # runtime closure
    s = {n}
    for p, ty in preds[n]:
        if ty in ('runtime', 'both'): s |= RT(p)
    return frozenset(s)
direct = collections.defaultdict(set)   # build-scope consumers: elements that stage n in their sandbox
for n in els:
    for p, ty in preds[n]:
        if ty in ('build', 'both'):
            for x in RT(p): direct[x].add(n)
def vol(cut_classes):
    total = 0; world = 0
    for head, files in commits:
        hit = set()
        for f in files:
            for k, es in owners.items():
                if f == k or (k.endswith('/') and f.startswith(k)): hit |= es
        if 'project.conf' in files: hit = set(els)
        if not hit: continue
        reb = set()
        for h in hit:
            if cls(h) in cut_classes or 'ALL' in cut_classes: reb |= {h} | direct[h]
            else: reb |= {h} | down[h]
        total += len(reb); world += len(reb) / N >= .5
    return total, world
base = vol(set())
print('baseline', base)
for c in ['interface (libc, kernel/uapi, *-headers)', 'toolchain (gcc, binutils, llvm, seed)', 'build tools', 'ALL']:
    v = vol({c}); print(f'cutoff on {c}: volume {v[0]} ({100*(1-v[0]/base[0]):.1f}% less), world commits {v[1]}')
