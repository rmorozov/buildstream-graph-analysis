"""UX-1060: what every exported value path discloses, per bundle member.

`docs/design/anonymized-bundle.md` sections 3 and 6.11. Each bundle
member has a treatment (keep, transform, drop); a transformed member has
a policy keyed by its contract version, or by its layout path when it has
none. A policy names every value path with one of the eight classes,
including map keys that are data and array items:

    name        a literal schema key
    {A}         a map key that is data, of that class
    {B:vocab}   a map key checked against a vocabulary
    []          an array item
    [0]         an array item by its place: the array has exactly the places named

A class B path names a vocabulary: the values it may carry verbatim, and
the fallback for one it may not (a `b-` pseudonym, or `None`: refuse).
`gaps` walks a document and returns every path the policy does not name,
every class B value its vocabulary refuses, and the whole member for a
contract version with no policy. Transforming values is `UX-1062`'s.
"""

import re
from collections.abc import Iterator
from typing import Any, NamedTuple, Optional

from .plane2 import GRAPH_DENOMINATOR, WIDTH_FINDINGS
from .sources import KEYING_BY_KIND

KEEP, TRANSFORM, DROP = "keep", "transform", "drop"

CLASSES = {
    "A": "project identifier: pseudonym, keyed and structure-preserving",
    "B": "public vocabulary: kept only when the value is on its allowlist",
    "C": "measurement: kept",
    "D": "host fact: hostname pseudonymized, the rest kept",
    "E": "content hash: re-keyed by HMAC",
    "F": "free text: rebuilt from a grammar, or dropped",
    "G": "secret: dropped, never pseudonymized",
    "H": "time: shifted to epoch 0",
}


class Vocabulary(NamedTuple):
    allowed: Any  # a frozenset of values, or a compiled pattern
    fallback: Optional[str]  # "b-" pseudonym prefix, or None: refuse
    numbers: bool = False  # a number is admitted beside the words

    def admits(self, value: Any) -> bool:
        if not isinstance(value, str):
            return self.numbers and isinstance(value, (int, float)) and not isinstance(value, bool)
        if isinstance(self.allowed, re.Pattern):
            return self.allowed.fullmatch(value) is not None
        return value in self.allowed


_BINARIES = frozenset(
    [
        "sh",
        "bash",
        "dash",
        "env",
        "make",
        "gmake",
        "cmake",
        "ctest",
        "jobserver_pool.py",
        "cpack",
        "ninja",
        "meson",
        "samu",
        "cc",
        "c++",
        "gcc",
        "g++",
        "cpp",
        "clang",
        "clang++",
        "cc1",
        "cc1plus",
        "cc1obj",
        "lto1",
        "lto-wrapper",
        "collect2",
        "as",
        "ld",
        "ld.bfd",
        "ld.gold",
        "ld.lld",
        "lld",
        "ar",
        "ranlib",
        "nm",
        "strip",
        "objcopy",
        "objdump",
        "readelf",
        "python",
        "python3",
        "perl",
        "install",
        "cp",
        "mv",
        "rm",
        "ln",
        "mkdir",
        "rmdir",
        "chmod",
        "cat",
        "sed",
        "awk",
        "gawk",
        "grep",
        "egrep",
        "fgrep",
        "tr",
        "sort",
        "uniq",
        "head",
        "tail",
        "cut",
        "find",
        "xargs",
        "touch",
        "tar",
        "gzip",
        "xz",
        "bzip2",
        "patch",
        "diff",
        "cmp",
        "wc",
        "date",
        "basename",
        "dirname",
        "mktemp",
        "expr",
        "test",
        "true",
        "false",
        "uname",
        "pkg-config",
        "pkgconf",
        "libtool",
        "autoconf",
        "automake",
        "autoreconf",
        "aclocal",
        "m4",
        "configure",
        "config.status",
        "bison",
        "flex",
        "yacc",
        "lex",
        "rustc",
        "cargo",
        "go",
        "javac",
        "java",
        "bst",
        "bwrap",
        "buildbox-run",
        "buildbox-casd",
    ]
)
_TOOLS = frozenset(
    [
        "bst",
        "bwrap",
        "buildbox-run",
        "buildbox-casd",
        "cc",
        "c++",
        "gcc",
        "g++",
        "clang",
        "clang++",
        "ld",
        "make",
        "cmake",
        "ninja",
        "meson",
        "python3",
    ]
)
_TOOL = "|".join(sorted(map(re.escape, _TOOLS), key=len, reverse=True))
_DISTRO = r"\((?:Ubuntu|Debian|GCC|Red Hat|Fedora|SUSE|Alpine|Arch Linux)[^()]*\)"
_ELEMENT_KINDS = frozenset(
    [
        "import",
        "manual",
        "stack",
        "compose",
        "filter",
        "junction",
        "link",
        "script",
        "autotools",
        "cmake",
        "make",
        "meson",
        "pip",
        "distutils",
        "setuptools",
        "qmake",
        "makemaker",
        "modulebuild",
    ]
)

#: UX-2230: the words `tools/jobserver`, the shim and the escape reader write; one off the list is pseudonymized.
_JOBSERVER_WORDS = frozenset(
    [
        # the pool: its mode, a control row's action and cause, what gave a token back, who ranked admission
        *("dynamic", "static", "add", "withdraw", "hold", "withdraw_held"),
        *("no_sample", "in_band", "pool_floor", "streak", "tokens_idle", "rss_unsettled", "rss_over", "vault_full"),
        *("vault_refused", "underload", "memory_psi", "cpu_psi", "busy_over", "rss_over_width", "outside_load"),
        *("own_demand", "sandbox_exit", "wrapper_audit", "drain_back", "plan", "structural", "cached-logs"),
        # a ledger pass not read whole
        *("another pass", "reductions", "durations", "peaks", "waits"),
        # a sandbox's decision, and a wrapper's policy
        *("pinned", "joined", "capped_pending", "show_lost", "max_jobs_mismatch", "command_line", "annotation"),
        *("make", "cargo", "cmake_meson", "maxjobs_env", "unknown_kind", "jobs_env", "declared_env", "pyproject"),
        *("ninja_client", "ninja_wrapper", "ninja_static"),
        *("fd", "fifo", "off", "flto", "absent", "held", "pass-through", "staged", "unrecorded"),
        "no relay or booked pool for this sandbox (BGA_TOKEN or BST_TRACE_JOBSERVER_POOL not injected)",
        "jsgate.so is not staged in the bind (BST_TRACE_JSGATE=off)",
        # an escape: why, how its argv was read, where its width came from
        *("own pool", "no jobserver client", "sandbox over the ceiling", "observed peak", "argv"),
        *("whole", "cut", "unread", "unframed", "sandbox"),
    ]
)
_JOBSERVER_TOOLS = frozenset(
    [
        *("make", "gmake", "make-relay", "ninja", "ctest", "flto", "dtlto", "bst-scheduler", "jobserver_pool.py"),
        *("ld.lld", "lld", "lld-link", "ld.gold", "mold", "cc", "c++", "gcc", "g++"),
    ]
)
#: `--version`'s first line as the public builds print it: a private build's suffix or commit is off the list.
_JOBSERVER_VERSION = re.compile(
    r"\d+(?:\.\d+)*|GNU Make \d+(?:\.\d+)*|GNU gold \(GNU Binutils(?: for (?:Ubuntu|Debian))?\) \d+(?:\.\d+)*"
    r"|GNU gold \(GNU Binutils(?: for (?:Ubuntu|Debian))? \d+(?:\.\d+)*\) \d+(?:\.\d+)*"
    r"|(?:(?:Ubuntu|Debian) )?LLD \d+(?:\.\d+)*(?: \(compatible with GNU linkers\))?"
    r"|mold \d+(?:\.\d+)* \(compatible with GNU ld(?: and GNU gold)?\)"
)

