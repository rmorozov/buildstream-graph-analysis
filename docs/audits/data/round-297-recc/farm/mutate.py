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
B = "tools/jobserver/bst_patch.py"
TR = "tools/bst_native_build_tracer.py"


def sub(a, b=""):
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

    def _hung_up''',
        '''refused=True)
            _append_row(self.ledger_path, row | {"t": time.time()})

    def _hung_up''',
    )(s)


def inside(s):
    old = 'f"{self.tickets_path}.farm"'
    assert s.count(old) == 3, s.count(old)
    return s.replace(old, 'f"{self._scratch}/farm"').replace(
        "        if not spec.farm:\n            return None\n",
        "        if not spec.farm:\n            return None\n        self._scratch = spec.scratch\n",
    )


muts = [
    ("the row after the byte", L, late),
    ("no debt on a closed connection", L, sub("loan.fd, self.gone = None, self.gone + 1", "loan.fd = None")),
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
    ("extra never taken back", L, sub("if self.extra and unread and", "if False and unread and")),
    (
        "a loan left out of the surplus",
        L,
        sub("return len(self._out) + self.extra + self.gone", "return self.extra + self.gone"),
    ),
    (
        "extra left out of the surplus",
        L,
        sub("return len(self._out) + self.extra + self.gone", "return len(self._out) + self.gone"),
    ),
    (
        "gone left out of the surplus",
        L,
        sub("return len(self._out) + self.extra + self.gone", "return len(self._out) + self.extra"),
    ),
    ("gone left out of the books", L, sub(', "gone": self.gone}', "}")),
    (
        "gone collected from a survivor",
        L,
        sub(
            "        if self.gone and over > 0:\n            self.gone -= len(_read_tokens(self.vault, min(over, self.gone)))\n",
            "        if self.gone:\n            self.gone -= len(_read_tokens(self.vault, self.gone))\n",
        ),
    ),
    ("gone collected beside loans out", L, sub("- pool - len(self._out) - self.extra", "- pool - self.extra")),
    ("gone never collected", L, sub("            self._collect(pool)\n")),
    (
        "the stop takes more than the surplus",
        L,
        sub("over = max((_count_tokens(self.vault) or 0) - pool, 0)", "over = _count_tokens(self.vault) or 0"),
    ),
    (
        "a client that left waits on",
        L,
        sub('        self._finish(loan, {"event": "owed"})\n', "        self._back.append(loan)\n"),
    ),
    ("consent assumed", L, sub("return bool(os.read(self.consent, 1))", "return True")),
    (
        "consent assumed by the hook",
        F,
        sub("        if not self.of(context):\n            say(", "        if False:\n            say("),
    ),
    ("a failure recorded as the element's", F, sub("        if ran is not None:\n", "        if False:\n")),
    ("bst's record not wrapped", F, sub("    element._Element__set_build_result = set_build_result\n")),
    ("a success raised too", F, sub("ran = None if success else farm.ran.get", "ran = farm.ran.get")),
    (
        "a retry blamed for the last try",
        F,
        sub("        farm.ran.pop(self._get_full_name(), None)  # a retry's own commands alone\n"),
    ),
    (
        "the exit code raised where it is read",
        F,
        sub(
            "        return stock_execute(self, action, flags)\n\n    @functools.wraps(stock_result)",
            "        result = stock_execute(self, action, flags)\n        if result.exit_code:\n            raise errors.SandboxError(\"Command failed\")\n        return result\n\n    @functools.wraps(stock_result)",
        ),
    ),
    (
        "a cached failure that raises as it is read",
        F,
        sub(
            "    element._Element__set_build_result = set_build_result\n",
            "    element._Element__set_build_result = set_build_result\n    element._get_build_result = lambda self: set_build_result(self, *self._Element__build_result)\n",
        ),
    ),
    ("a missing tree raised as nothing", F, sub("        if missing:", "        if False:")),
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
    ("the farm not handed to the pool", TR, sub("                farm=jobserver_farm,  # UX-3182\n")),
    ("the flag not handed to the build", TR, sub("                jobserver_farm=args.jobserver_farm,\n")),
    ("the farm's hooks not installed", B, sub("        if route is not None:\n", "        if False:\n")),
    ("the farm's line not said", TR, sub('                say_farm(report["jobserver_pool"])  # UX-3182\n')),
    (
        "the newest loan paid first",
        L,
        sub("self._finish(self._back[0], paid_by", "self._finish(self._back[-1], paid_by"),
    ),
    ("pressure lengthens nothing", C, sub("lambda: psi_mem_over or self._no_memory()", "lambda: self._no_memory()")),
    (
        "no memory for one more lengthens nothing",
        C,
        sub("lambda: psi_mem_over or self._no_memory()", "lambda: psi_mem_over"),
    ),
    (
        "extra taken back while a loan waits",
        L,
        sub("if self.extra and unread and not self._back and", "if self.extra and unread and"),
    ),
    (
        "an ask handed back stays queued",
        L,
        sub(
            "                self._want = [ask for ask in self._want if ask[0] != fd]\n                self._answer",
            "                self._answer",
        ),
    ),
    (
        "nothing settled at the stop",
        C,
        sub(
            "            self._lending(\"settle\", self.pool)  # after the audit: a dead relay's refund can be a lent token\n"
        ),
    ),
    (
        "a stop that does not wait for the lender",
        C,
        sub('self.stopped = self._lending("ended", 2 * _STOP_GRACE_S) is not False and self.stopped', "pass"),
    ),
    (
        "the lender's thread owns no descriptor",
        "tools/jobserver/shutdown.py",
        sub('"_audit_thread", "_lend_thread")', '"_audit_thread")'),
    ),
    (
        "the lender's tokens left out of _cut_short",
        "tools/jobserver/_io.py",
        sub('row["pool"] + row.get("loans", 0) + row.get("extra", 0) + row.get("gone", 0) -', 'row["pool"] -'),
    ),
    (
        "loans left out of _unseen",
        C,
        sub("unseen = self.pool + sum(self._lent_out().values()) -", "unseen = self.pool -"),
    ),
    (
        "a refused last row unsaid",
        L,
        sub("            self.unread = \"the ledger refused a loan's last row\"", "            pass"),
    ),
    ("a failed lender may balance", C, sub("if self.lender is not None and self.lender.unread:", "if False:")),
    ("the hook without a remote", F, sub("if not (farm.of(context) and self.re_remote):", "if not farm.of(context):")),
    ("no wait for the socket", F, sub("while not os.path.exists(self.socket) and time", "while False and time")),
    (
        "the build root not said",
        F,
        sub(
            "farm.here(self._get_element_name(), element_of(command.working_directory))",
            'farm.here(self._get_element_name(), "a.bst")',
        ),
    ),
    (
        "lent nothing by the element's name",
        "tools/jobserver/ledger.py",
        sub("if not roots & lent)", "if element not in lent)"),
    ),
    (
        "no reserve descriptor",
        L,
        sub(
            "        if error.errno in (errno.EMFILE, errno.ENFILE):\n            self._release()",
            "        if False:\n            self._release()",
        ),
    ),
    (
        "the reserve spent once",
        L,
        sub(
            "                self._reserve = os.open(self.directory, os.O_PATH | os.O_CLOEXEC)\n        if",
            "                pass\n        if",
        ),
    ),
    ("no word that a client is heard", K, sub("while (heard || mono_ms() < end)", "while (1)")),
    ("a fault a message", L, sub(' and fd not in self._faulted:', ':')),
    (
        "a socket that cannot open ends the tick",
        L,
        sub("            self._fail(error)\n            return\n", "            raise\n"),
    ),
    (
        "no PDEATHSIG",
        K,
        sub(
            "        prctl(PR_SET_PDEATHSIG, SIGKILL);\n        if (getppid() != me)\n            _exit(127);\n        int fd = fcntl(slot[1]",
            "        int fd = fcntl(slot[1]",
        ),
    ),
    ("a signal kept from recc", K, sub("            kill(child, sig);\n            until", "            until")),
    ("a signalled recc waited for without end", K, sub("if (ends && mono_ms() >= until)", "if (0)")),
    (
        "recc's death by a signal as a status",
        K,
        sub("    if (died)\n        reraise(died);\n", "    if (died)\n        return 128 + died;\n"),
    ),
    (
        "RECC_CONFIG_DIRECTORY that only switches on",
        K,
        sub(
            'if (dir && *dir && snprintf(path, sizeof path, "%s/recc.conf", dir)',
            'if (!on && dir && *dir && snprintf(path, sizeof path, "%s/recc.conf", dir)',
        ),
    ),
    ("the install's own recc.conf unread", K, sub("if (slash && snprintf", "if (0 && slash && snprintf")),
    (
        "nothing forgiven",
        L,
        sub("                if self._unpaid >= strained", "                if False and self._unpaid >= strained"),
    ),
    (
        "a busy or unread host forbids",
        L,
        sub(
            "            if self._back and unread == 0:\n",
            "            if self._back and unread == 0 and busy_cores is not None and busy_cores < 3:\n",
        ),
    ),
    (
        "memory that binds forbids",
        L,
        sub(
            "if self._unpaid >= strained or (calm and not scarce()):",
            "if calm and not scarce():",
        ),
    ),
    ("ticks with the host unread do not count", L, sub("self._unpaid += 1", "self._unpaid += busy_cores is not None")),
    ("a strained host waits as a calm one", L, sub("STRAINED_TICKS = 16 ", "STRAINED_TICKS = 2 ")),
    ("a link to recc is not followed", K, sub("realpath(recc, real) ? real : recc", "recc")),
    ("one core is never calm", L, sub("max(1, min(capacity - 1, pool))", "min(capacity - 1, pool)")),
    ("a payment does not set the count to 0", L, sub("if paid or not self._back:", "if not self._back:")),
    ("the count outlives those who waited", L, sub("if paid or not self._back:", "if paid:")),
    ("a client that left counts as a payment", L, sub(' and row["event"] != "owed"')),
    ("ticks count beside an unread token", L, sub("if self._back and unread == 0:", "if self._back:")),
    ("let go after one tick", L, sub("CALM_TICKS = (2, 16)", "CALM_TICKS = (1, 16)")),
    ("each let go as soon as the first, calm", L, sub("CALM_TICKS = (2, 16)", "CALM_TICKS = (2, 2)")),
    (
        "each let go as soon as the first, strained",
        L,
        sub("STRAINED_TICKS << (min(self.extra, 2) if idle else self.extra)", "STRAINED_TICKS"),
    ),
    ("a pool narrower than the host is calm while its jobs run", L, sub("min(capacity - 1, pool)", "capacity - 1")),
    ("the wait stops doubling", L, sub("if idle else self.extra)", "if idle else min(self.extra, 2))")),
    (
        "an idle host with no memory waits as a busy one",
        L,
        sub("(min(self.extra, 2) if idle else self.extra)", "self.extra"),
    ),
    (
        "a loan for a client that has left",
        L,
        sub("            if self._hung_up(fd):\n                continue  # `_hear` closes it\n"),
    ),
    ("a loan whose row was refused", L, sub("no row, no loan\n                continue\n", "no row, no loan\n")),
    (
        "a token the vault refused stays lent",
        L,
        sub("                self._finish(loan, refused=True)\n", "                pass\n"),
    ),
    (
        "the socket is seen before it listens",
        L,
        sub(
            "            server.listen(self.room + 1)\n            os.replace(self._path(\".new\"), self._path())  # who sees it can connect\n",
            "            os.replace(self._path(\".new\"), self._path())\n            server.listen(self.room + 1)\n",
        ),
    ),
    ("the consent FIFO in the sandbox's directory", "tools/jobserver/lifecycle.py", inside),
    ("the consent's name left to bst", B, sub('os.environ.pop(FARM_ENV, "")', 'os.environ.get(FARM_ENV, "")')),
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
