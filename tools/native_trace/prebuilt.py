"""UX-1373: the hook and spine a `BGA_HOOK=prebuilt` wheel carries, and whether they may be used.

Stdlib only: `setup.py` loads this file by path inside an isolated build
that has neither the package nor its dependencies. A prebuilt binary is
used only while the stamp's sha256 of its source matches the source
shipped beside it and the machine matches the one it was built on, so a
stale binary is never loaded (UX-11).
"""

import glob
import hashlib
import json
import os
import platform
import re
import shlex
import shutil
import struct
import subprocess

HERE = os.path.dirname(os.path.abspath(__file__))
PREBUILT_DIR = os.path.join(HERE, "prebuilt")
STAMP = "stamp.json"
SOURCES = {"hook.so": "hook.c", "spine": "spine.c", "bga-token": "token.c", "jsgate.so": "jsgate.c"}
CLIENT_DIR = os.path.join(os.path.dirname(HERE), "jobserver", "client")  # UX-1519: token.c, beside its wrappers
CLIENT_SOURCES = ("token.c", "jsgate.c")  # UX-1854: the gate beside the relay it starts
# UX-1374: `$CC` first, then these in order; any of them builds both.
CANDIDATES = ("cc", "gcc", "clang")
SHT_GNU_VERNEED = 0x6FFFFFFE
SHT_DYNAMIC, DT_NEEDED = 6, 1
# UX-1525: the DT_NEEDED soname that names each libc; upstream musl's is `libc.so`, Alpine's `libc.musl-<arch>.so.1`.
LIBC_SONAMES = (("glibc", re.compile(r"libc\.so\.6")), ("musl", re.compile(r"libc\.so|libc\.musl-\w+\.so\.1")))
# pip lists nothing below manylinux_2_5, so a hook needing 2.3.4 is tagged 2_5.
MANYLINUX_MIN_MINOR = 5
# Non-numeric GLIBC_ labels as the glibc that first defines them (DT_RELR: 2.36 NEWS; the others: absent from 2.39's libc.so.6, present in 2.40's).
GLIBC_ABI_LABELS = {"GLIBC_ABI_DT_RELR": (2, 36), "GLIBC_ABI_DT_X86_64_PLT": (2, 40), "GLIBC_ABI_GNU2_TLS": (2, 40)}
# (e_machine, EI_CLASS, EI_DATA) by `platform.machine()`: a cross or `-mx32` `$CC` exits 0, so the binary is asked.
ELF_TARGET = {
    "x86_64": (62, 2, 1),
    "aarch64": (183, 2, 1),
    "i686": (3, 1, 1),
    "armv7l": (40, 1, 1),
    "riscv64": (243, 2, 1),
    "ppc64le": (21, 2, 1),
    "s390x": (22, 2, 2),
}


def elf_target(path: str):
    """The ELF header's (e_machine, EI_CLASS, EI_DATA), or None when the file is not ELF."""
    try:
        with open(path, "rb") as fh:
            head = fh.read(20)
    except OSError:
        return None
    if len(head) < 20 or head[:4] != b"\x7fELF" or head[5] not in (1, 2):
        return None
    return int.from_bytes(head[18:20], "little" if head[5] == 1 else "big"), head[4], head[5]


def elf_sections(data: bytes):
    """(byte order, section headers) of an ELF image, or None; a header is (name, type, flags, addr, offset, size, link, info)."""
    if len(data) < 64 or data[:4] != b"\x7fELF" or data[4] not in (1, 2) or data[5] not in (1, 2):
        return None
    end = "<" if data[5] == 1 else ">"
    if data[4] == 2:
        (shoff,) = struct.unpack_from(end + "Q", data, 40)
        shentsize, shnum = struct.unpack_from(end + "HH", data, 58)
        fields = "IIQQQQII"
    else:
        (shoff,) = struct.unpack_from(end + "I", data, 32)
        shentsize, shnum = struct.unpack_from(end + "HH", data, 46)
        fields = "IIIIIIII"
    return end, [struct.unpack_from(end + fields, data, shoff + i * shentsize) for i in range(shnum)]


def verneed_labels(data: bytes, end: str, sections: list):
    """Every version label a `.gnu.version_r` section names."""
    for sec in sections:
        if sec[1] != SHT_GNU_VERNEED:
            continue
        strtab = sections[sec[6]][4]
        off = sec[4]
        for _ in range(sec[7]):
            _, cnt, _, aux, nxt = struct.unpack_from(end + "HHIII", data, off)
            aoff = off + aux
            for _ in range(cnt):
                _, _, _, name, anext = struct.unpack_from(end + "IHHII", data, aoff)
                yield data[strtab + name : data.index(b"\0", strtab + name)].decode("ascii", "replace")
                aoff += anext
            off += nxt