VOCABULARIES = {
    "binary": Vocabulary(_BINARIES, "b-"),
    "tool": Vocabulary(_TOOLS, "b-"),
    "toolchain": Vocabulary(re.compile(rf"(?:(?:{_TOOL})(?: {_DISTRO})? |bubblewrap )?\d[\w.~+-]*"), "b-"),
    # UX-2712: a private plugin kind is a pseudonym, never a refusal
    "element_kind": Vocabulary(_ELEMENT_KINDS, "b-"),
    "source_kind": Vocabulary(frozenset(KEYING_BY_KIND), "b-"),
    # "url" is written by no producer; the `one_source_many_elements` fixture holds it.
    "keying": Vocabulary(frozenset(KEYING_BY_KIND.values()) | {"unknown", "url"}, None),
    "dependency_type": Vocabulary(frozenset({"build", "runtime", "all"}), None),
    "status": Vocabulary(frozenset({"SUCCESS", "FAILURE", "SKIPPED"}), None),
    "resource": Vocabulary(frozenset({"PROCESS", "DOWNLOAD", "UPLOAD", "CACHE", "OTHER"}), None),
    "action": Vocabulary(frozenset({"build", "fetch", "pull", "push", "track", "source-push"}), None),
    "tail_phase": Vocabulary(
        frozenset(
            {
                "before the build",
                "run directory",
                "Plane 2 report",
                "raw log copy-out",
                "raw log gzip",
                "analyze",
                "element slice",
                "compare",
                "store size",
                "timeline",
            }
        ),
        None,
    ),
    "tail_part": Vocabulary(
        frozenset(
            {"records", "correlation", "fold", "opens wait", "declared-vs-used", "jobserver readers", "pool escapes"}
        ),
        None,
    ),
    "tail_stage": Vocabulary(frozenset({"before", "after"}), None),
    "phase": Vocabulary(
        frozenset(
            {
                "cache_cleanup",
                "Loading elements",
                "Resolving elements",
                "Initializing remote caches",
                "Query cache",
                # the last only when casd takes over 0.5 s to end
                "Checking sources",
                "Loading artifacts",
                "Querying remotes for cached status",
                "Terminating buildbox-casd",
            }
        ),
        None,
    ),
    "provenance": Vocabulary(
        frozenset(
            {
                "cas_walk",
                "not_walked",
                "absent",
                "budget_exceeded",
                "operator_declared",
                "parsed_from_invocation",
                "resolved_from_graph",
                "log_timestamp",
                "file_mtime",
                "env:BGA_REQUESTED_AT",
                "gitlab_ci:CI_PIPELINE_CREATED_AT",
                "no_request_instant",
                "no_start_instant",
                "request_after_start",
                "start_not_an_instant",
            }
        ),
        None,
    ),
    "schema": Vocabulary(re.compile(r"[a-z0-9-]+/v\d+"), None),
    "producer": Vocabulary(frozenset({"bga"}), None),
    "command_peaks": Vocabulary(frozenset({"own"}), None),
    "version": Vocabulary(re.compile(r"\d+(?:\.\d+)*(?:[.+-][\w.]+)?"), None),
    # `str` of a sandbox's number (UX-3200: `PID.2` is the second one of its pid), or of a row without one
    "invocation": Vocabulary(re.compile(r"-?\d+(?:\.\d+)?|None"), None),
    # as buildstream.conf spells one
    "cache_size": Vocabulary(
        re.compile(r"infinity|\d+(?:\.\d+)?\s*[KMGTkmgt]?i?[Bb]?|\d+(?:\.\d+)?\s*%"), "b-", numbers=True
    ),
    "clock": Vocabulary(frozenset({"CLOCK_MONOTONIC"}), None),
    "mem_bound_by": Vocabulary(frozenset({"meminfo", "cgroup"}), None),
    "coverage": Vocabulary(frozenset({"spine+hook", "spine-only", "hook-only"}), None),
    "spine_policy": Vocabulary(frozenset({"off", "auto", "on", "always"}), None),
    "parallelism_finding": Vocabulary(frozenset({*WIDTH_FINDINGS, "underachieved_requested_jobs"}), None),
    "jobs_denominator": Vocabulary(frozenset({GRAPH_DENOMINATOR}), None),
    "starved_reference": Vocabulary(frozenset({"sibling_free"}), None),
    "jobserver_auth": Vocabulary(frozenset({"fd", "fifo"}), None),
    "jobserver_mode": Vocabulary(frozenset({"off", "auto", "n"}), None),
    "bst_patch": Vocabulary(frozenset({"jobserver"}), None),
    # a release number or "unknown"; a dev build's `2.8.2.dev0+gabc` names a commit, so it is pseudonymized
    "bst_version": Vocabulary(re.compile(r"\d+(?:\.\d+)*|unknown"), "b-"),
    "jobserver_seed_bound": Vocabulary(frozenset({"max_jobs", "cores", "typed", "cgroup"}), None),
    "jobserver_word": Vocabulary(_JOBSERVER_WORDS, "b-"),
    "jobserver_tool": Vocabulary(_JOBSERVER_TOOLS, "b-"),
    "jobserver_version": Vocabulary(_JOBSERVER_VERSION, "b-"),
    # a fifo's word is a path of the build host
    "jobserver_word_auth": Vocabulary(re.compile(r"-?\d+,-?\d+"), "b-"),
    "jobserver_width": Vocabulary(frozenset({"unlimited"}), "b-", numbers=True),
    "artifact_weight_source": Vocabulary(frozenset({"cas_walk", "ref_absent", "incomplete", "budget_exceeded"}), None),
    "artifact_output_source": Vocabulary(frozenset({"ref", "ref_absent", "failed", "workspaced", "incomplete"}), None),
}

_PER_ELEMENT = "{A}"

_HOLD_STATS = ("holds", "p50_s", "p95_s", "max_s", "peak_holders", "untimed", "audited", "audited_lower_bound_s",
               "open", "open_lower_bound_s")  # fmt: skip
