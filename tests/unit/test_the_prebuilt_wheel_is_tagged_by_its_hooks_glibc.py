"""UX-1521: the prebuilt wheel's `manylinux_2_<minor>` tag is the glibc its hook's symbol table names."""

import json
import os
import re
import shutil
import subprocess
import sys
import zipfile

import pytest

from tools.native_trace import prebuilt

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
CC = shutil.which("cc") or shutil.which("gcc")
needs_cc = pytest.mark.skipif(CC is None, reason="no C compiler on PATH")
needs_objdump = pytest.mark.skipif(shutil.which("objdump") is None, reason="no objdump on PATH")


def objdump_floor(path):
    """The highest GLIBC_x.y `objdump -T` names, as "x.y"."""
    out = subprocess.run(["objdump", "-T", path], capture_output=True, text=True, check=True).stdout
    versions = {tuple(map(int, m.split("."))) for m in re.findall(r"GLIBC_(\d+(?:\.\d+)+)", out)}
    return ".".join(map(str, max(versions)))


@needs_cc
@needs_objdump
class TestBuildStampsWhatTheSymbolTableNames:
    def test_the_stamp_is_the_highest_glibc_version_objdump_names(self, tmp_path):
        stamp = prebuilt.build(str(tmp_path), [CC])
        assert stamp["glibc"] == objdump_floor(str(tmp_path / "hook.so"))
        assert prebuilt.read_stamp(str(tmp_path))["glibc"] == stamp["glibc"]

    def test_a_hook_needing_less_stamps_less(self, tmp_path):
        # Same build(), a source whose only libc symbol is old: a constant stamp cannot satisfy both tests.
        src = tmp_path / "src"
        src.mkdir()
        (src / "hook.c").write_text("#include <stdlib.h>\nvoid *f(void){return malloc(1);}\n")
        (src / "spine.c").write_text("int main(void){return 0;}\n")
        stamp = prebuilt.build(str(tmp_path / "out"), [CC], str(src))
        assert stamp["glibc"] == objdump_floor(str(tmp_path / "out" / "hook.so"))
        assert tuple(map(int, stamp["glibc"].split("."))) < (2, 17)


class TestTheTagFollowsTheStamp:
    @pytest.mark.parametrize("glibc, tag", [("2.17", "manylinux_2_17_x86_64"), ("2.28", "manylinux_2_28_x86_64")])
    def test_a_stamped_glibc_becomes_the_manylinux_tag(self, tmp_path, glibc, tag):
        (tmp_path / "stamp.json").write_text(json.dumps({"glibc": glibc}))
        assert prebuilt.wheel_platform("linux_x86_64", str(tmp_path)) == tag

    @pytest.mark.parametrize("glibc", ["2.3.4", "2.4"])
    def test_a_hook_needing_less_than_2_5_is_tagged_manylinux_2_5(self, tmp_path, glibc):
        # pip lists no manylinux tag below 2_5, so manylinux_2_3 would never install.
        (tmp_path / "stamp.json").write_text(json.dumps({"glibc": glibc}))
        assert prebuilt.wheel_platform("linux_x86_64", str(tmp_path)) == "manylinux_2_5_x86_64"

    def test_a_stamp_without_glibc_keeps_the_linux_tag(self, tmp_path):
        (tmp_path / "stamp.json").write_text(json.dumps({"glibc": None}))
        assert prebuilt.wheel_platform("linux_x86_64", str(tmp_path)) == "linux_x86_64"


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
        minor = stamp["glibc"].split(".")[1]
        assert wheel.name.endswith(f"-py3-none-manylinux_2_{minor}_{os.uname().machine}.whl"), (wheel.name, stamp)
