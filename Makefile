# BuildStream Build Efficiency Analyzer - Makefile

.PHONY: lint-code lint-shell test test-shard push-check test-tiers test-small test-medium test-large test-fast test-touching test-e2e lint lint-docs sizes dev-run clean check-clean install dev help records

# Default target
help:
	@echo "BuildStream Build Efficiency Analyzer (bga) - Available targets:"
	@echo ""
	@echo "  make test          - Run the whole suite - CI's matrix is the gate before merge"
	@echo "  make push-check    - The four fast checks - the gate before a push (UX-948)"
	@echo "  make test-touching - Just the tests that name what your diff touched (the inner loop)"
	@echo "  make test-small    - The small tier"
	@echo "  make test-medium   - Process/node harnesses"
	@echo "  make test-large    - Scale fixtures and real process trees"
	@echo "  make test-fast     - small + medium, everything that needs no real bst"
	@echo "  make test-e2e    - Run end-to-end tests directly"
	@echo "  make lint        - Run code linting (ruff, markdown, shellcheck)"
	@echo "  make lint-docs   - Markdown correctness (UX-98); part of make lint"
	@echo "  make sizes       - The size ratchet against the merge-base (UX-712); not part of make lint"
	@echo "  make dev-run     - Analyze a sample fixture and print a real report (fast smoke check)"
	@echo "  make clean       - Remove build artifacts and cache"
	@echo "  make check-clean - Fail if any ignored/build-artifact path is tracked by git"
	@echo "  make install     - Install package in production mode"
	@echo "  make dev         - Install package in development mode"
	@echo ""

# UX-238: four tiers, assigned from measured per-file duration in
# tests/tiers.py. `test` still runs everything, as CI's matrix does before
# a merge (UX-948); the tiers are for the inner loop.
#
#   small   160 files    18.2s   pure Python over in-memory fixtures
#   medium   53 files   184.0s   spawns a process or a node harness
#   large     7 files   159.0s   scale fixtures, real process trees
#   enormous  (the `bst` marker) needs a real bst/bwrap build
#
# UX-336: every target runs under `-n auto`. Measured on a 4-core
# container, full suite: 375s -> 148.7s, zero races - every server the
# suite starts already binds an ephemeral port and every fixture already
# writes under `tmp_path`, which is why the adoption cost was zero.
# `PYTEST_XDIST=` (empty) turns it off for a run that needs a single
# process - `-x` with a readable ordering, or a `pdb` session.
PYTEST_XDIST ?= -n auto

# Run the tier your change touches while you work; `make push-check`
# before a push, CI's matrix before a merge (UX-948).
# `PYTEST_ARGS` is for a caller that needs one more flag on the same
# run - `test-tiers` below passes `--junitxml=...` so
# `tools/dev_tier_drift.py` can read the timings the suite already
# produced (`UX-418`) rather than running it twice.
PYTEST_ARGS ?=

# UX-997 T2: the four records live on `refs/heads/records`, not main -
# a prerequisite of every target below that a guard could read one
# through. `|| true`: offline, `dev_records.py` itself falls back to a
# cached copy or fails loud; this target never blocks on that alone.
records:
	python3 tools/dev_records.py fetch || true

# UX-762: the sha this run covered, written only when the suite exits 0 -
# make aborts on any recipe line's failure, so a red suite never reaches
# it. UX-885: `lint` is a prerequisite, so a lint-red tree (ruff, or the
# markdown/baseline checks) never covers a sha either - the round-125 gap,
# where a blob CI's pinned PyMarkdown reddened still pushed because the
# gate ran `make test` alone. `.claude/hooks/gate-covers-push.sh` reads it.
test: records lint
	python -m pytest tests/ -q -m "not lab_root" $(PYTEST_XDIST) $(PYTEST_ARGS)
	@git rev-parse HEAD > .gate-covered

# UX-2690: one of N runners' share of `test`, for CI's `suite` job; no lint and no marker, which a share cannot earn.
test-shard:
	python -m pytest tests/ -q -m "not lab_root" --shard $(SHARD) $(PYTEST_XDIST) $(PYTEST_ARGS)