def glibc_floor(path: str):
    """The highest `GLIBC_x.y` in the ELF's `.gnu.version_r` as "x.y", or None (static, musl, no symbol versions).

    Read from the section headers, not `objdump -T`: a manylinux image or a bare build host need not carry binutils.
    """
    with open(path, "rb") as fh:
        data = fh.read()
    parsed = elf_sections(data)
    if parsed is None:
        return None
    found = [v for v in map(label_version, verneed_labels(data, *parsed)) if v]
    return ".".join(map(str, max(found))) if found else None


def dt_needed(data: bytes, end: str, sections: list):
    """Every DT_NEEDED soname a `.dynamic` section names, in order."""
    fmt = end + ("qQ" if data[4] == 2 else "iI")
    for sec in (s for s in sections if s[1] == SHT_DYNAMIC):
        strtab = sections[sec[6]][4]
        for off in range(sec[4], sec[4] + sec[5], struct.calcsize(fmt)):
            tag, val = struct.unpack_from(fmt, data, off)
            if tag == DT_NEEDED:
                yield data[strtab + val : data.index(b"\0", strtab + val)].decode("ascii", "replace")


def libc_fields(hook: str, cc: list, *preloads: str) -> dict:
    """The stamp's `libc` (by the soname `hook` links), `glibc` floor (the highest of `hook` and `preloads`) and `musl` version."""
    with open(hook, "rb") as fh:
        data = fh.read()
    parsed = elf_sections(data)
    names = dt_needed(data, *parsed) if parsed else ()
    libc = next((libc for name in names for libc, soname in LIBC_SONAMES if soname.fullmatch(name)), None)
    musl = musl_version(cc) if libc == "musl" else None
    if libc == "musl" and musl is None:  # untagged, pip would install it on glibc, where it cannot load
        raise RuntimeError(f"BGA_HOOK=prebuilt: hook.so links musl but {' '.join(cc)}'s libc.so names no musl version")
    floors = [floor for floor in map(glibc_floor, (hook, *preloads)) if floor]  # UX-1854: jsgate.so loads beside it
    glibc = max(floors, key=lambda floor: tuple(map(int, floor.split(".")))) if floors else None
    return {"libc": libc, "glibc": glibc, "musl": musl}


def host_libc():
    """`glibc` when confstr names one, `musl` when its loader is in /lib, else None."""
    try:
        if os.confstr("CS_GNU_LIBC_VERSION"):
            return "glibc"
    except (ValueError, OSError):
        pass
    return "musl" if glob.glob("/lib/ld-musl-*.so.1") else None


def musl_version(cc: list):
    """The musl `cc` links against, as "x.y.z", from its `libc.so` run as the loader; None when that is not musl."""
    try:
        lib = subprocess.run(
            [*cc, "-print-file-name=libc.so"], capture_output=True, text=True, timeout=30
        ).stdout.strip()
        banner = subprocess.run([lib], capture_output=True, text=True, timeout=10).stderr
    except (OSError, subprocess.TimeoutExpired):
        return None
    m = re.search(r"^Version (\d+\.\d+(?:\.\d+)?)", banner, re.M)
    return m.group(1) if m and banner.startswith("musl libc") else None


def label_version(label: str):
    """The (major, minor, ...) glibc a version label needs, None for a non-glibc label or GLIBC_PRIVATE; unknown GLIBC_ABI_* raises."""
    if not label.startswith("GLIBC_") or label == "GLIBC_PRIVATE":
        return None
    if label in GLIBC_ABI_LABELS:
        return GLIBC_ABI_LABELS[label]
    m = re.fullmatch(r"GLIBC_(\d+(?:\.\d+)+)", label)
    if m is None:
        raise ValueError(f"BGA_HOOK=prebuilt: unknown glibc label {label!r}; add it to GLIBC_ABI_LABELS")
    return tuple(int(part) for part in m.group(1).split("."))


def runs_here(path: str) -> bool:
    expected = ELF_TARGET.get(platform.machine())
    return expected is not None and elf_target(path) == expected


def compiler(environ=None):
    """The compiler argv: `$CC` split like a shell word list, else the first of CANDIDATES on PATH.

    A `$CC` that does not resolve is (None, reason), never a silent fall back to another compiler.
    """
    environ = os.environ if environ is None else environ
    named = shlex.split(environ.get("CC", ""))
    if named:
        path = shutil.which(named[0], path=environ.get("PATH"))
        return ([path, *named[1:]], None) if path else (None, f"CC={environ['CC']!r} is not on PATH")
    for name in CANDIDATES:
        path = shutil.which(name, path=environ.get("PATH"))
        if path:
            return [path], None
    return None, f"no C compiler ({'/'.join(CANDIDATES)}) found on PATH"


def source_path(src: str, source_dir=None) -> str:
    """`src` under `source_dir`, else where this tree keeps it."""
    return os.path.join(source_dir or (CLIENT_DIR if src in CLIENT_SOURCES else HERE), src)


