"""UX-1373: the hook and spine a `BGA_HOOK=prebuilt` wheel carries, and whether they may be used.

Stdlib only: `setup.py` loads this file by path inside an isolated build
that has neither the package nor its dependencies. A prebuilt binary is
used only while the stamp's sha256 of its source matches the source
shipped beside it and the machine matches the one it was built on, so a
stale binary is never loaded (UX-11). The two preloads link no libc
(UX-2018): the sandbox's libc is the runtime's, not the build host's.
"""

import glob
import hashlib
import json
import os
import platform
import shlex
import shutil
import struct
import subprocess

HERE = os.path.dirname(os.path.abspath(__file__))
PREBUILT_DIR = os.path.join(HERE, "prebuilt")
STAMP = "stamp.json"
SOURCES = {"hook.so": "hook.c", "spine": "spine.c", "bga-token": "token.c", "jsgate.so": "jsgate.c"}
CLIENT_DIR = os.path.join(os.path.dirname(HERE), "jobserver", "client")  # UX-1519: token.c, beside its wrappers
CLIENT_SOURCES = ("token.c", "jsgate.c", "trust.h")  # UX-1854: the gate beside the relay it starts
INCLUDES = {"token.c": ("trust.h",), "jsgate.c": ("trust.h",)}  # UX-2059: one trust rule, compiled into both
# UX-1374: `$CC` first, then these in order; any of them builds both.
CANDIDATES = ("cc", "gcc", "clang")
SHT_GNU_VERDEF, SHT_GNU_VERNEED, SHT_GNU_VERSYM, SHT_DYNSYM = 0x6FFFFFFD, 0x6FFFFFFE, 0x6FFFFFFF, 11
SHT_DYNAMIC, DT_NEEDED = 6, 1
STB_WEAK = 2
# UX-2018: the preloads link no libc and load before libdl.so.2 (dlsym before glibc 2.34); musl reads the name as
# its own libc, so first it would bind every call ahead of the hook.
PRELOAD_AFTER = "libdl.so.2"
# Names whose oldest glibc version, the one an unversioned reference binds, is a compat one the preloads may call:
# memcpy@2.2.5 is memmove, realpath@2.2.5 refuses only a NULL buffer, which they never pass, dlopen@2.2.5 is libdl's.
COMPAT_SAFE = frozenset(("memcpy", "clock_gettime", "dlopen", "dlsym", "realpath"))
# The lowest glibc the CI load matrix runs the neutral preloads on (manylinux2014); a stamp never claims lower.
GLIBC_FLOOR = "2.17"
# The lowest musl the CI load matrix runs the neutral preloads on (Alpine 3.12).
MUSL_FLOOR = "1.1"
# Every name the preloads may leave undefined and still load on musl 1.1 and 1.2 (both libcs' exports, read 2026-12-11).
# A name outside it drops the wheel's musllinux tag, and CI's musl leg reds on the wheel name.
# fmt: off
MUSL_SYMBOLS = frozenset((
    "__errno_location", "__fxstat", "__lxstat", "__stack_chk_fail", "__stack_chk_guard", "__tls_get_addr",
    "__xstat", "clock_gettime", "close", "dl_iterate_phdr", "dlopen", "dlsym", "environ", "exit", "fcntl", "free",
    "fstat", "ftruncate", "getcwd", "getenv", "getpid", "getppid", "getrlimit", "getrusage", "ioctl", "kill",
    "lstat", "madvise", "malloc", "memchr", "memcpy", "memmem", "memmove", "memset", "mmap", "munmap", "poll",
    "program_invocation_short_name", "read", "readlink", "realpath", "send", "setenv", "sigaction", "sigemptyset",
    "sigfillset", "sigismember", "sigprocmask", "snprintf", "socketpair", "stat", "strchr", "strcmp", "strdup",
    "strlen", "strncmp", "strnlen", "strrchr", "strstr", "strtol", "strtoll", "strtoul", "strtoull", "syscall",
    "sysconf", "unsetenv", "waitpid", "write",
))
# fmt: on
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


def verdef_names(data: bytes, end: str, sections: list) -> dict:
    """Version index -> name for every `.gnu.version_d` entry (its first aux is the version's own name)."""
    names = {}
    for sec in (s for s in sections if s[1] == SHT_GNU_VERDEF):
        strtab = sections[sec[6]][4]
        off = sec[4]
        for _ in range(sec[7]):
            _, _, ndx, _, _, aux, nxt = struct.unpack_from(end + "HHHHIII", data, off)
            (name,) = struct.unpack_from(end + "I", data, off + aux)
            names[ndx] = data[strtab + name : data.index(b"\0", strtab + name)].decode("ascii", "replace")
            off += nxt
    return names


