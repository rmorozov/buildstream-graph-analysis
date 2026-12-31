"""UX-336: the levers that made the loop fast, held in place.

Four of them are configuration, and configuration rots silently: a
`Makefile` target loses a flag in a merge, a dev extra is dropped when
someone tidies `pyproject.toml`, and the suite goes back to ten minutes
without anything going red. The wall-clock numbers themselves are *not*
guarded — they are a property of the machine, and a guard on them would
fail on a slower laptop for no defect. What is guarded is that the
mechanism is still wired up, and that the selector still selects.

holds: rules.md#make-test-touching-while-you-work-the-tier-when-it-is-wider
holds: rules.md#a-number-or-mechanism-you-moved-annotate-the-file-asserting-it
"""

import functools
import pathlib
import re
import subprocess
import sys

import pytest

REPO = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "tools"))

import dev_close_task as close_task
import dev_touching

MAKEFILE = (REPO / "Makefile").read_text(encoding="utf-8")
PYPROJECT = (REPO / "pyproject.toml").read_text(encoding="utf-8")


class _Done:
    """What `subprocess.run` hands back, for a `main()` that must not
    actually start pytest."""

    def __init__(self, returncode, stdout):
        self.returncode, self.stdout, self.stderr = returncode, stdout, ""


class TestTheSuiteStillRunsInParallel:
    def test_every_test_target_carries_the_parallel_flag(self):
        """375s -> 148.7s in the audit's trial, 642s -> 194s re-measured
        here. A target that loses `$(PYTEST_XDIST)` gets the old number
        back and says nothing."""
        targets = re.findall(r"^(test[a-z-]*):\n\t(.+)$", MAKEFILE, re.M)
        assert targets, "no test targets found; the Makefile shape moved"
        missing = [name for name, body in targets if "pytest" in body and "$(PYTEST_XDIST)" not in body]
        assert not missing, (
            f"{missing} run pytest without $(PYTEST_XDIST). Every tier runs "
            "parallel or the loop is back where UX-336 found it."
        )

    def test_the_flag_defaults_to_auto_and_can_be_turned_off(self):
        assert re.search(r"^PYTEST_XDIST \?= -n auto$", MAKEFILE, re.M), (
            "PYTEST_XDIST is not defaulted to `-n auto`, or is no longer "
            "overridable with `?=` - the off switch is what makes `-x` and "
            "`pdb` usable"
        )

    def test_xdist_is_a_declared_dev_dependency(self):
        assert "pytest-xdist" in PYPROJECT, (
            "pytest-xdist is not in the dev extras, so a fresh `pip install -e '.[dev]'` cannot run `make test`"
        )
        assert '"pytest-xdist' in PYPROJECT.split("[project.optional-dependencies]")[1].split("\n]")[0], (
            "pytest-xdist is mentioned but not in the dev extra list"
        )

    def test_ci_still_runs_the_small_tier_single_process(self):
        """The one thing parallelism can hide: an ordering assumption. The daily run (`UX-2691`) takes the
        tier single-process, so a test that passes only because xdist separated it reds within a day."""
        ci = (REPO / ".github/workflows/timing.yml").read_text(encoding="utf-8")
        assert "PYTEST_XDIST= " in ci, (
            "no CI step runs a tier single-process; a suite that is only ever run parallel has untested parallel-safety"
        )


@functools.lru_cache(maxsize=1)
def _selection_sizes():
    """`{module: how many files a one-module diff selects}`.

    `UX-662`: the two clauses below are two readings of one sweep, and
    each ran it - `select()` greps every test file per module, so the
    pair cost twice what the measurement does. Cached because the tree
    does not change inside a run; the clauses that vary the map
    replace `dev_touching.touch_map` and never reach here.
    """
    return {m: len(dev_touching.select([m])[0]) for m in dev_touching.touch_map()}


