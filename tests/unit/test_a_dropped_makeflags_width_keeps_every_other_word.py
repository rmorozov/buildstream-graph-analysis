"""UX-1852: a -j the make wrapper drops from a command-line MAKEFLAGS value is `-` where it stood, run on real makes
(4.2.1, 4.3, 4.4.1) under a pool of 4: I1 make forces no width, I2 the rewrite changes only -j."""

import os
import re
import shlex
import shutil
import subprocess

import pytest

from tests import jobserver_peak
from tools import compat_clients, nix_store_fetch

pytestmark = pytest.mark.timeout(600)
WRAPPERS = jobserver_peak.WRAPPERS
VERSIONS = {
    "4.4.1": lambda: compat_clients.PINS["make"][0],
    "4.2.1": lambda: nix_store_fetch.PINS["x86_64"]["paths"]["make-4.2"]["store_path"],
}
#: A sub-make re-encodes the switches it decoded: its recipe's MAKEFLAGS is make's reading, not the command line's text.
INNER = """.PHONY: all leaf $(T)
T := $(addprefix t,1 2 3 4 5 6)
all:
\t+@$(MAKE) --no-print-directory -f inner.mk leaf
leaf: $(T)
$(T):
\t@echo "$@ [$$MAKEFLAGS]" >> $(LOG)
"""
#: bga_run_make's decision, its relay's MAKEFLAGS less every -j word; the rewrite and the reading go to $OUT.
RUNNER = """real=$1; shift
. "$WRAPPERS/_common.sh"
if bga_make_scan "$@"; then
    case $bga_mw in
        unlimited | [2-9] | [1-9][0-9] | [1-9][0-9][0-9] | [1-9][0-9][0-9][0-9] | [1-9][0-9][0-9][0-9][0-9] | [1-9][0-9][0-9][0-9][0-9][0-9])
            eval "set -- $(bga_make_refs "$@")"
            if [ "$bga_mw" != unlimited ]; then
                mf= past=
                for w in $MAKEFLAGS; do case $past$w in --) past=1 mf="$mf $w" ;; -j*) ;; *) mf="$mf $w" ;; esac; done
                MAKEFLAGS=$mf
            fi ;;
    esac
fi
{ printf '%s|%s|' "$bga_mw" "$bga_unread"; for a do printf '[%s]' "$a"; done; } > "$OUT"
exec "$real" "$@"
"""
#: Round 203's R2 and its neighbours: a first word make expands, then reads as switches; a dropped first -j.
CELLS = {
    "R2": ["MAKEFLAGS=$(J) -j8", "J=-n"],
    "R2 a letter": ["MAKEFLAGS=$(J) -j8", "J=n"],
    "R2 braces": ["MAKEFLAGS=${J} -j8", "J=-n"],
    "R2 an append": ["MAKEFLAGS+=$(J) -j8", "J=-n"],
    "a backslash dash": ["MAKEFLAGS=\\-n -j8"],
    "F4": ["MAKEFLAGS=-j8 t X=y"],
    "a first word": ["MAKEFLAGS=j8 n"],
    "a cluster": ["MAKEFLAGS=kj8"],
    "a separate value": ["MAKEFLAGS=-j 8 -n"],
    "an emptied append": ["MAKEFLAGS+=-j8"],
    "a dry run after it": ["MAKEFLAGS=-k -j8 -n"],
}


def _makes(factory):
    out = {"4.3": shutil.which("make")}
    for version, store in VERSIONS.items():
        saved = compat_clients.PINS["make"]
        compat_clients.PINS["make"] = (store(), "bin/make")
        try:
            out[version] = jobserver_peak.client("make")
        finally:
            compat_clients.PINS["make"] = saved
    return out


@pytest.fixture(scope="module")
def makes(tmp_path_factory):
    found = _makes(tmp_path_factory)
    if not found["4.3"] or "4.3" not in subprocess.run([found["4.3"], "-v"], capture_output=True, text=True).stdout:
        found.pop("4.3")
    return found


