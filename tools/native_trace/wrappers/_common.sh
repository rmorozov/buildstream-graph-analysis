# UX-846: sourced by every wrapper in this directory - "a tool that
# will not read the pipe holds tokens instead". `bga_run_wrapped
# <threads|dashj> "$@"` is the one entry point: find the real tool past
# this directory on PATH, read MAKEFLAGS for a jobserver auth, acquire
# up to $BST_TRACE_WRAPPER_CAP tokens non-blockingly (a 50ms-bounded probe first),
# run the tool with that width plus its own implicit token, and return
# exactly the tokens read - via a trap, so a killed *child* still
# leaves the wrapper (the parent, running the tool as a foreground job
# rather than exec'ing into it) to give them back. A wrapper killed
# itself leaks until UX-852's audit.

# UX-918: parameter expansion, not `dirname`/`basename` - a sandbox
# staged by `examples/stage_cpp_toolchain.sh` has no coreutils, and this
# line runs at source time under `set -eu`, so an absent `dirname` failed
# the build before any wrapper logic ran (bst-examples exit 255).
bga_dir0=${0%/*}
if [ "$bga_dir0" = "$0" ]; then bga_dir0=.; fi
bga_self_dir=$(CDPATH= cd -- "$bga_dir0" && pwd)
bga_tool=${0##*/}
bga_held=0
bga_out=
bga_tokens=
bga_acquired=0
bga_wfd=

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

bga_ledger() {
    [ -n "${BST_TRACE_JOBSERVER_LEDGER:-}" ] || return 0
    bga_t=$(date +%s.%N 2>/dev/null)
    # A date without %N prints `<s>.%N` or `<s>.` (UX-1523's CI run); the row stays JSON whatever date prints.
    case "$bga_t" in *[!0-9.]* | *. | .* | *.*.* | '') bga_t=$(date +%s 2>/dev/null) ;; esac
    case "$bga_t" in *[!0-9.]* | *. | .* | *.*.* | '') bga_t=0 ;; esac
    printf '{"event":"%s","tool":"%s","pid":%s,"tokens":%s,"t":%s,"inv":"%s","pidns":"%s","element":"%s"}\n' \
        "$1" "$bga_tool" "$$" "$bga_held" "$bga_t" \
        "${BST_TRACE_INVOCATION:-}" "$bga_pidns" "${BST_TRACE_ELEMENT:-}" \
        >>"$BST_TRACE_JOBSERVER_LEDGER" 2>/dev/null
}

# UX-1450: one non-reentrant cleanup for exit and signal alike - a signal
# arriving mid-repayment is deferred, then re-raised once the books close.
# UX-1460: the count comes from what `dd` handed back, so a trap that runs before
# `bga_held` is set still returns every token taken - and none when the read never ran.
# UX-1461: the bytes go back as read; `bga_out` ends in the sentinel `x` that kept `$(...)`
# from stripping a trailing newline, and length is counted in bytes, not locale characters.
# UX-1460 review: the `release` row lands before the bytes go back - a refused row keeps them
# for the audit's one refund of the open `acquire`; `bga_acquired=2` is an `acquire` refused, none owed.
# UX-1460 review 2: only when the tracer names an auditor; with none, the wrapper pays them back itself.
bga_release() {
    bga_status=$?
    trap 'bga_pending=INT' INT
    trap 'bga_pending=TERM' TERM
    trap 'bga_pending=HUP' HUP
    bga_tokens=${bga_out%x}
    bga_held=$(LC_ALL=C; printf '%s' "${#bga_tokens}")
    if [ "$bga_acquired" = 0 ] && [ "$bga_held" -gt 0 ]; then
        if bga_ledger acquire; then bga_acquired=1; else bga_acquired=2; fi
    fi
    bga_kept=
    if [ "$bga_acquired" = 1 ] && ! bga_ledger release && [ "$bga_held" -gt 0 ] &&
        [ "${BST_TRACE_JOBSERVER_AUDITED:-}" = 1 ]; then
        bga_kept="the release row was refused; $bga_held token(s) left to the leak audit"
    elif [ "$bga_held" -gt 0 ] && ! printf '%s' "$bga_tokens" >&"${bga_wfd:-9}" 2>/dev/null; then
        bga_kept="$bga_held token(s) could not be written back"
    fi
    bga_out=
    bga_held=0
    if [ -n "$bga_kept" ]; then echo "bga: $bga_tool: $bga_kept" >&2; fi
    if [ -n "$bga_kept" ] && [ -z "${bga_pending:-}" ]; then
        trap - EXIT
        [ "$bga_status" != 0 ] || bga_status=1
        exit "$bga_status"
    fi
    if [ -n "${bga_pending:-}" ]; then
        trap - EXIT "$bga_pending"
        kill -s "$bga_pending" "$$"
    fi
}

bga_on_signal() {
    bga_pending=$1
    bga_release
}

