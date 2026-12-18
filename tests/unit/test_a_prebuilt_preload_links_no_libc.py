"""UX-2018: the prebuilt preloads link no libc, so one wheel per architecture serves glibc and musl sandboxes."""

import json
import os
import shutil
import struct
import subprocess
import sys
import zipfile

import pytest

from tools.native_trace import prebuilt

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
CC = shutil.which("cc") or shutil.which("gcc")
needs_cc = pytest.mark.skipif(CC is None, reason="no C compiler on PATH")
GLIBC_HOST = CC is not None and prebuilt.libc_path([CC]) is not None
needs_glibc = pytest.mark.skipif(not GLIBC_HOST, reason="no glibc on this host")
ARCH = os.uname().machine


def _src(tmp_path, hook="#include <stdlib.h>\nvoid *f(void){return malloc(1);}\n"):
    src = tmp_path / "src"
    src.mkdir()
    (src / "hook.c").write_text(hook)
    (src / "jsgate.c").write_text("int g(void){return 0;}\n")
    (src / "spine.c").write_text("int main(void){return 0;}\n")
    (src / "token.c").write_text("int main(void){return 0;}\n")
    (src / "trust.h").write_text("")
    return str(src)


def _binds_now(path):
    """DF_BIND_NOW in DT_FLAGS or DF_1_NOW in DT_FLAGS_1: a symbol the sandbox's libc lacks fails the load, not a call."""
    data = open(path, "rb").read()
    end, sections = prebuilt.elf_sections(data)
    fmt = end + "qQ"
    tags = {}
    for sec in (s for s in sections if s[1] == prebuilt.SHT_DYNAMIC):
        for off in range(sec[4], sec[4] + sec[5], 16):
            tag, val = struct.unpack_from(fmt, data, off)
            tags[tag] = val
    return bool(tags.get(30, 0) & 0x8 or tags.get(0x6FFFFFFB, 0) & 0x1)


def _links(path):
    data = open(path, "rb").read()
    parsed = prebuilt.elf_sections(data)
    return [*prebuilt.dt_needed(data, *parsed), *prebuilt.verneed_labels(data, *parsed)]


@needs_cc
@needs_glibc
class TestTheBuildLinksNoLibc:
    def test_the_real_preloads_need_no_library_and_no_symbol_version(self, tmp_path):
        stamp = prebuilt.build(str(tmp_path), [CC])
        assert (_links(tmp_path / "hook.so"), _links(tmp_path / "jsgate.so")) == ([], [])
        assert _binds_now(tmp_path / "hook.so") and _binds_now(tmp_path / "jsgate.so")
        assert stamp["libc"] == "neutral" and stamp["binaries"]["hook.so"] == prebuilt.sha256(tmp_path / "hook.so")

    def test_a_preload_that_links_libc_is_refused(self, tmp_path):
        so = tmp_path / "linked.so"
        source = "#include <stdlib.h>\nvoid *f(void){return malloc(1);}\n"
        subprocess.run([CC, "-shared", "-fPIC", "-o", str(so), "-x", "c", "-"], input=source, text=True, check=True)
        with pytest.raises(RuntimeError, match="must link no libc"):
            prebuilt.neutral_fields(str(so))

    def test_a_musl_build_host_is_refused(self, tmp_path, monkeypatch):
        monkeypatch.setattr(prebuilt, "libc_path", lambda cc: None)
        monkeypatch.setattr(prebuilt, "headers_glibc", lambda cc: None)
        with pytest.raises(RuntimeError, match="on glibc"):
            prebuilt.build(str(tmp_path / "out"), [CC], _src(tmp_path))
        assert not (tmp_path / "out" / prebuilt.STAMP).exists()


@needs_cc
@needs_glibc
class TestACompatBindingIsRefused:
    def test_a_name_glibc_binds_to_a_compat_version_is_refused_until_judged(self, tmp_path, monkeypatch):
        if not prebuilt.compat_bound({"realpath"}, prebuilt.libc_path([CC])):
            pytest.skip("this architecture's glibc has one realpath")
        monkeypatch.setattr(prebuilt, "COMPAT_SAFE", prebuilt.COMPAT_SAFE - {"realpath"})
        hook = "#include <limits.h>\n#include <stdlib.h>\nchar b[PATH_MAX];\nchar *f(const char *p){return realpath(p, b);}\n"
        with pytest.raises(RuntimeError, match=r"\['realpath'\] bind glibc's compat"):
            prebuilt.build(str(tmp_path / "out"), [CC], _src(tmp_path, hook))

    def test_the_shipped_preloads_bind_no_unsafe_compat_name(self, tmp_path):
        prebuilt.build(str(tmp_path), [CC])  # raises on one

    def test_the_real_preloads_link_only_names_musl_1_1_exports(self, tmp_path):
        # UX-2225: hook.c binds plain strtol, so glibc >= 2.38 headers no longer pull in __isoc23_*.
        assert prebuilt.build(str(tmp_path), [CC])["musl_lacks"] == []


