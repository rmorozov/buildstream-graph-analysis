"""UX-2274: a topology is named by its parameters, and the same parameters write the same bytes."""

import hashlib
import json
import re
import shutil
import subprocess

import pytest

from tools.vcpu import topology as T

SHA = "a" * 64
TINY = {"family": "layered", "depth": 3, "width": 3, "units": "2", "unit_s": "1,0.5"}


def _tree(root):
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in sorted(root.rglob("*")) if p.is_file()}


def _topo(params=None, seed=1, sha=SHA):
    return T.build({**TINY, **(params or {})}, seed, sha)


def _write(tmp_path, params=None, seed=1, sha=SHA, sub="out"):
    return T.write(_topo(params, seed, sha), tmp_path / sub)


class TestTheName:
    def test_same_parameters_write_byte_identical_trees_and_one_name(self, tmp_path):
        a, b = _write(tmp_path, sub="a"), _write(tmp_path, sub="b")
        assert a.name == b.name and re.fullmatch(r"topo-[0-9a-f]{12}", a.name)
        assert _tree(a) == _tree(b)

    def test_the_name_is_the_directory_the_project_name_and_the_hash_prefix(self, tmp_path):
        root = _write(tmp_path)
        topo = json.loads((root / "bga-topology.json").read_text())
        assert f"name: {root.name}\n" in (root / "project.conf").read_text()
        assert topo["name"] == root.name and topo["sha256"][:12] == root.name[5:] and len(topo["sha256"]) == 64

    @pytest.mark.parametrize(
        "change",
        [
            {"depth": 4},
            {"unit_s": "2,0.5"},
            {"edge_p": 0.25},
            {"family": "wide"},
            {"build_system": "ninja"},
            {"link_s": 1},
            {"lto": 0.5},
            {"recc": 0.5},
        ],
    )
    def test_one_changed_parameter_gives_another_name(self, change):
        assert _topo(change)["name"] != _topo()["name"]

    def test_the_seed_is_part_of_the_project(self):
        assert _topo(seed=2)["name"] != _topo(seed=1)["name"]

    def test_two_spellings_of_one_topology_give_one_name(self):
        spelled = {
            **TINY,
            "depth": "3",
            "units": 2,
            "build_system": "make:1",
            "edge_p": "0.5",
            "link_s": "0",
            "max_jobs": "N",
            "unit_s": [1, 0.5],
        }
        assert T.build(spelled, 1, SHA)["name"] == _topo()["name"]

    @pytest.mark.parametrize(
        "plan",
        [
            {"cores": "4"},
            {"cores": "64"},
            {"arms": "off,fixed"},
            {"repeats": 5},
            {"seeds": "7,8"},
            {"tenant": [[0, 10, 0.5, 0.1]]},
        ],
    )
    def test_two_plans_over_one_project_give_one_name(self, plan, tmp_path):
        base, other = _topo({"cores": "4"}), _topo(plan)
        assert base["name"] == other["name"] and base["sha256"] == other["sha256"]
        assert base["params"] == other["params"]
        assert _tree(_write(tmp_path, {"cores": "4"}, sub="a")).keys() == _tree(_write(tmp_path, plan, sub="b")).keys()

    def test_the_plan_is_recorded_beside_the_project_not_in_it(self):
        topo = _topo({"cores": "4,64", "repeats": 2})
        assert topo["plan"]["cores"] == [4, 64] and topo["plan"]["repeats"] == 2
        assert not set(topo["params"]) & set(topo["plan"])

    def test_a_toolchain_manifest_change_gives_another_name(self):
        assert _topo(sha="b" * 64)["name"] != _topo()["name"]
        assert _topo(sha="b" * 64)["toolchain_manifest_sha"] == "b" * 64

    def test_the_generator_version_is_hashed(self, monkeypatch):
        before = _topo()["name"]
        monkeypatch.setattr(T, "GENERATOR_VERSION", T.GENERATOR_VERSION + 1)
        assert _topo()["name"] != before

    def test_a_seeded_draw_belongs_to_its_element_not_to_a_global_stream(self):
        short, long = (
            _topo({"family": "chain", "depth": 3, "unit_s": "1,0.5"}),
            _topo({"family": "chain", "depth": 5, "unit_s": "1,0.5"}),
        )
        for name in ("chain-00.bst", "chain-01.bst", "chain-02.bst"):
            assert short["steps"][name] == long["steps"][name]

    def test_a_manifest_file_names_the_toolchain_by_its_sha(self, tmp_path, capsys):
        manifest = tmp_path / "manifest.json"
        manifest.write_text('{"toolchain": 1}')
        argv = [
            "--seed",
            "1",
            "--out",
            str(tmp_path / "o"),
            "--param",
            "depth=2",
            "--param",
            "units=1",
            "--family",
            "chain",
        ]
        assert T.main(argv + ["--toolchain-manifest", str(manifest)]) == 0
        root = next((tmp_path / "o").iterdir())
        topo = json.loads((root / "bga-topology.json").read_text())
        assert topo["toolchain_manifest_sha"] == hashlib.sha256(manifest.read_bytes()).hexdigest()
        assert root.name in capsys.readouterr().out


