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

# `$1` as a JSON string's body, in `bga_s`: `"` and `\` escaped, a control character written as `?` - no fork.
bga_json() {
    bga_in=$1 bga_s=
    while :; do
        bga_pre=${bga_in%%[[:cntrl:]\"\\]*}
        [ "$bga_pre" = "$bga_in" ] && break
        bga_s=$bga_s$bga_pre bga_in=${bga_in#"$bga_pre"}
        case $bga_in in
            \"* | \\*) bga_s=$bga_s\\${bga_in%"${bga_in#?}"} ;;
            *) bga_s=$bga_s? ;;
        esac
        bga_in=${bga_in#?}
    done
    bga_s=$bga_s$bga_in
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
bga_trusted() {
    case "$1" in
        fifo:?*) [ -p "${1#fifo:}" ] ;;
        *,*)
            # Both ends must be one pipe: a reused number may name an unrelated one.
            [ -p /dev/fd/"${1%%,*}" ] && [ -p /dev/fd/"${1#*,}" ] &&
                [ /dev/fd/"${1%%,*}" -ef /dev/fd/"${1#*,}" ]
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

# UX-1487: under make with no auth the build is serial (make -j1 sets none; 4.4 leaves MAKEFLAGS
# empty with no -j), so a tool that would take every core is pinned to width 1; outside make, untouched.
bga_is_serial() {
    [ -n "${MAKELEVEL:-}" ] || return 1
    for flag in ${MAKEFLAGS:-}; do
        case $flag in
            -j1 | --jobs=1) ;;
            -j | -j[0-9]* | --jobs | --jobs=*) return 1 ;;
        esac
    done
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
    bga_at "${bga_f#@}" 0 || :
    if [ "$bga_k" -lt "$bga_ddk" ] || [ "$bga_size" -gt "$bga_cap" ] || { [ "$bga_bsl" = 1 ] && [ "${bga_gram:-}" = unknown ]; }; then bga_ddk=0 bga_dd=$bga_ddhold; fi
}

# bga_at <file> <depth>: expand @file as libiberty's expandargv does, or fail and leave it a literal word.
bga_at() {
    [ -f "$1" ] && [ -r "$1" ] && [ "$2" -lt 32 ] && [ "$bga_ats" -lt 2000 ] || return 1
    bga_ats=$((bga_ats + 1))
    if [ -z "${bga_spec:-}" ]; then bga_odd=$(printf '\r\v\f') bga_blank=$(printf ' \t') bga_spec="'\"\\$bga_odd"; fi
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

# bga_rsp <file> <depth>: buildargv (binutils 2.44, measured): blanks split; '...' is literal; in "..." a \ escapes
# only $ ` " \ and newline; a bare \ escapes any byte; an escaped newline vanishes; a nested @file expands in place.
bga_rsp() {
    local IFS="$bga_blank" bga_line= bga_rest= bga_pre= bga_q= bga_tok= bga_has=0 bga_bs=0 bga_eol=1 bga_one= w=
    while bga_eol=1; IFS= read -r bga_line || { bga_eol=0; [ -n "$bga_line" ]; }; do
        case $bga_line in *\\*) bga_bsl=1; [ -n "${bga_gram:-}" ] || bga_gold_grammar ;; esac
        # Linear tiers: a quote-free line splits on blanks; one spaced by single spaces is read a field at a time.
        case $bga_has$bga_q:$bga_line in
            0:*["$bga_spec"]*) ;;
            0:*) for w in $bga_line; do bga_tokw "$w" "$2"; done; continue ;;
        esac
        case $bga_line in " "* | *" " | *"  "* | *["$bga_odd${IFS#?}"]*) bga_one=0 ;; *) bga_one=1 ;; esac
        if [ "$bga_one" = 1 ]; then
            bga_one=
            for w in $bga_line; do
                if [ -z "$bga_one" ]; then
                    bga_one=1
                elif [ -n "$bga_q" ] || [ "$bga_bs" = 1 ]; then
                    bga_tok="$bga_tok " bga_bs=0
                elif [ "$bga_has" = 1 ]; then
                    bga_tokw "$bga_tok" "$2"
                    bga_tok= bga_has=0
                fi
                bga_chunk "$w" "$2"
            done
        else
            bga_chunk "$bga_line" "$2"
        fi
        if [ "$bga_bs" = 1 ]; then
            bga_bs=0
            if [ "${bga_gram:-}" = old ] && [ "$bga_eol" = 1 ]; then bga_tok="$bga_tok
