# shellcheck shell=dash
# UX-846: sourced by every wrapper in this directory - "a tool that
# will not read the pipe holds tokens instead". `bga_run_wrapped
# <threads|dashj> "$@"` is the one entry point: find the real tool past
# this directory on PATH, read MAKEFLAGS for a jobserver auth, and exec
# `$BGA_TOKEN` (UX-1512's static helper, same pid), which takes up to
# $BST_TRACE_WRAPPER_CAP tokens, re-runs this wrapper with the width in
# BGA_TOKEN_GRANT, and returns exactly the bytes it read when the tool
# exits - signals held, so none splits a token from its ledger row.

# UX-918: parameter expansion, not `dirname`/`basename` - a sandbox
# staged by `examples/stage_cpp_toolchain.sh` has no coreutils, and this
# line runs at source time under `set -eu`, so an absent `dirname` failed
# the build before any wrapper logic ran (bst-examples exit 255).
bga_dir0=${0%/*}
if [ "$bga_dir0" = "$0" ]; then bga_dir0=.; fi
bga_self_dir=$(CDPATH= cd -- "$bga_dir0" && pwd)
bga_tool=${0##*/}

# A line on stderr. Refused, past RLIMIT_FSIZE or in a pipe nobody reads, it costs the line, never the tool (UX-2758).
# UX-3960: a stderr with no room costs a second, then that line and the later ones. A subshell's child writes and the subshell
# kills it when the time is spent (a sandbox may have no `sleep`), so the tool inherits no child; no fork for a plain file. A
# signal that comes meanwhile is this shell's again at the end: bash would drop it, and a child of a dead shell would stay.
bga_mute=
bga_say() {
    [ -z "$bga_mute" ] || return 0
    if [ -f /proc/self/fd/2 ]; then
        trap '' XFSZ PIPE
        printf 'bga: %s: %s\n' "$bga_tool" "$1" >&2 || :
        trap - XFSZ PIPE
        return 0
    fi
    bga_sig=
    trap ': "${bga_sig:=HUP}"' HUP
    trap ': "${bga_sig:=INT}"' INT
    trap ': "${bga_sig:=TERM}"' TERM
    (
        trap '' HUP INT QUIT TERM XFSZ PIPE
        printf 'bga: %s: %s\n' "$bga_tool" "$1" >&9 &
        bga_within_a_second $! 9>&-
    ) 9>&2 2>/dev/null >/dev/null </dev/null || bga_mute=1
    trap - HUP INT TERM
    [ -z "$bga_sig" ] || kill -s "$bga_sig" $$
}

# 0 once child $1 has ended; 1 when it was killed after a second of /proc/uptime, or a count where there is no /proc.
bga_within_a_second() {
    bga_from= bga_n=0
    while jobs && kill -0 "$1"; do  # `jobs` collects a child that has ended, so its pid is no one else's before
        bga_n=$((bga_n + 1))
        if read -r bga_up bga_rest </proc/uptime && case $bga_up in [0-9]*.[0-9][0-9]) ;; *) false ;; esac; then
            bga_up=$((${bga_up%.*} * 100 + 1${bga_up#*.} - 100))  # hundredths; the 1 keeps a `08` from being octal
            [ -n "$bga_from" ] || bga_from=$bga_up
        else
            bga_n=$((bga_n + 19)) bga_up=0 bga_from=0
        fi
        [ $((bga_up - bga_from)) -lt 100 ] && [ "$bga_n" -lt 2000000 ] && continue  # a faked /proc/uptime may stand still
        kill -9 "$1"
        wait "$1" || :
        return 1
    done
}

# UX-846 (post-merge incident): `$0`'s directory is the *invoked* path's
# directory, not necessarily the wrapper directory on `PATH` - a symlink,
# a relative path, or a copy elsewhere all break that assumption. Without
# this, `bga_find_real` picked the wrapper itself back up as "real",
# `"$real" --help` re-entered it, and the loop had no bound: 32,000
# processes, a container restart. `bga_resolve` follows symlinks with
# `readlink -f` where it exists; a candidate is also skipped if its own
# first 3 lines carry this item's own marker (a copy, not a symlink).
bga_resolve() {
    readlink -f -- "$1" 2>/dev/null || printf '%s\n' "$1"
}

# UX-918: the marker scan, in the shell - `head -3 | grep` needs two
# binaries a staged sandbox has not got, and a pipeline that dies 127
# reads as "no marker", which silently disarms UX-846's recursion guard.
bga_marks_self() {
    [ -r "$1" ] || return 1
    bga_seen=0
    while [ "$bga_seen" -lt 3 ] && IFS= read -r bga_line; do
        bga_seen=$((bga_seen + 1))
        case $bga_line in *UX-846*) return 0 ;; esac
    done < "$1"
    return 1
}

bga_find_real() {
    self_resolved=$(bga_resolve "$0")
    old_ifs=$IFS
    IFS=:
    set -f # UX-3747: a directory named `[a]` is not a pattern; the caller reads this in a subshell
    # shellcheck disable=SC2086 # split on IFS
    set -- $PATH
    IFS=$old_ifs
    for dir in "$@"; do
        [ -n "$dir" ] || continue
        [ "$dir" = "$bga_self_dir" ] && continue
        candidate="$dir/$bga_tool"
        [ -x "$candidate" ] || continue
        [ "$(bga_resolve "$candidate")" = "$self_resolved" ] && continue
        bga_marks_self "$candidate" && continue
        printf '%s\n' "$candidate"
        return 0
    done
    return 1
}

# UX-1451: `$$` is a pid in the sandbox's own namespace; the invocation and
# namespace let the host audit judge it without signalling a stranger.
bga_pidns=$(readlink /proc/self/ns/pid 2>/dev/null) || bga_pidns=

# UX-1534: this pid's starttime (`/proc/$$/stat` field 22), exported as `pid:start`: `bga-token`, exec'd in this
# pid, writes it on its rows, and in any other pid ignores it. Builtins only; no /proc, no start.
bga_start=
if { IFS= read -r bga_stat </proc/$$/stat; } 2>/dev/null; then
    bga_stat=${bga_stat##*) } bga_field=3
    while [ "$bga_field" -lt 22 ]; do
        bga_stat=${bga_stat#* } bga_field=$((bga_field + 1))
    done
    bga_start=${bga_stat%% *}
    case $bga_start in '' | *[!0-9]*) bga_start= ;; esac
fi
# `/proc` reads it on this process's time namespace's clock: less its boottime offset, it is the initial one's
# (USER_HZ is 100 on Linux: `/proc/<pid>/stat`'s ticks); no offsets file, no time namespaces. An offset of
# part of a tick rounds the start: none is written.
if [ -n "$bga_start" ] && [ -r /proc/self/timens_offsets ]; then
    while read -r bga_clock bga_sec bga_nsec; do
        if [ "$bga_clock" = boottime ]; then
            bga_start=$((bga_start - bga_sec * 100 - bga_nsec / 10000000))
            [ $((bga_nsec % 10000000)) -eq 0 ] || bga_start=
        fi
    done </proc/self/timens_offsets
fi
BGA_TOKEN_START=$$:$bga_start
export BGA_TOKEN_START

# `$1` as a JSON string's body, in `bga_s`: `"` and `\` escaped, a control character written as `?` - no fork.
bga_json() {
    bga_s=$1
    case $bga_s in *[[:cntrl:]\"\\]*) ;; *) return 0 ;; esac
    case $bga_s in *\\*) bga_sub "$bga_s" \\ \\\\; bga_s=$bga_bo ;; esac
    case $bga_s in *\"*) bga_sub "$bga_s" \" \\\"; bga_s=$bga_bo ;; esac
    case $bga_s in *[[:cntrl:]]*) ;; *) return 0 ;; esac
    bga_sub "$bga_s" "$bga_ctl" '?'
    # The seven no IFS splits exactly (`bga_ctl`): one at a time, each a copy of the rest.
    bga_in=$bga_bo
    bga_buf_new
    while :; do
        bga_pre=${bga_in%%[[:cntrl:]]*}
        [ "$bga_pre" = "$bga_in" ] && break
        bga_buf_add "$bga_pre?"
        bga_in=${bga_in#"$bga_pre"?}
    done
    bga_buf_add "$bga_in"
    bga_buf_end
    bga_s=$bga_bo
}

# The control characters an IFS splits on exactly, literal (UX-1630): not \t \n \v \f \r, which bash collapses as
# white space, nor \001 and \177, bash's own quoting bytes (measured).
bga_ctl=''

# bga_sub <text> <chars> <with>: each of <chars> in <text>, none of them IFS white space, replaced by <with>, in
# bga_bo - one split and a buffered join, linear in the text (UX-1630).
bga_sub() {
    bga_si=${IFS-} bga_ss=${IFS+1} bga_sg=+f bga_sw=$3 bga_sp=
    case $- in *f*) bga_sg=-f ;; esac
    set -f
    IFS=$2
    set -- "${1}x"
    # shellcheck disable=SC2086 # split on IFS
    set -- $1
    if [ -n "$bga_ss" ]; then IFS=$bga_si; else unset IFS; fi
    set "$bga_sg"
    bga_buf_new
    for bga_sf do
        bga_buf_add "$bga_sp$bga_sf"
        bga_sp=$bga_sw
    done
    bga_buf_end
    bga_bo=${bga_bo%x}
}

bga_ledger() {
    [ -n "${BST_TRACE_JOBSERVER_LEDGER:-}" ] || return 0
    bga_t=$(date +%s.%N 2>/dev/null)
    # A date without %N prints `<s>.%N` or `<s>.` (UX-1523's CI run); the row stays JSON whatever date prints.
    case "$bga_t" in *[!0-9.]* | *. | .* | *.*.* | '') bga_t=$(date +%s 2>/dev/null) ;; esac
    case "$bga_t" in *[!0-9.]* | *. | .* | *.*.* | '') bga_t=0 ;; esac
    bga_json "$bga_tool"
    bga_row="{\"event\":\"$1\",\"tool\":\"$bga_s\",\"pid\":$$,\"tokens\":0,\"t\":$bga_t"
    bga_json "${BST_TRACE_INVOCATION:-}"
    bga_row="$bga_row,\"inv\":\"$bga_s\""
    bga_json "$bga_pidns"
    bga_row="$bga_row,\"pidns\":\"$bga_s\""
    bga_json "${BST_TRACE_ELEMENT:-}"
    # Framed `\n{...}\n`: a torn row before it is isolated, never glued (UX-1512 review 2, the protocol page).
    # SIGXFSZ ignored for this write alone: past RLIMIT_FSIZE it costs the row, never the tool, which gets it back.
    trap '' XFSZ
    printf '\n%s"element":"%s"}\n' "$bga_row," "$bga_s" >>"$BST_TRACE_JOBSERVER_LEDGER" 2>/dev/null
    trap - XFSZ
}

# UX-880: the GCC-driver LTO shim - a grandchild across bwrap cannot
# open the raw fd `--jobserver-auth` names, so this strips it from the
# MAKEFLAGS it hands the real compiler unconditionally, and only when
# `-flto` is already requested, pins it to a static `-flto=N` cap
# lto-wrapper can honour without a jobserver. A non-LTO invocation's
# argv is untouched - this must never *introduce* LTO.
#
# UX-880 (verifier fix): these scripts sit in the one shared wrapper
# directory every jobserver-active sandbox mounts (UX-846), so they are
# on `PATH` whether or not *this* element's own override resolved to
# `flto` - gated on `BST_TRACE_FLTO_ACTIVE=1`, set only by
# `_jobserver_injection` for a matched element, never re-derived here.
# Unset (or anything but `1`): pure pass-through, argv and MAKEFLAGS
# both untouched - a working dynamic-fifo build must not be silently
# pinned to a static cap just because this shim happens to be on PATH.
bga_run_flto() {
    real=$1
    shift

    if [ "${BST_TRACE_FLTO_ACTIVE:-}" != "1" ]; then
        exec "$real" "$@"
    fi

    stripped=
    for flag in ${MAKEFLAGS:-}; do
        case "$flag" in
            --jobserver-auth=* | --jobserver-fds=*) ;;
            *) stripped="$stripped $flag" ;;
        esac
    done
    export MAKEFLAGS=${stripped# }

    has_flto=0
    for arg in "$@"; do
        case "$arg" in
            -flto | -flto=jobserver | -flto=auto) has_flto=1 ;;
        esac
    done
    if [ "$has_flto" -eq 0 ]; then
        exec "$real" "$@"
    fi

    cap=${BST_TRACE_LTO_CAP:-$(nproc 2>/dev/null || echo 1)}
    n=$#
    i=0
    while [ "$i" -lt "$n" ]; do
        i=$((i + 1))
        arg=$1
        shift
        case "$arg" in
            -flto | -flto=jobserver | -flto=auto) arg="-flto=$cap" ;;
        esac
        set -- "$@" "$arg"
    done
    exec "$real" "$@"
}