class TestTheFile:
    def test_defaults_round_trip(self, tmp_path):
        topo = _topo({"unit_s": "2.5,0", "link_s": 3, "dtlto": "8,1.5,2"})
        root = T.write(topo, tmp_path)
        on_disk = json.loads((root / "bga-topology.json").read_text())
        assert on_disk["defaults"] == topo["defaults"]
        assert on_disk["defaults"]["probe_s"] == 0
        assert (on_disk["defaults"]["cc1"], on_disk["defaults"]["link"], on_disk["defaults"]["backend"]) == (
            2.5,
            3,
            1.5,
        )
        assert set(on_disk["defaults"]) >= {"cc1", "cpp", "as", "link", "lto1", "backend", "lld", "lld-serial", "burn"}

    def test_every_parameter_and_the_seed_round_trip(self, tmp_path):
        topo = _topo({"family": "mixed", "width": 6, "dtlto": "4,2,1", "build_system": "make:1,ninja:1"}, seed=9)
        on_disk = json.loads((T.write(topo, tmp_path) / "bga-topology.json").read_text())
        assert on_disk == json.loads(json.dumps(topo))
        assert on_disk["seed"] == 9 and on_disk["params"]["dtlto"] == {"modules": 4, "backend_s": 2.0, "burners": 1}
        assert on_disk["params"]["build_system"] == [["make", 0.5], ["ninja", 0.5]]

    def test_a_wide_topology_declares_its_work_and_its_critical_path(self):
        topo = T.build(
            {"family": "wide", "width": 128, "units": "256", "unit_s": "1,0", "link_s": 0, "max_jobs": 8}, 1, SHA
        )
        assert (topo["W"], topo["CP"], topo["cp_jobs"]) == (32768.0, 32.0, 8)
        assert T.critical_path(topo, 1) == 256.0 and T.critical_path(topo, 256) == 1.0

    def test_a_chains_critical_path_is_the_sum_of_its_elements(self):
        topo = T.build(
            {"family": "chain", "depth": 5, "units": "4", "unit_s": "2,0", "link_s": 1, "max_jobs": 2}, 1, SHA
        )
        assert topo["CP"] == 5 * (4 * 2 / 2 + 1) and topo["W"] == 5 * (4 * 2 + 1)

    def test_a_layered_2x2_of_equal_elements_gives_the_hand_figures(self):
        topo = T.build(
            {
                "family": "layered",
                "depth": 2,
                "width": 2,
                "edge_p": 1,
                "units": "4",
                "unit_s": "1,0",
                "link_s": 1,
                "max_jobs": 2,
            },
            1,
            SHA,
        )
        assert (topo["W"], topo["CP"]) == (20.0, 6.0)

    def test_a_dependent_starts_when_its_slowest_dependency_ends(self):
        # seed 1: L0 units 8,2,2 (5 s, 2 s, 2 s), L1 units 2,8,2 (2 s, 5 s, 2 s); an element is
        # max(1, units / 2) + 1 s link. L1-w01 starts at 5 and ends at 10; the last element ends at 7.
        topo = T.build(
            {
                "family": "layered",
                "depth": 2,
                "width": 3,
                "edge_p": 1,
                "units": "giant:8@0.5,tiny:2",
                "unit_s": "1,0",
                "link_s": 1,
                "max_jobs": 2,
            },
            1,
            SHA,
        )
        assert [e["units"] for e in topo["elements"]] == [8, 2, 2, 2, 8, 2]
        assert (topo["W"], topo["CP"]) == (30.0, 10.0)

    def test_an_lto_elements_critical_path_holds_wpa_ltrans_and_link(self):
        topo = T.build(
            {
                "family": "wide",
                "width": 1,
                "lto": 1,
                "partitions": 4,
                "unit_s": "1,0",
                "link_s": 2,
                "lto_as_s": 1,
                "max_jobs": 2,
            },
            1,
            SHA,
        )
        # compile 5 x 1 s over 2 jobs = 2.5; wpa 2; five ltrans of 1 + 1 s over 2 jobs = 5; link 2
        assert (topo["W"], topo["CP"]) == (19.0, 11.5)

    def test_a_not_parallel_element_runs_its_steps_one_job_wide(self):
        topo = T.build(
            {"family": "wide", "width": 2, "units": "4", "unit_s": "1,0", "notparallel": 1, "max_jobs": 4}, 1, SHA
        )
        assert topo["CP"] == 4.0

    def test_a_symbolic_max_jobs_assumes_one_job(self):
        assert T.build({"family": "wide", "width": 1, "units": "4", "unit_s": "1,0"}, 1, SHA)["CP"] == 4.0

    def test_a_units_sum_matches_the_declared_steps_and_the_files(self, tmp_path):
        topo = _topo({"family": "mixed", "width": 8, "units": "giant:20@0.3,narrow:2"})
        root = T.write(topo, tmp_path)
        for el in topo["elements"]:
            steps = topo["steps"][el["name"]]
            sources = sorted(p.name for p in (root / "src" / el["name"][:-4]).glob("u_*.c"))
            assert len(steps["cc1"]) == len(steps["as"]) == el["units"] == len(sources)
            assert sorted(steps["cc1"]) == sources
        assert topo["W"] == round(sum(s for per in topo["steps"].values() for k in per.values() for s in k.values()), 6)


