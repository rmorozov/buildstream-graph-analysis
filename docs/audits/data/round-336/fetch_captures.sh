#!/bin/sh
# UX-1680: the published freedesktop-sdk captures, one directory each. usage: sh fetch_captures.sh DIR   (from the repository's root)
set -e
git fetch -q origin 'refs/heads/captures/fdsdk/*:refs/remotes/origin/captures/fdsdk/*'
for branch in $(git for-each-ref --format='%(refname:short)' refs/remotes/origin/captures/fdsdk); do
  mkdir -p "$1/${branch##*/}"
  git show "$branch:capture.tar.gz" | tar -xz -C "$1/${branch##*/}" --wildcards '*run' '*native-report.json'
done
