# UX-1400: `compare` says what changed in the graph and what the host did

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** outsider walk round 3 on fdsdk, 2026-11-28 (Ruslan's thread) | **Serves:** R4, R8 | **Topic:** analysis | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** none — open, no guard named yet

## Motivation

`bga compare 953683fb-cold-b4j4-36850726112 783dba2b-cold-b4j4-45353008659 --allow-mismatch` says REGRESSED +6.6% and lists openssl
+684 s, cmake-stage1 +633 s, icu +394 s. It does not say the declared graph lost `openssl → cmake-stage1` between the runs, that
every gcc element grew a uniform +8% (host speed), or that the three outliers are ×1.4–1.9 against it. It warns "cross-host" over a
6 MB RAM difference on the same CPU model and topology.

## Decomposition

Input classes: same graph; edges added or removed; uniform drift; outliers. Surfaces: `bga/compare.py` (element_diff, host
comparison), its text and JSON.

## Required Fix

`compare` prints the declared-edge diff, and each element's residual after the median per-element ratio; host class keys on CPU
model and core topology, so a few MB of RAM is not a cross-host comparison.

## Out of Scope

The producer-contract refusal (v6 → v7) on older captures; the noise band.

## Acceptance Test

On the two captures above: the edge diff names `components/openssl.bst -> components/_private/cmake-stage1.bst` removed, the median
ratio reads 1.05–1.10, openssl/icu/cmake-stage1 lead the residuals, and no cross-host warning prints. Synthetic guards for each; a
mutation per clause reddens one.

## Outcome