# UX-1452: make closes its fds for a recipe line without `+` but keeps the auth, so a
# named fd may be closed or reused by an unrelated file; only a FIFO is a pool.
# bga_ends R W: R reads and W writes by access mode, R == W only read-write (token.c's pair_trusted).
bga_ends() {
    # fd 0 and 2 are read through a dup on 9: the read's own redirects replace them (dash takes one digit there).
    bga_am() {
        bga_fl=
        case $1 in
            0 | 2) { read -r _ _ && read -r _ bga_fl; } 9<&"$1" 2>/dev/null < /proc/self/fdinfo/9 ;;
            *) { read -r _ _ && read -r _ bga_fl; } 2>/dev/null < /proc/self/fdinfo/"$1" ;;
        esac || return 1
        [ $((0$bga_fl & 010000000)) = 0 ] || return 1
        bga_a=$((0$bga_fl & 3))
    }
    bga_am "$1" && bga_ra=$bga_a && bga_am "$2" || return 1
    [ "$bga_ra" != 1 ] && [ "$bga_a" != 0 ] && { [ "$1" != "$2" ] || [ "$bga_a" = 2 ]; }
}

# bga_std_dup N: fd N (1 or 2) on the first closed fd of 8..3 the pair does not name, in bga_sp. The helper's own
# stdout and stderr replace fds 1 and 2, so an end named there is judged through its dup.
bga_std_dup() {
    for bga_sp in 8 7 6 5 4 3; do
        case ,$bga_pr,$bga_pw,$bga_d1, in *,"$bga_sp",*) continue ;; esac
        (: <&$bga_sp) 2>/dev/null && continue
        (eval "exec $bga_sp>&$1") 2>/dev/null || return 1
        eval "exec $bga_sp>&$1"
        return 0
    done
    return 1
}

# bga_noproc_check PAIR (UX-1560, no /proc): `bga-token check` fstats the fds; `reopen failed` is a pool it cannot reopen.
# An end named on fd 1 or 2 is judged through its dup; 0 when the helper says trusted.
bga_noproc_check() {
    bga_pr=${1%%,*} bga_pw=${1#*,} bga_d1= bga_d2= bga_cr=${1%%,*} bga_cw=${1#*,}
    case $bga_pr in 1 | 2) bga_std_dup "$bga_pr" || return 1; bga_d1=$bga_sp bga_cr=$bga_sp ;; esac
    case $bga_pw in
        1 | 2)
            if [ "$bga_pw" = "$bga_pr" ]; then
                bga_cw=$bga_cr
            elif bga_std_dup "$bga_pw"; then
                bga_d2=$bga_sp bga_cw=$bga_sp
            else
                bga_cw=
            fi ;;
    esac
    bga_t=$(printf '\t.') bga_n='
'
    bga_o=
    [ -z "$bga_cw" ] || bga_o=$(MAKEFLAGS="--jobserver-auth=$bga_cr,$bga_cw" "$BGA_TOKEN" check 2>/dev/null) || :
    [ -z "$bga_d1" ] || eval "exec $bga_d1>&-"
    [ -z "$bga_d2" ] || eval "exec $bga_d2>&-"
    case $bga_n$bga_o$bga_n in
        *"${bga_n}verdict${bga_t%.}trusted$bga_n"* | *"${bga_n}verdict${bga_t%.}reopen failed$bga_n"*) ;;
        *) false ;;
    esac
}

bga_trusted() {
    case "$1" in
        fifo:?*) [ -p "${1#fifo:}" ] ;;
        *,*)
            # Both ends must be one pipe: a reused number may name an unrelated one.
            if [ -d /dev/fd/ ]; then
                [ -p /dev/fd/"${1%%,*}" ] && [ -p /dev/fd/"${1#*,}" ] &&
                    [ /dev/fd/"${1%%,*}" -ef /dev/fd/"${1#*,}" ] && bga_ends "${1%%,*}" "${1#*,}"
            elif [ -n "${BGA_TOKEN:-}" ] && [ -f "$BGA_TOKEN" ] && [ -x "$BGA_TOKEN" ]; then
                # UX-1560: no /proc - the helper fstats the fds; `reopen failed` is a pool it cannot reopen.
                bga_noproc_check "$1"
            else
                bga_say "/dev/fd unusable and no token helper: the pool $1 is unchecked, not relayed"
                false
            fi
            ;;
        *) return 1 ;;
    esac
}

# UX-1337: a client that joins an fd-pair pool through libuv (ctest >= 3.29)
# sets O_NONBLOCK on the description it shares with make, and make 4.2.1
# then dies on EAGAIN ("read jobs pipe"). A reopen gives it its own.
bga_run_isolated() {
    real=$1
    shift
    flags=
    pair=
    for flag in ${MAKEFLAGS:-}; do
        case $flag in
            --jobserver-auth=fifo:*) ;;
            --jobserver-auth=*,* | --jobserver-fds=*,*) pair=${flag#*=}; continue ;;
        esac
        flags="$flags $flag"
    done
    if [ -n "$pair" ] && bga_trusted "$pair"; then
        exec 9<>/dev/fd/"${pair%%,*}"
        export MAKEFLAGS="${flags# } --jobserver-auth=9,9"
    fi
    exec "$real" "$@"
}

# UX-3061: ninja's jobserver_pool.py makes a pool and puts its auth over ours; its command, run in its place, joins
# ours. Returns for the script itself to run: no command, -j0 and -j1 (its pool off, a serial pin), a count below the
# element's JOBS (the recipe's own cap), a word unread here.
bga_run_pool() {
    bga_jobs=0
    for bga_word in ${JOBS-}; do bga_jobs=$bga_word; done
    # Set but empty is a `-jN` the shim emptied: the element's width is unknown, so any count is the recipe's cap.
    [ -n "${JOBS-x}" ] || bga_jobs=999999999
    case $bga_jobs in *[!0-9]* | ??????????*) bga_jobs=0 ;; esac
    bga_count=$bga_jobs
    while [ $# -gt 0 ]; do
        bga_val=999999999
        case $1 in
            --jobs=*) bga_val=${1#*=} ;;
            --fifo=*) ;;
            -j | --jobs | --fifo)
                [ $# -gt 1 ] || return 1
                case $1 in --fifo) ;; *) bga_val=$2 ;; esac
                shift ;;
            -j*) bga_val=${1#-j} ;;
            --pipe | --no-check) ;;
            '' | -*) return 1 ;;
            *)
                # A make stopped by a signal keeps the tokens it holds: with a width its wrapper relays them.
                if [ "$1" = make ] && [ "$bga_count" -gt 1 ] && [ "$bga_count" -lt 999999999 ]; then
                    shift
                    set -- make "-j$bga_count" "$@"
                fi
                unset BGA_WRAPPER_TOOL # the same pid may run this script again: `script a script b ninja`
                exec "$@" ;;
        esac
        case $bga_val in '' | *[!0-9]* | 0* | 1 | ??????????*) return 1 ;; esac
        [ "$bga_val" -ge "$bga_jobs" ] || return 1
        [ "$bga_val" -eq 999999999 ] || bga_count=$bga_val
        shift
    done
    return 1
}

# UX-1487: under make with no auth the build is serial (make -j1 sets none; 4.4 leaves MAKEFLAGS
# empty with no -j), so a tool that would take every core is pinned to width 1; outside make, untouched. make's last
# -j is its width, and below a -j1 make (BGA_PIN_AUTH, UX-1849) no -j it hands on names a pool.
bga_is_serial() {
    [ -n "${MAKELEVEL:-}" ] || return 1
    bga_n=1
    for flag in ${MAKEFLAGS:-}; do
        case $flag in
            -j1 | --jobs=1) bga_n=1 ;;
            -j | -j[0-9]* | --jobs | --jobs=*) bga_n= ;;
        esac
    done
    [ -n "$bga_n" ] || [ -n "${BGA_PIN_AUTH:-}" ] || return 1
    # A probe runs no jobs. Only ninja is exempt: a linker's width goes last, where a probe ignores it.
    if [ "$flag_style" = dashj ]; then bga_ninja_scan "$@"; [ "$bga_probe" = 0 ] || return 1; fi
    return 0
}

# bga_ninja_scan args...: ninja's getopt ("d:f:j:k:l:nt:vw:C:h", permuting, `--` ends it) in one pass, shared by
# the probe and the width. Sets bga_probe (-t, -h, --help, --version: no jobs), bga_drops and bga_reps (the recipe's
# -j; `-vj8` becomes `-v`). UX-888's two repairs stay: a dangling `-j` takes no non-number, `--jobs=` goes.
bga_ninja_scan() {
    bga_probe=0
    bga_drops=' '
    bga_reps=' '
    bga_eat=0
    i=0
    for arg do
        i=$((i + 1))
        [ "$i" != "$bga_eat" ] || continue
        case $arg in
            --) break ;;
            --h | --he | --hel | --help | --vers | --versi | --versio | --version) bga_probe=1; break ;;
            --jobs=*) bga_drops="$bga_drops$i "; continue ;;
            -?*) ;;
            *) continue ;;
        esac
        bga_rest=${arg#-}
        bga_pre=${bga_rest%%[!nv]*}
        bga_opt=${bga_rest#"$bga_pre"}
        case $bga_opt in
            [ht]*) bga_probe=1; break ;;
            [dfjklwC]*) ;;
            *) continue ;;
        esac
        bga_val=${bga_opt#?}
        if [ -z "$bga_val" ]; then
            eval "bga_val=\${$((i + 1))-}"
            case $bga_opt$bga_val in j | j*[!0-9]*) ;; *) bga_eat=$((i + 1)) ;; esac
        fi
        case $bga_opt in j*)
            if [ -n "$bga_pre" ]; then bga_reps="$bga_reps$i "; eval "bga_rep_$i=-\$bga_pre"; else bga_drops="$bga_drops$i "; fi
            if [ "$bga_eat" = $((i + 1)) ]; then bga_drops="$bga_drops$bga_eat "; fi ;;
        esac
    done
}

# The flags that set this tool's width: gold's `--threads` is a boolean (width: --thread-count).
bga_width_flags() {
    case $bga_style in
        dashj) bga_wflags="-j $1" ;;
        # COFF's `/threads:` sets ThinLTO's jobs too, but any later `/opt:lldltojobs=` overrides it.
        coff) bga_wflags="/threads:$1 /opt:lldltojobs=$1" ;;
        *) case $bga_tool in
            ld.gold | gold)
                # A phase's `--thread-count-{initial,middle,final}` beats `--thread-count` wherever it is.
                if [ "$1" = 1 ]; then
                    bga_wflags=--no-threads
                else
                    bga_wflags="--threads --thread-count=$1 --thread-count-initial=$1 --thread-count-middle=$1 --thread-count-final=$1"
                fi
                # gold refuses a -plugin-opt with no -plugin and hands it to the last one; LLVMgold takes the last jobs=
                # (an @rsp's too), GCC's lto-wrapper opens `jobs=1` as a file: only where the recipe set one, or LLVMgold.
                case $bga_ltojobs:${bga_plugin##*/} in 1:* | 0:*LLVMgold*) bga_wflags="$bga_wflags -plugin-opt=jobs=$1" ;; esac ;;
            ld.lld | lld | lld-link) bga_wflags="--threads=$1 --thinlto-jobs=$1" ;;
            *) bga_wflags="--threads=$1" ;;
        esac ;;
    esac
}

