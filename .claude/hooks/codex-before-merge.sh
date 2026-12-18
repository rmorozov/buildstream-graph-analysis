#!/bin/bash
# holds: rules.md#some-claims-have-no-local-instrument-open-the-pr-first-7-marked-ready-the-round-pr-gets-one-codex-review-and-each-finding-is-answered-like-a-hold-procedure-codex-reviews-md
# UX-1490: a session's merge call waits for Codex. The decision lives in
# codex_before_merge.py. Reads the PreToolUse payload on stdin, blocks with exit 2.
exec python3 "$(dirname "${BASH_SOURCE[0]}")/codex_before_merge.py"
