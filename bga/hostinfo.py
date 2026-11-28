"""UX-186: what machine measured this, and whether two runs share one.

Field feedback: *"generally we can compare builds only built on current
host — maybe we need some kind of sbom capture with information to
enable comparison of runs from different build hosts, to compare
comparable."*

The tool's own history agrees twice over. `UX-92` measured a **33%**
spread across five captures of one unchanged commit on nominally
identical CI runners; and before this module `run-context.json` recorded
`host_cpu_count` and `host_memory_mb` and nothing else - two numbers
that call a laptop and a build runner with the same core count the same
machine. `bga compare` performed no host check of any kind, so a
baseline from machine A gated a candidate from machine B with no
caveat, and `UX-78`'s refusal grammar - written for exactly this class
of not-a-measurement - never fired.

**Scope.** This manifests the *measuring machine*, not the build's
contents: an SBOM of the artifacts is a different document with a
different purpose. It is also deliberately not a *normalisation* model.
Durations are not scaled across hosts here, and should not be: `UX-129`
is the standing lesson that a model dressed as a measurement is worse
than a refusal. Refusal and honesty first.

Everything here is offline and cheap - `/proc/cpuinfo`, `/proc/meminfo`,
`os.uname`, `/etc/os-release` - except the toolchain versions, which are
the same short subprocess calls `UX-151`'s capture fingerprint already
makes, each with a timeout and each degrading to `None`.
"""

import os
import shutil
import subprocess
from typing import Optional

from .units import GIB, mb_to_bytes

SCHEMA = "host/v2"

# `UX-341`: `v1` said `memory_mb`. A stored manifest from before that
# is still read - `differing_fields` normalises it - so the id it was
# written under is declared retired rather than forgotten.
SUPERSEDED = ("host/v1",)

# The fields a difference in which moves durations, and therefore the
# fields a comparison is classified on. Kernel release, distro and
# toolchain versions are recorded because a human reading a refusal
# wants them, but they do not by themselves make two runs incomparable:
# a point release of `bwrap` is not the reason a build took 12% longer,
# and refusing on it would make the check noise that gets switched off.
COMPARED_FIELDS = ("cpu_model", "cpu_count", "memory_bytes")

_FIELD_LABELS = {
    "cpu_model": "CPU model",
    "cpu_count": "CPU count",
    "memory_bytes": "memory",
}


def _cpu_model() -> Optional[str]:
    """The CPU's own name for itself.

    `/proc/cpuinfo` rather than `platform.processor()`, which on Linux
    returns the architecture (`x86_64`) - true of every x86 machine ever
    built, and therefore useless for telling two of them apart.
    """
    try:
        with open("/proc/cpuinfo", encoding="utf-8") as handle:
            for line in handle:
                if line.startswith(("model name", "Model")):
                    _label, _colon, value = line.partition(":")
                    value = value.strip()
                    if value:
                        return value
    except OSError:
        pass
    return None


def _distro_id() -> Optional[str]:
    """`id version` from `/etc/os-release`, e.g. `debian 12`."""
    fields = {}
    try:
        with open("/etc/os-release", encoding="utf-8") as handle:
            for line in handle:
                key, _sep, value = line.partition("=")
                fields[key.strip()] = value.strip().strip('"')
    except OSError:
        return None
    name = fields.get("ID")
    if not name:
        return None
    version = fields.get("VERSION_ID")
    return f"{name} {version}" if version else name


def _version_line(argv: list[str], timed: bool = False) -> Optional[str]:
    """The first line of a `--version`, or None.

    Same shape as `UX-151`'s fingerprint probe, including reading
    stderr: several of these tools print their version there.

    `timed` (UX-1080): only `bst`'s own call is a BuildStream restart
    worth a `calls` row in the tail's ledger - `bwrap`/`buildbox-run`/`cc`
    are not.
    """
    from bga import progress

    try:
        if timed:
            with progress.timed_call(argv) as call:
                result = subprocess.run(argv, capture_output=True, text=True, timeout=30)
                call["exit"] = result.returncode
        else:
            result = subprocess.run(argv, capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.SubprocessError):
        return None
    text = (result.stdout or result.stderr or "").strip()
    return text.splitlines()[0] if text else None