class TestTheFamilies:
    def test_chain_is_depth_d_width_one(self):
        topo = _topo({"family": "chain", "depth": 6, "width": 9})
        names = [e["name"] for e in topo["elements"]]
        assert names == [f"chain-{i:02d}.bst" for i in range(6)]
        assert [e["deps"] for e in topo["elements"]] == [[]] + [[n] for n in names[:-1]]

    def test_wide_is_one_layer_of_independent_elements(self):
        topo = _topo({"family": "wide", "depth": 5, "width": 7})
        assert len(topo["elements"]) == 7 and all(e["deps"] == [] for e in topo["elements"])

    @pytest.mark.parametrize("edge_p,full", [(1.0, True), (0.0, False)])
    def test_layered_depends_only_on_the_layer_below(self, edge_p, full):
        topo = _topo({"family": "layered", "depth": 4, "width": 3, "edge_p": edge_p})
        assert len(topo["elements"]) == 12
        for el in topo["elements"]:
            layer = int(el["name"][1])
            assert all(d.startswith(f"L{layer - 1}-") for d in el["deps"])
            assert len(el["deps"]) == (3 if full and layer else 0)

    def test_fanin_objects_is_one_link_of_the_stated_inputs(self):
        topo = _topo({"family": "fanin-objects", "link_inputs": 40})
        (el,) = topo["elements"]
        assert (el["name"], el["units"], el["deps"]) == ("link-final.bst", 40, [])
        assert len(topo["steps"]["link-final.bst"]["link"]) == 1

    def test_fanin_libs_is_l_libraries_into_one_binary(self):
        topo = _topo({"family": "fanin-libs", "link_inputs": 5})
        *libs, final = topo["elements"]
        assert [e["name"] for e in libs] == [f"lib-{i:04d}.bst" for i in range(5)]
        assert final["name"] == "link-final.bst" and final["deps"] == [e["name"] for e in libs] and final["exec"]

    def test_mixed_has_a_giant_beside_narrows(self):
        topo = _topo({"family": "mixed", "width": 12, "units": "giant:30@0.01,narrow:2"})
        counts = {e["name"]: e["units"] for e in topo["elements"]}
        assert counts["giant-00.bst"] == 30 and sum(1 for n in counts if n.startswith("narrow-")) >= 10

    def test_an_input_out_of_range_is_refused(self):
        for bad in (
            {"depth": 65},
            {"width": 0},
            {"edge_p": 1.5},
            {"bogus": 1},
            {"family": "star"},
            {"family": "fanin-libs", "link_inputs": 257},
            {"build_system": "bazel"},
            {"units": "a:2,b:3"},
            {"recc_mode": "warm"},  # Codex pass 4 on #427: hashed into the name, never run warm
        ):
            with pytest.raises(ValueError):
                _topo(bad)