# bga_refs <n>: args 1..n less the dropped, as `"${i}"`, our width in its place, for one `eval set --`;
# printed rather than appended to a variable, so the rebuild is linear in dash and bash alike.
# shellcheck disable=SC2016 # text for an eval
bga_refs() {
    j=0
    if [ "$bga_style" = dashj ]; then printf '%s ' "$bga_wflags"; fi
    while [ "$j" -lt "$1" ]; do
        j=$((j + 1))
        if [ "$j" = "$bga_dd" ] && [ "$bga_style" != dashj ]; then
            # A `--` inside @file `$j`: its words take its place, ours before the `--` (`bga_ddk`).
            if [ "$bga_ddk" != 0 ]; then
                t=0
                while [ "$t" -lt "$bga_k" ]; do
                    t=$((t + 1))
                    if [ "$t" = "$bga_ddk" ]; then printf '%s ' "$bga_wflags"; fi
                    printf '"$bga_t_%d" ' "$t"
                done
                bga_wflags=
                continue
            fi
            printf '%s ' "$bga_wflags"
            bga_wflags=
        fi
        case $bga_drops in *" $j "*) continue ;; esac
        case $bga_reps in *" $j "*) printf '"$bga_rep_%d" ' "$j"; continue ;; esac
        printf '"${%d}" ' "$j"
    done
    if [ "$bga_style" != dashj ]; then printf '%s' "$bga_wflags"; fi
}

# bga_linker_scan args...: one pass over the argv gold reads, every readable @file expanded in place, that drops
# nothing, since every linker's width is last-wins (UX-1487): where ours goes (`bga_dd`, a `--` or a value-taking
# option left with no value), the last plugin named and whether the recipe set a plugin's `jobs=`.
bga_linker_scan() {
    # lld refuses a `--` (ELF) or parses past it (COFF), and reads no plugin: there is nothing to find.
    case $bga_style:$bga_tool in coff:* | *:ld.lld | *:lld | *:lld-link) return 0 ;; esac
    # execve's limits are bytes: under a UTF-8 locale bash's ${#x} counts characters.
    local LC_ALL=C
    bga_next=
    bga_ddk=0
    bga_dgi=0
    bga_ddhold=0
    bga_ats=0
    bga_mode=scan
    bga_i=0
    for arg do
        bga_i=$((bga_i + 1))
        bga_k=0
        case $arg in
            @?*)
                # An option still owed a value owns this @file's first word: a fallback goes before that option.
                bga_bsl=0 bga_hold=$bga_i
                if [ -n "$bga_next" ]; then bga_hold=$bga_dgi; fi
                if bga_at "${arg#@}" 0; then
                    # A \ in an @file of a gold whose buildargv is unmeasured: ours goes before that file, unread.
                    if [ "$bga_bsl" = 1 ] && [ "${bga_gram:-}" = unknown ] && [ "$bga_dd" = 0 ]; then bga_dd=$bga_hold; fi
                    if [ "$bga_dd" = "$bga_i" ]; then bga_ddhold=$bga_hold; fi
                    continue
                fi ;;
            -?*) ;;
            *) [ -n "$bga_next" ] || continue ;; # an operand, no option's value: nothing to read
        esac
        bga_word "$arg"
        [ "$bga_dd" = 0 ] || break
    done
    # A value-taking option with nothing after it: gold refuses the link, and ours must not become its value.
    if [ -n "$bga_next" ] && [ "$bga_dd" = 0 ]; then bga_dd=$bga_dgi; fi
    [ "$bga_ddk" != 0 ] || return 0
    # The `--` is inside @file `$bga_dd`: its words, for `bga_refs`, while argv and env stay within half the kernel's
    # ARG_MAX (stack rlimit / 4, at least 128 KiB) and 1 MiB.
    bga_cap=1048576 bga_v=$(ulimit -s 2>/dev/null) || bga_v=
    case $bga_v in
        '' | *[!0-9]*) ;;
        *) bga_v=$((bga_v * 256)); [ "$bga_v" -ge 131072 ] || bga_v=131072; [ $((bga_v / 2)) -ge "$bga_cap" ] || bga_cap=$((bga_v / 2)) ;;
    esac
    bga_v=$(export -p) bga_cap=$((bga_cap - ${#bga_v}))
    for bga_v do bga_cap=$((bga_cap - ${#bga_v} - 9)); done
    eval "bga_f=\${$bga_dd}"
    bga_mode=collect bga_k=0 bga_size=0 bga_ats=0 bga_bsl=0
    # shellcheck disable=SC2154 # the eval above sets it
    bga_at "${bga_f#@}" 0 || :
    if [ "$bga_k" -lt "$bga_ddk" ] || [ "$bga_size" -gt "$bga_cap" ] || { [ "$bga_bsl" = 1 ] && [ "${bga_gram:-}" = unknown ]; }; then bga_ddk=0 bga_dd=$bga_ddhold; fi
}

# bga_at <file> <depth>: expand @file as libiberty's expandargv does, or fail and leave it a literal word.
bga_at() {
    [ -f "$1" ] && [ -r "$1" ] && [ "$2" -lt 32 ] && [ "$bga_ats" -lt 2000 ] || return 1
    bga_ats=$((bga_ats + 1))
    if [ -z "${bga_spec:-}" ]; then bga_odd=$(printf '\r\v\f') bga_blank=$(printf ' \t') bga_spec="'\"\\$bga_odd" bga_bsep=$bga_blank$bga_odd; fi
    case $- in *f*) bga_rsp "$1" "$2" ;; *) set -f; bga_rsp "$1" "$2"; set +f ;; esac
}

# bga_gold_grammar: which buildargv `$real` reads a \ with - `old` (binutils <= 2.42: a \ escapes any byte, quoted or
# not, an escaped newline stays), `new` (>= 2.44, below), else `unknown`; probed once, only for an @file holding a \.
bga_gold_grammar() {
    bga_gram=unknown
    [ -n "${real:-}" ] || return 0
    bga_v=$("$real" --version 2>/dev/null) || return 0
    bga_v=${bga_v%%"
"*}
    case $bga_v in *"Binutils"*" 2."[0-9]*")"*) ;; *) return 0 ;; esac
    bga_v=${bga_v#*Binutils} bga_v=${bga_v%%")"*} bga_v=${bga_v##* 2.} bga_v=${bga_v%%[!0-9]*}
    case $bga_v in '' | *[!0-9]*) return 0 ;; esac
    if [ "$bga_v" -le 42 ]; then bga_gram=old; elif [ "$bga_v" -ge 44 ]; then bga_gram=new; fi
}

# dash makes a `local` with no global behind it at the tail of its hash chain, behind every `bga_t_N`: declared here.
bga_cf= bga_ci= bga_cn= bga_cd= bga_cv= bga_cw= bga_x= bga_dep= bga_c= bga_lead= bga_trail=
bga_line= bga_q= bga_tok= bga_has=0 bga_bs=0 bga_eol=1 bga_pe=0 bga_t1= bga_t2= bga_tc1=0 bga_tc2=0

# bga_rsp <file> <depth>: buildargv (binutils 2.44, measured): blanks split; '...' is literal; in "..." a \ escapes
# only $ ` " \ and newline; a bare \ escapes any byte; an escaped newline vanishes; a nested @file expands in place.
bga_rsp() {
    local IFS="$bga_blank" bga_line= bga_q= bga_tok= bga_has=0 bga_bs=0 bga_eol=1 bga_pe=0 w=
    local bga_t1= bga_t2= bga_tc1=0 bga_tc2=0
    while bga_eol=1; IFS= read -r bga_line || { bga_eol=0; [ -n "$bga_line" ]; }; do
        case $bga_line in *\\*) bga_bsl=1; [ -n "${bga_gram:-}" ] || bga_gold_grammar ;; esac
        # A quote-free line outside a token splits on blanks.
        case $bga_has$bga_q:$bga_line in
            0:*["$bga_spec"]*) ;;
            0:*) for w in $bga_line; do bga_tokw "$w" "$2"; done; continue ;;
        esac
        bga_chunk "$bga_line" "$2"
        if [ "$bga_bs" = 1 ]; then
            bga_bs=0
            if [ "${bga_gram:-}" = old ] && [ "$bga_eol" = 1 ]; then bga_tadd "
"; fi
        elif [ -n "$bga_q" ]; then
            if [ "$bga_eol" = 1 ]; then bga_tadd "
"; fi
        elif [ "$bga_has" = 1 ]; then
            bga_tflush "$2"
        fi
    done <"$1"
    if [ "$bga_has" = 1 ]; then bga_tflush "$2"; fi
}

# bga_chunk <text> <depth>: buildargv over `text`, in `bga_rsp`'s state. The text is split on ", each piece on ', each
# of those on \ - three linear splits - and the pieces and the delimiters between them read in order (UX-1630).
bga_chunk() {
    bga_cl "$1" \" 1 "$2"
    if [ "$bga_pe" = 1 ]; then bga_pe=0 bga_bs=1; fi
}

# bga_cl <text> <delimiter> <level> <depth>: one level of `bga_chunk`'s split.
bga_cl() {
    local bga_cf bga_ci=0 bga_cn bga_cd="$2" bga_cv="$3" bga_cw="$4"
    IFS=$2
    # shellcheck disable=SC2086 # split on IFS
    set -- ${1}x
    IFS=$bga_blank
    bga_cn=$#
    for bga_cf do
        bga_ci=$((bga_ci + 1))
        # The x keeps a last empty piece a field.
        if [ "$bga_ci" = "$bga_cn" ]; then bga_cf=${bga_cf%x}; fi
        if [ "$bga_ci" != 1 ]; then bga_ed "$bga_cd"; fi
        # A piece with nothing left to split on skips the levels below.
        case $bga_cv:$bga_cf in
            1:*[\'\\]*) bga_cl "$bga_cf" "'" 2 "$bga_cw" ;;
            2:*\\*) bga_cl "$bga_cf" \\ 3 "$bga_cw" ;;
            *) bga_et "$bga_cf" "$bga_cw" ;;
        esac
    done
}

# bga_ed <delimiter>: a quote or a \, read in `bga_q`'s state; `bga_pe` is a \ still to apply.
# shellcheck disable=SC1003 # a backslash
bga_ed() {
    if [ "$bga_pe" = 1 ]; then
        bga_pe=0 bga_has=1
        if [ "$bga_q$1" = \"\' ] && [ "${bga_gram:-}" != old ]; then bga_tadd "\\'"; else bga_tadd "$1"; fi
        return 0
    fi
    case $bga_q in
        '') if [ "$1" = \\ ]; then bga_pe=1; else bga_q=$1; fi; bga_has=1 ;;
        \')
            case $1 in
                \') bga_q= ;;
                \\) if [ "${bga_gram:-}" = old ]; then bga_pe=1; else bga_tadd '\'; fi ;;
                *) bga_tadd "$1" ;;
            esac ;;
        *) case $1 in \") bga_q= ;; \\) bga_pe=1 ;; *) bga_tadd "$1" ;; esac ;;
    esac
}