class TestTheSelectorStillSelects:
    # `UX-606`: measured over all 85 mapped modules, not one. The
    # ceilings sit above min 11 / median 17 / p90 40 / max 124
    # (`UX-624`, which added the `from x import y` spelling) with room,
    # so ordinary drift is quiet and a shape change is loud.
    #
    # `UX-730` moved the census 14 -> 19, and re-measured over 88 mapped
    # modules: min 14 -> 19, median 20 -> 25, p90 43 -> 47, max 128 ->
    # 131 - not a uniform +5, because five of the new census files were
    # already grep-reachable from some modules' own selections. Same
    # +2 headroom kept on p90 and max; median left at the measurement.
    #
    # `UX-737` moved the census 19 -> 31 (the subprocess-population
    # half `UX-730` deferred), re-measured over 94 mapped modules: min
    # 19 -> 31, median 25 -> 37, p90 47 -> 58, max 131 -> 143. Same
    # convention: median at the measurement, +2 headroom kept on p90
    # and max.
    #
    # `UX-752` derived two guards' spelling tables from
    # `dev_track_cost.count_word`, so two more test files name that
    # module and its selection grew by two. Measured either side:
    # median 37 at `0c334ed`, 38 with the imports, p90 and max
    # unmoved. Median at the measurement, as above.
    #
    # `UX-683` added one test file naming `bga.findings`,
    # `bga.correlate`, `bga.graph.fan_in`, `bga.ingest.loader` and
    # `bga.ingest.models` - a module already at the widest selection
    # gained one more file. Measured: median 37, p90 59, max 145 -> 146.
    # Only max moves, +2 headroom kept on it as above; median and p90
    # are still under their ceiling.
    #
    # Round 111 added four test files (`UX-680`, `UX-684`, `UX-805`,
    # `UX-678`'s CLI guards); max 148 -> 149, +2 headroom as above.
    #
    # Round 116 added seven test files over nineteen rows; measured
    # median 37, p90 57, max 152 over 539 files. Max 152 -> 154, +2.
    #
    # Round 119 added four test files over five rows (the snapshot
    # switch, the broker's memory sum and leak audit, the probe's
    # guard); measured median 37, p90 58, max 155 over 551 files.
    # Max 154 -> 157, +2 headroom as above.
    #
    # Round 131 added two test files over two rows (the cache's ceiling,
    # the transfer rate); measured on that branch median 36, p90 59,
    # max 158 over 564 files.
    #
    # Round 132 added four test files over four rows (the CPU floor, the
    # resolved width, the token width series, the CPU curve); measured
    # on that branch median 36, p90 59, max 159 over 566 files.
    #
    # Merged: the two rounds ran in parallel off one base, and their
    # files name overlapping modules, so the widest selection lands
    # above either branch's own reading rather than at the larger of
    # them. Measured over the merge: median 36, p90 59, max 160 over
    # 568 files (105 modules). Max 161 -> 162, +2 headroom as above;
    # median and p90 are still under their ceiling.
    #
    # Then `UX-898`/`UX-903` merged, adding two more test files naming
    # modules this branch's files already name: measured over that
    # merge median 36, p90 59, max 162 over 570 files (106 modules).
    # Max 162 -> 164, +2 headroom as above.
    #
    # Round 138's chain, with `UX-956`'s lane guard naming the docs:
    # measured median 37, p90 57, max 165 over 590 files. Max 164 -> 167.
    #
    # `UX-1005` track C added six test files, two of which name
    # `bga.cli` (`analyzed`/`_resolve_admission_wait`): measured median
    # 38, p90 59, max 169 over 623 files. Max 167 -> 169, +0 headroom -
    # the measurement is already at the prior ceiling plus the +2 two
    # rounds ago spent; median and p90 unmoved.
    # `UX-1005`'s default-line guard names `bga.cli` too: max 170 over 625.
    # `UX-1031`'s declaration guard names it too: max 171 over 640.
    # `UX-1037`'s bound guard runs `-m bga.cli` now: median 38, p90 59, max 172 over 641.
    # `UX-1064`'s CLI-level resolve refusal test names `bga.cli` too:
    # median 38, p90 59, max 173 over 649.
    # `UX-1073`'s reuse guard names `bga.cli`: median 38, p90 59, max 173 over 648.
    # `UX-1103`: #298's UX-1064 and #300's UX-1073 each name `bga.cli`; merged: median 38, p90 61, max 174 over 677.
    # `UX-1083`'s review test names the tracer and `bst_extract_run`: median 38, p90 62, max 174 over 679.
    # `UX-1120`'s census member adds one file to every selection: median 39, p90 63, max 175 over 697.
    # Round 151's merged tree (UX-1112/1113/1119's guards name the lint tools): median 40 over 700.
    # `UX-900`'s tree-of-bundles guard runs `bundle --load DIR` through `bga.cli`: median 40, p90 63, max 176 over 702.
    # Round 152's merged tree (UX-1106's, UX-1131's and UX-1134's guards name `bga.cli`): median 40, p90 63, max 179 over 718.
    # `UX-1138`'s pinned guard runs `analyze` through `bga.cli`: median 40, p90 64, max 180 over 723.
    # Round 154's merged tree (13 guards over the viewer's modules): median 40, p90 65, max 180 over 736.
    # Round 161's merged tree (14 browser guards over the viewer): median 40, p90 65, max 184 over 782.
    # Round 163's merged tree (the round's guards over findings, the viewer and the schema): median 40, p90 66, max 189 over 795.
    # Round 165's merged tree (owner-call default; the round's guards over findings, the viewer and the sweep):
    # median 40, p90 66, max 193 over 803.
    # `UX-902`'s census member adds one file to every selection: median 41, p90 67, max 194 over 806.
    # The pilot-kit round's merged tree (UX-1285/1286/1295/1288's guards run `bga.cli`): median 41, p90 67, max 196 over 814.
    # `UX-1296`'s pilot guard reads `bga.compare.MIN_BASELINE_RUNS`, and `compare` is the p90 module: median 41, p90 68, max 196 over 814.
    # `UX-1290`'s command-section guard reads `bga.cli`'s parser: median 41, p90 68, max 197 over 816.
    # `UX-1291`'s sharing-guide guard runs `bga.cli.main`: median 41, p90 68, max 198 over 817.
    # `UX-1300`'s jobserver-guide guard imports `bga.cli`: median 41, p90 68, max 199 over 818.
    # `UX-1301`'s help guard reads `bga.cli`'s translators: median 41, p90 68, max 200 over 819.
    # `UX-1302`'s snapshot guard runs `bga.cli.main`: median 41, p90 68, max 201 over 820.
    # Round 168's merged tree (UX-1304/1311/1312's guards over the shim, the tracer and `bga.cli`): median 41, p90 68, max 204 over 827.
    # Round 169's restructuring guard runs `bga.cli.main`: median 41, p90 68, max 205 over 830.
    # Round 170's merged tree (UX-1320..1331's guards over `bga.cli`, `bga.blast` and the shim): median 41, p90 69, max 209 over 837.
    # Round 170, review 37's rows (UX-1332..1334: three guards over `bga.cli`, `bga.schemas`, `bga.compare`): median 41, p90 70, max 210 over 840.
    # Round 170 merged with round 169 (`UX-998`'s guards join the selection): median 41, p90 70, max 211 over 843.
    # `UX-1283`'s seed guard runs `bga.cli`'s jobserver translator: median 41, p90 70, max 212 over 847.
    # The field-test rows' merged tree (UX-1357/1363/1364/1365/1366's guards run `bga.cli`): median 41, p90 70, max 217 over 871.
    # `UX-1368`'s regime guard runs `bga.cli`'s builders line: median 41, p90 70, max 218 over 873.
    # This batch's merged tree (UX-1367/1377/1381's guards, the census growing to 36): median 42, p90 71, max 220 over 884.
    # `UX-1389`'s third rework and `UX-1396`'s guard run `bga.correlate`, `bga.cli`: median 43, p90 71, max 222 over 890.
    # `UX-1398`'s guards run `bga.cli`, `bga.ingest.loader`: median 43, p90 71, max 223 over 892.
    # `UX-1405`'s guard runs `bga.cli`'s builders line and `bga sweep`: median 43, p90 72, max 224 over 898.
    # `UX-1403`'s guard runs `bga.compare`, `bga.findings`, `bga.cli`: median 43, p90 73, max 225 over 899.
    # `UX-1401`'s guard runs `bga.cli`, `bga.analyzer`: median 43, p90 73, max 226 over 900.
    # `UX-1406` grows the census to 37, so every mapped module gains that one file: median 44, p90 74, max 227 over 900.
    # `UX-1465`'s guard runs `bga.cli`'s jobserver width parse: median 44, p90 74, max 228 over 924.
    # Round 182's merged tree (UX-1510/1511/1521/1523's guards run `bga.cli`'s capture path): median 44, p90 74, max 229 over 962.
    # Round 184's merged tree (UX-1516's doctor guard runs `bga.cli`): median 44, p90 74, max 230 over 983.
    # UX-1575: a new test file names the widest module: max 230 -> 231 over 1016.
    # UX-1578: and a second: 231 -> 232 over 1017.
    # Round 192 merged tree (UX-1571/1577/1579 and wave d): p90 74 -> 75, max 232 -> 233 over 1018.
    # `UX-1497`, `UX-1592` grow the census to 39 (two guards glob `.claude/agents/` and the leak example): median 46, p90 77, max 235 on the tree merged with round 192.
    # `UX-2015` adds one file naming `bga.cli` (max 236).
    # `UX-2182` grows the census to 40 (its guard globs `.github/workflows/`): median 47, p90 78, max 237.
    # `UX-2187`, `UX-2189` add two files naming `bga.cli` (max 239 over 1107).
    # `UX-2211` adds one file naming `bga.cli` (max 240 over 1110).
    # `UX-2273`'s guard adds one file naming `bga.cli` (max 241 over 1115; ae025549f measures 240 on the same map).
    # `UX-2275`'s guard adds one file naming `bga.cli` (max 242).
    # `UX-2223` adds one file naming `bga.cli` (max 243 over 1116).
    # `UX-2220` adds one file the widest module's selection takes (max 244 over 1117).
    # Round 226 merged onto #429 (UX-2273/2275 and UX-2223/2220 together): max 245 over 1130.
    # `UX-1807`'s guard adds one file naming `bga.cli` (max 247 over 1157).
    # `UX-1800`'s guard adds one file naming `bga.cli` (max 247 over 1156).
    # `UX-1801`'s guard adds one more (max 248 over 1157).
    # `UX-2500` grows the census to 41: median 48, p90 79, max 247 over 1156.
    # `UX-1931` adds one file naming `bga.cli` (max 248 over 1161).
    # `UX-2551` and `UX-2550` add one file each naming `bga.cli`: max 252 over 1166.
    # Round 253's export guards: max 253 over 1182.
    # Round 255's daemon guard runs `bga analyze`: max 254 over 1185.
    # Round 251 adds two files naming `bga.cli`, then `UX-2681`'s one: p90 80, max 255 over 1188.
    # Both on one tree: max 256 over 1189.
    # Rounds 263 and 264 add five guards naming `bga.cli`: max 261 over 1195.
    # Rounds 264, 267 and 268 on one tree: max 263 over 1209.
    # Round 265 adds one guard naming `bga.cli`: max 264 over 1215.
    # Round 289 adds two guards naming `bga.cli`: max 266 over 1235.
    # Round 267's advice guard runs the CLI: max 257 over 1188; round 268's three guards: 258 over 1194.
    # `UX-3041` adds one more: max 265 over 1234.
    # `UX-3042` adds one more: max 266 over 1235.
    # Round 291 adds two guards over the tracer: max 268 over 1238.
    # Round 284 adds eight guards that run the CLI: max 274 over 1244.
    # Rounds 284, 289 and 293 on one tree: max 276 over 1249.
    # `UX-1803` adds one more: max 277 over 1253.
    # `UX-1804` and `UX-1815` add one each: max 279 over 1261.
    # Round 300 adds two guards that run the CLI: max 281 over 1265.
    # Rounds 297, 299, 300 and 301 on one tree: p90 82 over 1271.
    # Round 302 adds one that compares two runs: max 282 over 1275.
    # `UX-3414`..`UX-3422` add seven naming `bga.cli`, two of them `bga.compare`: p90 83, max 289 over 1285.
    # `UX-3424` adds one naming `bga.cli` and `bga.compare`: p90 84, max 290 over 1288.
    # `UX-3410` and `UX-3411` add two naming `bga.cli`: max 292 over 1292.
    # `UX-1999`, `UX-2193` and `UX-2907` add three naming `bga.cli`: max 295 over 1300.
    # `UX-3425` and `UX-3560` add two that compare two runs: p90 86, max 297 over 1307.
    # Round 313 adds two guards naming the token client: median 49 over 1310.
    # `UX-3621` adds one that compares two runs: median 49, p90 87, max 298 over 1315.
    # `UX-3703` adds one naming `bga.cli`: max 299.
    # `UX-3751`'s guard names a line filed on `bga/cli.py`: max 300 over 1318.
    # `UX-3725` adds one naming `bga.cli`: max 300 over 1319.
    # Both on one tree: max 301 over 1319.
    # Round 322 adds four naming `bga.cli`: max 305 over 1323.
    # `UX-3774`'s guard names `bga.cli`: max 306 over 1332; with round 333, max 309 over 1338.
    # Round 333 adds three naming `bga.cli`: max 308 over 1335.
    # `UX-3744`'s guard names `bga.cli`: max 310 over 1344.
    # `UX-4007`'s guard names `bga.cli`: max 311 over 1346.
    # `UX-3961`'s guard names `bga.cli` too: p90 88, max 312 over 1355.
    # `UX-4008`'s guard joins it: max 313.
    # `UX-4021`'s guard joins it: max 314.
    # With rounds 338, 340 and 339 on one tree, and `UX-4001`'s and `UX-4005`'s guards: p90 90 over 1364.
    # `UX-4240`'s guard names `bga.cli`: max 315 over 1369.
    # `UX-4162`'s guard joins it: max 316 over 1372.
    # `UX-4143`'s guard joins it: max 317 over 1373.
    # `UX-4221` and `UX-4222` add one each that compare two runs: p90 91 over 1375.
    # `UX-4481`'s guard names `bga.cli`: max 318 over 1390.
    # `UX-4461`'s guard writes the page by `bga.cli`: max 319 over 1391.
    # `UX-4343`'s guard compares two runs too: p90 92 over 1394.
    # `UX-4468`'s guard names `bga.normalize.timestamps`, and `UX-4469`'s `bga.cli`: p90 92, max 320 over 1395.
    # With rounds 364 to 369 and 366 on one tree: p90 93 over 1400.
    CEILING = {"median": 49, "p90": 93, "max": 320}
    POPULATION_FLOOR = 60
    #: `UX-645`: **13 census + 14 of your own**. The census floor is
    #: inside this bound because those files run - the figure is what
    #: pytest is handed - and it is the same 13 under all 87 mapped
    #: modules, so 48% of the bound is spent before a module's own
    #: tests are counted. Derived below rather than trusted.
    #:
    #: `UX-718` moved the census 11 -> 13 and every figure here moved
    #: with it, by exactly two: min 11 -> 13, median 17 -> 19, p90 40
    #: -> 41, `store_aggregate` 25 -> 26. The floor is a fixed cost on
    #: every selection, so a bound that did not move with it would say
    #: the census can never grow - which is the opposite of what
    #: `UX-718` argued. The 14 of your own is unchanged, and that is
    #: the half this bound is actually about.
    #:
    #: Round 98 moved it 13 -> 14, declaring `UX-713`'s skill-membership
    #: guard (it walks `.claude/skills/` and no grep selects it). Same
    #: arithmetic: 27 -> 28, so "14 of your own" still holds.
    #:
    #: `UX-730` moved it 14 -> 19: the detector widened to a guard whose
    #: population is a named index file reached through a tool function
    #: rather than a direct `WALKS` name, and five of those were already
    #: in the tree. Same arithmetic: 28 -> 33.
    #:
    #: `UX-737` moved it 19 -> 31: the detector widened again, to a
    #: guard whose population comes from a subprocess (`git ls-files`,
    #: `pytest --collect-only`) rather than a tool function - twelve
    #: pre-existing guards, `UX-730`'s own deferred half. Same
    #: arithmetic: 33 -> 45. `store_aggregate`'s own grep-only count is
    #: still 14, unchanged - measured 41 rather than the arithmetic's
    #: 45 because 4 of the 14 are now also census members, but `HANDFUL`
    #: keeps the stated formula's headroom rather than the tighter
    #: measured one.
    #:
    #: `UX-940` moved it 31 -> 32 (its register guard walks `bga/`).
    #: Same arithmetic: 45 -> 46; `WIDE` unchanged at 46.
    #: `UX-996` moved it 32 -> 33 (its guard walks every tracked `.md`).
    #: Same arithmetic: 46 -> 47.
    #: `UX-1120` moved it 33 -> 34 (its guard walks every tracked `.py`).
    #: Same arithmetic: 47 -> 48.
    #: `UX-902` moved it 34 -> 35 (its guard lists `docs/cases/` with `git ls-files`).
    #: Same arithmetic: 48 -> 49.
    #: `UX-1381` moved it 35 -> 36 (its guard globs `.claude/agents/`).
    #: Same arithmetic: 49 -> 50.
    #: `UX-1406` moved it 36 -> 37 (its guard walks `.github/`,
    #: `.circleci/` and `tools/` for a BuildStream install).
    #: Same arithmetic: 50 -> 51.
    #: `UX-1497` and `UX-1592` moved it 37 -> 39 (their guards glob
    #: `.claude/agents/` and the leak example's wrappers). Same arithmetic: 51 -> 53.
    #: `UX-2182` moved it 39 -> 40 (its guard globs `.github/workflows/`). Same arithmetic: 53 -> 54.
    #: `UX-2500` moved it 40 -> 41 (its guard greps `examples/`, `tools/` and the guides). Same arithmetic: 54 -> 55.
    HANDFUL = 55
    CENSUS_FLOOR = 41

    # Wide because the module's name is how a test invokes it, not
    # because the selector is wrong. `UX-606` argued each one.
    #
    # `UX-730`: `bga/report/_shared.py` (33) and
    # `tools/native_trace/bwrap_shim.py` (32) left when `HANDFUL` moved
    # 28 -> 33 with the census - neither was wide by name or map, only
    # by a bound the census widening itself raised past them.
    WIDE = {
        "bga/cli.py",
        "tools/bga_view.py",
        "tools/bst_native_build_tracer.py",
        "bga/ingest/models.py",
        "bga/report/text.py",
        "bga/analyzer.py",
        "tools/bga_snapshot.py",
        "bga/run_store.py",
        "bga/compare.py",
        "bga/findings.py",
        "tools/native_trace/trackevent.py",
        "tools/bga_timeline.py",
        "tools/native_trace_to_chrome_trace.py",
        "tools/bst_extract_run.py",
        "bga/tools_dispatch.py",
        "bga/attribution/blame_chain.py",
        "bga/correlate.py",
        "bga/report/json.py",
        "bga/schemas.py",
        # Round 165: 49 = 30 census + 19 named, one over `HANDFUL`. Wide by **name**: UX-1264/1271's
        # step guard imports the resource-wait hint it checks from `bga.report._shared`.
        "bga/report/_shared.py",
        # Round 168: wide by **name**: the documented-invocations guard reads it for the build-class flags.
        "tools/_run_context_common.py",
        # Round 170: 51, two over `HANDFUL`. Wide by **name**: UX-1321/1326/1330's guards run `bga.blast` to price a junction.
        "bga/blast.py",
        # Round 366: 56, one over `HANDFUL`. Wide by **name**: UX-4468's guard clamps a build's starts by the edges it waited on.
        "bga/normalize/timestamps.py",
        # Round 209: 54 = 39 census + 15 own, one over `HANDFUL`. Wide by **name**: UX-1930's preflight guard and
        # the doctor guards invoke `tools.bga_doctor` (10 files name it; 4 of them also by map entry).
        "tools/bga_doctor.py",
        # Round 235: 55, one over `HANDFUL`. Wide by **name**: UX-2220/2236's keeper guards run a stand-in bst through
        # `run_wrapped`, the launch the capture itself uses.
        "tools/bst_run_wrapped.py",
        # `UX-740`, round 102: 46 = 31 census + 16 named, one over the
        # bound. Wide by **name**: loading a fixture run is what a guard
        # does to get one, so `from bga.ingest.loader import load_all`
        # is the sixteenth such line and the sixteenth is what tipped
        # it. Its map entry is 193 files, seven times `MAP_ENTRY_CAP`,
        # so `UX-605`'s rule discards it and the 16 are the whole
        # selection.
        "bga/ingest/loader.py",
        # `UX-624`: 14 -> 27. A one-word stem is not a token, so every
        # one of its 16 importers reached it only as `from bga import
        # contracts`; the width is those edges, not a looser rule.
        "bga/contracts.py",
        # `UX-644`: 36 = 23 map + 11 census + 4 named. The first member
        # here that is wide by map and not by name: its entry is 23,
        # one under `MAP_ENTRY_CAP`, so it counts in full.
        "bga/report/rate.py",
        # `UX-730`, round 100: 35 = 19 census + 16 named, one over the
        # bound. Wide by **name** and not by map - its map entry is 180
        # files, seven times `MAP_ENTRY_CAP`, so `UX-605`'s rule
        # discards it and the 16 are what a `fan_in` grep really finds.
        # It joined the *population* rather than the tree: CI's adopted
        # map went 88 -> 94 modules and named it for the first time, so
        # a branch that has not merged main cannot see this row at all
        # (`UX-716`'s class, in the map instead of the ledger).
        "bga/graph/fan_in.py",
        # `UX-681`: both at 29 against a bound of 27, and both tipped
        # over by the same new file. They are the two modules a graph
        # guard cannot avoid naming - `edg` is where reachability and
        # dominators live and `loader` is how a fixture becomes a graph
        # - so their width is the shape of the tree rather than a loose
        # rule, and it will keep rising with every graph item. They
        # crossed at 26 against 25 and stayed across when `UX-718`
        # moved both figures by two; `store_aggregate` crossed on the
        # same census change and is *not* here, because at 26 against
        # 27 it went back under and the worked example still holds.
        #
        # `UX-737`: `loader` left (45 against the new 45 - equal, not
        # over) when `HANDFUL` moved 33 -> 45 with the census; `edg`
        # stayed (46 against 45), one file over.
        "bga/graph/edg.py",
        # `UX-849`: 46 against 45, one file over - its own new tests
        # (`test_the_broker_grants_by_slack.py`'s Broker fixtures,
        # `test_bwrap_shim.py`'s proxy-auth cases) plus
        # `test_sandbox_stderr_and_replay.py`'s own shim import name it,
        # the same shape `edg`/`fan_in` already carry: the tree's own
        # growth, not a loose rule.
        "tools/native_trace/bwrap_shim.py",
        # `UX-932`: 46 against 45, wide by **name** - every backlog guard
        # imports the one tool that reads and derives the backlog, and
        # `UX-935`'s and `UX-932`'s own guards are the 45th and 46th.
        "tools/dev_close_task.py",
        # `UX-3820`: one over `HANDFUL`, wide by **name**: its guard reads a junit through `measured`.
        "tools/dev_tier_drift.py",
        # `UX-1036`: 48 = 33 census + 15 named, one over 47. Wide by
        # **name**: the export's `omitted` sentence is `plane2.py`'s, and
        # `test_the_export_message_is_punctuated.py` is the fifteenth.
        "bga/plane2.py",
        # `UX-900`: 49 = 34 census + 15 named, one over 48. Wide by
        # **name**: every bundle guard imports `bga.bundle`, and
        # `test_a_tree_of_bundles_is_a_store.py` and `UX-1066`'s
        # `test_a_raw_log_travels_tokenized.py` tip it.
        "bga/bundle.py",
        # `UX-2012`: 54, one over `HANDFUL` (53 without the guard). Wide by **name**: the descriptor guard stages the
        # pinned make-4.2 through `nix_store_fetch.PINS`, the only place that store path is pinned.
        "tools/nix_store_fetch.py",
        # Round 242: 56, one over `HANDFUL`. Wide by **name**: UX-2550's guard runs it as a stranger, by its path.
        "tools/bst_log_to_chrome_trace.py",
    }

    def test_a_one_module_change_selects_a_handful_not_the_suite(self):
        """The worked example, and `UX-606` measured the population it
        used to stand for. `store_aggregate` is a distinctive two-word
        name, which is why 25 holds here; the selector's own contract
        is the distribution below.

        `UX-606` measured min 11 / median 16 / p90 38 / max 116;
        `UX-624` re-measured it at min 11 / median 17 / p90 40 / max
        124 after the import spelling joined the grep; `UX-718` at min
        13 / median 19 / p90 41 / max 127 after the census took two
        more; round 98 at min 14 / median 20 / p90 43 / max 128 over
        87 modules, after the census took one more. p90 moved by two,
        not one - the floor is flat, the tail is not."""
        selected, _ = dev_touching.select(["bga/store_aggregate.py"])
        assert 1 <= len(selected) <= self.HANDFUL, (
            f"a one-module diff selected {len(selected)} files. The point is "
            "to be faster than the tier; selecting everything is not."
        )
        assert "tests/unit/test_the_aggregate_says_what_it_mixes.py" in selected, (
            f"the file whose whole subject is the changed module was not selected: {selected}"
        )

    def test_the_selection_is_a_fraction_of_the_suite(self):
        """`UX-606`. The claim `store_aggregate` used to carry alone,
        measured over every module the map names — 85 of them against
        456 test files:

            min 11 · median 16 · p90 38 · max 116 (`bga/cli.py`, 25%)

        The ceilings carry headroom over those, and each failure names
        the figure it read, because the point is a selector faster than
        the tier and not a number for its own sake."""
        sizes = sorted(_selection_sizes().values())
        assert len(sizes) >= self.POPULATION_FLOOR, (
            f"only {len(sizes)} modules in the map — the population is broken, not the selector"
        )
        total = len(dev_touching.test_files())
        got = {"median": sizes[len(sizes) // 2], "p90": sizes[int(0.9 * len(sizes))], "max": sizes[-1]}
        over = {k: v for k, v in got.items() if v > self.CEILING[k]}
        assert not over, (
            f"the selection outgrew its measured shape: {got} against {self.CEILING}, over a suite of {total} files"
        )

    def test_the_wide_modules_are_named_and_not_merely_tolerated(self):
        """The clause that makes a *new* wide module loud. Width is
        honest in two shapes, so the old ≤25 bound was the wrong one:
        by **name**, where the module's name is what a test says to
        invoke it — 116 files name `bga.cli` because they run the CLI
        — and by **map**, where a coverage entry under
        `MAP_ENTRY_CAP` carries a module tests never name
        (`UX-644`: `bga/report/rate.py`, 23 of its 36). A module
        joining or leaving the set has to be argued here, beside its
        name."""
        wide = {m for m, size in _selection_sizes().items() if size > self.HANDFUL}
        assert wide == self.WIDE, f"joined: {sorted(wide - self.WIDE)}; left: {sorted(self.WIDE - wide)}"

    def test_an_over_wide_map_entry_is_not_a_selection(self, monkeypatch):
        """`UX-605`. `--cov-context=test` attributes a module's
        import-time lines to every test that imports it, so the map CI
        adopted in `0bc5aff` named 200 of 449 files for
        `bga/progress.py`. A selection that wide is not one."""
        wide = dev_touching.test_files()[: dev_touching.MAP_ENTRY_CAP + 1]
        monkeypatch.setattr(dev_touching, "touch_map", lambda: {"bga/store_aggregate.py": wide})
        selected, why = dev_touching.select(["bga/store_aggregate.py"])
        assert len(selected) <= self.HANDFUL, f"the map widened the selection to {len(selected)}"
        assert not [n for n in selected if "map" in why.get(n, [])], (
            "an entry over the bound still contributed to the selection"
        )

    def test_a_narrow_entry_in_the_same_map_is_still_used(self, monkeypatch):
        """The half that stops the cap becoming 'ignore the map'. The
        import chain a grep cannot see is why `UX-524` exists."""
        unrelated = "tests/unit/test_the_loop_stays_fast.py"
        monkeypatch.setattr(
            dev_touching,
            "touch_map",
            lambda: {"bga/store_aggregate.py": [unrelated], "bga/progress.py": dev_touching.test_files()},
        )
        selected, why = dev_touching.select(["bga/store_aggregate.py"])
        assert unrelated in selected and "map" in why[unrelated], (
            f"a one-file map entry was dropped with the wide ones: {why}"
        )

    def test_the_map_in_the_tree_says_which_entries_it_cannot_use(self):
        """`wide_entries()` is what `--why` prints, so it is derived
        here rather than trusted. Written first as "every reported
        entry is over the cap", it stayed green when the reporter was
        made to report nothing - vacuous both ways. Equality reddens.

        48 of 85 on the map `0bc5aff` adopted; 0 on a clean map, which
        is the same assertion."""
        mapped = dev_touching.touch_map()
        cap = dev_touching.MAP_ENTRY_CAP
        derived = {k: len(v) for k, v in mapped.items() if len(v) > cap}
        assert dev_touching.wide_entries() == derived, "what --why reports is not what the map holds"

    def test_the_bound_is_a_census_floor_plus_the_module_s_own(self):
        """`UX-645`. The bound means two things at once unless the
        floor inside it is named, and a named floor rots unless it is
        derived: 25 is `11 + 14` only while the census is 11 files."""
        floor = len(dev_touching.census_set())
        assert floor == self.CENSUS_FLOOR, (
            f"the census is {floor} files, not {self.CENSUS_FLOOR} - the "
            f"bound now means {self.HANDFUL - floor} of a module's own "
            f"tests, and `HANDFUL`'s note says otherwise"
        )
        assert 0 < floor < self.HANDFUL, floor

    @pytest.mark.parametrize("module", ["bga/store_aggregate.py", "bga/cli.py"])
    def test_the_floor_is_under_every_module_and_not_a_selection(self, module):
        """The half that makes the arithmetic true rather than stated.
        Measured over all 87 mapped modules, every selection carries
        the whole census set and the narrowest is the floor itself; the
        two here are the median-ish and the widest.

        The narrow end is deliberately not named: this file is one the
        selector greps, so a module named here stops being a module no
        test names (it moved the published figure 11 -> 12 when it
        was, which is the measurement destroying its own subject)."""
        census = set(dev_touching.census_set())
        whole = set(dev_touching.select([module])[0])
        assert census <= whole, (
            f"{module} is missing {sorted(census - whole)} of the census floor, so the floor is not a floor"
        )
        own = set(dev_touching.select([module], census=False)[0])
        assert whole - own <= census, (
            f"{module}: {sorted(whole - own - census)} appeared with the census and is not a census file"
        )

    def test_a_change_nothing_names_is_a_finding_the_floor_cannot_hide(self, monkeypatch, capsys):
        """`UX-645`'s consequence, and why the two populations are
        reported. One of the 87 mapped modules selects the floor and
        nothing else; keyed on the whole selection the tool called that
        a pass, because the floor is never empty. The module is not
        named here for the reason the clause above gives."""
        census = dev_touching.census_set()
        monkeypatch.setattr(dev_touching, "changed_files", lambda *a, **_: ["bga/nothing_names_this.py"])
        monkeypatch.setattr(dev_touching, "select", lambda *a, **_: (census, {n: ["census"] for n in census}))
        monkeypatch.setattr(dev_touching.subprocess, "run", lambda *a, **k: _Done(0, "1 passed in 0.1s"))
        dev_touching.main([])
        said = capsys.readouterr().err
        assert "No test file names any of 1 changed file(s)" in said, said
        assert "not a pass" in said, said

    def test_the_split_is_reported_and_not_only_the_total(self):
        """A count a reader takes for "tests that see my change" when
        44% of it is the same under every module."""
        census = dev_touching.census_set()
        why = {n: ["census"] for n in census}
        why[census[0]] = ["census", "bga/cli.py"]
        named = dev_touching.naming([*census, "tests/unit/test_cli.py"], why)
        assert named == [census[0], "tests/unit/test_cli.py"], named

    def test_a_changed_test_file_runs_itself(self):
        selected, _ = dev_touching.select(["tests/unit/test_the_loop_stays_fast.py"])
        assert "tests/unit/test_the_loop_stays_fast.py" in selected

    def test_a_shared_harness_change_selects_everything(self):
        """The honest edge: `conftest.py` and `tiers.py` are changes to
        every test, and a selector that pretended otherwise would be
        wrong on exactly the days it matters."""
        selected, why = dev_touching.select(["tests/conftest.py"])
        assert len(selected) == len(dev_touching.test_files())
        assert "*" in why

    def test_a_documentation_change_selects_the_guards_that_read_it(self):
        selected, _ = dev_touching.select(["docs/guides/cli.md"])
        assert "tests/unit/test_docs_links_and_commands.py" in selected, (
            "a guide changed and the guard that reads guides was not "
            f"selected - grep, not the import graph, is the whole reason "
            f"this works: {selected}"
        )

    def test_a_one_word_module_stem_is_not_used_as_a_token(self):
        """`findings` is also an English word this project uses
        constantly - measured, 57 files matched against 7 for
        `store_aggregate`. The stem is only distinctive with a `_`."""
        assert "findings" not in dev_touching.tokens_for("bga/findings.py")
        assert "store_aggregate" in dev_touching.tokens_for("bga/store_aggregate.py")


class TestAnImportIsASpellingTheGrepKnows:
    """`UX-624`. A one-word stem is not a token, so `bga/schemas.py` was
    spelled only `bga.schemas` - and its 70 importers all write `from
    bga import schemas`. The map covered for that until `UX-605` capped
    it, and then `test_every_number_says_what_it_is.py`, which is the
    census of every declared quantity, stopped being selected at all.
    """

    GUARD = "tests/unit/test_every_number_says_what_it_is.py"

    def test_the_map_entry_really_is_over_the_cap(self):
        """Non-vacuity, first: the clause below claims the *grep* now
        reaches the guard. That claim is empty unless the map cannot -
        so read the width the cap rejects rather than assuming it."""
        entry = dev_touching.touch_map().get("bga/schemas.py", ())
        assert len(entry) > dev_touching.MAP_ENTRY_CAP, (
            f"bga/schemas.py maps {len(entry)} files, inside the "
            f"{dev_touching.MAP_ENTRY_CAP} cap - this item's premise is gone "
            f"and the clause below no longer tests the grep"
        )
        assert self.GUARD in entry, f"{self.GUARD} is not in the map entry either - the item's subject has moved"

    def test_the_guard_the_cap_dropped_is_selected_again(self):
        """The acceptance clause. `--why` has to say the changed path,
        not `map` or `census`: those are the two routes that would make
        this pass without the grep having improved at all."""
        selected, why = dev_touching.select(["bga/schemas.py"])
        assert self.GUARD in selected, (
            f"{self.GUARD} reads every declared quantity in bga/schemas.py "
            f"and a schemas-only diff selected {len(selected)} files without "
            f"it"
        )
        assert why[self.GUARD] == ["bga/schemas.py"], f"selected, but not by the grep: {why[self.GUARD]}"

    def test_another_name_written_first_still_matches(self):
        """`from bga import contracts, schemas` is the same import as
        `from bga import schemas`, and 25 edges across 8 modules hung
        on which name the author happened to write first."""
        pattern = re.compile(dev_touching.import_pattern("bga/schemas.py"))
        for line in (
            "from bga import schemas",
            "from bga import contracts, schemas",
            "from bga import provenance, contracts, schemas",
        ):
            assert pattern.search(line), line

    def test_it_does_not_match_a_longer_name_that_starts_the_same(self):
        """The false edge the word boundary buys: a sibling module
        whose name extends this one is a different module."""
        pattern = re.compile(dev_touching.import_pattern("bga/schemas.py"))
        assert not pattern.search("from bga import schemas_registry")
        assert not pattern.search("from bga.viewer import schemas")

    def test_a_package_init_is_still_not_a_spelling(self):
        """`UX-522` removed `__init__` as a token because fifteen
        packages' inits each 'selected' the skip census. This door does
        not reopen it."""
        assert dev_touching.import_pattern("bga/graph/__init__.py") is None
        assert dev_touching.import_pattern("docs/guides/cli.md") is None


class TestTheCloseHelperRefusesTheJudgementParts:
    def _run(self, *argv):
        return subprocess.run(
            [sys.executable, str(REPO / "tools/dev_close_task.py"), *argv],
            capture_output=True,
            text=True,
            cwd=str(REPO),
            timeout=120,
        )

    def test_check_reports_a_clean_tree_as_clean(self):
        done = self._run("--check")
        assert done.returncode == 0, done.stdout + done.stderr

    def test_the_outcome_skeleton_leaves_every_measurement_blank(self):
        """A pre-filled figure is an invitation to the unmeasured claim
        the `verify` skill exists to prevent.

        `UX-506` restated this from one literal phrase to the property:
        **every fenced block is a placeholder**. The literal made the
        clause a copy of the skeleton's wording, so rewording it reddened
        a guard about measurement for a reason that had nothing to do
        with one.
        """
        import re

        done = self._run("UX-336", "--outcome", "--round", "47")
        assert done.returncode == 0, done.stderr
        fences = re.findall(r"```text\n(.*?)```", done.stdout, re.S)
        assert fences, "the skeleton asks for no pasted output at all"
        for body in fences:
            assert body.strip().startswith("<") and body.strip().endswith(">"), (
                f"the skeleton pre-fills a measurement: {body.strip()!r}"
            )
        for heading in ("## Outcome", "Mutations verified red and reverted", "Deviation from the Required Fix"):
            assert heading in done.stdout, heading

    @staticmethod
    def _backlog_with_an_open_row(tmp_path):
        """A copy of the backlog with one synthetic open row in it.

        Both refusals below need an id that is open and has no Outcome.
        They used to name a real one, and `UX-337` closing turned this
        file red for a reason that had nothing to do with the loop -
        the guard was coupled to which task happened to be unfinished.
        A row this test writes itself cannot go stale, and the copy is
        deliberate: falsifying the refusal made the clause perform the
        move, and a guard that edits the repository when the code under
        test misbehaves is worse than what it is testing.
        """
        import shutil

        scenarios = tmp_path / "scenarios"
        shutil.copytree(REPO / "docs/backlog/scenarios", scenarios)
        uid, slug = "UX-9999", "UX-9999-a-row-this-guard-wrote"
        (scenarios / f"{slug}.md").write_text(
            f"# {uid}: a row this guard wrote\n\n"
            f"**Priority:** Low | **Status:** \U0001f534 Not Started | "
            f"**Serves:** nobody | **Topic:** guards\n\n"
            f"## Motivation\n\nNo Outcome section, which is the point.\n",
            encoding="utf-8",
        )
        return uid, scenarios

    def test_move_refuses_without_the_one_line_nobody_can_write_for_you(self, tmp_path):
        uid, scenarios = self._backlog_with_an_open_row(tmp_path)
        done = self._run(uid, "--move", "--scenarios", str(scenarios))
        assert done.returncode != 0
        assert "--note" in done.stderr

    def test_move_refuses_a_task_file_with_no_outcome(self, tmp_path):
        uid, scenarios = self._backlog_with_an_open_row(tmp_path)
        before = sorted((p.name, p.read_bytes()) for p in scenarios.glob("*.md"))
        done = self._run(uid, "--move", "--note", "x" * 20, "--scenarios", str(scenarios))
        assert done.returncode == 2, done.stdout + done.stderr
        assert "no Outcome section" in done.stderr, done.stderr
        assert sorted((p.name, p.read_bytes()) for p in scenarios.glob("*.md")) == before, "a refused --move wrote"

    def test_the_verify_skill_cites_the_helper(self):
        """A scaffold nobody is told about is a scaffold nobody uses."""
        skill = (REPO / ".claude/skills/verify/SKILL.md").read_text(encoding="utf-8")
        assert "dev_close_task.py" in skill
        assert "make test-touching" in skill


class TestTheIndexIsDerivedNotMerged:
    """`UX-501`/`UX-996`: the two aggregates at the top of the backlog
    index.

    The `N scenarios: **M open**` sentence and the per-topic table say
    nothing the row lists do not already say. Hand-maintained, they were
    the line every parallel track collided on. Measured on two branches
    of a throwaway repository, each closing one item, with `--move`
    writing the counts as it used to:

    ```text
    CONFLICT (content): Merge conflict in scenarios/README.md
    506 scenarios: **16 open**, 490 closed.      <- 14 rows
    ```

    Both halves at once: the topic table conflicted (the two items'
    topic rows are adjacent, so git reads them as one hunk) and the
    counts sentence *auto-merged* - both sides had written the same
    decrement from the same base - into a number neither branch meant
    and nothing then checked. `UX-996` went further: `move` never wrote
    them and `--check --write` still re-derived them into the index -
    the same collision one merge later. Now nothing commits them at
    all; `--counts` prints `index_header()` and the index carries
    neither sentence nor table.
    """

    def _run(self, *argv):
        return subprocess.run(
            [sys.executable, str(REPO / "tools/dev_close_task.py"), *argv],
            capture_output=True,
            text=True,
            cwd=str(REPO),
            timeout=120,
        )

    def test_the_index_carries_neither_aggregate(self):
        """The figure is printed, never committed (`UX-996`) - the
        clause that used to catch a header edited by hand in the index
        now catches the header ever reappearing there at all."""
        text = (REPO / "docs/backlog/scenarios/README.md").read_text(encoding="utf-8")
        assert not re.search(r"^\d+ scenarios: \*\*\d+ open\*\*", text, re.M), (
            "the counts sentence is committed in the index; `--counts` prints it instead (UX-996)"
        )
        assert "| Topic | Open | Total |" not in text, (
            "the topic table is committed in the index; `--counts` prints it instead (UX-996)"
        )

    def test_counts_prints_what_the_rows_say(self):
        """`--counts` against the derivation it wraps - the read half of
        the old committed-header check, aimed at the command instead of
        a file."""
        sentence, table = close_task.index_header()
        done = self._run("--counts")
        assert done.returncode == 0, done.stdout + done.stderr
        assert sentence in done.stdout, done.stdout
        assert table in done.stdout, done.stdout

    def test_the_totals_account_for_every_row(self):
        """The property the hand-written table failed: its Total column
        summed to **495** over 504 rows, so nine items were in no topic
        at all and nothing said which. A derived table cannot lose one -
        every row lands in a bucket, `unclassified` included."""
        _sentence, table = close_task.index_header()
        totals = [
            int(line.split("|")[3])
            for line in table.splitlines()
            if line.startswith("| ") and not line.startswith("| Topic")
        ]
        rows = len(close_task.open_ids()) + len(close_task.closed_ids())
        assert sum(totals) == rows, f"the topic table accounts for {sum(totals)} of {rows} rows"

    def test_no_row_is_left_in_the_unclassified_bucket(self, monkeypatch):
        """`UX-507`: the bucket is empty, and this is the clause that
        says so.

        The acceptance test named `test_the_totals_account_for_every_row`
        for this, and that clause **does not discriminate**: its property
        - every row lands in a bucket - holds *with* `unclassified`
        present, by design, and its own docstring says so. Measured by
        the track that classified the rows: dropping one `**Topic:**`
        header left it green while the derived table grew
        `| unclassified | 0 | 1 |`. So the bucket needs a clause of its
        own, and this is it.
        """
        unknown = sorted(uid for uid, topic in close_task.topics().items() if topic == close_task.TOPIC_UNKNOWN)
        assert unknown == [], (
            f"{len(unknown)} row(s) are in no topic: {unknown[:5]}. Every "
            f"task file carries a `**Topic:**` header from UX-507 on; a "
            f"new one filed without it lands here"
        )

    def test_the_bucket_is_still_reachable(self, tmp_path, monkeypatch):
        """The clause above passes on an empty set, which is how a guard
        stops discriminating (`UX-512`, same round). This runs the
        mutation the acceptance test asks for - drop one header - as a
        standing clause rather than by hand, on a copy, and reads the
        derived table for the bucket that must reappear.

        `TOPIC_UNKNOWN` therefore stays in `dev_close_task.py`. `UX-507`'s
        Required Fix said it "can go" and its Out of Scope forbade
        touching the tool; the Out of Scope is right, and this is why -
        the fallback is what reports a row filed without a header, and
        deleting it would make the next such row silently uncounted.
        """
        import shutil

        scenarios = tmp_path / "scenarios"
        shutil.copytree(REPO / "docs/backlog/scenarios", scenarios)
        victim = next(iter(sorted(scenarios.glob("UX-0001-*.md"))))
        text = victim.read_text(encoding="utf-8")
        assert "**Topic:**" in text, victim.name
        victim.write_text(re.sub(r" \| \*\*Topic:\*\* [a-z]+", "", text, count=1), encoding="utf-8")

        monkeypatch.setattr(close_task, "SCENARIOS", scenarios)
        monkeypatch.setattr(close_task, "CLOSED", scenarios / "closed.md")
        of = close_task.topics()
        assert [uid for uid, topic in of.items() if topic == close_task.TOPIC_UNKNOWN] == ["UX-01"], (
            "dropping a `**Topic:**` header did not put that row in the "
            "unclassified bucket, so the clause above would pass over a "
            "row nobody classified"
        )
        _sentence, table = close_task.index_header()
        assert "| unclassified | 0 | 1 |" in table, table

    def test_check_does_not_write(self, tmp_path):
        """`UX-996`: `--check` is read-only. A hand-edited README - the
        old mutation - is no longer a thing `--check` even reads, and
        `--check` must not touch the file it was pointed at either way."""
        import shutil

        scenarios = tmp_path / "scenarios"
        shutil.copytree(REPO / "docs/backlog/scenarios", scenarios)
        readme = scenarios / "README.md"
        was = readme.read_text(encoding="utf-8")

        told = self._run("--check", "--scenarios", str(scenarios))
        assert told.returncode == 0, told.stdout
        assert readme.read_text(encoding="utf-8") == was, "`--check` wrote to the index it was asked to check"

    def test_write_needs_shape(self):
        """`--write` on its own would be a command that edits something
        and says nothing about it - and `--check` no longer takes it."""
        done = self._run("--write")
        assert done.returncode != 0
        assert "--shape" in done.stderr, done.stderr
        done = self._run("--check", "--write")
        assert done.returncode != 0, done.stdout
        assert "--shape" in done.stderr, done.stderr

    def test_closing_a_task_no_longer_writes_the_aggregates(self):
        """The change itself, read off the source rather than run: a
        `move` that writes the header puts both tracks on the same line
        again, and the clause above would still pass because a single
        close computes the right number.

        Read as text because the discriminating case is a two-branch
        merge, and this file is the fast tier."""
        body = (REPO / "tools/dev_close_task.py").read_text(encoding="utf-8")
        move = body.split("def move(", 1)[1].split("\ndef ", 1)[0]
        assert "write_index" not in move, (
            "`move` writes the derived header again, so two tracks each "
            "closing one item collide on it - UX-501's own measurement"
        )
        assert "--counts" in move, "`move` neither writes the header nor says what prints it"

    def test_the_merge_recipe_is_written_down(self):
        """A tool nobody is told to run after a merge is a tool that
        does not run after a merge."""
        skill = (REPO / ".claude/skills/decompose/SKILL.md").read_text(encoding="utf-8")
        assert "--counts" in skill, (
            "the decompose skill's shared-files section does not name the command that prints the counts"
        )


class TestTheSkeletonFitsTheRegister:
    """`UX-506`: the shape the skeleton asks for is the shape that fits.

    Counted over round 74's range (`UX-440`..`UX-496`), under the
    skeleton `UX-336` printed:

    ```text
    Outcomes written              56
    median length                117 lines
    longest                      284
    over the 80-line cap         45   (80 %)
    ```

    The skeleton was never over the cap - the prose under it was - but
    it *invited* the prose: a heading reading "what the fix had to be,
    and why that shape" asks for a narrative and gets one. It is gone;
    what the headings now name is what a later round reads.

    Two things the skeleton must keep, and a clause each. It seeds
    `dev_process_bands.py`'s census - the phrases that tool counts are
    printed by this skeleton and by nothing else - and it states the cap,
    so a session sees the budget while writing rather than when the
    guard reds.
    """

    def _printed(self):
        return close_task.OUTCOME_SKELETON.format(round="NN", date="YYYY-MM-DD", n=2, cap=close_task.OUTCOME_CAP)

    def test_the_skeleton_seeds_the_process_census(self):
        """`dev_process_bands.py` counts phrases this repository already
        writes by convention rather than fields anyone fills in - and the
        convention is this skeleton. A reworded heading silently drops a
        row of a census over 288 closed items to zero, and nothing else
        would say so."""
        import dev_process_bands as bands

        printed = self._printed()
        for key in ("falsified",):
            pattern = next(p for k, _h, p in bands.SIGNALS if k == key)
            assert pattern.search(printed), (
                f"the skeleton no longer prints what `{key}` counts; "
                f"dev_process_bands.py reads the committed record for "
                f"this phrase and would report 0 %"
            )
        assert "Deviation from the Required Fix" in printed, (
            "the deviation heading is what `deviated` is measured from, in both directions"
        )

    def test_it_leaves_room_under_the_cap(self):
        """A skeleton that filled the budget would make the cap
        unreachable, which is a different defect from the one this item
        is about."""
        printed = len(self._printed().strip().splitlines())
        assert printed < close_task.OUTCOME_CAP * 0.6, (
            f"the skeleton is {printed} lines of a {close_task.OUTCOME_CAP}-"
            f"line budget; there is no room left for the measurements"
        )

    def test_it_states_the_cap_the_guard_holds(self):
        """One copy. A skeleton that names a different number than the
        guard enforces sends every session to the wrong budget."""
        assert str(close_task.OUTCOME_CAP) in self._printed(), "the skeleton does not tell a session what the budget is"
        source = (REPO / "tests/unit/test_the_register_is_terse.py").read_text(encoding="utf-8")
        assert f"OUTCOME_CAP = {close_task.OUTCOME_CAP}" in source, (
            f"the tool prints a cap of {close_task.OUTCOME_CAP} and the guard holds a different one"
        )

    def test_it_asks_for_no_narrative(self):
        """The heading this item removed, by name. A skeleton that asks
        "why that shape" gets a page of design history, and the task
        file is not where design history goes - the register is."""
        printed = self._printed()
        for asked in ("why that shape", "Counts are what the run printed"):
            assert asked not in printed, f"the skeleton still asks for {asked!r}"


class TestTheCloseHelperRunsTheGrepNobodyRan:
    """`UX-493`: fixing guide §3.6's grep, run rather than remembered.

    Round 73 moved `golden`'s export bound 406,000 -> 411,000 and left
    `UX-479`'s Outcome saying it stands. The verdict stays judgement -
    `UX-132` declined to make that a test - but the grep is not, and
    the grep is the half that was skipped.
    """

    #: The real shape: a Python literal moved, prose that quotes it.
    MOVED = (
        "--- a/tests/unit/test_the_report_you_can_attach.py\n"
        "+++ b/tests/unit/test_the_report_you_can_attach.py\n"
        "@@ -664,1 +664,1 @@\n"
        '-    ("golden", GOLDEN, 406_000),\n'
        '+    ("golden", GOLDEN, 411_000),\n'
    )
    SAYS_IT = "# UX-479\n\n## Outcome\n\ngolden's 406,000 stands. Both recorded figures were stale.\n"

    def _run(self, *argv):
        return subprocess.run(
            [sys.executable, str(REPO / "tools/dev_close_task.py"), "--figures", *argv],
            capture_output=True,
            text=True,
            cwd=str(REPO),
            timeout=120,
        )

    @staticmethod
    def _scenarios(tmp_path, says=SAYS_IT):
        where = tmp_path / "scenarios"
        where.mkdir()
        (where / "UX-0479-a-bound.md").write_text(says, encoding="utf-8")
        return where

    @staticmethod
    def _diff(tmp_path, text):
        path = tmp_path / "the.diff"
        path.write_text(text, encoding="utf-8")
        return path

    def test_a_moved_figure_the_backlog_still_writes_is_named(self, tmp_path):
        where = self._scenarios(tmp_path)
        done = self._run("--diff", str(self._diff(tmp_path, self.MOVED)), "--scenarios", str(where))
        assert done.returncode == 0, done.stdout + done.stderr
        assert "406,000" in done.stdout, done.stdout
        assert "UX-0479-a-bound.md:5" in done.stdout, (
            "the diff writes 406_000 and the backlog writes 406,000; a "
            "reader matching the literal spelling sees neither\n" + done.stdout
        )

    def test_the_same_commits_own_record_does_not_cancel_the_figure(self, tmp_path):
        """`UX-469` wrote `406,000 -> 411,000` into its own task file.

        Subtracting added figures across the whole diff cancels exactly
        the figure the commit moved, and the replay printed nothing.
        Kept per file.
        """
        diff = self.MOVED + (
            "--- a/docs/backlog/scenarios/UX-0469-fields.md\n"
            "+++ b/docs/backlog/scenarios/UX-0469-fields.md\n"
            "@@ -215,0 +215,1 @@\n"
            "+`golden`'s bound moved 406,000 -> 411,000 with the split.\n"
        )
        where = self._scenarios(tmp_path)
        done = self._run("--diff", str(self._diff(tmp_path, diff)), "--scenarios", str(where))
        assert "UX-0479-a-bound.md:5" in done.stdout, done.stdout

    def test_a_figure_nothing_writes_is_reported_clean_not_silently(self, tmp_path):
        where = self._scenarios(tmp_path, says="# UX-479\n\nNo figure.\n")
        done = self._run("--diff", str(self._diff(tmp_path, self.MOVED)), "--scenarios", str(where))
        assert done.returncode == 0, done.stdout + done.stderr
        assert "1 figure(s) removed" in done.stdout, done.stdout
        assert "none still written" in done.stdout, (
            "a clean run has to say it checked, not print nothing\n" + done.stdout
        )

    def test_the_closing_items_own_file_is_not_reported_against_itself(self, tmp_path):
        where = self._scenarios(tmp_path)
        done = self._run("UX-479", "--diff", str(self._diff(tmp_path, self.MOVED)), "--scenarios", str(where))
        assert "none still written" in done.stdout, done.stdout
