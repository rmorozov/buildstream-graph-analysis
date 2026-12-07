"""UX-1525: a hook linked against musl is stamped musl and tagged `musllinux_1_<minor>`, never `manylinux`; used only on its own libc."""

import json
import platform
import shutil
import subprocess

import pytest

from tools.native_trace import prebuilt

CC = shutil.which("cc") or shutil.which("gcc")
needs_cc = pytest.mark.skipif(CC is None, reason="no C compiler on PATH")
GLIBC_HOST = platform.libc_ver()[0] == "glibc"  # this interpreter's libc, which the host `cc` links too


def _stamp(tmp_path, **stamp):
    (tmp_path / "stamp.json").write_text(json.dumps(stamp))
    return str(tmp_path)


class TestTheTagFollowsTheLibc:
    @pytest.mark.parametrize("musl, tag", [("1.2.5", "musllinux_1_2_x86_64"), ("1.1.24", "musllinux_1_1_x86_64")])
    def test_a_musl_stamp_is_musllinux(self, tmp_path, musl, tag):
        assert prebuilt.wheel_platform("linux_x86_64", _stamp(tmp_path, libc="musl", glibc=None, musl=musl)) == tag

    def test_a_musl_stamp_is_never_manylinux_even_with_a_glibc_field(self, tmp_path):
        plat = prebuilt.wheel_platform("linux_x86_64", _stamp(tmp_path, libc="musl", glibc="2.17", musl="1.2.5"))
        assert plat == "musllinux_1_2_x86_64"

    def test_a_glibc_stamp_is_unchanged(self, tmp_path):
        plat = prebuilt.wheel_platform("linux_x86_64", _stamp(tmp_path, libc="glibc", glibc="2.17", musl=None))
        assert plat == "manylinux_2_17_x86_64"


@needs_cc
class TestBuildReadsTheLibcFromTheHook:
    def _stub_cc(self, tmp_path, soname):
        """A `cc` that links every `-shared` output against a stub carrying `soname`, as that libc's toolchain does."""
        stub_c = tmp_path / "stub.c"
        stub_c.write_text("int musl_stub(void){return 0;}\n")
        stub = tmp_path / soname
        cmd = [CC, "-shared", "-fPIC", "-nostdlib", f"-Wl,-soname,{soname}", "-o", str(stub), str(stub_c)]
        subprocess.run(cmd, check=True)
        script = tmp_path / "musl-cc"
        script.write_text(
            f'#!/bin/sh\ncase " $* " in *" -shared "*) exec {CC} -nostdlib "$@" -Wl,--no-as-needed {stub} ;; esac\nexec {CC} "$@"\n'
        )
        script.chmod(0o755)
        return [str(script)]

    def _src(self, tmp_path):
        src = tmp_path / "src"
        src.mkdir()
        (src / "hook.c").write_text("int f(void){return 0;}\n")
        (src / "spine.c").write_text("int main(void){return 0;}\n")
        (src / "token.c").write_text("int main(void){return 0;}\n")
        (src / "jsgate.c").write_text("int g(void){return 0;}\n")
        return str(src)

    @pytest.mark.parametrize("soname", ["libc.musl-x86_64.so.1", "libc.so"])
    def test_a_musl_linked_hook_is_stamped_musl_and_tagged_musllinux(self, tmp_path, monkeypatch, soname):
        monkeypatch.setattr(prebuilt, "musl_version", lambda cc: "1.2.5")  # the build host's loader, not this one
        out = tmp_path / "out"
        stamp = prebuilt.build(str(out), self._stub_cc(tmp_path, soname), self._src(tmp_path))
        data = (out / "hook.so").read_bytes()
        assert soname in prebuilt.dt_needed(data, *prebuilt.elf_sections(data))
        assert (stamp["libc"], stamp["glibc"], stamp["musl"]) == ("musl", None, "1.2.5")
        assert prebuilt.wheel_platform("linux_x86_64", str(out)) == "musllinux_1_2_x86_64"

    def test_a_glibc_soname_stamps_glibc_whatever_the_toolchains_musl_says(self, tmp_path, monkeypatch):
        monkeypatch.setattr(prebuilt, "musl_version", lambda cc: "1.2.5")
        stamp = prebuilt.build(str(tmp_path / "out"), self._stub_cc(tmp_path, "libc.so.6"), self._src(tmp_path))
        assert (stamp["libc"], stamp["musl"]) == ("glibc", None)

    def test_a_musl_hook_without_a_readable_version_is_refused(self, tmp_path, monkeypatch):
        # Untagged it would be `linux_<arch>`, which pip installs on glibc, where the hook cannot load.
        monkeypatch.setattr(prebuilt, "musl_version", lambda cc: None)
        with pytest.raises(RuntimeError, match="links musl"):
            prebuilt.build(str(tmp_path / "out"), self._stub_cc(tmp_path, "libc.so"), self._src(tmp_path))
        assert not (tmp_path / "out" / "stamp.json").exists()

    def test_the_host_hook_is_stamped_the_hosts_libc(self, tmp_path):
        stamp = prebuilt.build(str(tmp_path / "out"), [CC])
        tag = prebuilt.wheel_platform("linux_x86_64", str(tmp_path / "out"))
        if GLIBC_HOST:
            assert (stamp["libc"], stamp["musl"], tag.startswith("manylinux_2_")) == ("glibc", None, True)
        else:
            assert (stamp["libc"], tag.startswith("musllinux_1_")) == ("musl", True)


@needs_cc
class TestTheMuslVersionIsTheLoadersBanner:
    @pytest.mark.parametrize(
        "banner, want",
        [
            ("musl libc (x86_64)\\nVersion 1.2.5\\nDynamic Program Loader", "1.2.5"),
            ("uClibc ld.so\\nVersion 1.0.45", None),
        ],
    )
    def test_only_a_musl_banners_version_is_read(self, tmp_path, banner, want):
        loader = tmp_path / "libc.so"
        loader.write_text(f'#!/bin/sh\nprintf "{banner}\\n" >&2\nexit 1\n')
        loader.chmod(0o755)
        cc = tmp_path / "cc"
        cc.write_text(f"#!/bin/sh\necho {loader}\n")
        cc.chmod(0o755)
        assert prebuilt.musl_version([str(cc)]) == want

    def test_only_a_musl_toolchain_has_a_musl_version(self):
        assert (prebuilt.musl_version([CC]) is None) == GLIBC_HOST


def test_the_hosts_libc_is_the_interpreters():
    assert prebuilt.host_libc() == ("glibc" if GLIBC_HOST else "musl")


@needs_cc
class TestFindUsesOnlyThisHostsLibc:
    @pytest.mark.parametrize(
        "stamped, host, found",
        [
            ("musl", "glibc", False),
            ("glibc", "musl", False),
            (None, "musl", False),  # a stamp before UX-1525 is glibc's
            (None, "glibc", True),
            ("glibc", "glibc", True),
            ("musl", "musl", True),
        ],
    )
    def test_a_prebuilt_for_another_libc_is_not_used(self, tmp_path, monkeypatch, stamped, host, found):
        prebuilt.build(str(tmp_path), [CC])
        stamp = json.loads((tmp_path / "stamp.json").read_text())
        stamp.pop("libc")
        (tmp_path / "stamp.json").write_text(json.dumps({**stamp, **({"libc": stamped} if stamped else {})}))
        monkeypatch.setattr(prebuilt, "host_libc", lambda: host)
        assert (prebuilt.find("hook.so", str(tmp_path)) is not None) == found