# bga_et <text> <depth>: a piece with no quote or \ in it, read in `bga_q`'s state.
bga_et() {
    local bga_x="$1" bga_dep="$2" bga_c bga_lead bga_trail
    [ -n "$bga_x" ] || return 0
    if [ "$bga_pe" = 1 ]; then
        # One character is `${x%%"${x#?}"}`, which matches at its second offset.
        bga_pe=0 bga_has=1 bga_c=${bga_x%%"${bga_x#?}"} bga_x=${bga_x#?}
        if [ "$bga_q" = \" ] && [ "${bga_gram:-}" != old ]; then
            case $bga_c in [\$\`]) ;; *) bga_c=\\$bga_c ;; esac
        fi
        bga_tadd "$bga_c"
        [ -n "$bga_x" ] || return 0
    fi
    if [ -n "$bga_q" ]; then bga_tadd "$bga_x"; return 0; fi
    case $bga_x in ["$bga_bsep"]*) bga_lead=1 ;; *) bga_lead=0 ;; esac
    case $bga_x in *["$bga_bsep"]) bga_trail=1 ;; *) bga_trail=0 ;; esac
    IFS=$bga_bsep
    # shellcheck disable=SC2086 # split on IFS
    set -- $bga_x
    IFS=$bga_blank
    for bga_c do
        # dash keeps the empty field between two of \r \v \f; bash reads them as white space.
        if [ -z "$bga_c" ]; then bga_lead=1; continue; fi
        if [ "$bga_lead" = 1 ] && [ "$bga_has" = 1 ]; then bga_tflush "$bga_dep"; fi
        bga_lead=1 bga_has=1
        bga_tadd "$bga_c"
    done
    if [ "$bga_trail" = 1 ] && [ "$bga_has" = 1 ]; then bga_tflush "$bga_dep"; fi
}

# bga_tadd <s>, bga_tflush <depth>: the token, appended through two buffers of 128 (`bga_buf_add`'s), then read.
bga_tadd() {
    bga_t1=$bga_t1$1 bga_tc1=$((bga_tc1 + 1))
    if [ "$bga_tc1" -ge 128 ]; then
        bga_t2=$bga_t2$bga_t1 bga_t1= bga_tc1=0 bga_tc2=$((bga_tc2 + 1))
        if [ "$bga_tc2" -ge 128 ]; then bga_tok=$bga_tok$bga_t2 bga_t2= bga_tc2=0; fi
    fi
}
bga_tflush() {
    bga_tok=$bga_tok$bga_t2$bga_t1
    bga_tokw "$bga_tok" "$1"
    bga_tok= bga_t1= bga_t2= bga_tc1=0 bga_tc2=0 bga_has=0
}

# bga_tokw <word> <depth>: one word of an @file - a nested @file, or the next word gold reads.
bga_tokw() {
    case $1 in @?*) if bga_at "${1#@}" $(($2 + 1)); then return 0; fi ;; esac
    bga_k=$((bga_k + 1))
    if [ "$bga_mode" = scan ]; then
        case $1 in -?*) ;; *) [ -n "$bga_next" ] || return 0 ;; esac
        bga_word "$1"
        return 0
    fi
    eval "bga_t_$bga_k=\$1"
    # execve refuses a word over 128 KiB (MAX_ARG_STRLEN) whatever the total: such a file is not inlined.
    if [ "${#1}" -ge 131072 ]; then bga_size=1048577; else bga_size=$((bga_size + ${#1} + 9)); fi
}

# bga_word <word>: gold's grammar, one word at a time (`bga_next`: what the last option still takes).
bga_word() {
    [ "$bga_dd" = 0 ] || return 0
    case $bga_next in
        '') ;;
        plugin) bga_plugin=$1 bga_ltojobs=0 bga_next=; return 0 ;;
        popt) case $1 in jobs=*) bga_ltojobs=1 ;; esac; bga_next=; return 0 ;;
        *) bga_next=; return 0 ;;
    esac
    case $1 in
        --) bga_dd=$bga_i bga_ddk=$bga_k ;;
        -plugin | --plugin) bga_next=plugin ;;
        -plugin=* | --plugin=*) bga_plugin=${1#*=} bga_ltojobs=0 ;;
        -plugin-opt=jobs=* | --plugin-opt=jobs=*) bga_ltojobs=1 ;;
        -plugin-opt | --plugin-opt) bga_next=popt ;;
        -*=* | -EL | -dy | -pie | --?) ;;
        --oformat | -optimize) bga_next=eat ;;
        -?*)
            # gold 1.16's value-taking options (each says `missing argument` alone; UX-1487): an operand is no marker.
            case ${1#-} in
                Map | -Map | Tbss | -Tbss | Tdata | -Tdata | Trodata-segment | -Trodata-segment | Ttext | -Ttext | \
                    Ttext-segment | -Ttext-segment | assert | -assert | auxiliary | -auxiliary | \
                    build-id-chunk-size-for-treehash | -build-id-chunk-size-for-treehash | \
                    build-id-min-file-size-for-treehash | -build-id-min-file-size-for-treehash | \
                    compress-debug-sections | -compress-debug-sections | debug | -debug | defsym | -defsym | \
                    dependency-file | -dependency-file | dynamic-linker | -dynamic-linker | dynamic-list | \
                    -dynamic-list | entry | -entry | exclude-libs | -exclude-libs | export-dynamic-symbol | \
                    -export-dynamic-symbol | filter | -filter | fini | -fini | format | -format | fuse-ld | -fuse-ld | \
                    hash-bucket-empty-fraction | -hash-bucket-empty-fraction | hash-style | -hash-style | icf | -icf | \
                    icf-iterations | -icf-iterations | incremental-base | -incremental-base | incremental-patch | \
                    -incremental-patch | init | -init | just-symbols | -just-symbols | keep-unique | -keep-unique | \
                    library | -library | library-path | -library-path | orphan-handling | -orphan-handling | \
                    output | -output | print-symbol-counts | -print-symbol-counts | retain-symbols-file | \
                    -retain-symbols-file | rosegment-gap | -rosegment-gap | rpath | -rpath | rpath-link | -rpath-link | \
                    script | -script | section-ordering-file | -section-ordering-file | section-start | -section-start | \
                    soname | -soname | sort-section | -sort-section | spare-dynamic-tags | -spare-dynamic-tags | \
                    split-stack-adjust-size | -split-stack-adjust-size | stub-group-size | -stub-group-size | sysroot | \
                    -sysroot | target2 | -target2 | thread-count | -thread-count | thread-count-final | \
                    -thread-count-final | thread-count-initial | -thread-count-initial | thread-count-middle | \
                    -thread-count-middle | trace-symbol | -trace-symbol | undefined | -undefined | unresolved-symbols | \
                    -unresolved-symbols | version-script | -version-script | wrap | -wrap)
                    bga_next=eat ;;
                -*) ;;
                # Not a long option: a run of flag letters ending in a value letter takes the next word.
                *[befhlmouyzFILORTY])
                    bga_mid=${1%?}
                    case ${bga_mid#-} in *[!dnpqrstvxEGMNSX\(]*) ;; *) bga_next=eat ;; esac ;;
            esac ;;
    esac
    if [ -n "$bga_next" ]; then bga_dgi=$bga_i; fi
}

# UX-1652: `BST_TRACE_JOBSERVER_LTO=dtlto` hands a ThinLTO link's backends to `bga-token dtlto` (UX-1651) instead of pinning
# lld's in-process pool. `bga_dtlto args...` returns 0 only for an lld that names the flag, whose line (and every @file it
# reaches) says nothing of `thinlto-distributor`, and whose remote compiler is known; `bga_remote` is the one to add.
bga_dtlto() {
    bga_remote=
    bga_given=0
    bga_pf=
    if [ "$bga_tool" = lld ]; then
        case ${1:-}:${2:-} in
            -flavor:gnu) bga_pf="-flavor gnu" ;;
            *) bga_say "DTLTO not used: lld without -flavor gnu: the pin stays"; return 1 ;;
        esac
    fi
    bga_dtlto_scan "$@" || return 1
    # shellcheck disable=SC2086 # two words or none
    bga_h=$(BGA_WRAPPER_FORK="$bga_tool:$$" "$real" $bga_pf --help 2>&1) || :
    case $bga_h in
        *--thinlto-distributor=*) ;;
        *) bga_say "DTLTO not used: $real --help names no --thinlto-distributor=: the pin stays"; return 1 ;;
    esac
    [ "$bga_given" = 0 ] || return 0
    # shellcheck disable=SC2086 # two words or none
    bga_v=$(BGA_WRAPPER_FORK="$bga_tool:$$" "$real" $bga_pf --version 2>/dev/null) || :
    bga_v=${bga_v%%"
"*}
    case $bga_v in *"LLD "[0-9]*) bga_v=${bga_v#*"LLD "} bga_v=${bga_v%%[!0-9.]*} ;; *) bga_v= ;; esac
    if [ -z "$bga_v" ]; then
        bga_say "DTLTO not used: $real --version names no LLD X.Y.Z: the pin stays"
        return 1
    fi
    bga_rd=${real%/*}
    [ "$bga_rd" != "$real" ] || bga_rd=.
    bga_rr=$(bga_resolve "$real")
    for bga_c in "$bga_rd/clang" "${bga_rr%/*}/clang"; do
        [ -f "$bga_c" ] && [ -x "$bga_c" ] || continue
        bga_cv=$(BGA_WRAPPER_FORK="$bga_tool:$$" "$bga_c" --version 2>/dev/null) || :
        bga_cv=${bga_cv%%"
"*}
        case $bga_cv in *"clang version "[0-9]*) bga_cv=${bga_cv#*"clang version "} bga_cv=${bga_cv%%[!0-9.]*} ;; *) continue ;; esac
        if [ "$bga_cv" = "$bga_v" ]; then bga_remote=$bga_c; return 0; fi
    done
    bga_say "DTLTO not used: no clang $bga_v beside $real: the pin stays"
    return 1
}

# bga_dtlto_scan args...: the argv and each @file it reaches (64 at most), every `"`, `'` and `\` dropped and nothing
# tokenized: `thinlto-distributor` anywhere, or an @-reference no reading of which opens, keeps the pin (1).
bga_dtlto_scan() {
    bga_seen=' ' bga_files=0 bga_pending=
    for bga_a do
        bga_dtlto_word "$bga_a" || return 1
        case $bga_a in @?*) bga_t=${bga_a#@} bga_q=1; bga_dtlto_ref . || return 1 ;; esac
    done
    while [ -n "$bga_pending" ]; do
        bga_cur=${bga_pending%%"
"*}
        bga_pending=${bga_pending#*"
"}
        bga_files=$((bga_files + 1))
        if [ "$bga_files" -gt 64 ]; then
            bga_say "DTLTO not used: more than 64 @files: the pin stays"
            return 1
        fi
        bga_dir=${bga_cur%/*}
        [ "$bga_dir" != "$bga_cur" ] || bga_dir=.
        while IFS= read -r bga_l || [ -n "$bga_l" ]; do
            bga_dtlto_word "$bga_l" || return 1
            # A backslash decodes more than one way (Codex on #376): an @-reference beside one keeps the pin.
            case $bga_l in *\\*@* | *@*\\*)
                bga_say "DTLTO not used: an @file line with a backslash names another @file: the pin stays"
                return 1 ;;
            esac
            bga_t=" $bga_s"
            while :; do
                case $bga_t in
                    *[[:space:]]@[![:space:]]*) bga_t=${bga_t#*[[:space:]]@} ;;
                    *) break ;;
                esac
                case $bga_t in [[:space:]]*) continue ;; esac
                bga_dtlto_ref "$bga_dir" || return 1
            done
        done <"$bga_cur"
    done
}

# One argv word or @file line, its quotes and backslashes dropped into `bga_s` (`bga_q` 1 if it had any):
# `thinlto-distributor` in it is the user's own (1); `thinlto-remote-compiler` but its `-arg` forms, the user's compiler.
bga_dtlto_word() {
    bga_s=$1 bga_q=0
    case $bga_s in *[\"\'\\]*) bga_q=1 ;; esac
    if [ "$bga_q" = 1 ]; then
        bga_o=
        while :; do
            case $bga_s in
                *[\"\'\\]*)
                    bga_o=$bga_o${bga_s%%[\"\'\\]*}
                    bga_s=${bga_s#*[\"\'\\]} ;;
                *) break ;;
            esac
        done
        bga_s=$bga_o$bga_s
    fi
    case $bga_s in
        *thinlto-distributor*) bga_say "DTLTO not used: the link line names a thinlto-distributor of its own: the pin stays"; return 1 ;;
    esac
    case $bga_s in *thinlto-remote-compiler*) ;; *) return 0 ;; esac
    # An option word, not a file name that holds the text (Codex on #376).
    case $- in *f*) bga_nf=0 ;; *) bga_nf=1; set -f ;; esac
    for bga_w in $bga_s; do
        case $bga_w in -thinlto-remote-compiler | -thinlto-remote-compiler=* | --thinlto-remote-compiler | --thinlto-remote-compiler=*) bga_given=1 ;; esac
    done
    if [ "$bga_nf" = 1 ]; then set +f; fi
    return 0
}

# The @-reference starting `bga_t` from a file in dir $1: its first word, and on a line that had quotes or backslashes
# every longer run to the line's end too, each from the cwd and from $1; every one that opens is read; none - 1.
bga_dtlto_ref() {
    bga_c= bga_r=$bga_t bga_hit=0
    while :; do
        bga_w=${bga_r%%[[:space:]]*}
        bga_c=$bga_c$bga_w
        bga_r=${bga_r#"$bga_w"}
        if [ -f "$bga_c" ] && [ -r "$bga_c" ]; then bga_dtlto_queue "$bga_c"; bga_hit=1; fi
        case $bga_c in
            /*) ;;
            *) if [ "$1" != . ] && [ -f "$1/$bga_c" ] && [ -r "$1/$bga_c" ]; then bga_dtlto_queue "$1/$bga_c"; bga_hit=1; fi ;;
        esac
        [ "$bga_q" = 1 ] && [ -n "$bga_r" ] || break
        bga_c=$bga_c${bga_r%"${bga_r#?}"}
        bga_r=${bga_r#?}
    done
    [ "$bga_hit" = 1 ] && return 0
    bga_say "DTLTO not used: @${bga_t%%[[:space:]]*} cannot be opened: the pin stays"
    return 1
}

# A file once: its resolved path is the key, so a cycle or a second name for one file is read a single time.
bga_dtlto_queue() {
    bga_k=$(bga_resolve "$1")
    case $bga_seen in *" $bga_k "*) return 0 ;; esac
    bga_seen="$bga_seen$bga_k "
    bga_pending="$bga_pending$1
"
}

# bga_launch <exec|client> <width> args...: ninja's own -j is dropped so ours is the only one; `client`
# passes the rest on with no width. A linker keeps every word and takes ours last, before a `--` it honours
# (gold; lld 22 refuses one), as lld, gold and LLVMgold take the last width and expand an @rsp in place.
bga_launch() {
    mode=$1
    width=$2
    shift 2
    bga_ltojobs=0
    bga_style=$flag_style
    # lld's dispatcher reads `-flavor` at argv[1] whatever its own name; `link` is COFF, `/threads:N`.
    case $bga_tool in
        ld.lld | lld | lld-link)
            if [ "${1:-}" = -flavor ]; then
                case ${2:-} in [Ll][Ii][Nn][Kk]) bga_style=coff ;; esac
            elif [ "$bga_tool" = lld-link ]; then
                bga_style=coff
            fi ;;
    esac
    bga_drops=' '
    bga_reps=' '
    bga_dd=0
    bga_ddk=0
    bga_eat=0
    bga_plugin=
    if [ "$bga_style" = dashj ]; then bga_ninja_scan "$@"; else bga_linker_scan "$@"; fi
    bga_wflags=
    if [ "$mode" != client ]; then bga_width_flags "$width"; fi
    # Only the grant child (`bga_granted`): the width is tokens this wrapper holds, the distributor's first slots.
    if [ "${bga_granted:-}" = 1 ] && [ "${BST_TRACE_JOBSERVER_LTO:-pin}" = dtlto ]; then
        case $bga_tool in
            ld.lld | lld)
                if bga_dtlto "$@"; then
                    set -- "$@" "--thinlto-distributor=$BGA_TOKEN" --thinlto-distributor-arg=dtlto "--thinlto-distributor-arg=--slots=$width"
                    # The wrapper's cap is the link's: the tokens it holds (width - 1) are spent, the distributor may take the rest.
                    case ${BST_TRACE_WRAPPER_CAP:-} in
                        '' | *[!0-9]* | ???????*) ;;
                        *)
                            bga_xcap=$((BST_TRACE_WRAPPER_CAP - width + 1))
                            [ "$bga_xcap" -ge 0 ] || bga_xcap=0
                            set -- "$@" "--thinlto-distributor-arg=--cap=$bga_xcap" ;;
                    esac
                    [ -z "$bga_remote" ] || set -- "$@" "--thinlto-remote-compiler=$bga_remote"
                fi ;;
        esac
    fi
    if [ "$bga_drops$bga_reps" != '  ' ] || { [ "$bga_dd" != 0 ] && [ "$bga_style" != dashj ] && [ -n "$bga_wflags" ]; }; then
        bga_argv=$(bga_refs "$#")
        eval "set -- $bga_argv"
        bga_wflags=
    elif [ "$bga_style" = dashj ]; then
        # shellcheck disable=SC2086 # the words of a flag this file wrote
        set -- $bga_wflags "$@"
        bga_wflags=
    fi
    # shellcheck disable=SC2086 # the words of a flag this file wrote
    exec "$real" "$@" $bga_wflags
}

# bga_bytes <s>, in a subshell (it sets LC_ALL): its length in bytes, which is what execve counts.
bga_bytes() {
    LC_ALL=C
    printf '%s' "${#1}"
}

# UX-1551: MAKEFLAGS plus ninja's auth, within execve's MAX_ARG_STRLEN (131072 bytes with `MAKEFLAGS=` and the NUL).
# Past it: as given when no variable holds an auth word (ninja's last is ours), else the earlier auth words dropped;
# still past it, or past ARG_MAX with argv and the environment (UX-1635), ninja runs on MAKEFLAGS as given, said.
bga_ninja_auth() {
    bga_mf="$MAKEFLAGS --jobserver-auth=$auth"
    if [ "$(bga_bytes "$bga_mf")" -gt 131061 ]; then
        bga_head=${MAKEFLAGS%% -- *}
        case ${MAKEFLAGS#"$bga_head"} in *--jobserver-auth=* | *--jobserver-fds=*) ;; *) return 0 ;; esac
        bga_mf= bga_glob=
        case $- in *f*) ;; *) bga_glob=1; set -f ;; esac
        for bga_w in $bga_head; do
            case $bga_w in --jobserver-auth=* | --jobserver-fds=*) ;; *) bga_mf="$bga_mf $bga_w" ;; esac
        done
        [ -z "$bga_glob" ] || set +f
        bga_mf="${bga_mf# }${MAKEFLAGS#"$bga_head"} --jobserver-auth=$auth"
        if [ "$(bga_bytes "$bga_mf")" -gt 131061 ]; then
            bga_say "MAKEFLAGS and our auth pass execve's 131072-byte string limit: ninja reads MAKEFLAGS as given"
            return 0
        fi
    fi
    if ! bga_fits "$bga_mf" "$@"; then
        bga_say "MAKEFLAGS with our auth takes argv and the environment past execve's ARG_MAX: ninja reads MAKEFLAGS as given"
        return 0
    fi
    export MAKEFLAGS="$bga_mf"
}

# bga_fits <makeflags> args...: whether `$real args` would exec with MAKEFLAGS set so, read off an exec of /bin/sh
# that carries at least as many bytes and pointers (`$real` as its filename and argv[0], twice) - one fork.
bga_fits() {
    bga_pad256=________________________________________________________________
    bga_pad256=$bga_pad256$bga_pad256$bga_pad256$bga_pad256
    (
        MAKEFLAGS=$1
        export MAKEFLAGS
        shift
        # 256 more: a `#!` tool's exec carries its interpreter's path too (BINPRM_BUF_SIZE).
        exec /bin/sh -c : "$real" "$real" "$bga_pad256" "$@"
    ) >/dev/null 2>&1
}

# `flag_style` is `threads` (--threads=N), `dashj` (-j N), `flto` (UX-880)
# or `isolate` (UX-1337) - the last two are not token-holders at all.
bga_run_wrapped() {
    flag_style=$1
    shift

    # UX-846/UX-1315: refuse only a recursion. `exec`ing a wrapper copy keeps
    # this PID ($$ matches the tool marker); forking one makes this shell its
    # PPID (the fork marker, set only on the forked command lines below). A
    # nested build is a descendant of the real tool, which matches neither.
    if [ "${BGA_WRAPPER_TOOL:-}" = "$bga_tool:$$" ] || [ "${BGA_WRAPPER_FORK:-}" = "$bga_tool:$PPID" ]; then
        bga_say "wrapper re-entered itself"
        exit 127
    fi
    export BGA_WRAPPER_TOOL="$bga_tool:$$"
    # UX-1512: the token helper's own child - the tokens are held, the width is granted.
    case ${BGA_TOKEN_GRANT:-} in
        "$bga_tool:$PPID:"[1-9]*)
            bga_width=${BGA_TOKEN_GRANT##*:}
            unset BGA_TOKEN_GRANT
            case $bga_width in
                *[!0-9]*) ;;
                *)
                    real=$(bga_find_real) || {
                        bga_say "no real tool found on PATH past $bga_self_dir"
                        exit 127
                    }
                    bga_granted=1
                    bga_launch exec "$bga_width" "$@" ;;
            esac ;;
    esac
    unset BGA_TOKEN_GRANT
    # A recursion through an intermediate shell matches neither marker; a depth cap bounds it.
    case ${BGA_WRAPPER_DEPTH:-0} in '' | *[!0-9]*) BGA_WRAPPER_DEPTH=0 ;; esac
    if [ "${BGA_WRAPPER_DEPTH:-0}" -ge 16 ]; then
        bga_say "wrapper re-entered itself (nested 16 deep)"
        exit 127
    fi
    export BGA_WRAPPER_DEPTH=$((${BGA_WRAPPER_DEPTH:-0} + 1))

    # A joined pool never needs the script, so a sandbox without one is no failure until it does.
    real=$(bga_find_real) || [ "$flag_style" = "pool" ] || {
        bga_say "no real tool found on PATH past $bga_self_dir"
        exit 127
    }

    if [ "$flag_style" = "flto" ]; then
        bga_run_flto "$real" "$@"
    fi
    if [ "$flag_style" = "isolate" ]; then
        bga_run_isolated "$real" "$@"
    fi

    bga_auth_read # what follows a `--` is make's variables: a value is never an auth (UX-1543)

    if [ "$flag_style" = "pool" ]; then
        if [ -n "$auth" ] && bga_trusted "$auth"; then bga_run_pool "$@" || :; fi
        [ -n "$real" ] || {
            bga_say "no real tool found on PATH past $bga_self_dir"
            exit 127
        }
        exec "$real" "$@"
    fi

    if [ -z "$auth" ]; then
        if bga_is_serial "$@"; then bga_launch exec 1 "$@"; fi
        exec "$real" "$@"
    fi

    # UX-846: the same fact the capture's pass-through policy probed
    # before the build, checked again here - belt and braces against a
    # tool that ended up on this PATH despite speaking the protocol.
    if BGA_WRAPPER_FORK="$bga_tool:$$" "$real" --help 2>&1 | grep -qi jobserver; then
        exec "$real" "$@"
    fi
    # UX-1001: ninja 1.13+ is a client whose `--help` never says so - it
    # holds no tokens, but still loses the recipe's -j, which turns the client off.
    bga_client=0
    if [ "$bga_tool" = ninja ]; then
        case $(BGA_WRAPPER_FORK="$bga_tool:$$" "$real" --version 2>/dev/null) in
            1.1[3-9]* | 1.[2-9][0-9]* | [2-9]*) bga_client=1 ;;
        esac
        case $auth in fifo:*) ;; *) bga_client=0 ;; esac
        # ninja 1.13 reads MAKEFLAGS' last auth, past `--` too (UX-1513); make reads a variable there, so ours goes last.
        if [ "$bga_client" = 1 ]; then
            case " $MAKEFLAGS " in *" -- "*) bga_ninja_auth "$@" ;; esac
        fi
        # UX-1316: the pre-1.13 community patch (ninja PR #1140) is a client of an fd pair only, named nowhere but its binary.
        if [ "$bga_client" = 0 ] && LC_ALL=C grep -q 'ignoring GNU make jobserver' "$real" 2>/dev/null; then
            bga_client=1
            case $auth in
                fifo:*)
                    bga_trusted "$auth" || exec "$real" "$@"
                    exec 9<>"${auth#fifo:}"
                    # Read first by the patch; gcc and make read the trailing --jobserver-auth.
                    export MAKEFLAGS="--jobserver-fds=9,9 $MAKEFLAGS" ;;
            esac
        fi
    fi
    # UX-888: the wrapper owns the tool's width; ninja's own is dropped, a linker's outvoted by ours last.
    if [ "$bga_client" = 1 ]; then
        bga_launch client 0 "$@"
    fi
    # UX-1512: the helper takes, records and returns the tokens; without one the tool runs on its implicit token.
    if [ -z "${BGA_TOKEN:-}" ] || [ ! -f "$BGA_TOKEN" ] || [ ! -x "$BGA_TOKEN" ]; then
        bga_say "no token helper (BGA_TOKEN=${BGA_TOKEN:-}): running on the implicit token"
        bga_ledger unavailable || :
        bga_launch exec 1 "$@"
    fi
    # The grant child is this wrapper again: by path when that runs (its shebang's /bin/sh, under bash too), else by this shell.
    set -- "$0" "$@"
    case $1 in */*) [ -f "$1" ] && [ -x "$1" ] ;; *) false ;; esac || {
        bga_sh=$(readlink "/proc/$$/exe" 2>/dev/null) || bga_sh=
        # shellcheck disable=SC3028 # empty in a shell that is not bash
        [ -f "$bga_sh" ] && [ -x "$bga_sh" ] || bga_sh=${BASH:-/bin/sh}
        set -- "$bga_sh" "$@"
    }
    exec "$BGA_TOKEN" run --tool "$bga_tool" --cap "${BST_TRACE_WRAPPER_CAP:-}" \
        --budget-ms "${BGA_WRAPPER_ACQUIRE_MS:-50}" -- "$@"
}

# make 4.4.1's long options as `name:group:r`, sorted (main.c's `switches` and `long_option_aliases`; `--help` names
# all but jobserver-auth, jobserver-fds and sync-mutex): one group is one option, `r` takes the next word.
bga_make_longs='always-make:B: assume-new:W:r assume-old:o:r check-symlink-times:L: debug:D: directory:C:r dry-run:n:
environment-overrides:e: eval:E:r file:f:r help:h: ignore-errors:i: include-dir:I:r jobs:j: jobserver-auth:A:r
jobserver-fds:F:r jobserver-style:Y:r just-print:n: keep-going:k: load-average:l: makefile:f:r max-load:l: new-file:W:r
no-builtin-rules:r: no-builtin-variables:R: no-keep-going:S: no-print-directory:P: no-silent:Q: old-file:o:r
output-sync:O: print-data-base:p: print-directory:w: question:q: quiet:s: recon:n: shuffle:U: silent:s: stop:S:
sync-mutex:M:r touch:t: trace:T: version:v: warn-undefined-variables:V: what-if:W:r'

# bga_make_long <name>: `--name` as getopt_long reads it (the exact name, else the one group every name it begins
# names; two groups are ambiguous, which make refuses) into bga_lg: `j:` (jobs), `?:r` (takes the next word) or empty.
bga_make_long() {
    bga_lg=
    for bga_o in $bga_make_longs; do
        case $bga_o in
            "$1":*) bga_lg=${bga_o#*:}; return 0 ;;
            "$1"*) case $bga_lg in '' | "${bga_o#*:}") bga_lg=${bga_o#*:} ;; *) bga_lg=; return 0 ;; esac ;;
        esac
    done
}

# bga_make_scan args...: make 4.4.1's options in one pass (getopt permutes; `--` ends them), linear in the words and
# their lengths. Sets bga_mw, the last -j's value as make reads it (`unlimited` for a bare one, empty for none). A value
# make refuses (empty, 0, not a number) ends the scan, status 1: make is to refuse it itself.
bga_make_scan() {
    bga_make_walk '' "$@"
}

# bga_make_refs args...: the same pass, printing the args less every -j as `"${i}"` (`-kj8` as `"${i%%j*}"`, `-k`)
# for one `eval set --`; printed as decided, so no word's fate is looked up again.
bga_make_refs() {
    bga_make_walk 1 "$@"
}

# shellcheck disable=SC2016 # text for an eval
bga_make_walk() {
    local LC_ALL=C
    bga_emit=$1 bga_mw= bga_want= i=0 bga_as=
    bga_buf_new
    shift
    for arg do
        i=$((i + 1))
        bga_was=$bga_want
        bga_make_word "$arg"
        if [ "$bga_do" = k ] && [ "$bga_was" != eat ]; then bga_mf_note "$arg"; fi
        case $bga_do in
            k) [ -z "$bga_emit" ] || printf '"${%d}" ' "$i" ;;
            r) [ -z "$bga_emit" ] || printf '"${%d%%%%j*}" ' "$i" ;;
            end | bad)
                # The rest is make's to read: `--` and what follows it are kept, as is all after a refused value.
                if [ "$bga_do" = bad ]; then
                    if [ -n "$bga_emit" ]; then bga_make_rest "$i" "$@"; fi
                    return 1
                fi
                # Past `--` a word is a target or a variable.
                i=$((i - 1)) bga_want=
                if [ -n "$bga_emit" ]; then bga_make_rest "$i" "$@"; else bga_make_rest "$i" "$@" >/dev/null; fi
                break ;;
        esac
    done
    if [ "$bga_want" = j ]; then bga_mw=unlimited; fi
    return 0
}

# bga_make_rest <i> args...: the args past the i-th, printed as kept.
# shellcheck disable=SC2016 # text for an eval
bga_make_rest() {
    i=$1
    shift
    shift "$i"
    # `for` over what is left: an `eval` of `${i}` per word is quadratic in bash.
    for arg do
        i=$((i + 1))
        bga_mf_note "$arg"
        printf '"${%d}" ' "$i"
    done
}

# bga_mf_note <word>: bga_as is set by a word that may give (GNU)MAKEFLAGS a width (bga_mf_may), or whose name make
# expands. One that names MAKEFLAGS itself, blanks and operator aside, adds its value to the buffer bga_mf_args reads.
bga_mf_note() {
    case $1 in *=*) ;; *) return 0 ;; esac
    bga_nm=${1%%=*}
    case $bga_nm in *\$*) bga_as=1; return 0 ;; *MAKEFLAGS*) ;; *) return 0 ;; esac
    case $bga_nm in *[!GNUMAKEFLS+:!?[:space:]]* | *MAKEFLAGS[A-Z]* | *[A-Z]GNUMAKEFLAGS*) return 0 ;; esac
    case $bga_nm in *!*) bga_as=1; return 0 ;; esac
    case $bga_nm in *+*) bga_op=+ ;; *) bga_op= ;; esac
    [ -n "$bga_as" ] || bga_mf_may "${1#*=}" "$bga_op"
    case $bga_nm in *[A-Z]MAKEFLAGS* | *\?*) return 0 ;; esac
    [ -n "$bga_op" ] || bga_buf_new
    bga_buf_add " ${1#*=}"
}