_WAIT_STATS = ("acquires", "p50_s", "p95_s", "max_s", "short", "short_share")
_CONSERVATION = ("balanced", "ceiling", "pool", "vault", "lent", "debt", "holders", "outstanding", "surplus")
_POOL = ("ceiling", "seed", "capacity", "moves", "pool_min", "pool_max", "psi_present", "controller_stopped", "leaks",
         "tokens_refilled", "tickets_booked")  # fmt: skip
_BROKER = ("grants", "drains", "elements_in_plan", "elements_median_slack", "memory_withheld", "leaks",
           "tokens_refilled")  # fmt: skip
_ESCAPE = ("pid", "descendants", "descendant_cpu_us", "descendant_cpu_measured", "wall_us", "longest_job_us",
           "useful_width", "idle_tokens", "saving_bound_us", "slots", "total_slots", "ceiling")  # fmt: skip


def _counts(prefix: str, names: tuple) -> dict:
    return {f"{prefix}.{name}": "C" for name in names}


#: UX-2230: what a capture with a jobserver adds to `plane2.json` (`ledger.report_block`, the tracer, the escape reader).
_JOBSERVER = {
    "jobserver": "C",
    "jobserver_seed": "C",
    "jobserver_seed_bound": "B:jobserver_seed_bound",
    "jobserver_auth": "B:jobserver_auth",
    "jobserver_kinds_read": "C",
    "project_max_jobs": "C",
    "bst_patch": "B:bst_patch",
    "bst_patch_version": "B:bst_version",
    "jobserver_pool.mode": "B:jobserver_word",
    **_counts("jobserver_pool", _POOL),
    "jobserver_pool.decisions.by_cause[].action": "B:jobserver_word",
    "jobserver_pool.decisions.by_cause[].cause": "B:jobserver_word",
    "jobserver_pool.decisions.by_cause[].count": "C",
    "jobserver_pool.decisions.reversals": "C",
    "jobserver_pool.decisions.rule": "F",
    **_counts("jobserver_pool.conservation", _CONSERVATION),
    "jobserver_pool.conservation.unknown": "F",
    "jobserver_pool.leaks_by_cause.{B:jobserver_word}": "C",
    **_counts("jobserver_pool.token_seconds", ("idle_token_s", "vault_empty_s", "sampled_s")),
    "jobserver_pool.token_seconds.proxy_empty_s.{A}": "C",
    **_counts("jobserver_pool.memory", ("withheld", "psi_memory_present", "psi_memory_withdraws", "rss_withheld")),
    **_counts("jobserver_pool.memory.narrowed", ("seconds", "before", "narrowest")),
    "jobserver_pool.memory.narrowed.beside[].element": "A",
    **_counts("jobserver_pool.memory.narrowed.beside[]", ("job_bytes", "seconds")),
    "jobserver_pool.broker.plan": "F",
    **_counts("jobserver_pool.broker", _BROKER),
    **_counts(
        "jobserver_pool.farm",
        (
            "lent",
            "returned",
            "forgiven",
            "owed",
            "faults",
            "seats",
            "seats_bad",
            "most_out",
            "waited_s",
            "loans_left",
            "extra_left",
            "gone_left",
        ),
    ),
    "jobserver_pool.farm.whole[].element": "A",
    "jobserver_pool.farm.whole[].why": "F",
    "jobserver_pool.farm.lent_nothing[]": "A",
    "jobserver_pool.farm.seats_alone[]": "A",
    "jobserver_pool.max_jobs.predicted": "C",
    "jobserver_pool.max_jobs.bst[]": "C",
    **_counts("jobserver_admission_pool", ("pool_size", "wait_total_us", "ranked_grants")),
    "jobserver_admission_pool.ranking_source": "B:jobserver_word",
    "jobserver_admission_wait_by_element.{A}": "C",
    **_counts("jobserver_shares", ("tokens_idle_share", "tokens_starved_share", "ticks")),
    "jobserver_shares.unreadable": "B:jobserver_word",
    "jobserver_pool_series[][0]": "H",
    "jobserver_pool_series[][1]": "C",
    **_counts("jobserver_rows_rejected", ("admission_wait", "tick")),
    "jobserver_tokens_withheld": "C",
    "jobserver_tokens_unmapped": "C",
    **_counts(
        "jobserver_tokens_by_element.{A}",
        (
            "tokens_held_p50",
            "tokens_held_max",
            "tokens_series_coverage",
            "tokens_series_truncated",
            "tokens_series_open",
        ),
    ),
    "jobserver_tokens_by_element.{A}.tokens_held_series[][0]": "H",
    "jobserver_tokens_by_element.{A}.tokens_held_series[][1]": "C",
    **_counts("jobserver_holds.by_tool.{B:jobserver_tool}", _HOLD_STATS),
    **_counts("jobserver_holds.by_element.{A}", _HOLD_STATS),
    **_counts("jobserver_holds", ("unpaired", "malformed", "out_of_order")),
    "jobserver_holds.unreadable": "B:jobserver_word",
    **_counts("jobserver_waits.by_element.{A}.waits", _WAIT_STATS),
    **_counts("jobserver_waits.by_element.{A}.refill", _WAIT_STATS),
    **_counts("jobserver_waits", ("unmeasured", "unmapped", "malformed")),
    "jobserver_waits.unreadable": "B:jobserver_word",
    **{f"jobserver_decisions[].{name}": "A" for name in ("element", "candidates[]", "dir_tag", "build_root")},
    **_counts(
        "jobserver_decisions[]",
        ("max_jobs", "pid", "element_unresolved", "qualified", "kind_mismatch", "wheel_scrubbed", "unplaced"),
    ),
    **{
        f"jobserver_decisions[].{name}": "B:jobserver_word"
        for name in ("decision", "policy", "auth_style", "forced_style", "forced_by", "refused")
    },
    "jobserver_decisions[].kind": "B:element_kind",
    "jobserver_decisions[].sandbox_make": "B:jobserver_version",
    # a random word nothing exported joins on, and clock ticks since the host booted
    "jobserver_decisions[].nonce": "F",
    "jobserver_decisions[].start": "F",
    "jobserver_wrappers[].tool": "B:jobserver_tool",
    "jobserver_wrappers[].version": "B:jobserver_version",
    "jobserver_wrappers[].policy": "B:jobserver_word",
    **_counts("jobserver_escapes.{A}[]", _ESCAPE),
    **{f"jobserver_escapes.{{A}}[].{name}": "B:jobserver_word" for name in ("reason", "argv", "width_used_source")},
    "jobserver_escapes.{A}[].width": "B:jobserver_width",
    "jobserver_escapes.{A}[].width_used": "B:jobserver_width",
    "jobserver_escapes.{A}[].pool_auth": "B:jobserver_word_auth",
    "jobserver_escapes.{A}[].foreign_auths[]": "B:jobserver_word_auth",
    "jobserver_escapes.{A}[].cmd": "F",
    "jobserver_escapes.{A}[].parent.pid": "C",
    "jobserver_escapes.{A}[].parent.cmd": "F",
    "jobserver_escapes.{A}[].descendants_top[].pid": "C",
    "jobserver_escapes.{A}[].descendants_top[].cpu_us": "C",
    "jobserver_escapes.{A}[].descendants_top[].cmd": "F",
    "jobserver_escapes.{A}[].candidates[].pid": "C",
    "jobserver_escapes.{A}[].candidates[].cmd": "F",
    "jobserver_gate.ceiling": "C",
    "jobserver_gate.gate": "B:jobserver_word",
    "jobserver_gate.bare_j_assigned[].element": "A",
    "jobserver_gate.bare_j_assigned[].pid": "C",
    "jobserver_gate.bare_j_assigned[].cmd": "F",
    "jobserver_gate.bare_j_count": "C",
    **_counts(
        "jobserver_slots.by_element.{A}",
        ("clients", "slots_peak", "slot_time_us", "wait_us", "unread", "wait_unread", "lone_makes"),
    ),
    "jobserver_slots.unnamed": "C",
    **_counts(
        "jobserver_slots.idle",
        (
            "beside_client_us",
            "no_client_us",
            "unused_us",
            "held_us",
            "counted_us",
            "gap_us",
            "tick_us",
            "held_error_us",
        ),
    ),
}