def _run(make, words, gnu, where, pooled, runner=True):
    """`(recipes, rc, stderr, out)` of the inner make: under `make -j4`, through the runner, or alone as written."""
    where.mkdir()
    (where / "inner.mk").write_text(INNER)
    (where / "run.sh").write_text(RUNNER)
    log, out = where / "log", where / "out"
    argv = ["--no-print-directory", "-f", "inner.mk", f"LOG={log}", *words]
    env = {k: v for k, v in os.environ.items() if k not in ("MAKEFLAGS", "GNUMAKEFLAGS", "MAKELEVEL", "MFLAGS")}
    env.update(WRAPPERS=str(WRAPPERS), OUT=str(out))
    if gnu is not None:
        env["GNUMAKEFLAGS"] = gnu
    if pooled:
        inner = " ".join(shlex.quote(w) for w in [*(["dash", "run.sh"] if runner else []), make, *argv])
        inner = inner.replace("$", "$$")
        (where / "outer.mk").write_text(f"all:\n\t+@{inner}\n")
        proc = subprocess.run([make, "-j4", "-f", "outer.mk"], cwd=where, env=env, capture_output=True, text=True)
    else:
        proc = subprocess.run([make, *argv], cwd=where, env=env, capture_output=True, text=True)
    recipes = sorted(log.read_text().splitlines()) if log.exists() else []
    return recipes, proc.returncode, proc.stderr, out.read_text() if out.exists() else ""


def _flags(recipes):
    """Each recipe's target and the sub-make's switches: letters less `j`, words less -j and the auth, and the
    command line's variables less the (GNU)MAKEFLAGS ones, whose text is what the rewrite changes."""
    seen = []
    for line in recipes:
        target, _, flags = line.partition(" ")
        words = [w for w in re.split(r"(?<!\\) ", flags.strip("[]")) if w]
        cut = words.index("--") if "--" in words else len(words)
        letters = re.sub("j[0-9]*", "", words[0]) if words and words[0][0] != "-" else ""
        switches = [w for w in words[bool(letters) : cut] if not re.match(r"-j|--jobserver-", w)]
        made = [w for w in words[cut + 1 :] if not re.match(r"(GNU)?MAKEFLAGS|LOG=", w)]
        seen.append((target, "".join(sorted(letters)), switches, made))
    return seen


def _forced(stderr):
    """The width make's own line says the inner make forced: `-jN` on 4.2.1, `unlimited` for 4.3's `-j0`."""
    hit = re.search(r"^make\[1\]: warning: -j([0-9]+|N) forced in", stderr, re.M)
    return None if not hit else "unlimited" if hit[1] == "0" else hit[1]


@pytest.mark.parametrize("case", CELLS, ids=str)
def test_a_dropped_makeflags_width_keeps_every_other_word(case, makes, tmp_path):
    words = CELLS[case]
    for version, make in makes.items():
        wrapped = _run(make, words, None, tmp_path / f"{version}-wrapped", pooled=True)
        original = _run(make, words, None, tmp_path / f"{version}-original", pooled=True, runner=False)
        where = f"{version} {case}: {wrapped[3]}\n{wrapped[2]}\n{original}"
        assert wrapped[3].startswith("8|"), f"relayed {where}"
        # UX-1843: 4.3 re-applies the inherited -j4 past any command-line `+=`, on the pool's auth.
        appended = version == "4.3" and any("+=" in w for w in words)
        assert _forced(wrapped[2]) in ((None, "4") if appended else (None,)), f"I1 {where}"
        assert len(wrapped[0]) == len(original[0]), f"I2 recipes {where}"
        assert (wrapped[1] == 0) == (original[1] == 0), f"I2 rc {where}"
        assert _flags(wrapped[0]) == _flags(original[0]), f"I2 flags {where}"