def glibc_version(label: str):
    """`GLIBC_2.2.5` as (2, 2, 5), or None for any other label."""
    head, _, rest = label.partition("_")
    parts = rest.split(".")
    return tuple(int(p) for p in parts) if head == "GLIBC" and all(p.isdigit() for p in parts) else None


def dt_needed(data: bytes, end: str, sections: list):
    """Every DT_NEEDED soname a `.dynamic` section names, in order."""
    fmt = end + ("qQ" if data[4] == 2 else "iI")
    for sec in (s for s in sections if s[1] == SHT_DYNAMIC):
        strtab = sections[sec[6]][4]
        for off in range(sec[4], sec[4] + sec[5], struct.calcsize(fmt)):
            tag, val = struct.unpack_from(fmt, data, off)
            if tag == DT_NEEDED:
                yield data[strtab + val : data.index(b"\0", strtab + val)].decode("ascii", "replace")


def dynamic_symbols(data: bytes, end: str, sections: list):
    """(name, binding, defined, versym) for every `.dynsym` entry past the null one; versym is None without one."""
    fmt, size = (end + "IBBHQQ", 24) if data[4] == 2 else (end + "IIIBBH", 16)
    versyms = [s for s in sections if s[1] == SHT_GNU_VERSYM]
    for sec in (s for s in sections if s[1] == SHT_DYNSYM):
        strtab = sections[sec[6]][4]
        for i, off in enumerate(range(sec[4] + size, sec[4] + sec[5], size), 1):
            entry = struct.unpack_from(fmt, data, off)
            name, info, shndx = (entry[0], entry[1], entry[3]) if data[4] == 2 else (entry[0], entry[3], entry[5])
            ver = struct.unpack_from(end + "H", data, versyms[0][4] + 2 * i)[0] if versyms else None
            text = data[strtab + name : data.index(b"\0", strtab + name)].decode("ascii", "replace")
            yield text, info >> 4, shndx != 0, ver


def undefined_symbols(data: bytes, end: str, sections: list):
    """Every strong undefined name a `.dynsym` section holds: what the loader must find in the process."""
    for name, bind, defined, _ in dynamic_symbols(data, end, sections):
        if not defined and name and bind != STB_WEAK:
            yield name


def compat_bound(names, libc: str) -> list:
    """The names an unversioned reference binds to a hidden compat version of in `libc` (its oldest one)."""
    with open(libc, "rb") as fh:
        data = fh.read()
    parsed = elf_sections(data)
    if parsed is None:
        raise RuntimeError(f"BGA_HOOK=prebuilt: {libc} is not ELF")
    versions = {}
    for name, _, defined, ver in dynamic_symbols(data, *parsed):
        if defined and ver is not None and name in names:
            versions.setdefault(name, []).append(ver)
    return sorted(n for n, vs in versions.items() if len(vs) > 1 and min(vs, key=lambda v: v & 0x7FFF) & 0x8000)


def symbol_floor(names, libc: str):
    """The oldest glibc whose `libc` defines every one of `names` it holds at all, as a version tuple, or None."""
    with open(libc, "rb") as fh:
        data = fh.read()
    parsed = elf_sections(data)
    if parsed is None:
        raise RuntimeError(f"BGA_HOOK=prebuilt: {libc} is not ELF")
    labels = verdef_names(data, *parsed)
    first = {}  # an unversioned reference loads on any glibc that defines the name in any version
    for name, _, defined, ver in dynamic_symbols(data, *parsed):
        version = glibc_version(labels.get(ver & 0x7FFF, "")) if defined and ver is not None else None
        if name in names and version is not None:
            first[name] = min(first.get(name, version), version)
    return max(first.values(), default=None)


def headers_glibc(cc: list):
    """`__GLIBC__.__GLIBC_MINOR__` of the headers `cc` compiles against, as a tuple, or None on another libc."""
    run = subprocess.run(
        [*cc, "-dM", "-E", "-x", "c", "-"], input="#include <features.h>\n", capture_output=True, text=True
    )
    macros = dict(line.split()[1:3] for line in run.stdout.splitlines() if len(line.split()) >= 3)
    major, minor = macros.get("__GLIBC__", ""), macros.get("__GLIBC_MINOR__", "")
    return (int(major), int(minor)) if major.isdigit() and minor.isdigit() else None