_RECC_NETWORK = ("lookups", "lookup_failed", "lookup_ms", "fetch_ms", "upload_ms", "uploads")
_RECC_COUNTERS = ("hits", "misses", "execute_local", "execute_remote", "compiler_deps_ms", "unparsed_lines")

POLICIES = {
    "graph/v9": {
        "run_identity_hash": "E",
        "elements[].uid": "A",
        "elements[].cache_key": "E",
        "elements[].element_kind": "B:element_kind",
        "elements[].max_jobs": "C",
        "elements[].notparallel": "C",
        "elements[].requested_target": "C",
        "dependencies[].predecessor": "A",
        "dependencies[].successor": "A",
        "dependencies[].dependency_type": "B:dependency_type",
        "dependencies[].also_runtime": "C",
        "foundation[]": "A",
        # UX-1083's whole-graph equivalence test
        "cache_fingerprint.cache_key_set.sha256": "E",
        "cache_fingerprint.cache_key_set.elements": "C",
        "cache_fingerprint.targets[]": "A",
        "cache_fingerprint.bst_global_options[]": "F",
        "cache_fingerprint.resolved_max_jobs": "C",
        "cache_fingerprint.bga_foundation[]": "A",
    },
    "trace/v9": {
        "run_identity_hash": "E",
        "spans[].task_key": "A",
        "spans[].ts_us": "H",
        "spans[].dur_us": "C",
        "spans[].status": "B:status",
        "spans[].primary_resource": "B:resource",
        "spans[].resources[]": "B:resource",
        "phases[].name": "B:phase",
        "phases[].ts_us": "H",
        "phases[].dur_us": "C",
    },
    "run-context/v9": {
        "host": "D",
        "host_cpu_count": "C",
        "host_physical_cores": "C",
        "host_memory_mb": "C",
        "host_manifest.schema": "B:schema",
        "host_manifest.cpu_count": "D",
        "host_manifest.physical_cores": "D",
        "host_manifest.cpu_model": "D",
        "host_manifest.distro_id": "D",
        "host_manifest.kernel_release": "D",
        "host_manifest.memory_bytes": "D",
        "host_manifest.memory_mb": "D",
        "host_manifest.toolchain.{B:tool}": "B:toolchain",
        "max_jobs": "C",
        "native_max_jobs": "C",
        "native_max_jobs_source": "B:provenance",
        "trace_epsilon_us": "C",
        "cpu_accounting.effective_cpus": "C",
        "cpu_budget": "C",
        "memory_budget_mb": "C",
        "estimated_job_memory_mb": "C",
        "jobserver_env[].name": "F",
        "jobserver_env[].prefix": "F",
        "jobserver.mode": "B:jobserver_mode",
        "jobserver.ceiling": "C",
        "jobserver.seed": "C",
        "jobserver.seed_bound": "B:jobserver_seed_bound",
        "jobserver.auth": "B:jobserver_auth",
        "jobserver.project_max_jobs": "C",
        "jobserver.bst_patch": "B:bst_patch",
        "jobserver.bst_patch_version": "B:bst_version",
        "release": "A",
        "build_class.type": "A",
        "build_class.variant.{A}": "A",
        "artifact_weights.cachedir": "A",
        "artifact_weights.project": "A",
        "artifact_weights.run_unique_bytes": "C",
        "artifact_weights.walk_dirs_read": "C",
        "artifact_weights.elements.{A}.files_bytes": "C",
        "artifact_weights.elements.{A}.buildtree_bytes": "C",
        "artifact_weights.elements.{A}.source": "B:artifact_weight_source",
        "artifact_outputs.elements.{A}.weak_key": "E",
        "artifact_outputs.elements.{A}.files": "E",
        "artifact_outputs.elements.{A}.public_data": "E",
        "artifact_outputs.elements.{A}.source": "B:artifact_output_source",
        "reused_commands.elements.{A}.answered": "C",
        "reused_commands.elements.{A}.ran": "C",
        "reused_commands.elements.{A}.answered_at[]": "C",
        "reused_commands.asked": "C",
        "reused_commands.logs_read": "C",
        "reused_commands.logs_unread": "C",
        "project_refs_provenance.path": "A",
        "project_refs_provenance.sha256": "E",
        "build_outcome.cut_elements[]": "A",
        "build_outcome.failed_count": "C",
        "build_outcome.failed_elements[]": "A",
        "build_outcome.interrupted": "C",
        "build_outcome.replayed_failures[]": "A",
        "build_outcome.suspended.suspended_seconds": "C",
        "cache_capacity.cache_used_bytes": "C",
        "cache_capacity.cache_used_source": "B:provenance",
        "cache_capacity.cachedir": "A",
        "cache_capacity.config_path": "A",
        "cache_capacity.low_watermark_declared": "B:cache_size",
        "cache_capacity.quota_bytes": "C",
        "cache_capacity.quota_declared": "B:cache_size",
        "cache_capacity.reserved_bytes": "C",
        "cache_capacity.reserved_declared": "B:cache_size",
        "cache_capacity.volume_free_bytes": "C",
        "cache_capacity.volume_total_bytes": "C",
        "pipeline_overhead[].phase": "B:phase",
        "pipeline_overhead[].elapsed_us": "C",
        "producer.tool": "B:producer",
        "producer.version": "B:version",
        "producer.contracts[]": "B:schema",
        "producer.command_peaks": "B:command_peaks",
        "queue_seam.absent_reason": "B:provenance",
        "queue_seam.queue_wait_us": "C",
        "queue_seam.requested_at_source": "B:provenance",
        "queue_seam.requested_at_us": "H",
        "queue_seam.started_at_source": "B:provenance",
        "queue_seam.started_at_us": "H",
        "queue_summary.{B:action}.cut": "C",
        "queue_summary.{B:action}.failed": "C",
        "queue_summary.{B:action}.processed": "C",
        "queue_summary.{B:action}.skipped": "C",
        "resource_capacities.{B:resource}": "C",
        "run_identity.manifest_hash": "E",
        "run_identity.project_git_commit": "E",
        "run_identity.project_identity": "A",
        "run_identity.project_refs_sha256": "E",
        "run_identity.scheduler.builders": "C",
        "run_identity.scheduler.fetchers": "C",
        "run_identity.scheduler.native_max_jobs": "C",
        "run_identity.scheduler.pushers": "C",
        "run_identity.targets[]": "A",
        "timestamp_agreement.note": "F",
        "timestamp_agreement.tasks_compared": "C",
        "timestamp_agreement.tasks_shorter_than_bst": "C",
        "timestamp_agreement.worst_excess_s": "C",
        "timestamp_agreement.worst_shortfall_s": "C",
        "timestamp_agreement.shorter_than_bst[].action": "B:action",
        "timestamp_agreement.shorter_than_bst[].bst_elapsed_s": "C",
        "timestamp_agreement.shorter_than_bst[].element": "A",
        "timestamp_agreement.shorter_than_bst[].shortfall_s": "C",
        "timestamp_agreement.shorter_than_bst[].span_s": "C",
        "wall_clock.start_us": "H",
        "wall_clock.end_us": "H",
        "wall_clock.start_us_source": "B:provenance",
    },
    "sources/v1": {
        "schema": "B:schema",
        "elements.{A}[].kind": "B:source_kind",
        "elements.{A}[].identity": "A",
        "elements.{A}[].declared": "A",
        "elements.{A}[].keying": "B:keying",
        "elements.{A}[].staged_at": "A",
        "unreadable.{A}[]": "F",
        "source_kind_map.{A}": "B:source_kind",
    },
    "host-samples/v1": {
        "schema": "B:schema",
        "available": "C",
        "clock": "B:clock",
        "mem_bound_by": "B:mem_bound_by",
        "interval_s": "C",
        "wall_at_start": "H",
        "monotonic_at_start": "H",
        "t": "H",
        **dict.fromkeys(
            (
                "affine_busy_jiffies",
                "affine_cores",
                "affine_total_jiffies",
                "cached_kb",
                "cores",
                "cpu_busy_cores",
                "cpu_iowait_cores",
                "cpu_stolen_cores",
                "disk_busy_share",
                "disk_read_bytes",
                "disk_write_bytes",
                "load1",
                "mem_available_kb",
                "mem_free_kb",
                "mem_headroom_kb",
                "mem_limit_kb",
                "mem_total_kb",
                "net_rx_bytes",
                "net_tx_bytes",
                "pgmajfault",
                "pswpin",
                "pswpout",
                "swap_free_kb",
                "swap_total_kb",
                "usable_cpus",
            ),
            "C",
        ),
    },
    "plane2/v3": {
        "schema": "B:schema",
        **dict.fromkeys(
            (
                "matched_count",
                "max_concurrency",
                "open_count",
                "process_count",
                "wall_span_s",
                "wrapped_command_exit_code",
            ),
            "C",
        ),
        **_JOBSERVER,
        "cache_key_set.sha256": "E",
        "cache_key_set.elements": "C",
        "open_records_note": "F",
        "static_binary_disclaimer": "F",
        "by_binary.{B:binary}": "C",
        "by_element.{A}": "C",
        "commands_not_observed.available": "C",
        "commands_not_observed.note": "F",
        "commands_not_observed.elements_with_gap[]": "A",
        "commands_not_observed.reused_elements[]": "A",
        "commands_not_observed.per_element.{A}.named[]": "B:binary",
        "commands_not_observed.per_element.{A}.observed[]": "B:binary",
        "commands_not_observed.per_element.{A}.named_not_observed[]": "B:binary",
        "commands_not_observed.per_element.{A}.commands_not_read": "C",
        f"binary_cost.{_PER_ELEMENT}.available": "C",
        f"binary_cost.{_PER_ELEMENT}.note": "F",
        f"binary_cost.{_PER_ELEMENT}.measured_cpu_us": "C",
        f"binary_cost.{_PER_ELEMENT}.blocked_unparented": "C",
        f"binary_cost.{_PER_ELEMENT}.by_count[].binary": "B:binary",
        f"binary_cost.{_PER_ELEMENT}.by_count[].count": "C",
        **{f"binary_cost.{_PER_ELEMENT}.by_cpu[].{key}": "C" for key in ("count", "cpu_share", "cpu_us", "wall_s")},
        f"binary_cost.{_PER_ELEMENT}.by_cpu[].binary": "B:binary",
        f"binary_cost.{_PER_ELEMENT}.single_process_costs[].binary": "B:binary",
        f"binary_cost.{_PER_ELEMENT}.single_process_costs[].cpu_us": "C",
        f"binary_cost.{_PER_ELEMENT}.single_process_costs[].wall_s": "C",
        f"binary_cost.{_PER_ELEMENT}.binaries[].binary": "B:binary",
        **{
            f"binary_cost.{_PER_ELEMENT}.binaries[].{key}": "C"
            for key in ("blocked_us", "count", "cpu_us", "forks_cpu_us", "wall_s")
        },
        # UX-1573: a subtree and its root are source directories, so project identifiers.
        **{
            f"compile_cost_by_subtree.{_PER_ELEMENT}.{key}": "C"
            for key in (
                "compiler_cpu_us",
                "processes",
                *(
                    f"unkeyed.{name}"
                    for name in ("cpu_us", "processes", "relative", "argv_cut", "pathless", "outside_tree")
                ),
                *(f"depth_{n}[].{name}" for n in (1, 2) for name in ("cpu_us", "processes")),
                *(f"depth_{n}_rest.{name}" for n in (1, 2) for name in ("cpu_us", "subtrees")),
            )
        },
        # UX-1808: counters and CPU are measurements; `metrics_reason` is an enum or the disagreement sentence.
        **{
            f"recc.{_PER_ELEMENT}.{key}": "C"
            for key in (
                "invocations",
                "deps_runs",
                "compile_runs",
                "m_only",
                "deps_cpu_us",
                "compile_cpu_us",
                "avoided_cpu_us",
                "saved_cpu_us",
                "network",
                *("network." + name for name in _RECC_NETWORK),
                "recc_cpu_us",
                "passthrough",
                "passthrough_cpu_us",
                *(f"metrics.{name}" for name in _RECC_COUNTERS),
                *(f"metrics_partial.{name}" for name in (*_RECC_COUNTERS, "blocks", "invocations")),
            )
        },  # fmt: skip
        f"recc.{_PER_ELEMENT}.metrics_reason": "F",
        f"recc.{_PER_ELEMENT}.priced_by": "F",
        **{f"bazel.{_PER_ELEMENT}.{name}": "C" for name in ("clients", "hook_only", "without_jobs")},
        **{f"recc_metrics_unattributed.{name}": "C" for name in _RECC_COUNTERS},
        **{
            f"recc_server.{name}": "C"
            for name in (
                "new_results",
                "gone_results",
                "other_builds",
                "shared_hits",
                "host_rx_bytes",
                "host_tx_bytes",
                "stall_ms",
                "stalled_compiles",
            )
        },
        "recc_server.addresses[]": "A",
        "recc_server.unread": "F",
        **{f"recc_server.{name}": "C" for name in ("at_least", "elsewhere")},
        f"compile_cost_by_subtree.{_PER_ELEMENT}.root": "A",
        f"compile_cost_by_subtree.{_PER_ELEMENT}.depth_1[].subtree": "A",
        f"compile_cost_by_subtree.{_PER_ELEMENT}.depth_2[].subtree": "A",
        "configure_phase.available": "C",
        "configure_phase.configure_cpu_us": "C",
        "configure_phase.configure_share": "C",
        "configure_phase.total_cpu_us": "C",
        "configure_phase.note": "F",
        **{
            f"configure_phase.per_element.{_PER_ELEMENT}.{key}": "C"
            for key in (
                "build_cpu_us",
                "build_processes",
                "configure_cpu_us",
                "configure_processes",
                "configure_share",
                "coverage",
                "measured",
                "unmeasured",
            )
        },
        **{
            f"cpu_time.{key}": "C"
            for key in (
                "available",
                "measured_processes",
                "runq_measured_processes",
                "runq_unmeasured_processes",
                "spine_sourced_processes",
                "total_cpu_us",
                "total_runq_cpu_us",
                "total_runq_us",
                "unmeasured_processes",
            )
        },
        "cpu_time.note": "F",
        "cpu_time.runq_note": "F",
        **{
            f"cpu_time.sandbox_daemons.{key}": "C"
            for key in (
                "available",
                "casd_cpu_us",
                "cpu_us",
                "daemon_reads",
                "fuse_cpu_us",
                "fuse_views",
                "longest_find_gap_us",
                "longest_gap_us",
                "mean_gap_us",
                "read_faults",
                "sandboxes",
                "unattributed_fuse_cpu_us",
                "unread_us",
            )
        },
        "cpu_time.sandbox_daemons.reason": "F",
        **{f"cpu_time.sandbox_daemons.per_element.{_PER_ELEMENT}.{key}": "C" for key in ("fuse_cpu_us", "views")},
        **{
            f"cpu_time.per_element.{_PER_ELEMENT}.{key}": "C"
            for key in (
                "children_cpu_us",
                "coverage",
                "cpu_per_wall_second",
                "cpu_us",
                "forks_cpu_us",
                "kernel_by_reading",
                "kernel_cpu_us",
                "left_cpu_us",
                "measured",
                "missed_cpu_us",
                "runq_cpu_us",
                "runq_measured",
                "runq_unmeasured",
                "runq_us",
                "unmeasured",
                "wall_span_s",
            )
        },
        f"cpu_time.per_element_series.{_PER_ELEMENT}[][0]": "H",
        f"cpu_time.per_element_series.{_PER_ELEMENT}[][1]": "C",
        "declared_vs_used.available": "C",
        "declared_vs_used.note": "F",
        **{
            f"declared_vs_used.opens_coverage.{key}": "C"
            for key in ("elements_considered", "elements_fully_covered", "processes", "hook_covered_processes")
        },
        **{
            f"declared_vs_used.{block}[].{key}": "A"
            for block in ("unused_candidates", "used", "aggregating_dependencies")
            for key in ("element", "dependency")
        },
        **{
            f"declared_vs_used.{block}[].{key}": "C"
            for block in ("unused_candidates", "used", "aggregating_dependencies")
            for key in ("opened_files", "staged_files")
        },
        **{
            f"declared_vs_used.used[].opened_by_class.{key}": "C"
            for key in (
                "header",
                "pkg_config",
                "shared_library_linked",
                "static_library_linked",
                "executable_run",
                "directory",
                "other",
            )
        },
        "declared_vs_used.used[].interface_only": "C",
        "declared_vs_used.used[].interface_doubt": "F",
        "declared_vs_used.unused_candidates[].evidence": "F",
        "declared_vs_used.aggregating_dependencies[].reason": "F",
        "declared_vs_used.uncovered_elements[].element": "A",
        "declared_vs_used.uncovered_elements[].reason": "F",
        "declared_vs_used.skipped[].element": "A",
        "declared_vs_used.skipped[].dependency": "A",
        "declared_vs_used.skipped[].reason": "F",
        **{
            f"element_attribution.{key}": "C"
            for key in (
                "attributed_share",
                "largest_bucket_processes",
                "recognized_processes",
                "reliable",
                "tagged_processes",
                "unattributed_processes",
            )
        },
        "element_attribution.largest_bucket": "A",
        "element_attribution.unresolved_bucket": "A",
        "element_attribution.recognized_elements[]": "A",
        "element_attribution.note": "F",
        "invocation_correlation.ambiguous[]": "B:invocation",
        "invocation_correlation.unmatched[]": "B:invocation",
        "invocation_correlation.certain": "C",
        "invocation_correlation.ruled_out_by_logs": "C",
        "invocation_correlation.by_commands": "C",
        "invocation_correlation.by_commands_and_timing": "C",
        "invocation_correlation.by_timing": "C",
        "invocation_correlation.element_logs_missing": "C",
        "invocation_correlation.element_logs_without_commands": "C",
        "invocation_correlation.element_logs_unended": "C",
        "invocation_correlation.element_logs_no_sandbox": "C",
        "invocation_correlation.elements_in_plane1": "C",
        "invocation_correlation.intervals_used": "C",
        "invocation_correlation.relabelled_processes": "C",
        "invocation_correlation.resolved.{B:invocation}": "A",
        "junction_names.projects": "C",
        "lost_records[]": "F",
        "jobserver_refused": "F",
        **{f"unreadable.{key}": "C" for key in ("trace_lines", "opens_blocks", "invocation_rows", "decision_rows")},
        "junction_names.relabelled_sandboxes": "C",
        "junction_names.ambiguous_projects[]": "A",
        **{
            f"opens_captured.{_PER_ELEMENT}.{key}": "C"
            for key in ("dropped", "paths", "processes", "windows", "relative", "dirfd", "cut")
        },
        "peak_memory.available": "C",
        "peak_memory.note": "F",
        "peak_memory.job_sizes[].size_kb": "C",
        "peak_memory.job_sizes[].jobs": "C",
        "peak_memory.job_sizes[].at_most": "C",
        "peak_memory.job_sizes[].binary": "B:binary",
        "peak_memory.unsized_binaries[]": "B:binary",
        f"peak_memory.element_job_sizes.{_PER_ELEMENT}[][]": "C",
        **{f"peak_memory.per_element.{_PER_ELEMENT}.{key}": "C" for key in ("measured", "peak_rss_kb", "unmeasured")},
        "per_element_parallelism[].element": "A",
        "per_element_parallelism[].findings[]": "B:parallelism_finding",
        "per_element_parallelism[].jobs_denominator": "B:jobs_denominator",
        "per_element_parallelism[].unclassified_binaries.{B:binary}": "C",
        **{
            f"per_element_parallelism[].{key}": "C"
            for key in (
                "achieved_vs_requested",
                "mean_work_concurrency",
                "peak_work_concurrency",
                "requested_jobs",
                "resolved_jobs",
                "work_process_count",
                "work_process_lifetime_s",
                "work_span_s",
                "element_span_s",
                "serial_wall_s",
                "serial_share",
                "cpu_sampled_s",
                "cpu_contended_s",
                "uncontended_cores",
                "starved_wall_s",
                "starved_lost_s",
                "starved_sibling_wall_s",
                "starved_sibling_lost_s",
                "starved_unattributed_wall_s",
                "starved_unattributed_lost_s",
                "serial_cores_line",
                "observed_process_concurrency",
                "observed_process_concurrency_in_serial",
                "serial_wall_under_jobs_one_s",
            )
        },
        "per_element_parallelism[].serial_unknown": "F",
        "per_element_parallelism[].starved_unknown": "F",
        "per_element_parallelism[].uncontended_reference": "B:starved_reference",
        "per_element_parallelism[].starved_siblings[].element": "A",
        "per_element_parallelism[].starved_siblings[].wall_s": "C",
        "per_element_parallelism[].serial_owners[].signature": "F",
        "per_element_parallelism[].serial_owners[].wall_s": "C",
        "redundant_operations[].elements[]": "A",
        "redundant_operations[].worst_element": "A",
        "redundant_operations[].example_cmd": "F",
        "redundant_operations[].signature": "F",
        **{
            f"redundant_operations[].{key}": "C"
            for key in ("element_count", "max_element_duration_s", "occurrence_count", "total_duration_s")
        },
        "redundant_operations_coverage.excluded_element_command_blocks": "C",
        "redundant_operations_coverage.excluded_unresolved_only": "C",
        "redundant_operations_coverage.findings_cap": "C",
        "redundant_operations_coverage.omitted_beyond_cap": "C",
        "redundant_operations_coverage.total_findings": "C",
        "redundant_operations_coverage.display_floor_seconds": "C",
        "redundant_operations_coverage.note": "F",
        "resource_pressure.available": "C",
        "resource_pressure.note": "F",
        "resource_pressure.measured": "C",
        "resource_pressure.unmeasured": "C",
        **{
            f"resource_pressure.per_element.{_PER_ELEMENT}.{key}": "C"
            for key in (
                "read_bytes",
                "written_bytes",
                "major_faults",
                "minor_faults",
                "voluntary_switches",
                "involuntary_switches",
                "measured",
                "unmeasured",
                "coverage",
            )
        },
        "process_outcomes.available": "C",
        "process_outcomes.note": "F",
        "process_outcomes.unknown": "C",
        "process_outcomes.exited_zero": "C",
        "process_outcomes.exited_nonzero": "C",
        "process_outcomes.killed": "C",
        "process_outcomes.killed_by_signal.{C}": "C",
        f"process_outcomes.per_element.{_PER_ELEMENT}.killed": "C",
        f"process_outcomes.per_element.{_PER_ELEMENT}.exited_nonzero": "C",
        f"process_outcomes.per_element.{_PER_ELEMENT}.statuses.{{C}}": "C",
        "spine_policy.policy": "B:spine_policy",
        "spine_policy.sandboxes": "C",
        "spine_policy.spine_traced": "C",
        "static_census.note": "F",
        "static_census.static_executables[]": "A",
        "static_census.elements_at_risk[]": "A",
        "static_census.elements_unassessable[]": "A",
        f"static_census.per_element.{_PER_ELEMENT}.dynamic_executables": "C",
        f"static_census.per_element.{_PER_ELEMENT}.static_count": "C",
        f"static_census.per_element.{_PER_ELEMENT}.assessable": "C",
        f"static_census.per_element.{_PER_ELEMENT}.unassessable_because[]": "A",
        f"static_census.per_element.{_PER_ELEMENT}.own_static[]": "A",
        f"static_census.per_element.{_PER_ELEMENT}.static_executables[]": "A",
        f"static_census.per_element.{_PER_ELEMENT}.staged_by_dependencies.{{A}}[]": "A",
        "stream_coverage.by_coverage.{B:coverage}": "C",
        **{
            f"stream_coverage.{key}": "C"
            for key in (
                "cpu_disagreement_count",
                "cpu_from_spine_only",
                "cpu_reconciled_processes",
                "exec_chains_collapsed",
                "fork_only_exits",
                "opens_coverage",
                "opens_covered_processes",
                "processes",
                "unmatched_ends",
            )
        },
        "stream_coverage.note": "F",
        **{
            f"stream_coverage.cpu_aggregate.{key}": "C"
            for key in ("processes", "spine_cpu_us", "hook_cpu_us", "delta_us", "delta_pct")
        },
        "stream_coverage.cpu_disagreements[].pid": "C",
        "stream_coverage.cpu_disagreements[].element": "A",
        "stream_coverage.cpu_disagreements[].cmd": "F",
        **{f"stream_coverage.cpu_disagreements[].{key}": "C" for key in ("spine_cpu_us", "hook_cpu_us", "delta_us")},
    },
    "plane2-resource.json": {
        "cores_busy": "C",
        "peak_rss_bytes": "C",
        f"element_job_sizes.{_PER_ELEMENT}[][]": "C",
        "unsized_binaries[]": "B:binary",
        "job_sizes_whole": "C",
    },
    "tail/v1": {
        "schema": "B:schema",
        "producer.tool": "B:producer",
        "producer.version": "B:version",
        "producer.contracts[]": "B:schema",
        "producer.command_peaks": "B:command_peaks",
        "build_wall_us": "C",
        "complete": "C",
        "phases[].name": "B:tail_phase",
        "phases[].wall_us": "C",
        "phases[].peak_rss_bytes": "C",
        "phases[].stage": "B:tail_stage",
        "phases[].parts[].name": "B:tail_part",
        "phases[].parts[].wall_us": "C",
        "phases[].parts[].workers": "C",
        "phases[].parts[].shard_records_max_share": "C",
        # A call's argv names elements and paths: rebuilt by 6.2's command grammar.
        "phases[].calls[].verb": "F",
        "phases[].calls[].wall_us": "C",
        "phases[].calls[].exit": "C",
    },
    "element-slice.json": {
        "elements[].element_uid": "A",
        "elements[].duration_us": "C",
        "elements[].share_of_path": "C",
        "elements[].on_critical_path": "C",
        "elements_considered": "C",
        "bounded_at": "C",
    },
}
# UX-1524: v4 dropped the raw `jobserver_ledger`, which this policy never named.
POLICIES["plane2/v4"] = POLICIES["plane2/v3"]