bga_arm() {
    trap 'bga_on_signal INT' INT
    trap 'bga_on_signal TERM' TERM
    trap 'bga_on_signal HUP' HUP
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

bga_hold() {
    # A redirection failure here is fatal to a POSIX `exec` (no command)
    # rather than something `||` can catch - accepted, since a jobserver
    # auth string this wrapper cannot open is already a broken build.
    #
    # `/dev/fd/$r`, not `exec 9<&"$r"`: dash's IO-number lexer only
    # recognises a *single*-digit fd immediately before `<&`/`>&` -
    # `exec 9<&"$r"` with a real two-digit inherited fd (11, common
    # once bwrap and the trace hook have their own open) fails outright
    # with "Bad fd number", silently discarding the whole pool. A path
    # under `/dev/fd/` is an ordinary filename argument to the parser,
    # so the digit-count limit never applies (measured: `exec
    # 15<>/dev/null` fails the same way `dash` here; `exec
    # 9<>/dev/fd/15` does not).
    bga_trusted "$1" || {
        echo "bga: $bga_tool: jobserver unavailable ($1): running on the implicit token" >&2
        bga_ledger unavailable || :
        return 0
    }
    case "$1" in
        fifo:*)
            fifo_path=${1#fifo:}
            exec 9<>"$fifo_path"
            bga_wfd=9
            ;;
        *)
            r=${1%%,*}
            w=${1#*,}
            exec 9<>/dev/fd/"$r"
            if [ "$w" != "$r" ]; then
                exec 8>/dev/fd/"$w"
                bga_wfd=8
            else
                bga_wfd=9
            fi
            ;;
    esac

    cap=${BST_TRACE_WRAPPER_CAP:-}
    case $cap in # UX-1465: only a positive integer of at most 6 numerals is a cap (dd refuses a wider one)
        '' | *[!0-9]* | ???????*) cap= ;;
        *[!0]*) ;;
        *) cap= ;;
    esac
    [ -n "$cap" ] || cap=$(nproc 2>/dev/null || echo 1)
    # One `dd`, one `read(2)` of up to `$cap` bytes: a short read is
    # the tokens there are, and an empty pool is EAGAIN (`|| :` under
    # `set -e`). UX-1386: `if=`, not stdin - uutils dd ignores `iflag`
    # on stdin, and `count=$cap` single-byte reads let it drop the bytes
    # it had read when the last one fails, so tokens left the pool.
    #
    # `BGA_WRAPPER_ACQUIRE_MS` (default 50): the budget is production's
    # own choice, not a test's - a guard asserting an exact token count
    # must not also be a scheduling bet under `make test`'s own xdist
    # contention. `timeout` takes seconds; `ms / 1000` and `ms % 1000`,
    # zero-padded to 3 digits, is exact for any integer millisecond
    # count (no float parsing, no locale-dependent decimal point).
    acquire_ms=${BGA_WRAPPER_ACQUIRE_MS:-50}
    acquire_budget=$(printf '%d.%03d' "$((acquire_ms / 1000))" "$((acquire_ms % 1000))")
    # UX-1460: the traps come first, and the read runs with the three signals ignored
    # (an ignore survives `exec`) - a signal to the group cannot kill `dd` between its
    # read and its write, and one to the wrapper waits for the substitution to finish.
    trap bga_release EXIT
    bga_arm
    # UX-1460 review: the budget kills only a probe that reads nothing (`count=0`); the read
    # itself is never killed, since a kill between its read and its write loses the bytes.
    if command -v timeout >/dev/null 2>&1; then
        bga_out=$(trap '' INT TERM HUP
            if timeout -s KILL "$acquire_budget" dd if=/dev/fd/9 bs="$cap" count=0 iflag=nonblock 2>/dev/null; then
                dd if=/dev/fd/9 bs="$cap" count=1 iflag=nonblock 2>/dev/null || :
            fi
            printf x)
    else
        bga_out=$(trap '' INT TERM HUP; dd if=/dev/fd/9 bs="$cap" count=1 iflag=nonblock 2>/dev/null || :; printf x)
    fi
    bga_tokens=${bga_out%x}
    bga_held=$(LC_ALL=C; printf '%s' "${#bga_tokens}")
    # The acquire row and its flag are one step: a signal in between is replayed after, so
    # no `acquire` row is left without its `release` (the leak audit reads that as a leak).
    bga_sig=
    trap 'bga_sig=INT' INT
    trap 'bga_sig=TERM' TERM
    trap 'bga_sig=HUP' HUP
    if bga_ledger acquire; then bga_acquired=1; else bga_acquired=2; fi
    bga_arm
    if [ -n "$bga_sig" ]; then bga_on_signal "$bga_sig"; fi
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

# bga_launch <exec|fork|client> <width> args...: ninja's own -j is dropped so ours is the only one; `client`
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
    if [ "$bga_drops$bga_reps" != '  ' ] || { [ "$bga_dd" != 0 ] && [ "$bga_style" != dashj ] && [ -n "$bga_wflags" ]; }; then
        bga_argv=$(bga_refs "$#")
        eval "set -- $bga_argv"
        bga_wflags=
    elif [ "$bga_style" = dashj ]; then
        set -- $bga_wflags "$@"
        bga_wflags=
    fi
    case $mode in
        fork) BGA_WRAPPER_FORK="$bga_tool:$$" "$real" "$@" $bga_wflags ;;
        *) exec "$real" "$@" $bga_wflags ;;
    esac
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
    if [ "$bga_client" = 0 ]; then
        bga_hold "$auth"
    fi

    # UX-888: the wrapper owns the tool's width; ninja's own is dropped, a linker's outvoted by ours last.
    if [ "$bga_client" = 1 ]; then
        bga_launch client 0 "$@"
    fi
    bga_launch fork $((bga_held + 1)) "$@"
}