def _toolchain() -> dict[str, Optional[str]]:
    """The programs whose version changes what a build does.

    `cc` is included because the compiler is usually the largest single
    consumer of a build's wall clock, and a compiler upgrade is a
    perfectly ordinary reason for a 10% shift that has nothing to do
    with the change under test.
    """
    probes = {
        "bst": ["bst", "--version"],
        "bwrap": ["bwrap", "--version"],
        "buildbox-run": ["buildbox-run", "--version"],
        "cc": ["cc", "--version"],
    }
    found = {}
    for name, argv in probes.items():
        found[name] = _version_line(argv, timed=(name == "bst")) if shutil.which(argv[0]) else None
    return found


def cpu_label(logical, physical):
    """`4 cpu`, `4 logical / 2 physical` or `4 logical / physical unknown`, for the page's Host row."""
    if physical == logical:
        return f"{logical} cpu"
    return core_denominators(logical, physical, True)


def core_denominators(logical, physical, say_unknown=False):
    """`4` when logical and physical agree, `4 logical / 2 physical` when they differ.

    A run context from before UX-1364 has no physical count: `physical unknown` if asked."""
    if physical is None:
        return f"{logical} logical / physical unknown" if say_unknown else str(logical)
    if physical == logical:
        return str(logical)
    return f"{logical} logical / {physical} physical"


def collect(with_toolchain: bool = True) -> dict:
    """The manifest for the machine this is running on.

    `with_toolchain=False` skips the four subprocess calls - for callers
    that build a manifest in a tight loop, and for tests that would
    otherwise depend on what happens to be installed.

    Every field degrades to `None` rather than to a guess. A manifest of
    `None`s is still worth writing: it says a capture from this version
    of `bga` looked, which is different from a capture too old to have
    looked at all.
    """
    # `UX-325`: see `store_aggregate.read` - the same class, found by
    # sweeping for it rather than by a second stranger.
    from .tools_dispatch import _import_tool

    _common = _import_tool("tools._run_context_common")
    host_cpu_count = _common.host_cpu_count
    host_memory_mb = _common.host_memory_mb

    uname = os.uname() if hasattr(os, "uname") else None
    manifest = {
        "schema": SCHEMA,
        "cpu_model": _cpu_model(),
        "cpu_count": host_cpu_count(),
        "physical_cores": _common.host_physical_cores(),
        # UX-341: the capture reads `/proc/meminfo` in MB; the
        # manifest, which is embedded in `analyze`, publishes bytes.
        "memory_bytes": mb_to_bytes(host_memory_mb()),
        "kernel_release": uname.release if uname else None,
        "distro_id": _distro_id(),
    }
    if with_toolchain:
        manifest["toolchain"] = _toolchain()
    return manifest