# bga_mf_may <value> <+ or nothing>: bga_as is set by a word of it that may be a -j. Only what make surely reads otherwise is passed: a
# jobserver word, a later word with no dash (the first gets one, as in make), a letter before the `j` that takes the
# rest as its value, a variable past a `--` no word before takes, nor may in a `+=` value. Make ignores a letter it does not know: a miss widens it.
bga_mf_may() {
    case $1 in *j* | *[\$\\]*) ;; *) return 0 ;; esac
    bga_ifs_keep
    bga_glob=+f
    case $- in *f*) bga_glob=-f ;; esac
    set -f
    IFS=' 	'
    bga_pw= bga_end=
    for bga_w in $1; do
        case $bga_w in *\$* | *MAKEFLAGS* | *\\?*) bga_as=1; break ;; esac
        [ -z "$bga_end" ] || continue
        if [ -z "$bga_pw" ]; then
            # Make skips any white space before the first word, a newline too.
            case $bga_w in [[:space:]]*) bga_as=1; break ;; -* | *=*) ;; *) bga_w=-$bga_w ;; esac
        fi
        case $bga_w in
            --jobserver*) ;;
            *\\ | --j*) bga_as=1 ;;
            --)
                case $2$bga_pw in
                    --*=* | --no-print-directory | --trace | --warn-undefined-variables) bga_end=1 ;;
                    +* | --* | *[CfIoWE]) ;;
                    *) bga_end=1 ;;
                esac ;;
            --* | [!-]*) ;;
            *j*) case ${bga_w%%j*} in *[CfIoWlO]*) ;; *) bga_as=1 ;; esac ;;
        esac
        [ -z "$bga_as" ] || break
        bga_pw=$bga_w
    done
    bga_ifs_back
    set "$bga_glob"
}