#: `{snapshot-relative member: treatment}`, stage 4 of the design.
TREATMENTS = {
    "run/graph.json": TRANSFORM,
    "run/trace.json": TRANSFORM,
    "run/run-context.json": TRANSFORM,
    "run/sources.json": TRANSFORM,
    "run/chrome_trace.json": DROP,
    "plane2.json": TRANSFORM,
    "plane2-resource.json": TRANSFORM,
    "host-samples.jsonl": TRANSFORM,
    "element-slice.json": TRANSFORM,
    "tail.json": TRANSFORM,
    "analyze.json": DROP,
    "plane2.log.gz": TRANSFORM,
    "build.log": TRANSFORM,
    "capture-context.txt": TRANSFORM,
    ".size": DROP,
}

#: The transformed members that are text, not JSON: rewritten line by line
#: (`anonymize.tokenize_line`), a `.gz` one inflated and deflated again.
LINE_MEMBERS = frozenset({"plane2.log.gz", "build.log", "capture-context.txt"})


class Gap(NamedTuple):
    path: str  # "" is the whole member
    reason: str

    def __str__(self) -> str:
        return f"{self.path or '<member>'}: {self.reason}"


def layout_members() -> dict:
    """`{snapshot-relative member: contract}`, from `CAPTURE_LAYOUT`."""
    from .run_store import CAPTURE_LAYOUT, RUNS_DIRNAME, STORE_DIRNAME

    prefix = f"{STORE_DIRNAME}/{RUNS_DIRNAME}/<stamp>/"
    return {
        path[len(prefix) :]: contract
        for path, _presence, contract, _what in CAPTURE_LAYOUT
        if path.startswith(prefix) and not path.endswith("/")
    }