def memory_key(memory_bytes):
    """RAM as the host class reads it: the nearest whole GiB, so hosts a few MB apart are one host (`UX-1400`).

    Nearest, not floor: a 16 GiB host reports ~15.6, and a floor's boundary sits where hosts do."""
    if isinstance(memory_bytes, (int, float)) and not isinstance(memory_bytes, bool):
        return int((memory_bytes + GIB // 2) // GIB)
    return memory_bytes


def keyed(manifest: Optional[dict]) -> dict:
    """`COMPARED_FIELDS` as they are compared: normalised units, memory through `memory_key`."""
    manifest = normalised(manifest or {})
    values = {field: manifest.get(field) for field in COMPARED_FIELDS}
    if "memory_bytes" in values:
        values["memory_bytes"] = memory_key(values["memory_bytes"])
    return values


def differing_fields(baseline: Optional[dict], candidate: Optional[dict]) -> list[str]:
    """Which of `COMPARED_FIELDS` the two manifests disagree on.

    A field missing from *both* is not a difference: two captures from a
    machine with no readable `/proc/cpuinfo` are as comparable as they
    ever were. A field present in one and absent in the other is a
    difference, because the absence is not evidence of a match.
    """
    if not baseline or not candidate:
        return []
    baseline, candidate = keyed(baseline), keyed(candidate)
    return [
        field
        for field in COMPARED_FIELDS
        if not (baseline[field] is None and candidate[field] is None) and baseline[field] != candidate[field]
    ]


def normalised(manifest: dict) -> dict:
    """A `host/v1` manifest read in this release's units.

    `UX-341`: `v1` recorded the host's RAM as `memory_mb`. An old
    baseline in a store is exactly the case `classify`'s own docstring
    argues for keeping readable - a tool that refused every capture
    older than itself would be telling users to throw away the
    baselines they came with - so the old spelling is converted here
    rather than counted as a difference from every new candidate.
    """
    if "memory_bytes" in manifest or "memory_mb" not in manifest:
        return manifest
    converted = {k: v for k, v in manifest.items() if k != "memory_mb"}
    converted["memory_bytes"] = mb_to_bytes(manifest["memory_mb"])
    return converted


def classify(baseline: Optional[dict], candidate: Optional[dict]) -> dict:
    """`{"status": same|different|unknown, "differing": [...], ...}`.

    `unknown` is for a run captured before this manifest existed. Those
    keep comparing exactly as they did - a tool that refused every
    capture older than itself would be telling users to throw away the
    baselines they came with.
    """
    if not baseline or not candidate:
        which = []
        if not baseline:
            which.append("baseline")
        if not candidate:
            which.append("candidate")
        return {"status": "unknown", "differing": [], "missing": which}
    differing = differing_fields(baseline, candidate)
    return {
        "status": "different" if differing else "same",
        "differing": differing,
        "missing": [],
    }


def describe(classification: dict, baseline: Optional[dict], candidate: Optional[dict]) -> Optional[str]:
    """One sentence for the report, or None when the hosts match.

    Names the fields *and their values*: "different host" is a fact a
    reader can do nothing with, and "CPU model: Xeon E5-2680 vs Ryzen
    9 7950X" is the same fact plus the reason to believe it.
    """
    status = classification.get("status")
    if status == "same":
        return None
    if status == "unknown":
        missing = " and ".join(classification.get("missing") or ["one run"])
        return (
            f"Host unknown: the {missing} carries no host manifest (captured "
            f"before host manifests were recorded), so this comparison "
            f"cannot tell whether both runs were measured on the same "
            f"machine."
        )
    parts = []
    before, after = keyed(baseline), keyed(candidate)
    for field in classification.get("differing") or []:
        label = _FIELD_LABELS.get(field, field)
        unit = " GiB" if field == "memory_bytes" else ""
        shown = [
            f"{value}{unit}" if value is not None else "unknown" for value in (before.get(field), after.get(field))
        ]
        parts.append(f"{label}: {shown[0]} vs {shown[1]}")
    return (
        "Cross-host comparison: these runs were measured on different "
        "machines (" + "; ".join(parts) + "). Run-to-run noise on one "
        "machine already reaches 33%; across machines the "
        "difference between the two runs is not evidence about the change."
    )


def homogeneous(manifests: list[Optional[dict]]) -> bool:
    """Whether every manifest in a baseline set describes one machine.

    `bga baseline` warns rather than refuses: a band assembled across
    machines is a real thing somebody may want to look at, and it is not
    the thing the band's arithmetic claims to be.
    """
    known = [manifest for manifest in manifests if manifest]
    if len(known) < 2:
        return True
    first = known[0]
    return all(not differing_fields(first, other) for other in known[1:])