# bga_buf_new, bga_buf_add <s>, bga_buf_end: an append through two buffers of 128, so each piece is copied a
# bounded number of times; `x=$x$s` per piece copies all of x (UX-1668). The result is in bga_bo.
bga_buf_new() { bga_bo= bga_b1= bga_b2= bga_bc1=0 bga_bc2=0; }
bga_buf_add() {
    bga_b1=$bga_b1$1 bga_bc1=$((bga_bc1 + 1))
    if [ "$bga_bc1" -ge 128 ]; then
        bga_b2=$bga_b2$bga_b1 bga_b1= bga_bc1=0 bga_bc2=$((bga_bc2 + 1))
        if [ "$bga_bc2" -ge 128 ]; then bga_bo=$bga_bo$bga_b2 bga_b2= bga_bc2=0; fi
    fi
}
bga_buf_end() { bga_bo=$bga_bo$bga_b2$bga_b1 bga_b1= bga_b2= bga_bc1=0 bga_bc2=0; }

# bga_make_word <word>: its fate in bga_do: `k` kept, `d` dropped, `r` kept less its -j, `end` (`--`), `bad` (refused).
bga_make_word() {
    bga_do=k
    case $bga_want in
        eat) bga_want=; return 0 ;;
        j)
            # A -j with no value attached takes the next word when it is all digits, or empty (make's own rule).
            bga_want=
            case $1 in
                *[!0-9]*) bga_mw=unlimited ;;
                *) bga_do=d; bga_make_jval "$1" || bga_do=bad; return 0 ;;
            esac ;;
    esac
    case $1 in
        --) bga_do=end; return 0 ;;
        --jobs=*) bga_do=d; bga_make_jval "${1#--jobs=}" || bga_do=bad; return 0 ;;
        --*=*) return 0 ;;
        --*)
            bga_make_long "${1#--}"
            case $bga_lg in j:) bga_do=d bga_want=j ;; ?:r) bga_want=eat ;; esac
            return 0 ;;
        -?*) ;;
        *) return 0 ;;
    esac
    # One cut per word: the flag letters before its first value-taking letter, then that letter's value.
    bga_rest=${1#-}
    bga_pre=${bga_rest%%[jCfIoWElO]*}
    case $bga_rest in
        "$bga_pre"j*) ;;
        "$bga_pre"[CfIoWE]) bga_want=eat; return 0 ;;
        *) return 0 ;;
    esac
    if [ -n "$bga_pre" ]; then bga_do=r; else bga_do=d; fi
    case $bga_rest in
        "$bga_pre"j) bga_want=j ;;
        j*) bga_make_jval "${bga_rest#j}" || bga_do=bad ;;
        *) bga_make_after "$bga_rest" j; bga_make_jval "$bga_a" || bga_do=bad ;;
    esac
}

# bga_ifs_keep, bga_ifs_back: IFS saved and given back, unset again when it was unset.
bga_ifs_keep() {
    bga_ifs=${IFS-} bga_ifs_set=${IFS+1}
}

bga_ifs_back() {
    if [ -n "$bga_ifs_set" ]; then IFS=$bga_ifs; else unset IFS; fi
}

# bga_make_after <word> <letter>: the word past its first <letter>, in bga_a: one split and one join, no copy per letter.
bga_make_after() {
    bga_ifs_keep
    bga_glob=+f
    case $- in *f*) bga_glob=-f ;; esac
    set -f
    IFS=$2
    # shellcheck disable=SC2086 # split on IFS
    set -- ${1}x
    shift
    bga_a="$*"
    bga_ifs_back
    set "$bga_glob"
    bga_a=${bga_a%x}
}