def hook_argv(cc: list, out: str, source_dir=None) -> list:
    # -ldl for UX-46's dlsym(RTLD_NEXT): needed before glibc 2.34, harmless after.
    return [*cc, "-shared", "-fPIC", "-O2", "-Wall", "-Wextra", "-o", out, source_path("hook.c", source_dir), "-ldl"]


def spine_argv(cc: list, out: str, source_dir=None) -> list:
    # UX-106: static, because a sandbox may have no dynamic loader at all.
    return [*cc, "-static", "-O2", "-Wall", "-Wextra", "-o", out, source_path("spine.c", source_dir)]


def token_argv(cc: list, out: str, source_dir=None) -> list:
    # UX-1512: static like the spine; the wrappers exec it inside the sandbox.
    return [*cc, "-static", "-O2", "-Wall", "-Wextra", "-o", out, source_path("token.c", source_dir)]


def jsgate_argv(cc: list, out: str, source_dir=None) -> list:
    # UX-1854: a preload like the hook, built beside it; the shim loads it from UX-1856 on.
    return [*cc, "-shared", "-fPIC", "-O2", "-Wall", "-Wextra", "-o", out, source_path("jsgate.c", source_dir), "-ldl"]


def sha256(path: str) -> str:
    with open(path, "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()


def read_stamp(prebuilt_dir=None):
    try:
        with open(os.path.join(prebuilt_dir or PREBUILT_DIR, STAMP)) as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return None


def wheel_platform(plat: str, prebuilt_dir: str) -> str:
    """`linux_<arch>` as `musllinux_1_<minor>_<arch>` from a musl stamp, `manylinux_2_<minor>_<arch>` (at least 2_5) from a glibc one."""
    stamp = read_stamp(prebuilt_dir) or {}
    if not plat.startswith("linux_"):
        return plat
    arch = plat[len("linux_") :]
    if stamp.get("libc") == "musl":  # UX-1525: never manylinux, whatever else the stamp says
        return f"musllinux_{'_'.join(stamp['musl'].split('.')[:2])}_{arch}"
    glibc = stamp.get("glibc")
    return f"manylinux_2_{max(int(glibc.split('.')[1]), MANYLINUX_MIN_MINOR)}_{arch}" if glibc else plat


def find(name: str, prebuilt_dir=None, source_dir=None):
    """The prebuilt `hook.so`, `spine`, `bga-token` or `jsgate.so`, or None: absent, built elsewhere, or older than its source."""
    prebuilt_dir = prebuilt_dir or PREBUILT_DIR
    stamp = read_stamp(prebuilt_dir)
    path = os.path.join(prebuilt_dir, name)
    if stamp is None or stamp.get("machine") != platform.machine() or not runs_here(path):
        return None
    if stamp.get("libc", "glibc") != host_libc():  # a stamp before UX-1525 is glibc's
        return None
    source = source_path(SOURCES[name], source_dir)
    if not os.path.isfile(source) or stamp.get("sources", {}).get(SOURCES[name]) != sha256(source):
        return None
    return path


def build(dest: str, cc: list, source_dir=None) -> dict:
    """Compile all four into `dest` and stamp them; any compile failure raises, so a wheel never ships half."""
    os.makedirs(dest, exist_ok=True)
    for argv in (
        hook_argv(cc, os.path.join(dest, "hook.so"), source_dir),
        spine_argv(cc, os.path.join(dest, "spine"), source_dir),
        token_argv(cc, os.path.join(dest, "bga-token"), source_dir),
        jsgate_argv(cc, os.path.join(dest, "jsgate.so"), source_dir),
    ):
        result = subprocess.run(argv, capture_output=True, text=True)
        if result.returncode != 0:
            raise RuntimeError(f"BGA_HOOK=prebuilt: {' '.join(argv)} failed:\n{result.stderr}")
        out = argv[argv.index("-o") + 1]
        if not runs_here(out):
            raise RuntimeError(
                f"BGA_HOOK=prebuilt: {' '.join(cc)} built {os.path.basename(out)} as ELF "
                f"(machine, class, data) {elf_target(out)}, not this {platform.machine()} host; cross wheels are not supported"
            )
    version = subprocess.run([*cc, "--version"], capture_output=True, text=True).stdout.splitlines()
    stamp = {
        "machine": platform.machine(),
        "compiler": version[0] if version else " ".join(cc),
        **libc_fields(os.path.join(dest, "hook.so"), cc, os.path.join(dest, "jsgate.so")),
        "sources": {src: sha256(source_path(src, source_dir)) for src in SOURCES.values()},
    }
    with open(os.path.join(dest, STAMP), "w") as fh:
        fh.write(json.dumps(stamp, indent=2, sort_keys=True) + "\n")
    return stamp