def policy_key(member: str, contract: Optional[str]) -> str:
    """The policy a member is read under: its contract, else its layout path."""
    return contract or member


_ARRAY_STEP = re.compile(r"\[\d*\]")
_ARRAY_STEPS = re.compile(r"(?:\[\d*\])+$")


def items(node: dict, value: list) -> Optional[list]:
    """`[(step, item)]` of an array at `node`; `None` where the policy names no array, or one of another length."""
    if "[]" in node:
        return [("[]", item) for item in value]
    places = [f"[{n}]" for n in range(len(value))]
    named = [k for k in node if k.startswith("[")]
    return list(zip(places, value)) if named and len(named) == len(value) and set(named) == set(places) else None


def _parse(pattern: str) -> list[str]:
    steps = []
    for part in pattern.split("."):
        # A `{...}` placeholder may itself be followed by `[]` or `[0]`.
        name = _ARRAY_STEPS.sub("", part)
        steps.append(name)
        steps.extend(_ARRAY_STEP.findall(part[len(name) :]))
    return steps


def names(pattern: str) -> list[str]:
    """The map steps of `pattern`, its array steps left out."""
    return [step for step in _parse(pattern) if not step.startswith("[")]


def compile_policy(policy: dict) -> dict:
    """The patterns as a trie: `{step: subtrie}`, and `"."` for a value class."""
    trie: dict = {}
    for pattern, klass in policy.items():
        node = trie
        for step in _parse(pattern):
            node = node.setdefault(step, {})
        node["."] = klass
    return trie


