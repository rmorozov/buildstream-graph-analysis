#!/usr/bin/env python3
"""Convert a BuildStream log into Chrome Trace Event JSON.

Supports two input shapes, selected by `--format` (default `auto`,
detected per line):
  wrapped - a CI wrapper's log output (one bracketed prefix per line:
      `[tag][UTC timestamp] LEVEL: message`) wrapping BuildStream's own
      log lines. The wrapper's own UTC timestamp is the absolute time
      anchor; BuildStream's own elapsed-time prefix is not used.
  raw - a BuildStream log with no wrapper at all - BuildStream's own
      `[elapsed][hash][ action:element] STATUS message` lines directly.
      BuildStream's own log has no absolute time anchor (its `[HH:MM:SS]`
      prefix is elapsed time since the invocation started, not wall
      clock) - `--start-time` supplies one, defaulting to the input
      file's mtime.

Emits a Chrome Trace Event array (chrome://tracing / ui.perfetto.dev
compatible) with one swimlane per element and BuildStream task hash.

Used by tests/fixtures/synthetic_multi_subproject/ as the real, unmodified
conversion path (wrapped mode) from a BuildStream run log to the trace
data bga ingests - see tests/test_synthetic_multi_subproject.py for the
integration. tools/chrome_trace_to_bga_trace.py converts this tool's
Chrome Trace output the rest of the way into trace/v9 (see
docs/spec/ingestion-pipeline.md).
"""

import argparse
import json
import os
import re
import sys
from datetime import datetime, timezone

from bga.run_store import BUILD_LOG_NAME, refuse_unresolved

# UX-1385: the positionals `@last`/`@prev` name, and which file of that snapshot each takes.
SNAPSHOT_ARGUMENTS = {"input_log": BUILD_LOG_NAME}

# Regex to match your EXACT wrapper prefix and extract UTC time + the raw message
PREFIX_RE = re.compile(r"^\[.*?\]\s*\[(.*?)\]\s*[A-Z]+:\s*(.*)$")
ANSI_RE = re.compile(r"\x1b\[[0-9;]*m")

# Regex for specific wrapper events
EXEC_CMD_RE = re.compile(r"^Executing command:\s+(.*)$")
RETURN_CODE_RE = re.compile(r"^Return code:\s+(\d+)$")

# Regex for BuildStream's detailed log format (fixed for junctions and trailing spaces)
# [00:00:00][a59d6897][   build:my_package.bst] SUCCESS Staging dependencies at: /
#
# The elapsed-time bracket is captured (group 1) - unused by wrapped-mode
# processing (which anchors on the wrapper's own UTC timestamp instead)
# but required by raw mode, which has no other time source. `FAILURE` was
# added to the status alternation after a real failing build (BuildStream
# 2.7.0) showed the actual status word is "FAILURE", not "FAIL" - the
# original list never matched a real build failure at all, in either
# mode; `FAIL` is kept for tolerance in case another version/context uses
# it, but was never observed for real (see docs/spec/ingestion-pipeline.md).
BST_LOG_RE = re.compile(
    r"\[([^\]]*)\]\[([^\]]+)\]\[\s*(\w+):([^\]]+)\]\s+"
    r"(START|SUCCESS|FAILURE|FAIL|CACHED|SKIPPED|SKIP)\s+(.*)"
)
# UX-29: BuildStream's own summary header reports the resolved
# `--builders`/`--fetchers`/`--pushers` values, but never `--max-jobs`
# (native, intra-element build-system parallelism - `make -jN`). The one
# place it is recorded is the wrapper's own `Executing command:` line,
# which wrapped-mode logs always carry as their very first line. Both
# spellings are real click syntax (`--max-jobs 4` and `--max-jobs=4`).
NATIVE_MAX_JOBS_RE = re.compile(r"--max-jobs(?:[=\s]+)(\d+)")
BST_MAX_BUILD_RE = re.compile(r"Maximum Build Tasks:\s+(\d+)")
BST_MAX_FETCH_RE = re.compile(r"Maximum Fetch Tasks:\s+(\d+)")
BST_MAX_PUSH_RE = re.compile(r"Maximum Push Tasks:\s+(\d+)")

# BuildStream's own summary header prints the real, resolved target list
# unconditionally (e.g. "Targets:       base.bst, base2.bst") - present in
# both wrapped and raw logs since it comes from BuildStream itself, not
# the wrapper. This is a more reliable target-derivation source than
# parsing a wrapper's own shell command line (EXEC_CMD_RE), which only
# exists in wrapped logs and requires shell-quoting-aware parsing; see
# tools/bst_extract_run.py (P4-10), which uses this.
TARGETS_RE = re.compile(r"^\s*Targets:\s+(.*)$")
# The Pipeline header's `failed <cache key> <element>` entry: a failure bst cached earlier.
# UX-4469: BuildStream names each element it stops, then the stopped sandbox ends by a signal (130 on 2.8.2).
STOPPING_RE = re.compile(r"\[[^\]]*\]\[([^\]]+)\]\[\s*main:([^\]]+)\]\s+STATUS\s+\w+ terminating\s*$")
STOPPED_RE = re.compile(r"\[\s*main:core activity\s*\]\s+WARNING\s+.*\bTerminated\s*$")
CUT_RE = re.compile(r"buildbox-run failed with returncode (?:-\d+|130|137|143)\s*$")
CACHED_FAILURE_RE = re.compile(r"^\s*failed\s+[0-9a-f]{64}\s+(\S+)\s*$")