# bga_strip_zeros <digits>: into bga_z, split on `0`, one empty field dropped per leading zero, rejoined.
# Linear in dash and bash, where a `${w#0}` per zero, or `${w#"$zeros"}`, is quadratic.
bga_strip_zeros() {
    bga_z=${1%%[!0]*}
    bga_ifs_keep
    IFS=0
    # shellcheck disable=SC2086 # digits, split on 0
    set -- ${1}x
    shift "${#bga_z}"
    bga_z="$*"
    bga_ifs_back
    bga_z=${bga_z%x}
    bga_z=${bga_z:-0}
}

# bga_make_jval <value>: a -j value as make 4.4.1's strtoul reads it (C-locale whitespace, a sign, digits; wrapped
# mod 2^32, UINT_MAX past 2^64), into bga_mw; 1, the value left as written, when make refuses it.
bga_make_jval() {
    bga_mw=$1
    case $1 in
        '' | *[!0-9+[:space:]-]* | *[[:space:]]) return 1 ;;
        [[:space:]]*) bga_make_ws "$1" || { bga_mw=$1; return 1; } ;;
    esac
    case $bga_mw in -*) bga_neg=1 bga_mw=${bga_mw#-} ;; +*) bga_neg= bga_mw=${bga_mw#+} ;; *) bga_neg= ;; esac
    case $bga_mw in '' | *[!0-9]*) bga_mw=$1; return 1 ;; 0*) bga_strip_zeros "$bga_mw"; bga_mw=$bga_z ;; esac
    if [ -n "$bga_neg" ] || [ "${#bga_mw}" -gt 9 ]; then bga_make_wrap; fi
    [ "$bga_mw" != 0 ]
}

# bga_make_ws <value>: the value less its leading whitespace, in bga_mw, by one split on it; 1 when more follows.
# The six characters are made once per process (a fork per word made the scan quadratic in bash).
bga_blanks() {
    if [ -z "${bga_ws:-}" ]; then bga_ws=$(printf ' \t\n\v\f\r.') && bga_ws=${bga_ws%.}; fi
    bga_bl=${bga_ws%???}
    bga_mb=${bga_bl%?}
}
bga_make_ws() {
    bga_blanks
    bga_ifs_keep
    IFS=$bga_ws
    # shellcheck disable=SC2086 # split on IFS
    set -- $1
    eval "bga_mw=\${$#}"
    IFS=
    bga_all="$*"
    bga_ifs_back
    [ "$bga_all" = "$bga_mw" ]
}

# bga_make_wrap: bga_mw, digits less leading zeros (negated when bga_neg), as strtoul and then make's unsigned int
# read them: mod 2^32, and UINT_MAX (no -j at all) past 2^64-1, either sign.
bga_make_wrap() {
    if [ "${#bga_mw}" -gt 20 ]; then bga_mw=4294967295; return 0; fi
    bga_hi=0 bga_lo=$bga_mw
    # Ten digits a side, the low ten led by a 1 so a leading 0 is not read as octal.
    if [ "${#bga_mw}" -gt 10 ]; then bga_hi=${bga_mw%??????????} bga_lo=1${bga_mw#"$bga_hi"}; fi
    bga_lo=$((bga_lo % 10000000000))
    if [ "${#bga_mw}" = 20 ] && { [ "$bga_hi" -gt 1844674407 ] || { [ "$bga_hi" = 1844674407 ] && [ "$bga_lo" -gt 3709551615 ]; }; }; then
        bga_mw=4294967295
        return 0
    fi
    bga_mw=$(((bga_hi % 4294967296 * 1410065408 + bga_lo) % 4294967296))
    if [ -n "$bga_neg" ]; then bga_mw=$(((4294967296 - bga_mw) % 4294967296)); fi
}

# UX-1797: does `$real` read a `fifo:` auth (make >= 4.4)? `$real --help` once per wrapper.
bga_rf() {
    [ -n "${bga_rfv:-}" ] || case $("$real" --help 2>/dev/null) in *jobserver-style*) bga_rfv=1 ;; *) bga_rfv=0 ;; esac
    [ "$bga_rfv" = 1 ]
}

# UX-1799: a make before 4.4 stops on any `fifo:` auth word. The last one becomes a pair on the same FIFO, opened
# read-write (never blocks) on the highest free fd of 9..3; the rest go. Only the switches before ` -- ` are re-split.
bga_fifo_pair() {
    case $MAKEFLAGS in *--jobserver-auth=fifo:*) ;; *) return 0 ;; esac
    bga_mf_split
    bga_auth_sub "$bga_hd"
    case $bga_al in *' fifo:'*) ;; *) return 0 ;; esac
    ! bga_rf || return 0
    bga_fd=
    case $auth in
        fifo:?*)
            # No FIFO or no free fd: untouched, so make stops loudly rather than run past the pool.
            [ -p "${auth#fifo:}" ] && (: <>"${auth#fifo:}") 2>/dev/null || return 0
            for bga_n in 9 8 7 6 5 4 3; do
                (: <&$bga_n) 2>/dev/null || { bga_fd=$bga_n; break; }
            done
            [ -n "$bga_fd" ] || return 0 ;;
    esac
    if [ -n "$bga_fd" ]; then
        eval "exec $bga_fd<>\"\${auth#fifo:}\""
        bga_auth_sub "$bga_hd" "" "--jobserver-auth=$bga_fd,$bga_fd"
    else
        bga_auth_sub "$bga_hd" "" "" fifo
    fi
    export MAKEFLAGS="${bga_bo# }$bga_tl"
}

# brk402: with no /proc, `fifo:/proc/self/fd/N` names nothing, but fd N is still inherited: every auth word before
# ` -- ` becomes one `N,N` (make 4.2.1-4.4 read it); `auth` is that pair. A closed N is `-2,-2`: make keeps its own
# argv width.
bga_noproc_pair() {
    bga_auth_word "${auth#fifo:/proc/self/fd/},${auth#fifo:/proc/self/fd/}"
}

# bga_mf_split: " $MAKEFLAGS" into bga_hd, the switches before the first word that is `--`, and bga_tl, the rest from one
# blank before it. As make splits: on a space or a tab that no backslash escapes, so a value's `\ --\ ` ends nothing.
bga_mf_split() {
    local LC_ALL=C
    bga_blanks
    bga_hd=" $MAKEFLAGS" bga_tl=
    case "$bga_hd " in *[$bga_mb]--[$bga_mb]*) ;; *) return 0 ;; esac
    # Split on `-`, the word `--` is an empty field: one pass, where a prefix strip per `\ -- ` is quadratic.
    bga_ifs_keep
    bga_glob=+f
    case $- in *f*) bga_glob=-f ;; esac
    set -f
    IFS=-
    # shellcheck disable=SC2086,SC2026 # split on IFS, the last word made one longer
    set -- $bga_hd' 'x
    bga_ifs_back
    set "$bga_glob"
    bga_n=0 bga_q=
    bga_buf_new
    for bga_w do
        case $bga_n:$bga_q:$bga_w in
            0:*) bga_p=$bga_w bga_q=. bga_n=1 ;;
            1:*) bga_q=$bga_w bga_n=2 ;;
            3:*) bga_buf_add "-$bga_w" ;;
            *)
                case $bga_q:$bga_w in
                    :[$bga_mb]*) if [ -n "$bga_p" ] && bga_word_starts "$bga_p"; then # empty: the end of a `---`
                        bga_buf_add "${bga_p%?}"
                        bga_buf_end
                        bga_hd=$bga_bo bga_n=3
                        bga_buf_new
                        bga_buf_add "$bga_w"
                        continue
                    fi ;;
                esac
                bga_buf_add "$bga_p-"
                bga_p=$bga_q bga_q=$bga_w ;;
        esac
    done
    [ "$bga_n" = 3 ] || return 0
    bga_buf_end
    bga_tl=" --${bga_bo%??}"
}

# bga_cut <head>: bga_m less that head: `#` costs head^2, `##` head*tail, so the less is taken.
bga_cut() {
    if [ $((${#bga_m} - ${#1})) -lt ${#1} ]; then bga_m=${bga_m##"$1"}; else bga_m=${bga_m#"$1"}; fi
}

# bga_auth_sub <switches> [each [last [fifo]]]: bga_bo becomes the switches with the last auth word replaced by `last`, each
# one before it by `each`, and an empty one gone with the blank before it; every other byte stays. bga_al is their
# values, each behind a blank. With `fifo`, a word that is no `fifo:` one stays.
bga_auth_sub() {
    local LC_ALL=C
    bga_blanks
    bga_m=$1 bga_al= bga_held= bga_seen= bga_late=
    bga_buf_new
    while :; do
        case $bga_m in *--jobserver-auth=* | *--jobserver-fds=*) ;; *) break ;; esac
        bga_pre=${bga_m%%--jobserver-[af]*}
        bga_cut "$bga_pre"
        bga_w=
        case $bga_m in --jobserver-auth=* | --jobserver-fds=*)
            case $bga_seen$bga_pre in
                '' | *[$bga_mb]) ! bga_word_starts "$bga_pre" || bga_auth_word_at ;;
            esac ;;
        esac
        bga_seen=1
        if [ -z "$bga_w" ] || { [ "${4:-}" = fifo ] && case $bga_w in *=fifo:*) false ;; esac; }; then
            [ -n "$bga_w" ] || bga_w=--jobserver-
            bga_late=$bga_late$bga_pre$bga_w
        else
            case $bga_pre in *?) bga_pre=${bga_pre%?} bga_sp=' ' ;; *) bga_sp= ;; esac
            bga_buf_add "${bga_held:+${2:+$bga_hs$2}}$bga_late$bga_pre"
            bga_held=1 bga_hs=$bga_sp bga_late=
        fi
        bga_m=${bga_m#"$bga_w"}
    done
    bga_buf_end
    bga_bo=$bga_bo${bga_held:+${3:+$bga_hs$3}}$bga_late$bga_m
}

# bga_auth_word_at: bga_w becomes the auth word bga_m starts with, and bga_al gains its value.
bga_auth_word_at() {
    # shellcheck disable=SC2295 # a set of characters
    bga_w=${bga_m%%[$bga_mb]*}
    bga_al="$bga_al ${bga_w#*=}" # a value with a blank in it is cut there: no pool has that name
    while case $bga_w in *\\) ! bga_word_starts "$bga_w " ;; *) false ;; esac; do
        bga_rest=${bga_m#"$bga_w"}
        [ -n "$bga_rest" ] || break
        bga_rest=${bga_rest#?}
        # shellcheck disable=SC2295 # a set of characters
        bga_rest=${bga_rest%%[$bga_mb]*}
        bga_w=${bga_m%"${bga_m#"$bga_w"?"$bga_rest"}"}
    done
}

# bga_auth_read: `auth` becomes the value of MAKEFLAGS' last auth word, "" with none.
bga_auth_read() {
    auth=
    case ${MAKEFLAGS:-} in *--jobserver-auth=* | *--jobserver-fds=*) ;; *) bga_al=; return 0 ;; esac
    bga_mf_split
    bga_auth_sub "$bga_hd"
    auth=${bga_al##* }
}

# bga_auth_word <pair>: every auth word before ` -- ` becomes one `--jobserver-auth=<pair>`; `auth` is that pair.
bga_auth_word() {
    bga_mf_split
    auth=$1
    bga_auth_sub "$bga_hd" "" "--jobserver-auth=$auth"
    [ -n "$bga_al" ] || bga_bo="$bga_bo --jobserver-auth=$auth"
    export MAKEFLAGS="${bga_bo# }$bga_tl"
}

# bga_word_starts <text up to a word>: true where a word of MAKEFLAGS starts there, at its front or past a blank that no
# backslash escapes (make's own split), so a value's `\ -j3` is no switch.
bga_word_starts() {
    bga_wk=$1
    case $bga_wk in '') return 0 ;; *[$bga_mb]) bga_wk=${bga_wk%?} ;; *) return 1 ;; esac
    while :; do
        case $bga_wk in *\\\\) bga_wk=${bga_wk%??} ;; *\\) return 1 ;; *) return 0 ;; esac
    done
}