def _vocabulary(klass: str) -> Optional[Vocabulary]:
    return VOCABULARIES[klass[2:]] if klass.startswith("B:") else None


def measures(value: Any) -> bool:
    """UX-2715: a class C value is a number or a boolean; words there are not a measurement, whatever the path is called."""
    return isinstance(value, (int, float))


def _refused(klass: str, value: Any) -> bool:
    if klass == "C":
        return not measures(value)
    vocab = _vocabulary(klass)
    return vocab is not None and value is not None and vocab.fallback is None and not vocab.admits(value)


#: A class-C *key* names a number (a pid, a signal, an exit status), not a
#: measurement of its own - `_refused` only checks a `B:` vocabulary, so a
#: class-C key otherwise accepted any string verbatim.
_INTEGER_KEY_RE = re.compile(r"-?\d+")


def _key_refused(klass: str, key: Any) -> bool:
    """A map key's class, checked separately from `_refused`'s leaf values:
    a class-C key must itself look like the number it claims to be, fail-
    closed against anything else smuggled in as a key."""
    if klass == "C":
        return not (isinstance(key, str) and _INTEGER_KEY_RE.fullmatch(key))
    return _refused(klass, key)


class Step(NamedTuple):
    node: Optional[dict]  # None: the policy does not name the key
    path: str
    name: str  # the literal key, or its `{...}` placeholder
    gaps: list