# `UX-612`: where the bst-invocation's opening timestamp came from -
# and so where `wall_clock.start_us` came from, since that is the same
# event. Two of the three are instants the run itself produced; the
# third is when the log file was last written, which is not one, and a
# consumer subtracting from it is wrong by however long the build ran.
START_LOG_TIMESTAMP = "log_timestamp"
START_OPERATOR_DECLARED = "operator_declared"
START_FILE_MTIME = "file_mtime"
# UX-55: BuildStream's closing Pipeline Summary, e.g.
#     Build Queue: processed 25, skipped 65, failed 0
# The trailing whitespace and the variable run of spaces after the
# comma are both real - copied from a real freedesktop-sdk log.
QUEUE_SUMMARY_RE = re.compile(r"^\s*(\w+) Queue:\s+processed\s+(\d+),\s+skipped\s+(\d+),\s+failed\s+(\d+)")

# BuildStream's own elapsed-time prefix: HH:MM:SS optionally followed by
# .ffffff (only shown with --verbose's microsecond mode), or the literal
# "--:--:--" (elapsed not yet known - shown for the very first event(s)
# before BuildStream's per-tick clock has advanced). Confirmed against a
# real BuildStream 2.7.0 build (see docs/spec/ingestion-pipeline.md) - never
# observed a nonzero elapsed value in short test builds, but the format is
# also documented directly in BuildStream's own _frontend/widget.py
# (render_time).
ELAPSED_RE = re.compile(r"^(?:(\d\d):(\d\d):(\d\d)(?:\.(\d{6}))?|--:--:--(?:\.------)?)$")

# BuildStream's own bundled scheduler defaults (buildstream/data/userconfig.yaml,
# confirmed against a real BuildStream 2.7.0 install) - used only as a last
# resort when a log has no "Maximum {Fetch,Build,Push} Tasks:" header line
# to read the real, already-resolved values from (see get_scheduler_config).
DEFAULT_FETCHERS = 10
DEFAULT_BUILDERS = 4
DEFAULT_PUSHERS = 4


def parse_elapsed_to_seconds(elapsed_str):
    """Parse a BuildStream elapsed-time bracket's contents into seconds
    (float). Returns 0.0 for "--:--:--" (elapsed not yet known - the
    least-wrong interpretation, since that literally means "less than one
    visible tick has passed"), or None if the string doesn't match the
    known format at all.
    """
    m = ELAPSED_RE.match(elapsed_str.strip())
    if not m:
        return None
    if m.group(1) is None:
        return 0.0
    hours, minutes, seconds, micros = m.groups()
    total = int(hours) * 3600 + int(minutes) * 60 + int(seconds)
    if micros:
        total += int(micros) / 1_000_000
    return float(total)


#: The commands of `bst` that build nothing: a word `build` after one is a directory's or an option's.
_BUILDS_NOTHING = ("artifact", "help", "init", "shell", "show", "source", "workspace")
#: What parts the words of `sh -c "cd p;bst build a"`: a log keeps the script's own marks.
_SHELL_JOINS = re.compile(r"[\s;&|()'\"`]+")


def _may_build(command: str) -> bool:
    """Whether a logged `bst` command can be a build (`UX-3771`); one whose subcommand is not known is, by the word."""
    if __package__:
        from .bst_run_wrapped import bst_subcommand, is_bst_command
    else:  # run as a file
        from bst_run_wrapped import bst_subcommand, is_bst_command

    words = _SHELL_JOINS.split(command)
    starts = [i for i, word in enumerate(words) if is_bst_command([word])] or [0]
    calls = [
        words[at:end] for at, end in zip(starts, [*starts[1:], None], strict=True)
    ]  # `sh -c bst show a && bst build a`
    return any("build" in call and bst_subcommand(call) not in _BUILDS_NOTHING for call in calls)


