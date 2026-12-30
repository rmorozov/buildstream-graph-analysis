# UX-4462: `cpu_time.per_element_series` names folders, not elements, where a project shares its build root

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** round 360's first real build (Actions run 52774285022) | **Serves:** R2 | **Topic:** contracts | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_shared_build_root_still_draws_both_planes.py`, `tests/unit/test_two_sandboxes_of_one_pid_are_two_everywhere.py`

## Motivation

A build of `lz4` and `zip` publishes the curves `buildstream-build` and `meson`. A build of 130 elements (round 352, `cd57013b`) publishes five curves: `buildstream-build`, `gst-plugins-base`, `gstreamer`, `unknown`, `vcs-versioning`. The first one is most of the build in one line, under the description "each element's CPU rate over time".

The samples carry the sandbox's host pid, which is the key of the report's own resolved names. `UX-1358` uses it for the contention windows; this block never did.

## Decomposition

surfaces: `tools/bst_native_build_tracer.py` (`attach_element_cpu_series`)
inputs: a resolved sandbox; one that is not; two with one pid
track: judgement: which name wins where two are known

## Required Fix

Each sample takes the name its sandbox was resolved to, and keeps its tag where there is none.

## Out of Scope

A reader for the curves.

## Acceptance Test

The curves of a build with a shared build root are keyed as `by_element` is.

## Outcome (round 360, 2026-12-30) — 🟢 Done

**Premise:** held. The second small build (Actions run 52782862075) has the curves `components/lz4.bst` and `components/zip.bst`, where the first had `buildstream-build` and `meson`.

**What a reader sees change:** the keys of `cpu_time.per_element_series` in a new `plane2.json`, for a project that shares its build root. The values are the same samples, and no other project's keys move. A sandbox that no element was found for keeps its folder's name (`UX-4467`).

Mutations: the names not used in the function, red; left out of its call, red once `test_two_sandboxes_of_one_pid_are_two_everywhere.py` compared the whole set of keys.
