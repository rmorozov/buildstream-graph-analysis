"""Approximate fdsdk element graph from .bst YAML (all (?) branches taken), and cache-key blast per element."""
import os, sys, json, yaml
root = sys.argv[1]; E = os.path.join(root, 'elements')
class L(yaml.SafeLoader): pass
L.add_constructor(None, lambda l, n: None)
def load(p):
    try: return yaml.load(open(p), Loader=L) or {}
    except Exception: return {}
def walk(d, out, base):
    if isinstance(d, dict):
        for k, v in d.items():
            if k == '(@)':
                for inc in (v if isinstance(v, list) else [v]):
                    if isinstance(inc, str) and ':' not in inc:
                        walk(load(os.path.join(root, inc)), out, base)
            elif k in ('depends', 'build-depends', 'runtime-depends'):
                if isinstance(v, dict): v = [x for kk in ('(<)', '(>)', '(=)') for x in (v.get(kk) or [])]
                for dep in v or []:
                    t = {'depends': 'both', 'build-depends': 'build', 'runtime-depends': 'runtime'}[k]
                    if isinstance(dep, dict):
                        if dep.get('junction'): continue
                        t = dep.get('type', t) if k == 'depends' else t
                        dep = dep.get('filename')
                        if isinstance(dep, list):
                            for x in dep: out.append((x, t))
                            continue
                    if isinstance(dep, str) and ':' not in dep: out.append((dep, t))
            elif k == '(?)':
                for br in v or []:
                    for cond, sub in (br or {}).items():
                        if cond_true(cond): walk(sub, out, base)
            elif k in ('config', 'variables', 'public', 'environment', 'sources'): continue
            else: pass
OPT = dict(target_arch='x86_64', bootstrap_build_arch='x86_64', full_abi_diff=False, x86_64_v3=False, prod_keys=False, minimal_vm=[])
def cond_true(c):
    try: return bool(eval(c.replace('==','==').replace(' or ',' or ').replace(' and ',' and '), {}, OPT))
    except Exception as e: print('COND?', c, e); return True
els = {}
for dp, _, fs in os.walk(E):
    for f in fs:
        if f.endswith('.bst'):
            p = os.path.join(dp, f); n = os.path.relpath(p, E)
            d = load(p); deps = []; walk(d, deps, n)
            els[n] = {'kind': d.get('kind'), 'deps': deps}
succ_build, anc = {}, {}
preds = {n: [] for n in els}
for n, v in els.items():
    for dep, t in v['deps']:
        if dep in els: preds[n].append((dep, t))
# ancestors over all edges
import functools, sys as _s
_s.setrecursionlimit(10000)
@functools.lru_cache(None)
def A(n):
    s = set()
    for p, _ in preds[n]: s.add(p); s |= A(p)
    return frozenset(s)
trig = {}
for n in els:
    t = set()
    for p, ty in preds[n]:
        if ty in ('build', 'both'): t.add(p); t |= A(p)
    trig[n] = t
blast = {n: 0 for n in els}
for n, t in trig.items():
    for x in t: blast[x] += 1
json.dump({'elements': {n: {'kind': v['kind'], 'deps': v['deps']} for n, v in els.items()}, 'blast': blast}, open(sys.argv[2], 'w'))
print(len(els), 'elements')
for n, b in sorted(blast.items(), key=lambda x: -x[1])[:5]: print(b, n)
for n in sys.argv[3:]: print(blast.get(n), n)
