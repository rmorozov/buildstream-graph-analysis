"""UX-2006: the safe builder cap never serializes two ready critical chains on a host as wide as one."""

import subprocess
from pathlib import Path

from bga.correlate import compute_builder_pool_recommendation, safe_builder_cap

ARMS = Path(__file__).resolve().parents[2] / "examples" / "11-serial-giant" / "graviton_arms.sh"


class TestTheFloorIsTwoChains:
    def test_two_chains_of_eight_on_eight_cores_get_two_builders(self):
        recommendation = compute_builder_pool_recommendation(
            ready_set_width=2, host_cpu_count=8, critical_path_max_jobs=8
        )
        assert recommendation["safe_builder_cap"] == 2

    def test_a_single_ready_chain_keeps_one_builder(self):
        assert safe_builder_cap(8, 8, ready_set_width=1) == 1

    def test_a_wide_host_still_reads_the_cores_left_free(self):
        assert safe_builder_cap(16, 8, ready_set_width=25) == 8


class TestTheArmsScriptReadsTheSameRule:
    def test_the_script_calls_bgas_function(self):
        text = ARMS.read_text()
        assert "from bga.correlate import safe_builder_cap" in text

    def test_the_scripts_line_prints_two_on_eight_cores(self):
        line = next(line for line in ARMS.read_text().splitlines() if line.startswith("SAFE="))
        script = line.split("#")[0].replace('"$NCPU"', "8")
        out = subprocess.run(["sh", "-c", script + '; echo "$SAFE"'], capture_output=True, text=True, check=True)
        assert out.stdout.strip() == "2"