class TestTheRecipes:
    def test_a_build_system_writes_its_own_files_and_names_its_units(self, tmp_path):
        topo = _topo(
            {"family": "wide", "width": 24, "units": "3", "build_system": "make:1,ninja:1,cmake-make:1,cmake-ninja:1"},
            seed=3,
        )
        root = T.write(topo, tmp_path)
        assert {e["build_system"] for e in topo["elements"]} == {"make", "ninja", "cmake-make", "cmake-ninja"}
        for el in topo["elements"]:
            src, bs = root / "src" / el["name"][:-4], el["build_system"]
            recipe = (root / "elements" / el["name"]).read_text()
            text = (src / {"make": "Makefile", "ninja": "build.ninja"}.get(bs, "CMakeLists.txt")).read_text()
            assert all(f"u_{k:04d}.c" in text for k in range(el["units"]))
            pooled = bs in ("make", "cmake-make")  # UX-2334: make takes its width from MAKEFLAGS, never argv
            assert ("MAKEFLAGS: -j" in recipe) == pooled
            assert {"make": "- make\n", "ninja": "ninja -j", "cmake-ninja": "cmake --build build -j"}.get(
                bs, "- cmake --build build\n"
            ) in recipe
            assert ("Ninja" in recipe) == (bs == "cmake-ninja")

    def test_not_parallel_and_recc_elements_say_so(self, tmp_path):
        topo = _topo({"family": "wide", "width": 3, "notparallel": 1, "recc": 1})
        root = T.write(topo, tmp_path)
        for el in topo["elements"]:
            assert "-j1" in (root / "elements" / el["name"]).read_text()
            assert "recc gcc" in (root / "src" / el["name"][:-4] / "Makefile").read_text()

    def test_the_target_stacks_the_sinks_and_every_element_builds_on_the_toolchain(self, tmp_path):
        topo = _topo({"family": "chain", "depth": 3})
        root = T.write(topo, tmp_path)
        assert (root / "elements" / "all.bst").read_text() == "kind: stack\ndepends:\n- chain-02.bst\n"
        assert (root / "elements" / "toolchain.bst").read_text().startswith("kind: import")
        assert all("filename: toolchain.bst" in (root / "elements" / e["name"]).read_text() for e in topo["elements"])


