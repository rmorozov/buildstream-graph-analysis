"""UX-3182's mutations: M names a copy of the tree; an argument picks those whose name holds it."""

import os
import re
import subprocess
import sys

M = os.environ["M"]
T = [
    "tests/unit/test_a_compile_on_the_farm_lends_its_token.py",
    "tests/unit/test_a_farm_is_used_only_where_one_is_configured.py",
]
L = "tools/jobserver/lender.py"
F = "tools/jobserver/bst_farm.py"
C = "tools/jobserver/controller.py"
K = "tools/jobserver/client/token.c"


def sub(a, b):
    def f(s):
        assert s.count(a) == 1, (a, s.count(a))
        return s.replace(a, b)

    return f


grant_old = '''            if not _append_row(self.ledger_path, row | {"t": time.time()}):
                self._answer(fd, b"n")  # no row, no loan
                continue
'''


def late(s):
    s = sub(grant_old, "")(s)
    return sub(
        '''refused=True)

    def _pay''',
        '''refused=True)
            _append_row(self.ledger_path, row | {"t": time.time()})

    def _pay''',
    )(s)


muts = [
    ("the row after the byte", L, late),
    (
        "no debt on a closed connection",
        L,
        sub(
            "                self._left(loan)\n",
            "                self._by_fd.pop(fd, None)\n                del self._out[loan.number]\n                self._back = [w for w in self._back if w is not loan]\n",
        ),
    ),
    (
        "an answer before the token",
        L,
        sub(
            "                loan.handed = time.monotonic()\n",
            "                loan.handed = time.monotonic()\n                self._answer(fd, b\"r\")\n",
        ),
    ),
    (
        "a loan that starts pays nobody",
        L,
        sub(
            "            if self._back:\n                self._finish(self._back[0], paid_by=loan.number)\n            elif",
            "            if",
        ),
    ),
    ("nothing forgiven", L, sub("if self._idle >= IDLE_TICKS:", "if False:")),
    ("extra never taken back", L, sub("if self.extra and unread and", "if False and unread and")),
    ("a loan left out of the surplus", L, sub("return len(self._out) + self.extra", "return self.extra")),
    ("extra left out of the surplus", L, sub("return len(self._out) + self.extra", "return len(self._out)")),
    ("consent assumed", L, sub("return bool(os.read(self.consent, 1))", "return True")),
    (
        "consent assumed by the hook",
        F,
        sub("        if not self.of(context):\n            say(", "        if False:\n            say("),
    ),
    (
        "a farm error raised as the element's",
        F,
        sub(
            "            raise errors.SandboxError(\"The farm failed",
            "            return result\n            raise errors.SandboxError(\"The farm failed",
        ),
    ),
    ("a missing tree raised as nothing", F, sub("        if missing:", "        if False:")),
    ("forgiven on a busy host", L, sub("unread == 0 and idle else 0", "unread == 0 else 0")),
    (
        "a farm token kept until the payment",
        L,
        sub("len(self._out) - len(self._back) < self.farm", "len(self._out) < self.farm"),
    ),
    ("the fallback left to recc", K, sub('setenv("RECC_FALLBACK_TO_LOCAL", "", 1);', ';')),
    (
        "the farm's table read without the flag",
        "tools/jobserver/bst_patch.py",
        sub("FARM) if farm else None", "FARM)"),
    ),
    (
        "the wrapper mounted with no socket",
        "tools/native_trace/bwrap_shim.py",
        sub("or not recc or not os.path.exists(socket)", "or not recc"),
    ),
]
only = sys.argv[1:]
for name, path, f in muts:
    if only and not any(o in name for o in only):
        continue
    p = f"{M}/{path}"
    keep = open(p).read()
    try:
        new = f(keep)
    except Exception as e:
        print("CANNOT", name, e)
        continue
    open(p, "w").write(new)
    try:
        r = subprocess.run(
            [sys.executable, "-m", "pytest", "-q", "-n", "3", "-p", "no:cacheprovider", *T],
            cwd=M,
            capture_output=True,
            text=True,
            env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "PYTHONPATH": M},
        )
    finally:
        open(p, "w").write(keep)
    red = sorted(
        {
            re.sub(r"\[.*", "", l.split("::")[1].split(" - ")[0])
            for l in r.stdout.splitlines()
            if l.startswith(("FAILED", "ERROR")) and "::" in l
        }
    )
    print(f"{name} | {r.stdout.strip().splitlines()[-1].strip('= ')} | {', '.join(red)}", flush=True)