class WrapperTraceConverter:
    def __init__(self, raw_start_time_us=None, raw_start_time_source=START_FILE_MTIME):
        """
        Args:
            raw_start_time_us: absolute epoch microseconds to anchor raw-mode
                (no-wrapper) elapsed timestamps against. Unused in wrapped
                mode, which anchors on each line's own wrapper UTC timestamp
                instead. Required (by process_line_raw) when processing raw
                lines.
            raw_start_time_source: where that anchor came from (`UX-612`) -
                `_resolve_start_time_source` answers it for the same
                argument `raw_start_time_us` was resolved from. Defaults
                to the mtime, which is what `_resolve_start_time_us`
                defaults to.
        """
        self.trace_events = []
        self.last_known_ts = 0
        self.raw_start_time_us = raw_start_time_us
        self.raw_start_time_source = raw_start_time_source
        # `UX-612`: (ts, source) per bst-invocation B event, so the
        # source of the *earliest* one - the event
        # `invocation_wall_clock` takes as the run's start - is
        # answerable rather than assumed from the --format flag.
        self._invocation_starts = []

        # Wrapper state
        self.current_cmd = None
        self.current_cmd_start_ts = None
        self.is_bst = False
        self.cut_builds = 0  # UX-2682: each `bst build` of a wrapped log that no `Return code:` ends
        self.building = False

        # BuildStream state. Defaults match BuildStream's own bundled
        # scheduler defaults (see DEFAULT_* above) - overwritten if the log
        # contains the real "Maximum ... Tasks:" header lines, which report
        # the actual resolved values (including any CLI --builders/
        # --fetchers/--pushers override), not just the built-in default.
        self.bst_builders = DEFAULT_BUILDERS
        self.bst_fetchers = DEFAULT_FETCHERS
        self.bst_pushers = DEFAULT_PUSHERS
        # UX-29: real native `--max-jobs`, recovered from the wrapper's
        # own `Executing command:` line when there is one. Stays None in
        # raw mode (no wrapper line exists there) and when the invocation
        # simply didn't pass the flag - "not recorded", never a fabricated
        # default. See get_scheduler_config's docstring.
        self.bst_native_max_jobs = None
        self.queue_summary = {}
        self.targets = None  # from "Targets:" header, comma-separated string as seen
        self.stopped = False  # UX-4469: the closing line says `Terminated`
        self._stopping = set()
        self.cached_failures = set()  # elements the Pipeline header lists as `failed`
        # UX-55: {"build": {"processed": int, "skipped": int,
        # "failed": int}, "fetch": {...}} from the closing Pipeline
        # Summary. Empty when the log has none (a truncated capture,
        # or a bst subcommand that prints no summary) - absent must
        # stay distinguishable from "nothing was skipped".
        self.lane_of = {}  # (hash, element) -> a stable thread ID; two elements can share a hash (UX-4420)
        self.next_tid = 100
        # (task_hash, action, element) -> {"tid": int, "element": str, "phase": str, "action": str, "depth": int}
        # "depth" tracks nested START/terminal-status pairs sharing the same
        # key - BuildStream emits an outer START/terminal bracket
        # per real task plus one or more *nested* START/terminal pairs for
        # internal sub-phases (e.g. "Staging sources", "Caching artifact"),
        # all under the identical key (confirmed against a real
        # build - see docs/spec/ingestion-pipeline.md). Only the depth 0->1 START
        # opens a trace span and only the matching depth 1->0 terminal
        # closes it; without this, one task would read as several short spans.
        self.active_tasks = {}

        # UX-110: the wrapper's read-lag, measured rather than assumed.
        # Every per-element task's duration is available twice in a
        # wrapped log - see `_check_span_against_bst_elapsed`.
        self._plane1_agreement = {
            "tasks_compared": 0,
            "tasks_shorter_than_bst": 0,
            "shorter_than_bst": [],
            "worst_shortfall_s": 0.0,
            "worst_excess_s": 0.0,
            "worst_shortfall_task": None,
        }

        # BuildStream also logs a family of top-level, blank-hash,
        # non-element-scoped "main:core activity" phases (Loading
        # elements, Resolving elements, Initializing remote caches, Query
        # cache) before/around any real per-element FETCH/BUILD/PULL/PUSH
        # work. These are real work with a real elapsed cost - confirmed
        # material on a real ~2000-element fully-cached rebuild (P4-14) -
        # but chrome_trace_to_bga_trace.py already, deliberately, drops
        # action="main" events as "not a real element task" since they
        # have no per-element TaskKind equivalent. Tracked here as a
        # small, separate side list (never fed into
        # active_tasks/trace_events - the general per-hash depth
        # collapsing above is for genuinely nested sub-phases of one real
        # task, not this) so a consumer can surface each phase's own
        # aggregate elapsed time as a single number - not a per-element
        # breakdown, since that's not what BuildStream's own log
        # provides. These phases are confirmed strictly sequential, never
        # overlapping each other.
        #
        # A real `bst build` wraps them all in an outer "Build" bracket
        # (also action="main", also blank hash); `bst source track` wraps
        # them in "Track" instead (confirmed against a real build - see
        # docs/spec/ingestion-pipeline.md) - both spans the entire invocation
        # and are redundant with the horizon bga already computes
        # elsewhere, so both are excluded from the recorded list.
        # `bst source checkout`/`bst artifact checkout` have no such
        # outer wrapper at all (confirmed - their logs start directly
        # with "Loading elements") - nothing to exclude there.
        #
        # Critically, action="main" is *also* used for genuinely
        # per-element, real-hash-scoped work outside a plain `bst build`
        # (e.g. `bst source checkout`'s "Staging sources" and `bst
        # artifact checkout`'s "Staging dependencies"/"Integrating
        # sandbox"/"Checking out files in ..." - all logged under the
        # checked-out element's own real hash, confirmed against a real
        # build). Those must NOT be swept into this blank-hash-only
        # pipeline-level bucket - handle_bst_event only routes here when
        # hash_val is blank; a real hash falls through to the normal
        # active_tasks path below instead (see tools/bst_checkout_cost.py
        # for the separate, standalone tool that extracts *that* data -
        # checkout timing has no shared horizon with a build trace, so it
        # deliberately isn't threaded into this converter's main
        # trace/TaskKind output at all).
        self._MAIN_ACTIVITY_WRAPPER_NAMES = {"Build", "Track"}
        self.pipeline_overhead = []
        self._main_activity_stack = []

        # Raw-mode timestamp reconstruction state (UX-06) - see
        # _process_raw_line's own docstring for the real bug this fixes
        # and docs/backlog/scenarios/UX-0006-raw-log-timestamp-corruption.md for
        # the full evidence.
        self._raw_watermark_us = None
        self._raw_task_depth = {}  # (hash, action, element) -> current nesting depth
        self._raw_task_anchor_us = {}  # the same key -> that task's OUTER start ts
        self._raw_main_anchor_stack = []  # parallel to _main_activity_stack

    def get_scheduler_config(self):
        """Real (or defaulted) scheduler concurrency limits as observed in
        the log - see DEFAULT_* module constants for the fallback values
        and their source. Returned as a dict so tools/bst_run_context.py
        (P4-09) can consume it directly as run-context/v9's
        `resource_capacities`/`max_jobs` fields (PROCESS=builders,
        DOWNLOAD=fetchers, UPLOAD=pushers, max_jobs=builders - confirmed
        against real BuildStream: `--builders` is "Maximum simultaneous
        build tasks", the concurrency limit that actually gates dispatch;
        `--max-jobs` is a different, unrelated concept - parallelism
        *within* a single build task - and is not what run-context/v9's
        `max_jobs` field means).
        """
        return {
            "builders": self.bst_builders,
            "fetchers": self.bst_fetchers,
            "pushers": self.bst_pushers,
            # UX-29: `--max-jobs`, the *other* real concurrency input,
            # parsed from the wrapper's recorded invocation. None when
            # this log has no wrapper line (raw mode) or the invocation
            # didn't pass the flag - the consumer must treat that as "not
            # recorded", not as a value.
            "native_max_jobs": self.bst_native_max_jobs,
        }

    def parse_timestamp(self, ts_str):
        """Parses the wrapper's UTC stamp '2026-07-20 23:09:12,331' into epoch microseconds."""
        try:
            dt = datetime.strptime(ts_str, "%Y-%m-%d %H:%M:%S,%f").replace(tzinfo=timezone.utc)
            return int(dt.timestamp() * 1_000_000)
        except ValueError:
            return None

    def get_tid(self, hash_val, element):
        """Assigns a distinct swimlane (tid) for each element's task hash."""
        lane = (hash_val, element)
        if lane not in self.lane_of:
            self.lane_of[lane] = self.next_tid
            self.next_tid += 1
        return self.lane_of[lane]

    def end_current_command(self, end_ts, return_code=None):
        if not self.current_cmd:
            return

        event_args = {"Return Code": return_code} if return_code is not None else {}
        if return_code and return_code != "0":
            event_args["Error"] = True

        self.trace_events.append(
            {
                "name": self.current_cmd[:120] + ("..." if len(self.current_cmd) > 120 else ""),
                "cat": "bst-invocation" if self.is_bst else "wrapper",
                "ph": "E",
                "ts": end_ts,
                "pid": 1,
                "tid": 1,
                "args": event_args,
            }
        )

        if self.is_bst:
            # Force close any lingering builder tasks when the bst command ends
            for _h, task in list(self.active_tasks.items()):
                self.trace_events.append(
                    {
                        "name": f"{task['element']} [{task['phase']}]",
                        "cat": "bst-builder",
                        "ph": "E",
                        "ts": end_ts,
                        "pid": 1,
                        "tid": task["tid"],
                    }
                )
            self.active_tasks.clear()

        self.current_cmd = None
        self.is_bst = False

    def _open_bst_invocation(self, ts, label="bst (raw log)"):
        """Synthesize the bst-invocation B event raw mode has no wrapper
        'Executing command:' line to trigger - the whole raw log is one
        continuous bst invocation by definition. Kept as its own method
        so wrapped mode's real EXEC_CMD_RE-triggered path (which carries
        the real command text) is untouched.
        """
        self.current_cmd = label
        self.is_bst = True
        self.trace_events.append(
            {
                "name": label,
                "cat": "bst-invocation",
                "ph": "B",
                "ts": ts,
                "pid": 1,
                "tid": 1,
                "args": {"Full Command": label},
            }
        )
        # `UX-612`: this ts is the raw anchor, not an instant the log
        # recorded - the whole point of the field.
        self._invocation_starts.append((ts, self.raw_start_time_source))

    def invocation_start_source(self):
        """How the earliest bst-invocation B timestamp was obtained
        (`UX-612`) - the very event `invocation_wall_clock` reports as
        the run's start, so this is the provenance of
        `wall_clock.start_us`.

        Keyed on the earliest event rather than on the `--format` flag,
        because `auto` decides per line and a log can open one
        invocation each way. `None` where no bst invocation was found,
        which is the case `wall_clock` is omitted in.
        """
        if not self._invocation_starts:
            return None
        return min(self._invocation_starts, key=lambda pair: pair[0])[1]

    def _check_header_lines(self, text):
        """Check a line of BuildStream's own summary-header output
        (`Maximum {Fetch,Build,Push} Tasks:`, `Targets:`) - these are
        standalone lines (no `[hash][action:element] STATUS` bracket
        structure at all, confirmed against a real build), not per-task
        log lines, so they never reach handle_bst_event's BST_LOG_RE
        matching. Called against the wrapper-stripped message in wrapped
        mode, and the raw line directly in raw mode - both are real
        places these lines can appear (a CI wrapper wraps *every* line of
        bst's stdout, header included).
        """
        max_build_match = BST_MAX_BUILD_RE.search(text)
        if max_build_match:
            self.bst_builders = int(max_build_match.group(1))
        max_fetch_match = BST_MAX_FETCH_RE.search(text)
        if max_fetch_match:
            self.bst_fetchers = int(max_fetch_match.group(1))
        max_push_match = BST_MAX_PUSH_RE.search(text)
        if max_push_match:
            self.bst_pushers = int(max_push_match.group(1))
        targets_match = TARGETS_RE.search(text)
        if targets_match:
            self.targets = targets_match.group(1).strip()
        if "erminat" in text:
            if stopping := STOPPING_RE.search(text):
                self._stopping.add((stopping.group(1), stopping.group(2).strip()))
            self.stopped = self.stopped or bool(STOPPED_RE.search(text))
        self.cached_failures.update(CACHED_FAILURE_RE.findall(text))
        # UX-55: BuildStream's own closing Pipeline Summary, which states
        # how many elements each queue actually processed versus skipped
        # as already cached. This is the only place in the log that says
        # a run was incremental, and it is also a checksum: `processed`
        # must equal the number of elements that produced a task, or
        # extraction lost something. Same standalone-line shape as the
        # header lines above, hence the same hook.
        queue_match = QUEUE_SUMMARY_RE.search(text)
        if queue_match:
            self.queue_summary[queue_match.group(1).lower()] = {
                "processed": int(queue_match.group(2)),
                "skipped": int(queue_match.group(3)),
                "failed": int(queue_match.group(4)),
            }

    def handle_bst_event(self, ts, hash_val, action, element, status, msg, elapsed_s=None):
        # Clean up any accidental trailing whitespace from regex extraction
        action = action.strip()
        element = element.strip()

        if action == "main" and not hash_val.strip():
            self._handle_main_activity(ts, status, msg)
            return

        key = (hash_val, action, element)
        if status == "START":
            if key in self.active_tasks:
                # Nested sub-phase of an already-open task (same key) -
                # just track depth, don't touch the open span.
                self.active_tasks[key]["depth"] += 1
                return

            phase = msg.strip()
            tid = self.get_tid(hash_val, element)
            self.active_tasks[key] = {
                "tid": tid,
                "element": element,
                "phase": phase,
                "action": action,
                "depth": 1,
                # UX-110: kept so the closing line's own elapsed can be
                # checked against the span these two stamps describe.
                "start_ts": ts,
            }
            self.trace_events.append(
                {
                    "name": f"{element} [{phase}]",
                    "cat": "bst-builder",
                    "ph": "B",
                    "ts": ts,
                    "pid": 1,
                    "tid": tid,
                    "args": {"action": action, "element": element},
                }
            )
        else:  # SUCCESS, FAILURE, etc.
            task = self.active_tasks.get(key)
            if task is None:
                return
            task["depth"] -= 1
            if task["depth"] > 0:
                # Closes a nested sub-phase only - the outer span stays open.
                return
            self.active_tasks.pop(key)
            asked = (hash_val, element) in self._stopping
            self._stopping.discard((hash_val, element))
            self._check_span_against_bst_elapsed(task, ts, elapsed_s)
            self.trace_events.append(
                {
                    "name": f"{task['element']} [{task['phase']}]",
                    "cat": "bst-builder",
                    "ph": "E",
                    "ts": ts,
                    "pid": 1,
                    "tid": task["tid"],
                    "args": {
                        "Status": status,
                        "Message": msg,
                        "action": task["action"],
                        "element": task["element"],
                        **({"Cut": True} if asked and status == "FAILURE" and CUT_RE.search(msg) else {}),
                    },
                }
            )

    def _check_span_against_bst_elapsed(self, task, end_ts, elapsed_s):
        """UX-110: the same task duration, measured twice.

        A wrapped log line is stamped when the wrapper *reads* it, and
        BuildStream flushes in bursts, so both ends of a span carry a
        read-lag. The closing line also carries BuildStream's own
        measurement of that task - `[HH:MM:SS]`, truncated to whole
        seconds - which is independent of when anybody read anything.

        Compared, never substituted. The elapsed prefix is a second-
        resolution *lower bound*, so it cannot supply a better timestamp;
        and moving a `B` earlier (or an `E` later) to satisfy it would
        manufacture overlap between tasks that the capacity model would
        then report as a violation - trading a bounded measurement error
        for a fabricated finding.

        Measured on real logs: the wrapper's span runs from 0.56s short
        of BuildStream's own figure to 1.50s long, on tasks from 6s to
        1415s. Bounded, not proportional - which is why it is invisible
        on a real build and 11% of a three-second one.
        """
        if elapsed_s is None or task.get("start_ts") is None:
            return
        span_s = (end_ts - task["start_ts"]) / 1_000_000
        agreement = self._plane1_agreement
        agreement["tasks_compared"] += 1
        delta = span_s - elapsed_s
        if delta < agreement["worst_shortfall_s"]:
            agreement["worst_shortfall_s"] = delta
            agreement["worst_shortfall_task"] = {
                "element": task["element"],
                "action": task["action"],
                "span_s": round(span_s, 3),
                "bst_elapsed_s": elapsed_s,
            }
        if delta > agreement["worst_excess_s"]:
            agreement["worst_excess_s"] = delta
        if span_s < elapsed_s:
            # Provably wrong rather than merely imprecise: BuildStream
            # timed the task itself and says it ran longer than the span
            # these two stamps describe.
            agreement["tasks_shorter_than_bst"] += 1
            if len(agreement["shorter_than_bst"]) < 8:
                agreement["shorter_than_bst"].append(
                    {
                        "element": task["element"],
                        "action": task["action"],
                        "span_s": round(span_s, 3),
                        "bst_elapsed_s": elapsed_s,
                        "shortfall_s": round(elapsed_s - span_s, 3),
                    }
                )

    def get_timestamp_agreement(self):
        """UX-110: what the two independent measurements of every task's
        duration said. Empty when nothing was compared - a raw-format log
        has no second measurement, and saying so is not the same as
        saying they agreed."""
        agreement = self._plane1_agreement
        if not agreement["tasks_compared"]:
            return None
        return {
            "tasks_compared": agreement["tasks_compared"],
            "tasks_shorter_than_bst": agreement["tasks_shorter_than_bst"],
            "shorter_than_bst": agreement["shorter_than_bst"],
            "worst_shortfall_s": round(agreement["worst_shortfall_s"], 3),
            "worst_excess_s": round(agreement["worst_excess_s"], 3),
            "note": (
                "Each task's duration measured twice: the wrapped log's own "
                "timestamps, which are stamped when the wrapper read each line, "
                "against BuildStream's `[HH:MM:SS]` elapsed prefix, which is its "
                "own timing truncated to whole seconds. The difference is the "
                "wrapper's read-lag, and it bounds the resolution of every "
                "Plane 1 duration in this run. A task reported as shorter than "
                "BuildStream's own figure is provably short, not merely "
                "imprecise."
            ),
        }

    def _handle_main_activity(self, ts, status, msg):
        """Track BuildStream's top-level "main:core activity" phases
        (see the `pipeline_overhead`/`_main_activity_stack` comment in
        __init__) - a small, separate stack, deliberately not routed
        through active_tasks/trace_events at all.
        """
        phase = msg.strip()
        if status == "START":
            self._main_activity_stack.append({"phase": phase, "start_ts": ts})
            return
        if not self._main_activity_stack:
            # Unmatched terminal status with nothing open - shouldn't
            # happen in a real log, ignore defensively.
            return
        frame = self._main_activity_stack.pop()
        if frame["phase"] in self._MAIN_ACTIVITY_WRAPPER_NAMES:
            # The outermost command wrapper spans the entire invocation -
            # redundant with the horizon bga already computes elsewhere.
            return
        self.pipeline_overhead.append(
            {
                "phase": frame["phase"],
                "elapsed_us": ts - frame["start_ts"],
            }
        )

    def process_line(self, line):
        """Process one line, auto-detecting wrapped vs. raw format per
        line (matches the module docstring's `--format auto` default)."""
        line = ANSI_RE.sub("", line)

        match = PREFIX_RE.search(line)
        if match:
            self._process_wrapped_line(*match.groups())
            return

        self._process_raw_line(line)

    def process_line_wrapped(self, line):
        """Process one line, requiring the wrapper prefix (`--format
        wrapped`) - does not fall back to raw parsing."""
        line = ANSI_RE.sub("", line)
        match = PREFIX_RE.search(line)
        if not match:
            return
        self._process_wrapped_line(*match.groups())

    def process_line_raw(self, line):
        """Process one raw (unwrapped) BuildStream log line (`--format
        raw`) - does not attempt wrapper-prefix stripping."""
        line = ANSI_RE.sub("", line)
        self._process_raw_line(line)

    def _process_wrapped_line(self, utc_time_str, raw_msg):
        ts = self.parse_timestamp(utc_time_str)
        if ts is None:
            ts = self.last_known_ts
        else:
            self.last_known_ts = ts

        msg = raw_msg.strip()

        self._check_header_lines(msg)

        exec_match = EXEC_CMD_RE.search(msg)
        if exec_match:
            self.end_current_command(ts)

            self.current_cmd = exec_match.group(1)
            self.current_cmd_start_ts = ts

            # UX-29: the whole capacity-guard chain (UX-12/15/16/17/21)
            # keys off native_max_jobs and used to require the operator
            # to re-declare by hand a value that is right here, in the
            # line this parser already matches.
            native_max_jobs_match = NATIVE_MAX_JOBS_RE.search(self.current_cmd)
            if native_max_jobs_match:
                self.bst_native_max_jobs = int(native_max_jobs_match.group(1))

            # UX-2681: `$VENV/bin/bst build` is bst too
            self.is_bst = (
                " bst " in self.current_cmd
                or self.current_cmd.split(None, 1)[0] == "bst"
                or self.current_cmd.split(None, 1)[0].endswith("/bst")
            )
            self.building = self.is_bst and _may_build(self.current_cmd)
            self.cut_builds += self.building
            self._stopping.clear()
            self.stopped = self.stopped and not self.building  # UX-4469: a later build answers for itself

            self.trace_events.append(
                {
                    "name": self.current_cmd[:120] + ("..." if len(self.current_cmd) > 120 else ""),
                    "cat": "bst-invocation" if self.is_bst else "wrapper",
                    "ph": "B",
                    "ts": ts,
                    "pid": 1,
                    "tid": 1,
                    "args": {"Full Command": self.current_cmd},
                }
            )
            # `UX-612`: the wrapper stamped this line when it read it,
            # so this ts is a real instant.
            if self.is_bst:
                self._invocation_starts.append((ts, START_LOG_TIMESTAMP))
            return

        ret_match = RETURN_CODE_RE.search(msg)
        if ret_match:
            self.cut_builds -= self.building
            self.building = False
            self.end_current_command(ts, ret_match.group(1))
            return

        if self.is_bst:
            bst_match = BST_LOG_RE.search(msg)
            if bst_match:
                _elapsed, h, action, element, status, b_msg = bst_match.groups()
                # UX-110: BuildStream's own elapsed measurement of the
                # task, passed only from *this* path. In raw mode the
                # timestamps are reconstructed *from* that elapsed, so
                # comparing them there would be a tautology rather than a
                # cross-check.
                self.handle_bst_event(
                    ts,
                    h,
                    action,
                    element,
                    status,
                    b_msg,
                    elapsed_s=parse_elapsed_to_seconds(_elapsed),
                )
                return

    def _process_raw_line(self, line):
        """No wrapper prefix at all - try BST_LOG_RE directly against the
        raw line. The whole raw log is treated as one continuous bst
        invocation (there's no wrapper "Executing command:" line to
        trigger is_bst - see _open_bst_invocation).

        BuildStream's own `[HH:MM:SS]` elapsed prefix is NOT a session-
        wide clock (confirmed against the real installed BuildStream
        2.7.0 source, buildstream/_messenger.py's `timed_activity`): it
        resets to zero at the start of every individual timed activity -
        both each per-element sub-phase (Staging dependencies,
        Integrating sandbox, Running commands, ...) and, separately, the
        outer per-task bracket that wraps all of them (whose own closing
        line's elapsed is the *task's* total, relative to the task's own
        start - not the immediately preceding sub-phase's). Naively
        anchoring every line to a single global session-start timestamp
        collapses concurrent/later tasks toward the start of the file -
        see docs/backlog/scenarios/UX-0006-raw-log-timestamp-corruption.md for the
        real reproduction.

        Fix: reconstruct absolute timestamps from two real signals the
        log *does* provide - (1) each activity's own real, correctly-
        measured elapsed *duration*, and (2) the file's own line order,
        which is a genuine (if coarse) proxy for real chronological
        order, since BuildStream's scheduler serializes all workers'
        status messages into one output stream in the order it actually
        received them. Concretely: a monotonically-advancing watermark
        anchors every *new* task/activity's start to "now" (the latest
        real time established so far); each task's own real elapsed
        duration is then applied on top of that anchor. This only needs
        to get the *outer* bracket right for per-element tasks -
        handle_bst_event already only uses the first START's and the
        final closing terminal's timestamps for span boundaries (nested
        sub-phase timestamps are computed here for a sane last_known_ts
        but never drive span boundaries or the watermark itself, since
        their own elapsed is relative to a different, inner anchor).
        `main:core activity` phases (Loading elements, Resolving
        elements, ...) don't nest this way - each is tracked via
        _handle_main_activity's own real LIFO stack, so every frame's
        timestamp matters and is anchored/popped the same way.
        """
        self._check_header_lines(line)

        bst_match = BST_LOG_RE.search(line)
        if not bst_match:
            return

        elapsed_str, h, action, element, status, b_msg = bst_match.groups()
        elapsed_s = parse_elapsed_to_seconds(elapsed_str)
        if elapsed_s is None:
            return
        if self.raw_start_time_us is None:
            raise ValueError("raw_start_time_us is required to process raw-format lines")
        if self._raw_watermark_us is None:
            self._raw_watermark_us = self.raw_start_time_us

        elapsed_us = int(elapsed_s * 1_000_000)

        if action == "main" and not h.strip():
            # Main-activity phases are a genuine LIFO stack (see
            # _handle_main_activity) - every START pushes a new anchor,
            # every terminal pops and closes against it, no depth-
            # collapsing (these are sequential siblings under "Build",
            # not repeated START/terminal pairs of the same activity).
            if status == "START":
                ts = self._raw_watermark_us
                self._raw_main_anchor_stack.append(ts)
            else:
                anchor = self._raw_main_anchor_stack.pop() if self._raw_main_anchor_stack else self._raw_watermark_us
                ts = anchor + elapsed_us
                self._raw_watermark_us = max(self._raw_watermark_us, ts)
        else:
            # Per-element task - outer/nested depth-collapsing, mirroring
            # handle_bst_event's own (key in self.active_tasks)
            # check exactly, so this stays in lockstep with which START/
            # terminal it will actually treat as the outer bracket.
            key = (h, action, element.strip())
            depth = self._raw_task_depth.get(key, 0)
            if status == "START":
                if depth == 0:
                    ts = self._raw_watermark_us
                    self._raw_task_anchor_us[key] = ts
                else:
                    ts = self._raw_task_anchor_us.get(key, self._raw_watermark_us) + elapsed_us
                self._raw_task_depth[key] = depth + 1
            else:
                depth = max(0, depth - 1)
                self._raw_task_depth[key] = depth
                anchor = self._raw_task_anchor_us.get(key, self._raw_watermark_us)
                ts = anchor + elapsed_us
                if depth == 0:
                    self._raw_watermark_us = max(self._raw_watermark_us, ts)
                    self._raw_task_anchor_us.pop(key, None)

        self.last_known_ts = ts

        if not self.is_bst:
            self._open_bst_invocation(ts)

        self.handle_bst_event(ts, h, action, element, status, b_msg)

    def get_json(self):
        meta_events = [
            {
                "name": "process_name",
                "ph": "M",
                "pid": 1,
                "args": {"name": "Build System Wrapper"},
            },
            {
                "name": "thread_name",
                "ph": "M",
                "pid": 1,
                "tid": 1,
                "args": {"name": "Sequential Commands"},
            },
            {
                "name": "thread_sort_index",
                "ph": "M",
                "pid": 1,
                "tid": 1,
                "args": {"sort_index": 0},
            },
        ]

        # Add metadata for all the distinct builder threads we discovered
        for (h, _element), tid in self.lane_of.items():
            meta_events.append(
                {
                    "name": "thread_name",
                    "ph": "M",
                    "pid": 1,
                    "tid": tid,
                    "args": {"name": f"Builder {tid - 99} ({h[:8]})"},
                }
            )
            meta_events.append(
                {
                    "name": "thread_sort_index",
                    "ph": "M",
                    "pid": 1,
                    "tid": tid,
                    "args": {"sort_index": tid},
                }
            )

        return json.dumps(meta_events + self.trace_events, indent=2)