@needs_cc
@needs_glibc
class TestTheMuslFloorIsEarnedBySymbols:
    def test_names_musl_exports_keep_the_musl_floor(self, tmp_path):
        assert prebuilt.build(str(tmp_path / "out"), [CC], _src(tmp_path))["musl"] == prebuilt.MUSL_FLOOR

    def test_one_name_musl_lacks_drops_it(self, tmp_path):
        hook = (
            "extern long __isoc23_strtol(const char *, char **, int);\nlong f(void){return __isoc23_strtol(0, 0, 0);}\n"
        )
        stamp = prebuilt.build(str(tmp_path / "out"), [CC], _src(tmp_path, hook))
        assert (stamp["musl"], stamp["musl_lacks"]) == (None, ["__isoc23_strtol"])


class TestTheTagNamesBothLibcs:
    @pytest.mark.parametrize(
        "stamp, tag",
        [
            ({"libc": "neutral", "glibc": "2.17", "musl": "1.1"}, "manylinux_2_17_x86_64.musllinux_1_1_x86_64"),
            ({"libc": "neutral", "glibc": "2.39", "musl": None}, "manylinux_2_39_x86_64"),
            ({"libc": "glibc", "glibc": "2.17", "musl": None}, "linux_x86_64"),
        ],
    )
    def test_the_stamp_names_the_tags(self, tmp_path, stamp, tag):
        (tmp_path / prebuilt.STAMP).write_text(json.dumps(stamp))
        assert prebuilt.wheel_platform("linux_x86_64", str(tmp_path)) == tag


@needs_cc
@needs_glibc
class TestFindTakesANeutralStampOnly:
    @pytest.mark.parametrize(
        "libc, musl, host, found",
        [
            ("neutral", "1.1", "musl", True),
            ("neutral", None, "musl", False),
            ("neutral", None, "glibc", True),
            ("glibc", None, "glibc", False),
            (None, None, "glibc", False),
        ],
    )
    def test_a_stamp_is_used_where_its_preloads_load(self, tmp_path, monkeypatch, libc, musl, host, found):
        prebuilt.build(str(tmp_path), [CC])
        stamp = {k: v for k, v in json.loads((tmp_path / prebuilt.STAMP).read_text()).items() if k != "libc"}
        (tmp_path / prebuilt.STAMP).write_text(json.dumps({**stamp, "musl": musl, **({"libc": libc} if libc else {})}))
        monkeypatch.setattr(prebuilt, "host_libc", lambda: host)
        assert (prebuilt.find("hook.so", str(tmp_path)) is not None) == found


def test_a_neutral_hook_loads_ahead_of_libdl():
    # musl reads libdl.so.2 as its own libc: ahead of the hook it would bind every interposed call first.
    assert prebuilt.preload("/b/hook.so", True) == "/b/hook.so libdl.so.2"
    assert prebuilt.preload("/b/hook.so", False) == "/b/hook.so"


@needs_cc
@needs_glibc
class TestTheNeutralHookRecordsThreadsAndForks:
    def test_every_exec_from_threads_and_a_fork_has_its_start_and_end(self, tmp_path):
        prebuilt.build(str(tmp_path), [CC])
        log = tmp_path / "trace.log"
        script = (
            "import os, subprocess, threading\n"
            "ts = [threading.Thread(target=subprocess.call, args=(['true'],)) for _ in range(4)]\n"
            "[t.start() for t in ts]; [t.join() for t in ts]\n"
            "pid = os.fork()\n"
            "if pid == 0: os.execvp('echo', ['echo', 'child'])\n"
            "os.waitpid(pid, 0)\n"
        )
        env = {**os.environ, "LD_PRELOAD": prebuilt.preload(str(tmp_path / "hook.so"), True), "BST_TRACE_LOG": str(log)}
        run = subprocess.run([sys.executable, "-c", script], env=env, capture_output=True, text=True, timeout=60)
        assert run.returncode == 0 and "preloaded" not in run.stderr, run.stderr
        rows = log.read_text().splitlines()
        for kind in ("START", "END"):
            assert sum(r.startswith(kind) and r.endswith("cmd=true") for r in rows) == 4, rows
            assert sum(r.startswith(kind) and r.endswith("cmd=echo child") for r in rows) == 1, rows


@needs_cc
class TestTheBuiltWheelIsTaggedByItsOwnStamp:
    def test_the_wheel_name_and_its_stamp_agree(self, tmp_path):
        src = tmp_path / "src"
        ignore = shutil.ignore_patterns("__pycache__", "*.pyc", "prebuilt")
        for name in ("bga", "tools"):
            shutil.copytree(os.path.join(ROOT, name), src / name, ignore=ignore)
        for name in ("pyproject.toml", "setup.py", "README.md"):
            shutil.copy2(os.path.join(ROOT, name), src / name)
        env = {**os.environ, "BGA_HOOK": "prebuilt"}
        cmd = [sys.executable, "-m", "pip", "wheel", "-q", "--no-deps", "-w", str(tmp_path / "out"), str(src)]
        subprocess.run(cmd, env=env, check=True, capture_output=True)
        (wheel,) = (tmp_path / "out").glob("*.whl")
        with zipfile.ZipFile(wheel) as zf:
            stamp = json.loads(zf.read(next(n for n in zf.namelist() if n.endswith("prebuilt/stamp.json"))))
        tag = f"manylinux_2_{stamp['glibc'].split('.')[1]}_{ARCH}"
        tag += f".musllinux_1_1_{ARCH}" if stamp["musl"] else ""
        assert wheel.name.endswith(f"-py3-none-{tag}.whl"), (wheel.name, stamp)