def glibc_floor(needed, libc=None, cc=None):
    """The stamp's `glibc`: the newest of the names' first versions in `cc`'s libc, never below GLIBC_FLOOR; without
    that libc, `cc`'s headers; None when neither is glibc. The sandbox loads the preload, so the build host's own
    glibc says nothing."""
    found = (symbol_floor(needed, libc) or (0,)) if libc else (headers_glibc(cc) if cc else None)
    if found is None:
        return None
    floor = max(found[:2], tuple(int(p) for p in GLIBC_FLOOR.split(".")))
    return ".".join(str(p) for p in floor)


def preload_links(path: str) -> list:
    """The DT_NEEDED sonames and symbol version labels a preload names: a neutral one names none."""
    with open(path, "rb") as fh:
        data = fh.read()
    parsed = elf_sections(data)
    return [*dt_needed(data, *parsed), *verneed_labels(data, *parsed)] if parsed else []


def needs_glibc(path: str):
    """The newest `GLIBC_x.y` a compiled preload's version needs name, as "x.y", or None when it names none."""
    with open(path, "rb") as fh:
        data = fh.read()
    parsed = elf_sections(data)
    versions = [v for v in (glibc_version(lb) for lb in verneed_labels(data, *parsed)) if v] if parsed else []
    return ".".join(str(p) for p in max(versions)) if versions else None


def neutral_fields(*preloads: str, libc=None, cc=None) -> dict:
    """UX-2018: the stamp's `glibc` and `musl` floors for preloads that link no libc (UX-2225: `glibc` from the
    names they need, read in `cc`'s libc)."""
    needed = set()
    for path in preloads:
        with open(path, "rb") as fh:
            data = fh.read()
        parsed = elf_sections(data)
        if parsed is None:
            raise RuntimeError(f"BGA_HOOK=prebuilt: {os.path.basename(path)} is not ELF")
        linked = [*dt_needed(data, *parsed), *verneed_labels(data, *parsed)]
        if linked:
            raise RuntimeError(
                f"BGA_HOOK=prebuilt: {os.path.basename(path)} links {linked}; a preload must link no libc"
            )
        needed.update(undefined_symbols(data, *parsed))
    compat = [n for n in compat_bound(needed, libc) if n not in COMPAT_SAFE] if libc else []
    if compat:
        raise RuntimeError(
            f"BGA_HOOK=prebuilt: unversioned {compat} bind glibc's compat version; avoid or add to COMPAT_SAFE"
        )
    glibc = glibc_floor(needed, libc, cc)
    if glibc is None:  # musl headers lack glibc's pre-2.33 fstat ABI, so the preloads are built against glibc
        raise RuntimeError(
            "BGA_HOOK=prebuilt: build the prebuilt wheel on glibc (manylinux2014); it loads under musl too"
        )
    lacks = sorted(needed - MUSL_SYMBOLS)  # stamped, so a wheel without its musl tag says why
    return {"libc": "neutral", "glibc": glibc, "musl": None if lacks else MUSL_FLOOR, "musl_lacks": lacks}


def libc_path(cc: list):
    """The libc.so.6 `cc` links against, or None when it names none (a musl toolchain)."""
    out = subprocess.run([*cc, "-print-file-name=libc.so.6"], capture_output=True, text=True).stdout.strip()
    return out if os.path.isabs(out) and os.path.isfile(out) else None


def host_libc():
    """`glibc` when confstr names one, `musl` when its loader is in /lib, else None."""
    try:
        if os.confstr("CS_GNU_LIBC_VERSION"):
            return "glibc"
    except (ValueError, OSError):
        pass
    return "musl" if glob.glob("/lib/ld-musl-*.so.1") else None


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
    return [
        *cc,
        "-shared",
        "-fPIC",
        "-O2",
        "-Wall",
        "-Wextra",
        "-Wl,-z,now",
        "-o",
        out,
        source_path("hook.c", source_dir),
        "-ldl",
    ]


def spine_argv(cc: list, out: str, source_dir=None) -> list:
    # UX-106: static, because a sandbox may have no dynamic loader at all.
    return [*cc, "-static", "-O2", "-Wall", "-Wextra", "-o", out, source_path("spine.c", source_dir)]


