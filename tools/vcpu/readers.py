"""Every site that reads a core count, and what a modelled capture does about it (UX-2273).

One row per (file, function, call): `accountant` read from the meter's files, `manifest` typed N by the
manifest, `real` left reading the container (the header says so; `modelled.cores` carries N). A guard scans
tools/, bga/, examples/ and tests/'s helpers for PATTERNS and reds on a site no row names.
"""

#: call name -> regex over code lines (comments and docstrings stripped); the call name is the row's `call`.
PATTERNS = {
    "cpu_count": r"\bos\.cpu_count|\bcpu_count\(",
    "sched_getaffinity": r"sched_getaffinity",
    "CPU_COUNT": r"\bCPU_COUNT\b",
    "SC_NPROCESSORS": r"SC_NPROCESSORS",
    "hardware_concurrency": r"hardware_?[cC]oncurrency",
    "nproc": r"\bnproc\b",
    "getconf": r"\bgetconf\b",
    "cpu[0-9]": r"cpu[0-9]",
    'startswith("cpu")': r"""startswith\(\s*[rbf]*["']cpu""",
    "devices/system/cpu": r"devices/system/cpu",
    "cpuinfo": r"cpuinfo",
}

DISPOSITIONS = ("accountant", "manifest", "real")

_HOST = "the header reads the container; modelled.cores is N"
_ARMS = "a host-run arm script, never under the flag"
_DEV = "a dev tool, no capture path"
_SAMPLER = "bind_cpu_sampler(read_sample)"
_SERIES = "per-element series, a recorded fact"
_APPLET = "stages the applet, a recipe's nproc counts"
_TRACER = "tools/bst_native_build_tracer.py"

