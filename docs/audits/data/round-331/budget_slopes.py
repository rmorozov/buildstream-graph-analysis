import importlib.util
import pathlib
import sys
import tempfile
import types

sys.path.insert(0, '.')
m = types.ModuleType('pytest')


class M:
    def __getattr__(s, n):
        return lambda *a, **k: lambda f: f


m.mark = M()
m.fixture = lambda *a, **k: lambda f: f
sys.modules['pytest'] = m
sp = importlib.util.spec_from_file_location('g', 'tests/unit/test_the_report_fits_a_budget_per_process.py')
g = importlib.util.module_from_spec(sp)
sp.loader.exec_module(g)
d = pathlib.Path(tempfile.mkdtemp(dir=sys.argv[1]))
g.costs(d, 1476)
a, b = g.costs(d, g.SMALL), g.costs(d, g.LARGE)
print(sys.version[:6], {k: round((b[k] - a[k]) / (g.LARGE - g.SMALL), 1) for k in a})