# UX-1849: a make read as -j1 starts with no auth: make resets on -j1, then its own `MAKEFLAGS+=` reads the word again
# with no limit, and a make before 4.4 stops on the `fifo:` a `MAKEFLAGS=-j1` leaves. Each auth word becomes a
# `-j1`, so a make or ninja below is as serial as its parent; every other byte is the caller's. BGA_PIN_AUTH names the
# pool to a wrapped make below that sets a width of its own (bga_pin_join).
bga_make_serial() {
    unset BGA_PIN_AUTH
    if [ "$bga_mode" != off ] && bga_trusted "$auth"; then export BGA_PIN_AUTH="$auth"; fi
    bga_drop_auth
    auth=
    bga_make_exec "$@"
}

bga_drop_auth() {
    bga_auth_sub "$MAKEFLAGS" -j1 -j1
    export MAKEFLAGS="$bga_bo"
}

# bga_mf_width: bga_mw becomes the last width among MAKEFLAGS' switches that make takes, "" with none. As make reads
# them: a first word with no dash is a bundle, an escaped blank joins two words, a newline ends none.
bga_mf_width() {
    bga_mw= bga_pw= bga_want= bga_do=
    bga_blanks
    bga_ifs_keep
    bga_wglob=+f
    case $- in *f*) bga_wglob=-f ;; esac
    set -f
    IFS=' 	'
    for bga_w in $MAKEFLAGS; do
        bga_ifs_back
        case $bga_pw in
            '') case $bga_w in -* | *=*) ;; *) bga_w=-$bga_w ;; esac ;;
            *\\) bga_word_starts "$bga_pw " || { bga_pw=$bga_w; continue; } ;;
        esac
        bga_pw=$bga_w
        bga_lw=$bga_mw
        bga_make_word "$bga_w"
        case $bga_do:$bga_mw in end:*) break ;; bad:* | *:??????????*) bga_mw=$bga_lw ;; esac
    done
    bga_ifs_back
    set "$bga_wglob"
    if [ "$bga_want" = j ]; then bga_mw=unlimited; fi
}

# bga_mf_args: bga_aw becomes the width the MAKEFLAGS assignments of the last scan leave, "" with none it can read. For a
# pin (UX-1849) and never rewritten: any other width is the gate's to hold (UX-2042).
bga_mf_args() {
    bga_buf_end
    bga_aw=
    [ -n "$bga_bo" ] || return 0
    bga_mf=$MAKEFLAGS MAKEFLAGS=$bga_bo bga_ow=$bga_mw
    bga_mf_width
    MAKEFLAGS=$bga_mf bga_aw=$bga_mw bga_mw=$bga_ow
}

# bga_pool_is AUTH DEV:INO: true when the helper opens AUTH and it is that pool (any, with no second word).
bga_pool_is() {
    [ -n "${BGA_TOKEN:-}" ] && [ -f "$BGA_TOKEN" ] && [ -x "$BGA_TOKEN" ] || return 1
    bga_ck=$(MAKEFLAGS=" --jobserver-auth=$1" "$BGA_TOKEN" check 2>/dev/null) || return 1
    [ -z "${2:-}" ] || case "$bga_ck " in *"fifo	$2"[!0-9]*) ;; *) return 1 ;; esac
}

# bga_pin_join args...: true when a make with no auth sets a width on argv, or, below a -j1 one, in the MAKEFLAGS its
# parent wrote: the pool the capture or a relay named (BGA_POOL), else the pin's, is its pool, not one beside it.
bga_pin_join() {
    [ "$bga_mode" != off ] && [ -n "${BGA_PIN_AUTH:-}${BGA_POOL:-}" ] && bga_make_scan "$@" || return 1
    if [ -n "${BGA_PIN_AUTH:-}" ]; then
        if [ -z "$bga_mw" ]; then bga_mf_args; bga_mw=$bga_aw; fi
        [ -n "$bga_mw" ] || bga_mf_width
    elif [ -n "$bga_as" ]; then
        return 1 # ungated it keeps its argv, and would read the joined auth a second time
    fi
    case $bga_mw in '' | 1) return 1 ;; esac
    case $MAKEFLAGS in *--jobserver-auth=* | *--jobserver-fds=*) return 1 ;; esac
    if [ -z "${BGA_POOL:-}" ]; then
        bga_trusted "$BGA_PIN_AUTH" || return 1
        auth=$BGA_PIN_AUTH
    elif bga_pool=fifo:${BGA_POOL#*:*:} && bga_pool_is "$bga_pool" "${BGA_POOL%":${bga_pool#fifo:}"}"; then
        auth=$bga_pool
    else
        return 1
    fi
    bga_blanks
    # The first word, past any blank, may be make's bundle of letters: the auth goes behind it, else in front.
    # shellcheck disable=SC2295 # a set of characters
    MAKEFLAGS=${MAKEFLAGS#"${MAKEFLAGS%%[!$bga_bl]*}"}
    # shellcheck disable=SC2295 # a set of characters
    bga_pre=${MAKEFLAGS%%[$bga_bl]*}
    case $bga_pre in '' | -* | *=*) bga_pre= ;; esac
    export MAKEFLAGS="$bga_pre --jobserver-auth=$auth ${MAKEFLAGS#"$bga_pre"}"
}

# The real make with argv[0] the name it was called by, so `$(MAKE)` in a recipe comes back through this wrapper.
bga_make_exec() {
    bga_fifo_pair
    if [ -n "${BGA_TOKEN:-}" ] && [ -f "$BGA_TOKEN" ] && [ -x "$BGA_TOKEN" ]; then
        exec "$BGA_TOKEN" as "$bga_tool" --hold -- "$real" "$@"
    fi
    exec "$real" "$@"
}

# UX-1543: `-jN` (N > 1) beside a trusted inherited auth is a ceiling inside the pool, per
# BST_TRACE_JOBSERVER_SUBPOOL: `ceiling`/`adaptive` (the default) relay it, `widen` drops it, `off` leaves it.
# `-j1` is a pin in every mode: no auth (UX-1849). A bare `-j` is dropped: make joins the parent uncapped. No auth: untouched.
bga_run_make() {
    # UX-1912: make re-execs a remade makefile in its own pid, argv[0] back through here, MAKE_RESTARTS one higher.
    if [ "${BGA_WRAPPER_TOOL:-}" = "$bga_tool:$$:${MAKE_RESTARTS:-}" ]; then
        bga_say "wrapper re-entered itself"
        exit 127
    fi
    export BGA_WRAPPER_TOOL="$bga_tool:$$:${MAKE_RESTARTS:-}"
    # A real make between two wrappers raised MAKELEVEL: only a re-entry with no make between them counts.
    bga_level=${MAKELEVEL:-0} bga_n=1
    case ${BGA_MAKE_DEPTH:-} in "$bga_level":[0-9]*) bga_n=$((${BGA_MAKE_DEPTH#*:} + 1)) ;; esac
    if [ "$bga_n" -gt 16 ]; then
        bga_say "wrapper re-entered itself (16 deep with no make between)"
        exit 127
    fi
    export BGA_MAKE_DEPTH="$bga_level:$bga_n"
    : "${MAKEFLAGS:=}"
    real=$(bga_find_real) || {
        bga_say "no real tool found on PATH past $bga_self_dir"
        exit 127
    }
    bga_rfv=
    bga_auth_read
    bga_mode=${BST_TRACE_JOBSERVER_SUBPOOL:-adaptive}
    case $bga_mode in
        off | ceiling | widen | adaptive) ;;
        *)
            bga_say "BST_TRACE_JOBSERVER_SUBPOOL=$bga_mode is none of off|ceiling|widen|adaptive: adaptive"
            bga_mode=adaptive ;;
    esac
    case $auth in
        fifo:/proc/self/fd/ | fifo:/proc/self/fd/*[!0-9]*) ;;
        fifo:/proc/self/fd/*) [ -e "${auth#fifo:}" ] || bga_noproc_pair ;;
    esac
    if [ -z "$auth" ] && ! bga_pin_join "$@"; then bga_make_exec "$@"; fi
    bga_read=
    ! bga_make_scan "$@" || bga_read=1
    bga_mf_args
    if [ "$bga_read:${bga_mw:-$bga_aw}" = 1:1 ]; then bga_make_serial "$@"; fi
    unset BGA_PIN_AUTH
    if [ "$bga_mode" = off ]; then bga_make_exec "$@"; fi
    # A refused pool is never read: make gets -2,-2 and its own argv, as it would with that pool's fds closed.
    # UX-2391: with a -jN make would run beside an earlier `fifo:` word's live pool: that word is its pool then. Never
    # past -2,-2, a make's own refusal, nor an earlier pair, whose numbers may since be another pipe's.
    if ! bga_trusted "$auth"; then
        bga_live=
        if [ -n "$bga_read" ]; then
            case $bga_mw$bga_as in
                '') ;;
                *)
                    bga_mf_split
                    bga_auth_sub "$bga_hd"
                    for flag in $bga_al; do
                        case $flag in
                            -2,-2) bga_live= ;;
                            fifo:*) ! bga_trusted "$flag" || bga_live=$flag ;;
                        esac
                    done ;;
            esac
        fi
        bga_auth_word "${bga_live:--2,-2}"
        [ -n "$bga_live" ] || bga_make_exec "$@"
    fi
    [ -n "$bga_read" ] || bga_make_exec "$@"
    bga_big=
    case $bga_mw in
        '') bga_make_exec "$@" ;;
        unlimited) ;;
        *[!0-9]* | 0) bga_make_exec "$@" ;;
        ???????*)
            bga_big=$bga_mw bga_mw=999999 ;;
    esac
    # UX-1859: a make the probe proves the gate acts in gets the caller's argv, -jN kept; past 999999 it relays.
    if [ "$bga_mw" != unlimited ] && [ "$bga_mode" != widen ] && [ -z "$bga_big" ] && [ -n "${BGA_TOKEN:-}" ] &&
        [ -f "$BGA_TOKEN" ] && [ -x "$BGA_TOKEN" ] && "$BGA_TOKEN" gate "$bga_tool" -- "$real"; then
        exec "$BGA_TOKEN" as "$bga_tool" -- "$real" "$@"
    fi
    # UX-2042: with the option's -jN dropped an ungated make may run at the assignment's: its own argv, a pool of its own.
    if [ "$bga_mw" != unlimited ] && [ -n "$bga_as" ]; then bga_make_exec "$@"; fi
    [ -z "$bga_big" ] || bga_say "-j$bga_big is past the relay's 999999: relayed at 999999"
    # UX-1932: the relay's own judge, before -jN is dropped: a refused pool leaves make its argv.
    case $auth in fifo:/proc/self/fd/*)
        if ! bga_pool_is "$auth"; then
            bga_auth_word -2,-2
            bga_make_exec "$@"
        fi ;;
    esac
    eval "set -- $(bga_make_refs "$@")"
    if [ "$bga_mw" = unlimited ] || [ "$bga_mode" = widen ]; then bga_make_exec "$@"; fi
    if [ -z "${BGA_TOKEN:-}" ] || [ ! -f "$BGA_TOKEN" ] || [ ! -x "$BGA_TOKEN" ]; then
        bga_ledger unavailable || :
        # UX-1560: -j1 would drop the auth for the subtree; without -jN make joins the pool, uncapped.
        bga_say "no token helper (BGA_TOKEN=${BGA_TOKEN:-}): -j$bga_mw not applied, joining the pool uncapped"
        # No `as` without the helper: $(MAKE) is argv[0], a path past the wrapper, unless MAKE names it (env beats default).
        export MAKE="${MAKE:-$bga_tool}"
        bga_fifo_pair
        exec "$real" "$@"
    fi
    bga_st=pair
    ! bga_rf || bga_st=fifo
    exec "$BGA_TOKEN" relay "$bga_mw" --mode "$bga_mode" --style "$bga_st" --argv0 "$bga_tool" -- "$real" "$@"
}