# UX-948: the gate before a push; CI's full matrix is the gate before merge.
# The selector diffs against the merge-base: HEAD's own diff is empty once
# the change is committed. The marker line is last, so any red skips it.
# UX-1112: markdown is linted only where it changed against the merge-base
# (`make lint` and CI scan all of it); a `.pymarkdown.json` change scans all.
# UX-2692: file-seconds on CI's clock, about five minutes on four cores; past it the pull request's suite answers.
PUSH_BUDGET ?= 600
push-check: records lint-code lint-shell
	base=$$(git merge-base HEAD origin/main) && python3 tools/dev_lint_docs.py --base "$$base" > .lint-docs.list && xargs -0 -r -a .lint-docs.list python3 -m pymarkdown --config .pymarkdown.json scan; status=$$?; rm -f .lint-docs.list; exit $$status
	python3 tools/dev_sizes.py --check
	python3 tools/dev_close_task.py --check
	base=$$(git merge-base HEAD origin/main) && python tools/dev_push_tests.py --base "$$base" --budget $(PUSH_BUDGET)
	@git rev-parse HEAD > .gate-covered

# UX-418: the full suite, then which files have outgrown their tier.
# One command because the check reads the run's own report - it costs a
# parse, not a second suite. Here and not in CI: the floors are seconds
# measured on this kind of machine, and CI's runner differs from it per
# file rather than by a factor (see tools/dev_tier_drift.py).
test-tiers: records
	@$(MAKE) test PYTEST_ARGS="--junitxml=$(CURDIR)/.tier-report.xml"
	@python tools/dev_tier_drift.py "$(CURDIR)/.tier-report.xml"; \
	  status=$$?; rm -f "$(CURDIR)/.tier-report.xml"; exit $$status

# UX-3749: no tier takes the root-only lab cells either: CI's step for them is where they run.
test-small:
	python -m pytest tests/ -m "small and not lab_root" -q $(PYTEST_XDIST) $(PYTEST_ARGS)

test-medium:
	python -m pytest tests/ -m "medium and not lab_root" -q $(PYTEST_XDIST) $(PYTEST_ARGS)

test-large:
	python -m pytest tests/ -m "large and not lab_root" -q $(PYTEST_XDIST) $(PYTEST_ARGS)

# Everything that does not need a real bst build - the widest tier a
# machine without BuildStream can actually run to completion.
test-fast:
	python -m pytest tests/ -m "(small or medium) and not lab_root" -q $(PYTEST_XDIST) $(PYTEST_ARGS)

# UX-336: the inner loop. Maps the working diff to the test files that
# name the modules it touched (tools/dev_touching.py explains why grep
# and not the import graph) and runs those. A *selector*, not a gate:
# `make push-check` runs it against the merge-base as the push gate.
#
#   make test-touching            # what changed against HEAD
#   make test-touching ARGS=--why # and what selected each file
test-touching: records
	python tools/dev_touching.py $(ARGS)

# Run end-to-end tests directly  
test-e2e:
	python tests/test_e2e.py

# Code linting (ruff, pyflakes rule set - see pyproject.toml's [tool.ruff])
# UX-694: --check is the baselined families (S, C901, PLR0912, PLR0913,
# PLR0915, SIM115) - zero-tolerance for a finding not in the baseline.
# UX-698: the lockfile is the dev extra, resolved; CI diffs it.
# UX-1384: one Python and one header for every compile, so any host writes what quality.yml checks.
LOCK_PYTHON := 3.12
LOCK_COMPILE = uv pip compile pyproject.toml --extra dev -q --python-version $(LOCK_PYTHON) --custom-compile-command "make lock"
lock:
	$(LOCK_COMPILE) -o requirements.lock --upgrade

# Re-resolve without --upgrade: only what pyproject.toml moved moves (a dependabot bump).
lock-sync:
	$(LOCK_COMPILE) -o requirements.lock