#: (file, function, call, disposition, why)
SITES = (
    ("bga/cli.py", "<module>", "nproc", "real", "help text for --lto-cap"),
    ("bga/hostinfo.py", "_cpu_model", "cpuinfo", "real", _HOST),
    ("examples/11-serial-giant/graviton_arms.sh", "<file>", "nproc", "real", _ARMS),
    ("examples/11-serial-giant/graviton_arms.sh", "<file>", "nproc", "real", _ARMS),
    ("examples/18-jobserver-leak/stage_applets.sh", "<file>", "nproc", "real", _APPLET),
    ("examples/18-jobserver-leak/stage_applets.sh", "<file>", "nproc", "real", _APPLET),
    ("examples/20-forced-width/arms.sh", "<file>", "nproc", "real", _ARMS),
    ("examples/20-forced-width/arms.sh", "width_for", "nproc", "real", _ARMS),
    ("examples/20-forced-width/arms.sh", "width_for", "nproc", "real", _ARMS),
    ("examples/20-forced-width/check_gate.py", "fingerprint", "cpuinfo", "real", _HOST),
    ("examples/20-forced-width/check_gate.py", "fingerprint", "nproc", "real", _HOST),
    ("examples/20-forced-width/check_gate.py", "fingerprint", "sched_getaffinity", "real", _HOST),
    ("examples/20-forced-width/check_gate.py", "read_arm", "nproc", "real", _HOST),
    ("examples/20-forced-width/project.conf", "<file>", "nproc", "real", "a recipe's nproc, counted by execs"),
    ("tests/dtlto_cache_arms.py", "main", "cpu_count", "real", _ARMS),
    ("tests/subpool_measure.py", "sample", "cpu_count", "real", _ARMS),
    ("tools/_run_context_common.py", "cpu_topology_counts", "devices/system/cpu", "real", _HOST),
    ("tools/_run_context_common.py", "cpu_topology_counts", 'startswith("cpu")', "real", _HOST),
    ("tools/_run_context_common.py", "host_cpu_count", "cpu_count", "real", _HOST),
    ("tools/_run_context_common.py", "host_cpu_count", "sched_getaffinity", "real", _HOST),
    ("tools/_run_context_common.py", "host_cpu_count", "sched_getaffinity", "real", _HOST),
    ("tools/_run_context_common.py", "host_physical_cores", "sched_getaffinity", "real", _HOST),
    ("tools/_run_context_common.py", "host_physical_cores", "sched_getaffinity", "real", _HOST),
    ("tools/bga_snapshot.py", "_capture_context", "cpu_count", "real", _HOST),
    ("tools/bga_snapshot.py", "_capture_context", "nproc", "real", _HOST),
    ("tools/bga_snapshot.py", "_cpu_model", "cpuinfo", "real", _HOST),
    ("tools/bga_snapshot.py", "_cpu_model", "cpuinfo", "real", _HOST),
    ("tools/bga_snapshot.py", "cpu_topology", "cpuinfo", "real", _HOST),
    ("tools/bga_snapshot.py", "cpu_topology", "cpuinfo", "real", _HOST),
    ("tools/bga_snapshot.py", "cpu_topology", "cpuinfo", "real", _HOST),
    ("tools/bga_snapshot.py", "cpu_topology", "devices/system/cpu", "real", _HOST),
    ("tools/bst_native_build_tracer.py", "cpu_budget", "cpu_count", "manifest", "cpu_budget None: capacity typed"),
    (
        "tools/bst_native_build_tracer.py",
        "cpu_budget",
        "sched_getaffinity",
        "manifest",
        "cpu_budget None: capacity typed",
    ),
    (_TRACER, "element_cpu_series", "cpu[0-9]", "real", _SERIES),
    (_TRACER, "element_cpu_series", "cpu[0-9]", "real", _SERIES),
    (_TRACER, "element_cpu_series", "cpu[0-9]", "real", _SERIES),
    (_TRACER, "element_cpu_series", "cpu[0-9]", "real", _SERIES),
    (_TRACER, "read_cpu_sample", "sched_getaffinity", "accountant", _SAMPLER),
    (_TRACER, "read_cpu_sample", 'startswith("cpu")', "accountant", _SAMPLER),
    (_TRACER, "read_cpu_sample", 'startswith("cpu")', "accountant", _SAMPLER),
    ("tools/bst_native_build_tracer.py", "usable_cpus", "cpu_count", "manifest", "--jobserver-capacity N"),
    ("tools/bst_native_build_tracer.py", "usable_cpus", "sched_getaffinity", "manifest", "--jobserver-capacity N"),
    ("tools/bst_show_beside.py", "predict_max_jobs", "sched_getaffinity", "real", "bst's own cpu_count(8) reads it"),
    ("tools/dev_mutation.py", "main", "cpu_count", "real", _DEV),
    ("tools/dev_new_tests.py", "burner_count", "cpu_count", "real", _DEV),
    ("tools/jobserver/client/token.c", "cpus", "CPU_COUNT", "manifest", "BST_TRACE_WRAPPER_CAP behind --cap"),
    ("tools/jobserver/client/token.c", "cpus", "CPU_COUNT", "manifest", "BST_TRACE_WRAPPER_CAP behind --cap"),
    ("tools/jobserver/client/token.c", "cpus", "SC_NPROCESSORS", "manifest", "BST_TRACE_WRAPPER_CAP behind --cap"),
    ("tools/jobserver/client/token.c", "cpus", "sched_getaffinity", "manifest", "BST_TRACE_WRAPPER_CAP behind --cap"),
    ("tools/jobserver/client/wrappers/_common.sh", "bga_run_flto", "nproc", "manifest", "BST_TRACE_LTO_CAP = N"),
    ("tools/jobserver/controller.py", "_affine_cpus", "cpu_count", "manifest", "only when capacity is None"),
    ("tools/jobserver/controller.py", "_affine_cpus", "sched_getaffinity", "manifest", "only when capacity is None"),
    ("tools/jobserver_preflight.py", "read_host", "cpu_count", "real", _HOST),
    ("tools/owner_reading.py", "advisories", "nproc", "real", _HOST),
    ("tools/owner_reading.py", "host", "cpu_count", "real", _HOST),
    ("tools/owner_reading.py", "host", "devices/system/cpu", "real", _HOST),
    ("tools/owner_reading.py", "host", "sched_getaffinity", "real", _HOST),
    ("tools/vcpu/lab.py", "affinity", "sched_getaffinity", "real", "the CPUs the lab narrows from, C5a's points"),
    ("tools/vcpu/lab.py", "online_cpus", "cpu_count", "real", "C5b's online count, which affinity cannot move"),
    ("tools/vcpu/lab.py", "real_cpus", "sched_getaffinity", "real", "the harness bound's real CPUs"),
    (
        "tools/vcpu/accountant.py",
        "check_options",
        "sched_getaffinity",
        "accountant",
        "the meter's own real_cpus default",
    ),
    ("tools/vcpu/accountant.py", "check_options", "cpu_count", "accountant", "the meter's bound on a held t_cap"),
)
