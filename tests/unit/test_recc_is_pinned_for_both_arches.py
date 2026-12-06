"""UX-1970: examples/19-recc-cache-only stages recc from a pinned buildbox
closure, and its check reads the cold and warm action-cache counters.

The staging itself needs `cache.nixos.org` and is not run here; the pin, the
link it leaves and the check's verdicts are.
"""

import importlib.util
import os

import pytest

from tools import nix_buildbox

X86_RECC = "/nix/store/7h05jis8vbm397r7nn5w2fs42fd3cp29-buildbox-1.4.7"
EXAMPLE = os.path.join(os.path.dirname(__file__), "..", "..", "examples", "19-recc-cache-only")


def _load_check():
    spec = importlib.util.spec_from_file_location("check_recc", os.path.join(EXAMPLE, "check_recc.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _log(hits=0, misses=0, units=0):
    lines = [f"[ 1%] Building C object CMakeFiles/giant.dir/unit_{n}.c.o" for n in range(units)]
    lines += ["recc.action_cache_hit:1|c"] * hits + ["recc.action_cache_miss:1|c"] * misses
    return "\n".join(lines) + "\n"


class TestThePinIsDeclared:
    def test_x86_64_names_the_measured_store_path(self):
        assert nix_buildbox.recc_pin("x86_64")["store_path"] == X86_RECC

    def test_aarch64_reuses_the_buildbox_pin(self):
        assert nix_buildbox.recc_pin("aarch64") == nix_buildbox.BUILDBOX_PINS["aarch64"]

    def test_only_those_two_arches_are_pinned(self):
        assert sorted(nix_buildbox.RECC_PINS) == ["aarch64", "x86_64"]
        with pytest.raises(SystemExit):
            nix_buildbox.recc_pin("riscv64")

    def test_x86_64_stays_out_of_the_casd_pins(self):
        """A `BUILDBOX_PINS` row would put nix's casd on x86_64's `PATH`."""
        assert "x86_64" not in nix_buildbox.BUILDBOX_PINS

    def test_stage_recc_links_usr_bin_recc_to_the_pins_binary(self, tmp_path, monkeypatch):
        staged = []
        monkeypatch.setattr(nix_buildbox.nix_closure, "stage_closure", lambda dest, roots, cache: staged.append(roots))

        link = nix_buildbox.stage_recc(str(tmp_path), "x86_64", cache_dir="unused")

        assert staged == [[X86_RECC]]
        assert link == str(tmp_path / "usr" / "bin" / "recc")
        assert os.readlink(link) == X86_RECC + "/bin/recc"


class TestTheCheckReadsTheCounters:
    def test_a_cold_log_of_misses_passes(self):
        assert _load_check().check_cold(_log(misses=5, units=5)) == []

    def test_a_cold_hit_fails(self):
        assert _load_check().check_cold(_log(hits=1, misses=5, units=5))

    def test_a_cold_miss_short_of_the_units_fails(self):
        assert _load_check().check_cold(_log(misses=4, units=5))

    def test_the_neighbour_carrying_counters_fails(self):
        assert _load_check().check_cold(_log(misses=5, units=5), _log(misses=1))

    def test_a_warm_log_of_as_many_hits_as_cold_misses_passes(self):
        check = _load_check()
        assert check.check_warm(_log(hits=5, units=5), _log(misses=5, units=5)) == []

    def test_a_warm_log_short_of_hits_fails(self):
        check = _load_check()
        assert check.check_warm(_log(hits=3, units=5), _log(misses=5, units=5))

    def test_a_warm_miss_fails_beside_all_the_hits(self):
        check = _load_check()
        assert check.check_warm(_log(hits=5, misses=1, units=5), _log(misses=5, units=5))

    def test_a_warm_log_of_all_misses_fails(self):
        """What dropping `RECC_CACHE_UPLOAD_LOCAL_BUILD` or `action-cache-enable-update` reads as."""
        check = _load_check()
        assert check.check_warm(_log(misses=5, units=5), _log(misses=5, units=5))

    def test_main_exits_1_on_a_disagreement(self, tmp_path):
        cold, warm = tmp_path / "cold.log", tmp_path / "warm.log"
        cold.write_text(_log(misses=5, units=5))
        warm.write_text(_log(misses=5, units=5))

        assert _load_check().main(["warm", str(warm), str(cold)]) == 1


class TestTheElementCarriesWhatTheCheckNeeds:
    def test_giant_enables_both_halves_of_the_upload(self):
        text = open(os.path.join(EXAMPLE, "elements", "giant.bst"), encoding="utf-8").read()

        assert "action-cache-enable-update: true" in text
        assert "RECC_CACHE_UPLOAD_LOCAL_BUILD: '1'" in text
        assert "cat \"$RECC_METRICS_FILE\"" in text
