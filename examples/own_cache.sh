# UX-2500: sourced with $OUT set by an experiment that wipes BuildStream's cache between builds. bst's cache and data
# go to $OUT/bga-own-cache, whatever the caller's XDG_* say, so a wipe never reaches the caller's own.
OUT=$(cd "$OUT" && pwd)  # the builds run from the project directory
OWN_CACHE="$OUT/bga-own-cache"
export XDG_CACHE_HOME="$OWN_CACHE/cache" XDG_DATA_HOME="$OWN_CACHE/data"
wipe_own_cache() { rm -rf "${OWN_CACHE:?}"; }