def step(node: dict, key: str, path: str) -> Step:
    """Where `key` of a map at `node` leads, and the gaps the key alone makes."""
    where = f"{path}.{key}" if path else str(key)
    if key in node and not key.startswith(("{", "[", ".")):
        return Step(node[key], where, key, [])
    placeholder = next((k for k in node if k.startswith("{")), None)
    if placeholder is None:
        return Step(None, where, key, [Gap(where, "not named by the policy")])
    refused = _key_refused(placeholder[1:-1], key)
    return Step(
        node[placeholder], where, placeholder, [Gap(where, f"key {key!r} is not on its allowlist")] if refused else []
    )


def _walk_map(node: dict, value: dict, path: str) -> Iterator[Gap]:
    if not any(not k.startswith(("[", ".")) for k in node):
        yield Gap(path, "a map where the policy names none")
        return
    for key, item in value.items():
        where = step(node, key, path)
        yield from where.gaps
        if where.node is not None:
            yield from walk(where.node, item, where.path)


def walk(node: dict, value: Any, path: str) -> Iterator[Gap]:
    """Every gap in `value`, read at `node` of a compiled policy."""
    if value is None:
        return  # an absent value discloses nothing, at a leaf or a block
    if isinstance(value, dict):
        yield from _walk_map(node, value, path)
    elif isinstance(value, list):
        found = items(node, value)
        if found is None:
            named = any(k.startswith("[") for k in node)
            yield Gap(
                path, f"an array of {len(value)}, not the policy's" if named else "an array where the policy names none"
            )
            return
        for place, item in found:
            yield from walk(node[place], item, path + place)
    elif "." not in node:
        yield Gap(path, "a value where the policy names none")
    elif _refused(node["."], value):
        why = "is words where the policy says a measurement" if node["."] == "C" else "is not on its allowlist"
        yield Gap(path, f"value {value!r} {why}")


def gaps(member: str, contract: Optional[str], documents: list) -> list[Gap]:
    """Every path in `documents` (one, or one per `.jsonl` line) the policy
    for `member` under `contract` does not name, and every refused value."""
    policy = POLICIES.get(policy_key(member, contract))
    if policy is None:
        return [Gap("", f"{policy_key(member, contract)!r} has no disclosure policy")]
    trie = compile_policy(policy)
    found: list[Gap] = []
    for document in documents:
        for gap in walk(trie, document, ""):
            if gap not in found:
                found.append(gap)
    return found