class TestLto:
    def _lto(self, tmp_path, partitions=4):
        topo = _topo({"family": "wide", "width": 1, "lto": 1, "partitions": partitions})
        return topo, T.write(topo, tmp_path), topo["elements"][0]

    def test_partitions_four_declare_five_ltrans_keys_and_noinline_on_each_function(self, tmp_path):
        topo, root, el = self._lto(tmp_path)
        steps = topo["steps"][el["name"]]
        assert sorted(steps["lto1"]) == ["ltrans0", "ltrans1", "ltrans2", "ltrans3", "ltrans4", "wpa"]
        assert sorted(k for k in steps["as"] if k.startswith("ltrans")) == [f"ltrans{k}" for k in range(5)]
        assert el["units"] == 5 and el["exec"] and el["lto"]
        src = root / "src" / el["name"][:-4]
        funcs = [p.read_text() for p in sorted(src.glob("u_*.c"))[:-1]]
        assert len(funcs) == 4
        for text in funcs:
            assert f"{T.ATTR}\nint sym_" in text and "noinline" in text and "used" in text
        assert "int main(" in (src / "u_0004.c").read_text()
        assert "-flto -flto-partition=max" in (src / "Makefile").read_text()

    def test_a_plain_element_has_no_ltrans_and_no_attribute(self, tmp_path):
        topo = _topo({"family": "wide", "width": 1})
        root = T.write(topo, tmp_path)
        assert "lto1" not in topo["steps"][topo["elements"][0]["name"]]
        assert "noinline" not in "".join(p.read_text() for p in root.rglob("*.c"))

    @pytest.mark.skipif(not (shutil.which("gcc") and shutil.which("make")), reason="needs host gcc and make")
    def test_gcc_at_o2_splits_the_link_into_partitions_plus_one_ltrans(self, tmp_path):
        _, root, el = self._lto(tmp_path)
        done = subprocess.run(
            ["make", "CC=gcc -v", "LDFLAGS="], cwd=root / "src" / el["name"][:-4], capture_output=True, text=True
        )
        assert done.returncode == 0, done.stderr[-2000:]
        assert sorted(set(re.findall(r"ltrans\d+", done.stderr))) == [f"ltrans{k}" for k in range(5)]


@pytest.mark.skipif(not (shutil.which("gcc") and shutil.which("make")), reason="needs host gcc and make")
class TestEveryUnitResolvesInItsLink:
    def _link_all(self, topo, root, tmp_path):
        stage = tmp_path / "stage"
        (stage / "usr" / "lib").mkdir(parents=True)
        ldflags = f"-L{stage}/usr/lib -Wl,-rpath-link,{stage}/usr/lib"
        for el in topo["elements"]:
            work = tmp_path / "work" / el["name"]
            shutil.copytree(root / "src" / el["name"][:-4], work)
            done = subprocess.run(["make", "-j2", f"LDFLAGS={ldflags}"], cwd=work, capture_output=True, text=True)
            assert done.returncode == 0, f"{el['name']}: {done.stderr[-1500:]}"
            shutil.copy(work / el["artifact"], stage / "usr" / "lib")
        return stage

    def test_a_small_fanin_libs_tree_links(self, tmp_path):
        topo = _topo({"family": "fanin-libs", "link_inputs": 4, "units": "3"})
        stage = self._link_all(topo, T.write(topo, tmp_path / "p"), tmp_path)
        assert (stage / "usr" / "lib" / "link-final").is_file()

    def test_a_layered_tree_of_libraries_links_against_its_dependencies(self, tmp_path):
        topo = _topo({"family": "layered", "depth": 3, "width": 3, "edge_p": 1.0})
        stage = self._link_all(topo, T.write(topo, tmp_path / "p"), tmp_path)
        assert len(list((stage / "usr" / "lib").glob("libL*.so"))) == 9

    def test_a_missing_symbol_would_fail_the_link(self, tmp_path):
        topo = _topo({"family": "layered", "depth": 2, "width": 1, "edge_p": 1.0})
        root = T.write(topo, tmp_path / "p")
        (root / "src" / "L0-w00" / "u_0001.c").write_text("int other(int x) { return x; }\n")
        with pytest.raises(AssertionError):
            self._link_all(topo, root, tmp_path)


def test_a_library_calls_its_dependencies_last_symbols(tmp_path):
    topo = _topo({"family": "layered", "depth": 2, "width": 2, "edge_p": 1.0, "units": "2"})
    root = T.write(topo, tmp_path)
    hub = (root / "src" / "L1-w00" / "u_0001.c").read_text()
    assert "extern int sym_L0_w00_u0001(int);" in hub and "extern int sym_L0_w01_u0001(int);" in hub
    assert "-lL0-w00" in (root / "src" / "L1-w00" / "Makefile").read_text()