def _resolve_start_time_source(start_time_arg):
    """Which anchor `_resolve_start_time_us` uses for the same argument
    (`UX-612`), so the two never answer differently."""
    return START_OPERATOR_DECLARED if start_time_arg else START_FILE_MTIME


def _resolve_start_time_us(start_time_arg, input_log_path):
    """--start-time accepts an ISO-8601 timestamp; defaults to the input
    file's mtime (the least-wrong anchor available when the user doesn't
    know or care about absolute time - raw-log timestamps only need
    internal consistency, Part 3.1, not a particular real-world epoch)."""
    if start_time_arg:
        dt = datetime.fromisoformat(start_time_arg)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return int(dt.timestamp() * 1_000_000)
    mtime = os.path.getmtime(input_log_path)
    return int(mtime * 1_000_000)


def main(argv=None, quiet=False):
    """Convert one log. `quiet` suppresses the closing status line.

    `UX-197`: `bga timeline` calls this to build its Plane 1 half inside
    a scratch directory it deletes on the way out, so the "Open <path>"
    sentence named a file that no longer existed by the time the user
    read it. `UX-188` moved that sentence to stderr and wrote a comment
    saying it must not reach a timeline user - and then did not do it.
    The composing caller passes `quiet=True` and prints the final path
    itself.
    """
    parser = argparse.ArgumentParser(
        description="Convert a BuildStream log (wrapped or raw) to Chrome Trace Event JSON."
    )
    parser.add_argument("input_log", help="Path to the log file.")
    parser.add_argument("output_json", help="Path to save the output trace.json file.")
    parser.add_argument(
        "--format",
        choices=("auto", "wrapped", "raw"),
        default="auto",
        help="Input log format: 'wrapped' (CI wrapper prefix required), "
        "'raw' (BuildStream's own log lines only, no wrapper), or "
        "'auto' (try wrapped first, fall back to raw, per line - default).",
    )
    parser.add_argument(
        "--start-time",
        default=None,
        help="ISO-8601 timestamp to anchor raw-format elapsed timestamps "
        "against (only meaningful with --format raw or auto's raw "
        "fallback). Defaults to the input file's mtime.",
    )
    args = parser.parse_args(argv)

    if (refused := refuse_unresolved(args, SNAPSHOT_ARGUMENTS)) is not None:
        return refused

    try:
        start_time_us = _resolve_start_time_us(args.start_time, args.input_log)
    except FileNotFoundError:
        # `UX-197`: stderr and a non-zero code. This printed the error to
        # *stdout* and returned None, which `sys.exit(None)` renders as
        # exit 0 - so a missing input was a silent success to every
        # caller that checks the exit status, this file's own composing
        # caller included.
        print(f"Error: Could not find input file '{args.input_log}'", file=sys.stderr)
        return 2

    converter = WrapperTraceConverter(raw_start_time_us=start_time_us)

    try:
        with open(args.input_log, encoding="utf-8", errors="ignore") as f:
            for line in f:
                if args.format == "wrapped":
                    converter.process_line_wrapped(line)
                elif args.format == "raw":
                    converter.process_line_raw(line)
                else:
                    converter.process_line(line)
        # FIX: Use last_known_ts instead of 0 to prevent broken trace blocks at EOF
        converter.end_current_command(converter.last_known_ts)
    except FileNotFoundError:
        # `UX-197`: stderr and a non-zero code. This printed the error to
        # *stdout* and returned None, which `sys.exit(None)` renders as
        # exit 0 - so a missing input was a silent success to every
        # caller that checks the exit status, this file's own composing
        # caller included.
        print(f"Error: Could not find input file '{args.input_log}'", file=sys.stderr)
        return 2

    with open(args.output_json, "w") as f:
        f.write(converter.get_json())

    # UX-188: the payload is the file, so the status line goes to
    # stderr - and `bga timeline`, which calls this to build its Plane 1
    # half in a scratch directory, must not tell the user to open a
    # temporary path that is deleted a moment later.
    if not quiet:
        print(
            f"Successfully generated trace! Open {args.output_json} in chrome://tracing or ui.perfetto.dev",
            file=sys.stderr,
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