"; fi
        elif [ -n "$bga_q" ]; then
            if [ "$bga_eol" = 1 ]; then bga_tok="$bga_tok
"; fi
        elif [ "$bga_has" = 1 ]; then
            bga_tokw "$bga_tok" "$2"
            bga_tok= bga_has=0
        fi
    done <"$1"
    if [ "$bga_has" = 1 ]; then bga_tokw "$bga_tok" "$2"; fi
}

# bga_chunk <text> <depth>: buildargv over `text`, in `bga_rsp`'s state; a run at a time, so a long run is one copy.
bga_chunk() {
    bga_rest=$1
    while [ -n "$bga_rest" ]; do
        case $bga_q in
            \')
                if [ "${bga_gram:-}" = old ]; then bga_pre=${bga_rest%%[\'\\]*}; else bga_pre=${bga_rest%%\'*}; fi
                bga_rest=${bga_rest#"$bga_pre"}
                bga_tok=$bga_tok$bga_pre
                case $bga_rest in
                    \'*) bga_q= bga_rest=${bga_rest#?} ;;
                    \\) bga_bs=1 bga_rest= ;;
                    \\*)
                        bga_rest=${bga_rest#?}
                        bga_tok=$bga_tok${bga_rest%"${bga_rest#?}"} bga_rest=${bga_rest#?} ;;
                esac ;;
            \")
                bga_pre=${bga_rest%%[\"\\]*}
                bga_rest=${bga_rest#"$bga_pre"}
                bga_tok=$bga_tok$bga_pre
                case $bga_rest in
                    \"*) bga_q= bga_rest=${bga_rest#?} ;;
                    \\) bga_bs=1 bga_rest= ;;
                    \\[\$\`\"\\]*)
                        bga_rest=${bga_rest#?}
                        bga_tok=$bga_tok${bga_rest%"${bga_rest#?}"} bga_rest=${bga_rest#?} ;;
                    \\*)
                        bga_rest=${bga_rest#?}
                        if [ "${bga_gram:-}" != old ]; then bga_tok=$bga_tok\\; continue; fi
                        bga_tok=$bga_tok${bga_rest%"${bga_rest#?}"} bga_rest=${bga_rest#?} ;;
                esac ;;
            *)
                bga_pre=${bga_rest%%["$bga_spec$IFS"]*}
                bga_rest=${bga_rest#"$bga_pre"}
                if [ -n "$bga_pre" ]; then bga_tok=$bga_tok$bga_pre bga_has=1; fi
                case $bga_rest in
                    \'* | \"*) bga_q=${bga_rest%"${bga_rest#?}"} bga_has=1 bga_rest=${bga_rest#?} ;;
                    \\) bga_bs=1 bga_has=1 bga_rest= ;;
                    \\*)
                        bga_rest=${bga_rest#?}
                        bga_tok=$bga_tok${bga_rest%"${bga_rest#?}"} bga_has=1 bga_rest=${bga_rest#?} ;;
                    ?*)
                        bga_rest=${bga_rest#?}
                        if [ "$bga_has" = 1 ]; then bga_tokw "$bga_tok" "$2"; fi
                        bga_tok= bga_has=0 ;;
                esac ;;
        esac
    done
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
            *) echo "bga: $bga_tool: DTLTO not used: lld without -flavor gnu: the pin stays" >&2; return 1 ;;
        esac
    fi
    bga_dtlto_scan "$@" || return 1
    bga_h=$(BGA_WRAPPER_FORK="$bga_tool:$$" "$real" $bga_pf --help 2>&1) || :
    case $bga_h in
        *--thinlto-distributor=*) ;;
        *) echo "bga: $bga_tool: DTLTO not used: $real --help names no --thinlto-distributor=: the pin stays" >&2; return 1 ;;
    esac
    [ "$bga_given" = 0 ] || return 0
    bga_v=$(BGA_WRAPPER_FORK="$bga_tool:$$" "$real" $bga_pf --version 2>/dev/null) || :
    bga_v=${bga_v%%"
"*}
    case $bga_v in *"LLD "[0-9]*) bga_v=${bga_v#*"LLD "} bga_v=${bga_v%%[!0-9.]*} ;; *) bga_v= ;; esac
    if [ -z "$bga_v" ]; then
        echo "bga: $bga_tool: DTLTO not used: $real --version names no LLD X.Y.Z: the pin stays" >&2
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
    echo "bga: $bga_tool: DTLTO not used: no clang $bga_v beside $real: the pin stays" >&2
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
            echo "bga: $bga_tool: DTLTO not used: more than 64 @files: the pin stays" >&2
            return 1
        fi
        bga_dir=${bga_cur%/*}
        [ "$bga_dir" != "$bga_cur" ] || bga_dir=.
        while IFS= read -r bga_l || [ -n "$bga_l" ]; do
            bga_dtlto_word "$bga_l" || return 1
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
        *thinlto-distributor*) echo "bga: $bga_tool: DTLTO not used: the link line names a thinlto-distributor of its own: the pin stays" >&2; return 1 ;;
    esac
    bga_t=$bga_s
    while :; do
        case $bga_t in
            *thinlto-remote-compiler*) bga_t=${bga_t#*thinlto-remote-compiler} ;;
            *) return 0 ;;
        esac
        case $bga_t in -arg* | -prepend-arg*) ;; *) bga_given=1 ;; esac
    done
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
    echo "bga: $bga_tool: DTLTO not used: @${bga_t%%[[:space:]]*} cannot be opened: the pin stays" >&2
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
        set -- $bga_wflags "$@"
        bga_wflags=
    fi
    exec "$real" "$@" $bga_wflags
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
        echo "bga: $bga_tool: wrapper re-entered itself" >&2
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
                        echo "bga: $bga_tool: no real tool found on PATH past $bga_self_dir" >&2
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
        echo "bga: $bga_tool: wrapper re-entered itself (nested 16 deep)" >&2
        exit 127
    fi
    export BGA_WRAPPER_DEPTH=$((${BGA_WRAPPER_DEPTH:-0} + 1))

    real=$(bga_find_real) || {
        echo "bga: $bga_tool: no real tool found on PATH past $bga_self_dir" >&2
        exit 127
    }

    if [ "$flag_style" = "flto" ]; then
        bga_run_flto "$real" "$@"
    fi
    if [ "$flag_style" = "isolate" ]; then
        bga_run_isolated "$real" "$@"
    fi

    auth=
    for flag in ${MAKEFLAGS:-}; do
        case "$flag" in
            --) break ;; # make's command-line variables: a value is never an auth (UX-1543)
            --jobserver-auth=*) auth=${flag#--jobserver-auth=} ;;
            --jobserver-fds=*) auth=${flag#--jobserver-fds=} ;;
        esac
    done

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
            case " $MAKEFLAGS " in *" -- "*) export MAKEFLAGS="$MAKEFLAGS --jobserver-auth=$auth" ;; esac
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
        echo "bga: $bga_tool: no token helper (BGA_TOKEN=${BGA_TOKEN:-}): running on the implicit token" >&2
        bga_ledger unavailable || :
        bga_launch exec 1 "$@"
    fi
    # The grant child is this wrapper again: by path when that runs (its shebang's /bin/sh, under bash too), else by this shell.
    set -- "$0" "$@"
    case $1 in */*) [ -f "$1" ] && [ -x "$1" ] ;; *) false ;; esac || {
        bga_sh=$(readlink "/proc/$$/exe" 2>/dev/null) || bga_sh=
        [ -f "$bga_sh" ] && [ -x "$bga_sh" ] || bga_sh=${BASH:-/bin/sh}
        set -- "$bga_sh" "$@"
    }
    exec "$BGA_TOKEN" run --tool "$bga_tool" --cap "${BST_TRACE_WRAPPER_CAP:-}" \
        --budget-ms "${BGA_WRAPPER_ACQUIRE_MS:-50}" -- "$@"
}

# bga_make_scan args...: make's options in one pass (getopt permutes; `--` ends them). Sets bga_mw (the last -j's
# value, `unlimited` for a bare one, empty for none) and the words that drop it: `bga_drops`, `bga_reps` (`-kj8` -> `-k`).
bga_make_scan() {
    bga_mw= bga_drops=' ' bga_reps=' ' bga_eat=0 i=0
    for arg do
        i=$((i + 1))
        [ "$i" != "$bga_eat" ] || continue
        eval "bga_next=\${$((i + 1))-}"
        case $arg in
            --) break ;;
            --jobs=*) bga_mw=${arg#--jobs=} bga_drops="$bga_drops$i "; continue ;;
            --jobs) bga_drops="$bga_drops$i "; bga_make_jval; continue ;;
            --directory | --file | --makefile | --include-dir | --old-file | --assume-old | --new-file | --assume-new | \
                --what-if | --eval | --jobserver-style | --jobserver-auth | --jobserver-fds | --sync-mutex)
                bga_eat=$((i + 1)); continue ;;
            --*) continue ;;
            -?*) ;;
            *) continue ;;
        esac
        bga_rest=${arg#-} bga_kept= bga_j=0
        while [ -n "$bga_rest" ]; do
            bga_c=${bga_rest%%"${bga_rest#?}"} bga_rest=${bga_rest#?}
            case $bga_c in
                j)
                    bga_j=1
                    if [ -n "$bga_rest" ]; then bga_mw=$bga_rest bga_rest=; else bga_make_jval; fi ;;
                [CfIoWE])
                    # A value-taking option: the rest of the word, else the next word, is its value.
                    if [ -z "$bga_rest" ]; then bga_eat=$((i + 1)); fi
                    bga_kept=$bga_kept$bga_c$bga_rest bga_rest= ;;
                [lO]) bga_kept=$bga_kept$bga_c$bga_rest bga_rest= ;;
                *) bga_kept=$bga_kept$bga_c ;;
            esac
        done
        [ "$bga_j" = 1 ] || continue
        if [ -n "$bga_kept" ]; then bga_reps="$bga_reps$i "; eval "bga_rep_$i=-\$bga_kept"; else bga_drops="$bga_drops$i "; fi
    done
    # A decimal width's sign and leading zeros are make's too: `-j+04` is `-j4`, `-j00` is `-j0`.
    case $bga_mw in +[0-9]*) bga_mw=${bga_mw#+} ;; esac
    case $bga_mw in '' | *[!0-9]*) ;; 0?*) bga_mw=$(bga_strip_zeros "$bga_mw") ;; esac
}

# bga_strip_zeros <digits>, in a subshell (it sets IFS): split on `0`, drop one empty field per leading zero, rejoin.
# Linear in dash and bash, where a `${w#0}` per zero, or `${w#"$zeros"}`, is quadratic.
bga_strip_zeros() {
    bga_z=${1%%[!0]*} IFS=0
    set -- ${1}x
    shift "${#bga_z}"
    bga_z="$*"
    bga_z=${bga_z%x}
    printf '%s' "${bga_z:-0}"
}

# A -j with no value attached takes the next word when it is all digits (make's own rule), else is unlimited.
bga_make_jval() {
    case $bga_next in
        '' | *[!0-9]*) bga_mw=unlimited ;;
        *) bga_mw=$bga_next bga_eat=$((i + 1)) bga_drops="$bga_drops$bga_eat " ;;
    esac
}

# bga_make_refs <n>: args 1..n less every -j, as `"${i}"`, for one `eval set --`.
bga_make_refs() {
    j=0
    while [ "$j" -lt "$1" ]; do
        j=$((j + 1))
        case $bga_drops in *" $j "*) continue ;; esac
        case $bga_reps in *" $j "*) printf '"$bga_rep_%d" ' "$j"; continue ;; esac
        printf '"${%d}" ' "$j"
    done
}

# The real make with argv[0] the name it was called by, so `$(MAKE)` in a recipe comes back through this wrapper.
bga_make_exec() {
    if [ -n "${BGA_TOKEN:-}" ] && [ -f "$BGA_TOKEN" ] && [ -x "$BGA_TOKEN" ]; then
        exec "$BGA_TOKEN" as "$bga_tool" -- "$real" "$@"
    fi
    exec "$real" "$@"
}

# UX-1543: `-jN` (N > 1) beside a trusted inherited auth is a ceiling inside the pool, per
# BST_TRACE_JOBSERVER_SUBPOOL: `ceiling`/`adaptive` (the default) relay it, `widen` drops it, `off` leaves it.
# `-j1` stays a pin; a bare `-j` is dropped, so make joins the parent uncapped. No auth: untouched.
bga_run_make() {
    if [ "${BGA_WRAPPER_TOOL:-}" = "$bga_tool:$$" ]; then
        echo "bga: $bga_tool: wrapper re-entered itself" >&2
        exit 127
    fi
    export BGA_WRAPPER_TOOL="$bga_tool:$$"
    # A real make between two wrappers raised MAKELEVEL: only a re-entry with no make between them counts.
    bga_level=${MAKELEVEL:-0} bga_n=1
    case ${BGA_MAKE_DEPTH:-} in "$bga_level":[0-9]*) bga_n=$((${BGA_MAKE_DEPTH#*:} + 1)) ;; esac
    if [ "$bga_n" -gt 16 ]; then
        echo "bga: $bga_tool: wrapper re-entered itself (16 deep with no make between)" >&2
        exit 127
    fi
    export BGA_MAKE_DEPTH="$bga_level:$bga_n"
    real=$(bga_find_real) || {
        echo "bga: $bga_tool: no real tool found on PATH past $bga_self_dir" >&2
        exit 127
    }
    auth=
    for flag in ${MAKEFLAGS:-}; do
        case $flag in
            --) break ;;
            --jobserver-auth=* | --jobserver-fds=*) auth=${flag#*=} ;;
        esac
    done
    bga_mode=${BST_TRACE_JOBSERVER_SUBPOOL:-adaptive}
    case $bga_mode in
        off | ceiling | widen | adaptive) ;;
        *)
            echo "bga: $bga_tool: BST_TRACE_JOBSERVER_SUBPOOL=$bga_mode is none of off|ceiling|widen|adaptive: adaptive" >&2
            bga_mode=adaptive ;;
    esac
    if [ -z "$auth" ] || [ "$bga_mode" = off ] || ! bga_trusted "$auth"; then bga_make_exec "$@"; fi
    bga_make_scan "$@"
    case $bga_mw in
        '' | 1) bga_make_exec "$@" ;;
        unlimited) ;;
        *[!0-9]* | 0) bga_make_exec "$@" ;;
        ???????*)
            echo "bga: $bga_tool: -j$bga_mw is past the relay's 999999: make reads it itself (4.4 wraps it mod 2^32)" >&2
            bga_make_exec "$@" ;;
    esac
    eval "set -- $(bga_make_refs $#)"
    if [ "$bga_mw" = unlimited ] || [ "$bga_mode" = widen ]; then bga_make_exec "$@"; fi
    if [ -z "${BGA_TOKEN:-}" ] || [ ! -f "$BGA_TOKEN" ] || [ ! -x "$BGA_TOKEN" ]; then
        echo "bga: $bga_tool: no token helper (BGA_TOKEN=${BGA_TOKEN:-}): -j$bga_mw runs serial" >&2
        bga_ledger unavailable || :
        exec "$real" -j1 "$@"
    fi
    exec "$BGA_TOKEN" relay "$bga_mw" --mode "$bga_mode" --argv0 "$bga_tool" -- "$real" "$@"
}