def token_argv(cc: list, out: str, source_dir=None) -> list:
    # UX-1512: static like the spine; the wrappers exec it inside the sandbox.
    return [*cc, "-static", "-O2", "-Wall", "-Wextra", "-o", out, source_path("token.c", source_dir)]


def jsgate_argv(cc: list, out: str, source_dir=None) -> list:
    # UX-1854: a preload like the hook, built beside it; the shim loads it from UX-1856 on.
    return [*cc, "-shared", "-fPIC", "-O2", "-Wall", "-Wextra", "-o", out, source_path("jsgate.c", source_dir), "-ldl"]


def neutral_argv(cc: list, out: str, src: str, source_dir=None) -> list:
    """UX-2018: a preload that links no libc, so one per architecture loads under glibc and musl alike."""
    # Fortify's __*_chk names, string2.h's __strdup (glibc < 2.26 at -O2) and aarch64's __getauxval are glibc-only.
    arch = ["-mno-outline-atomics"] if platform.machine() == "aarch64" else []
    return [*cc, "-shared", "-fPIC", "-O2", "-Wall", "-Wextra", "-nostdlib", "-U_FORTIFY_SOURCE", "-D_FORTIFY_SOURCE=0", "-D__NO_STRING_INLINES",
            *arch, "-Wl,-z,now", "-o", out, source_path(src, source_dir), "-lgcc"]  # fmt: skip


def preload(path: str, neutral: bool) -> str:
    """The LD_PRELOAD value for the hook at `path`: a neutral one loads ahead of libdl.so.2."""
    return f"{path} {PRELOAD_AFTER}" if neutral else path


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
    """`linux_<arch>` as `manylinux_2_<minor>_<arch>`, plus `.musllinux_1_1_<arch>` when the stamp's preloads load on musl."""
    stamp = read_stamp(prebuilt_dir) or {}
    if not plat.startswith("linux_") or stamp.get("libc") != "neutral":
        return plat
    arch = plat[len("linux_") :]
    tags = [f"manylinux_2_{stamp['glibc'].split('.')[1]}_{arch}"]
    if stamp.get("musl"):
        tags.append(f"musllinux_{stamp['musl'].replace('.', '_')}_{arch}")
    return ".".join(tags)


def find(name: str, prebuilt_dir=None, source_dir=None):
    """The prebuilt `hook.so`, `spine`, `bga-token` or `jsgate.so`, or None: absent, built elsewhere, or older than its source."""
    prebuilt_dir = prebuilt_dir or PREBUILT_DIR
    stamp = read_stamp(prebuilt_dir)
    path = os.path.join(prebuilt_dir, name)
    if stamp is None or stamp.get("machine") != platform.machine() or not runs_here(path):
        return None
    if stamp.get("libc") != "neutral" or (host_libc() != "glibc" and not stamp.get("musl")):
        return None
    for src in (SOURCES[name], *INCLUDES.get(SOURCES[name], ())):
        source = source_path(src, source_dir)
        if not os.path.isfile(source) or stamp.get("sources", {}).get(src) != sha256(source):
            return None
    # UX-2225: the binary itself, so a hook.so swapped in beside a stamp that still matches its source is refused.
    if name in stamp.get("binaries", {}) and stamp["binaries"][name] != sha256(path):
        return None
    if name.endswith(".so") and preload_links(path):
        return None
    return path


def build(dest: str, cc: list, source_dir=None) -> dict:
    """Compile all four into `dest` and stamp them; any compile failure raises, so a wheel never ships half."""
    os.makedirs(dest, exist_ok=True)
    preloads = [os.path.join(dest, "hook.so"), os.path.join(dest, "jsgate.so")]
    for argv in (
        neutral_argv(cc, preloads[0], "hook.c", source_dir),
        spine_argv(cc, os.path.join(dest, "spine"), source_dir),
        token_argv(cc, os.path.join(dest, "bga-token"), source_dir),
        neutral_argv(cc, preloads[1], "jsgate.c", source_dir),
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
        **neutral_fields(*preloads, libc=libc_path(cc), cc=cc),
        "sources": {src: sha256(source_path(src, source_dir)) for src in (*SOURCES.values(), "trust.h")},
        "binaries": {name: sha256(os.path.join(dest, name)) for name in SOURCES},
    }
    with open(os.path.join(dest, STAMP), "w") as fh:
        fh.write(json.dumps(stamp, indent=2, sort_keys=True) + "\n")
    return stamp
