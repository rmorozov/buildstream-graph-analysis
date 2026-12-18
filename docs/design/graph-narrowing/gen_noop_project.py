import os, random, sys
n, deg, out = int(sys.argv[1]), int(sys.argv[2]), sys.argv[3]
random.seed(1); os.makedirs(out + '/elements', exist_ok=True); os.makedirs(out + '/files', exist_ok=True)
open(out + '/files/f.txt', 'w').write('x\n')
open(out + '/project.conf', 'w').write('name: scale\nmin-version: 2.0\nelement-path: elements\n')
width = max(10, int(n ** 0.5) * 2)
for i in range(n):
    layer = i // width
    deps = sorted({random.randrange(0, layer * width) for _ in range(deg)}) if layer else []
    body = f'kind: import\nsources:\n- kind: local\n  path: files\nconfig:\n  target: /d{i}\n'
    if deps: body += 'depends:\n' + ''.join(f'- e{d}.bst\n' for d in deps)
    open(f'{out}/elements/e{i}.bst', 'w').write(body)
g = 100; groups = [list(range(s, min(n, s + g))) for s in range(0, n, g)]
for k, grp in enumerate(groups):
    open(f'{out}/elements/s{k}.bst', 'w').write('kind: stack\ndepends:\n' + ''.join(f'- e{i}.bst\n' for i in grp))
open(out + '/elements/all.bst', 'w').write('kind: stack\ndepends:\n' + ''.join(f'- s{k}.bst\n' for k in range(len(groups))))