# UX-1128: seeded from the committed lock, so an upstream release is not a red.
# The seed, compile and comparison share one scratch directory per run.
lock-check:
	@python3 tools/dev_lock_check.py $(LOCK_COMPILE)

lint: lint-docs lint-code lint-shell

lint-code:
	python3 -m ruff check bga/ tools/ tests/ .claude/hooks/
	python3 -m ruff format --check bga/ tools/ tests/ .claude/hooks/
	python3 tools/dev_baseline.py --check

# UX-3747: the shell that runs in a user's sandbox or CI, and tools/'s own, found by its first line or its suffix.
# The pinned binary by its path: a runner's image has an older one. `.shellcheckrc` gives each switched-off check its reason.
SHELLCHECK = $$(python3 -c 'import sysconfig; print(sysconfig.get_path("scripts"))')/shellcheck
lint-shell:
	git ls-files -z -co --exclude-standard -- tools examples/ci \
	  | xargs -0 awk 'FNR == 1 && FILENAME !~ /\.py$$/ && (/^#!.*[\/ ](ba|da)?sh( |$$)/ || FILENAME ~ /\.sh$$/) { printf "%s%c", FILENAME, 0 } { nextfile }' \
	  | xargs -0 -r $(SHELLCHECK)

# UX-98: markdown correctness. Only the class that changes how a document
# renders is enabled - see .pymarkdown.json for why each disabled rule is
# disabled. Table cell counts are NOT checked here: PyMarkdown implements
# MD001-MD048 and the table rules are markdownlint v0.34+ additions with
# no equivalent, so tests/unit/test_docs_links_and_commands.py owns that
# one - which is the defect this repo actually shipped, five times.
# UX-509: the file list comes from git, not from walking the tree - an
# agent worktree under .claude/ is a whole second clone, and a walk
# lints it. `--respect-gitignore` would say the same thing but only on
# pymarkdown 0.9.34+, and `pymarkdownlnt>=0.9` admits older. The cost is
# that a brand-new .md is linted from its first `git add`, not before.
lint-docs:
	git ls-files -z -- README.md CLAUDE.md REVIEW.md CHANGELOG.md 'docs/*.md' '.claude/*.md' \
	  | xargs -0 -r python3 -m pymarkdown --config .pymarkdown.json scan

# UX-712: the size check - a file's longest function, its own line
# count, and pylint's duplicate-code block count, none of which have a
# finding identity. Not in `make lint`: pylint's duplicate-code sweep
# alone measured ~22s here, on every push nobody asked for; the pace of
# closing what it finds is UX-695's.
sizes:
	python3 tools/dev_sizes.py --check

# Local dev convenience: analyze a checked-in sample fixture and print a
# real report - one command from "I changed some code" to "I can see
# what a real report looks like" (P4-03). Pass ARGS=--large for the
# bigger synthetic_multi_subproject fixture instead of the small,
# instant golden one.
dev-run:
	./tools/dev_run.sh $(ARGS)

# Clean build artifacts
clean:
	find . -type d -name "__pycache__" -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name "*.egg-info" -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name ".pytest_cache" -exec rm -rf {} + 2>/dev/null || true
	find . -type f -name "*.pyc" -delete 2>/dev/null || true
	rm -rf build/ dist/ .coverage htmlcov/
	@echo "Cleaned build artifacts"

# Guard: fail if any file matching .gitignore patterns is nonetheless tracked by git.
# Run this before every commit. It would have caught bga.egg-info/, bga/**/__pycache__/,
# and tests/__pycache__/ getting committed in PR #9.
check-clean:
	@tracked_ignored=$$(git ls-files -ci --exclude-standard); \
	if [ -n "$$tracked_ignored" ]; then \
		echo "ERROR: the following tracked files match .gitignore patterns:"; \
		echo "$$tracked_ignored"; \
		echo ""; \
		echo "Fix with: git rm -r --cached <path>  (then commit the removal)"; \
		exit 1; \
	fi
	@echo "OK: no ignored files are tracked"

# Install in production mode
install:
	pip install -e .

# Install in development mode with test dependencies
dev:
	pip install -e ".[dev]"