def _floor_of(tmp_path, hook):
    return prebuilt.build(str(tmp_path / "out"), [CC], _src(tmp_path, hook))["glibc"]


def _defines(name):
    return prebuilt.symbol_floor({name}, prebuilt.libc_path([CC])) is not None


@needs_cc
@needs_glibc
class TestTheGlibcFloorIsReadFromTheNames:
    """UX-2225: the stamp's glibc is the newest first version among the names the preloads need, not the host's."""

    def test_names_every_glibc_has_stamp_the_floor(self, tmp_path):
        assert _floor_of(tmp_path, "#include <stdlib.h>\nvoid *f(void){return malloc(1);}\n") == prebuilt.GLIBC_FLOOR

    def test_a_c23_name_raises_it_to_2_38(self, tmp_path):
        hook = (
            "extern long __isoc23_strtol(const char *, char **, int);\nlong f(void){return __isoc23_strtol(0, 0, 0);}\n"
        )
        assert _floor_of(tmp_path, hook) == ("2.38" if _defines("__isoc23_strtol") else prebuilt.GLIBC_FLOOR)

    def test_the_shipped_hook_reads_numbers_without_the_c23_names(self, tmp_path):
        prebuilt.build(str(tmp_path), [CC])
        data = (tmp_path / "hook.so").read_bytes()
        names = set(prebuilt.undefined_symbols(data, *prebuilt.elf_sections(data)))
        assert "strtol" in names and not {n for n in names if n.startswith("__isoc23_")}

    def test_without_a_libc_the_headers_decide(self, tmp_path, monkeypatch):
        monkeypatch.setattr(prebuilt, "libc_path", lambda cc: None)
        monkeypatch.setattr(prebuilt, "headers_glibc", lambda cc: (2, 24))
        assert _floor_of(tmp_path, "int f(void){return 0;}\n") == "2.24"

    def test_the_build_hosts_own_glibc_is_not_read(self, tmp_path, monkeypatch):
        monkeypatch.setattr(os, "confstr", lambda name: "glibc 9.99")
        assert _floor_of(tmp_path, "int f(void){return 0;}\n") == prebuilt.GLIBC_FLOOR


@needs_cc
@needs_glibc
class TestFindRefusesAPreloadItDidNotBuild:
    """UX-2225: a hook.so beside a stamp that still matches hook.c is used only if it is the one built and neutral."""

    def _linked(self, tmp_path):
        so = tmp_path / "linked.so"
        subprocess.run([CC, "-shared", "-fPIC", "-o", str(so), "-x", "c", "-"], input="#include <stdlib.h>\nvoid *f(void){return malloc(1);}\n",
                       text=True, check=True)  # fmt: skip
        return so

    def test_the_built_hook_is_found(self, tmp_path):
        prebuilt.build(str(tmp_path / "pb"), [CC])
        assert prebuilt.find("hook.so", str(tmp_path / "pb")) is not None

    def test_a_swapped_neutral_hook_is_refused(self, tmp_path):
        prebuilt.build(str(tmp_path / "pb"), [CC])
        prebuilt.build(str(tmp_path / "other"), [CC], _src(tmp_path))
        shutil.copy2(tmp_path / "other" / "hook.so", tmp_path / "pb" / "hook.so")
        assert prebuilt.find("hook.so", str(tmp_path / "pb")) is None

    def test_a_linked_hook_is_refused_even_with_its_digest_stamped(self, tmp_path):
        prebuilt.build(str(tmp_path / "pb"), [CC])
        shutil.copy2(self._linked(tmp_path), tmp_path / "pb" / "hook.so")
        stamp = json.loads((tmp_path / "pb" / prebuilt.STAMP).read_text())
        stamp["binaries"]["hook.so"] = prebuilt.sha256(tmp_path / "pb" / "hook.so")
        (tmp_path / "pb" / prebuilt.STAMP).write_text(json.dumps(stamp))
        assert prebuilt.find("hook.so", str(tmp_path / "pb")) is None


@needs_cc
@needs_glibc
class TestACompiledHookNamesItsGlibc:
    def test_a_linked_hook_names_its_newest_version_and_a_neutral_one_none(self, tmp_path):
        linked = tmp_path / "hook.so"
        subprocess.run(prebuilt.hook_argv([CC], str(linked)), check=True, capture_output=True)
        labels = [prebuilt.glibc_version(lb) for lb in _links(linked) if lb.startswith("GLIBC_")]
        assert prebuilt.needs_glibc(str(linked)) == ".".join(map(str, max(labels)))
        prebuilt.build(str(tmp_path / "pb"), [CC])
        assert prebuilt.needs_glibc(str(tmp_path / "pb" / "hook.so")) is None
