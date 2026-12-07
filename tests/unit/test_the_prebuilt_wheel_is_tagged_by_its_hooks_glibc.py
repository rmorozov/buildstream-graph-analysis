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
        (src / "token.c").write_text("int main(void){return 0;}\n")  # UX-1512: stamped beside the other two
        (src / "jsgate.c").write_text("int g(void){return 0;}\n")  # UX-1854
        stamp = prebuilt.build(str(tmp_path / "out"), [CC], str(src))
        assert stamp["glibc"] == objdump_floor(str(tmp_path / "out" / "hook.so"))
        assert tuple(map(int, stamp["glibc"].split("."))) < (2, 17)

    def test_a_gate_needing_more_than_the_hook_stamps_the_gates(self, tmp_path):
        # UX-1854: jsgate.so is preloaded beside hook.so, so the wheel's floor is the higher of the two.
        src = tmp_path / "src"
        src.mkdir()
        (src / "hook.c").write_text("#include <stdlib.h>\nvoid *f(void){return malloc(1);}\n")
        (src / "jsgate.c").write_text("#include <sys/random.h>\nlong g(char *b){return getrandom(b, 1, 0);}\n")
        (src / "spine.c").write_text("int main(void){return 0;}\n")
        (src / "token.c").write_text("int main(void){return 0;}\n")
        stamp = prebuilt.build(str(tmp_path / "out"), [CC], str(src))
        assert stamp["glibc"] == objdump_floor(str(tmp_path / "out" / "jsgate.so")) == "2.25"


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


@needs_cc
class TestANonNumericGlibcLabelIsAFloorToo:
    def test_a_dt_relr_hook_is_tagged_2_36_or_more(self, tmp_path):
        try:
            stamp = prebuilt.build(str(tmp_path), [CC, "-Wl,-z,pack-relative-relocs"])
        except RuntimeError:
            pytest.skip("the toolchain cannot link -z pack-relative-relocs")
        labels = set(prebuilt.verneed_labels(*_sections(tmp_path / "hook.so")))
        if "GLIBC_ABI_DT_RELR" not in labels:
            pytest.skip("the linker emits no GLIBC_ABI_DT_RELR need")
        assert tuple(map(int, stamp["glibc"].split("."))) >= (2, 36)
        minor = int(prebuilt.wheel_platform("linux_x86_64", str(tmp_path)).split("_")[2])
        assert minor >= 36

    def test_an_unknown_glibc_label_raises(self, tmp_path, monkeypatch):
        (tmp_path / "x.c").write_text("int f(void){return 0;}\n")
        subprocess.run([CC, "-shared", "-fPIC", "-o", str(tmp_path / "x.so"), str(tmp_path / "x.c")], check=True)
        monkeypatch.setattr(prebuilt, "verneed_labels", lambda *a: iter(["GLIBC_2.17", "GLIBC_ABI_FROM_THE_FUTURE"]))
        with pytest.raises(ValueError, match="GLIBC_ABI_FROM_THE_FUTURE"):
            prebuilt.glibc_floor(str(tmp_path / "x.so"))


class TestLabelVersion:
    @pytest.mark.parametrize(
        "label, want",
        [
            ("GLIBC_2.34", (2, 34)),
            ("GLIBC_2.3.4", (2, 3, 4)),
            ("GLIBC_ABI_DT_RELR", (2, 36)),
            ("GLIBC_PRIVATE", None),
            ("libm.so.6", None),
        ],
    )
    def test_each_label_maps_to_its_floor(self, label, want):
        assert prebuilt.label_version(label) == want

    def test_every_table_entry_is_a_glibc_version(self):
        assert all(k.startswith("GLIBC_ABI_") and v >= (2, 36) for k, v in prebuilt.GLIBC_ABI_LABELS.items())


def _sections(path):
    data = path.read_bytes()
    end, sections = prebuilt.elf_sections(data)
    return data, end, sections
