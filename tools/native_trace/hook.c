/* LD_PRELOAD process-lifecycle hook for UX-11's native-build-system
 * tracer - see docs/backlog/scenarios/UX-0011-native-build-system-profiler-tool.md
 * for the real prototype this was validated against (119 real trace
 * lines from one `cmake`+`make`+`gcc` element build, real evidence of
 * -j4 concurrency).
 *
 * Records one START line (constructor - fires as the dynamic linker
 * loads this library into a freshly exec'd process) and one END line
 * (destructor - fires as that process exits normally) per traced
 * process, with real wall-clock timestamps from CLOCK_MONOTONIC. This
 * is the *same* underlying kernel monotonic clock for every process on
 * the system, including ones inside a bwrap `--unshare-pid` sandbox
 * (bwrap does not unshare CLONE_NEWTIME by default) - so timestamps
 * from different concurrent processes, even in different sandboxes, are
 * directly comparable on one shared timeline without any extra
 * correlation step.
 *
 * Known, deliberate limitation (see UX-11's "Risk 2" - confirmed real,
 * not hypothetical): LD_PRELOAD only affects dynamically-linked
 * executables. A statically-linked process produces no START/END lines
 * and no error - this hook cannot detect its own absence. Callers must
 * not treat a trace's process list as exhaustive; see
 * tools/bst_native_build_tracer.py's own report output for the
 * user-facing disclaimer this drives.
 *
 * The destructor does not fire if a process is killed by a signal
 * (SIGKILL, or terminated before returning from main abnormally) - such
 * processes appear as an unmatched START with no END in the trace, and
 * tools/bst_native_build_tracer.py's aggregation reports them as
 * "still open" rather than fabricating a duration.
 *
 * The trace log path is read from the BST_TRACE_LOG environment
 * variable at load time (not hardcoded) - a hardcoded path was the
 * actual, confirmed root cause of one dead-end during this design's own
 * real prototype (see UX-11's Deep Experiment Findings), so this is a
 * direct fix for a bug already hit once, not speculative hardening.
 * If BST_TRACE_LOG is unset, this hook is silently inert (no file is
 * opened, no crash) - matches the "never break the wrapped build" design
 * requirement: a build must succeed identically whether or not tracing
 * is active.
 *
 * UX-23: each line also carries `element=<name>` - the owning
 * BuildStream element, injected by tools/native_trace/bwrap_shim.py's
 * own `extract_element_name` (parsed from BuildStream's own real
 * `--dir` bwrap option) as the BST_TRACE_ELEMENT env var, one level
 * removed from this hook itself. Falls back to the literal string
 * "unknown" (never an empty field) when unset - this hook is also used
 * standalone without element tagging (UX-11's own original single-
 * element mode), and every trace line must stay parseable either way.
 *
 * UX-45: the END line also carries real, kernel-measured CPU time for
 * the process (getrusage utime/stime, plus cutime/cstime for children it
 * reaped). See append_rusage.
 *
 * UX-46: when BST_TRACE_OPENS is set, this hook additionally interposes
 * open/openat and records the absolute paths a process read, emitting
 * them as OPEN lines at exit. That is what makes "which of this
 * element's declared build dependencies did its sandbox never touch?"
 * answerable - BuildStream stages every dependency into one shared
 * sandbox root, so a command line cannot tell you which element a path
 * came from, but the *set of files opened* can be matched against each
 * artifact's own contents.
 *
 * The interposition is opt-in precisely because it is the invasive part:
 * unlike the lifecycle hooks it runs on a genuinely hot path (a single
 * cmake configure opens thousands of files). It is written to fail
 * silently into "no tracing" rather than to ever break the wrapped
 * build, per this file's own standing requirement.
 *
 * UX-865: a relative path is joined against the opener's own cwd
 * (cached, refreshed by interposing chdir/fchdir) and recorded as if
 * it were absolute, since compute_declared_vs_used matches exact
 * strings against `bst artifact list-contents`. Lexical only - `.`
 * and `..` are collapsed without touching the filesystem, so a path
 * reached under a symlinked alias still will not match.
 */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <errno.h>
#include <limits.h>
#include <stdarg.h>
#include <stdatomic.h>
#include <string.h>
#include <fcntl.h>
#include <inttypes.h>
#include <sched.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/mman.h>
#include <sys/resource.h>
#include <sys/stat.h>
#include <sys/syscall.h>
#include <sys/uio.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

static pid_t g_pid = 0;
static const char *g_trace_log = NULL;
static const char *g_element = NULL;
/* UX-56: which sandbox this process belongs to. Unlike the element
 * name above it does not depend on the project's build-root layout,
 * so a correlation can relabel a whole sandbox's processes at once
 * when the name collapsed. */
static const char *g_invocation = NULL;

/* ---- UX-46: opened-path recording ------------------------------------
 *
 * Design constraints, in priority order:
 *   1. Never break the wrapped build. Every failure path here degrades
 *      to "record nothing" and lets the real call through.
 *   2. Never recurse. Our own trace writes call open(); a guard flag
 *      keeps them out of the record.
 *   3. Bounded memory and bounded work per call. A cmake configure opens
 *      thousands of files, most of them repeatedly.
 *
 * Paths are deduplicated in-process by a fixed open-addressing hash set
 * and stored in a bump arena, then written once in the destructor -
 * a per-open write() would dominate the traced build's own runtime.
 */
/* UX-57: both were raised ~4x and, more importantly, stopped being a
 * ceiling at all (see flush_open_record). The raise is close to free:
 * both live in .bss, so their pages are anonymous zero pages that are
 * only faulted in when actually written - a process that records 30
 * paths pays for 30 paths no matter how large these are declared. A
 * real examples/06 capture averages 32 unique paths and 1.4 KiB of
 * arena per process (max 149 / 7 KiB), so the common case never comes
 * near either number; the point of raising them is to make a flush
 * rare on the processes that do. */
/* Overridable at compile time so the window-flush path can be
 * exercised for real by a test, rather than only on a build large
 * enough to fill a megabyte of paths. */
#ifndef OPEN_SLOTS
#define OPEN_SLOTS 32768          /* power of two; ~50% max load */
#endif
#ifndef OPEN_ARENA_BYTES
#define OPEN_ARENA_BYTES 1048576  /* 1 MiB of path text per process */
#endif
#ifndef PATH_MAX
#define PATH_MAX 4096  /* not guaranteed by POSIX; glibc's <limits.h> value */
#endif
/* Bounds the fixed stack array `normalize_abs_path` walks a path's
 * segments into - deep enough for any real path, and a path deeper
 * than this is refused (record nothing) rather than overflowed. */
#define MAX_PATH_SEGMENTS 512

static int g_record_opens = 0;
static __thread int g_in_hook = 0;
static unsigned long g_open_hashes[OPEN_SLOTS];
static char g_open_arena[OPEN_ARENA_BYTES];
static size_t g_open_arena_used = 0;
static unsigned g_open_unique = 0;
static unsigned g_open_dropped = 0;
static unsigned g_open_part = 0;
/* UX-865: running per-process totals, reported the same way `dropped`
 * is - re-emitted in full in every window rather than reset on flush,
 * since a count of events is not part of the window it happened to
 * land in. */
static unsigned g_open_relative = 0;
static unsigned g_open_dirfd = 0;
/* UX-1787: processes sharing this memory open concurrently, so a count is one atomic add. */
#define COUNT(counter) __atomic_fetch_add(&(counter), 1u, __ATOMIC_RELAXED)

/* UX-865: the opener's cwd, cached per thread and validated against a
 * process-wide generation. Two threads opening relative paths while a
 * third `chdir`s is a real race - a bare `g_cwd`/`g_have_cwd` pair
 * shared by every thread is a data race, torn or not. A `chdir` racing
 * an `open` is inherently racy at the kernel too (there is no instant
 * at which "the cwd" is well-defined across two threads that disagree
 * about it); this scheme only guarantees each thread reads a cwd that
 * was current at *some* instant, never a torn buffer. `chdir`/`fchdir`
 * bump the generation atomically rather than re-reading eagerly, to
 * keep them on the fast path; each thread re-reads `getcwd` lazily,
 * only when its own cached generation is stale. */
static _Atomic unsigned g_cwd_generation = 0;
static __thread char t_cwd[PATH_MAX];
static __thread unsigned t_cwd_generation = 0;
static __thread int t_have_cwd = 0;

typedef int (*open_fn)(const char *, int, ...);
typedef int (*openat_fn)(int, const char *, int, ...);
typedef int (*chdir_fn)(const char *);
typedef int (*fchdir_fn)(int);
static open_fn g_real_open = NULL;
static open_fn g_real_open64 = NULL;
static openat_fn g_real_openat = NULL;
static openat_fn g_real_openat64 = NULL;
static chdir_fn g_real_chdir = NULL;
static fchdir_fn g_real_fchdir = NULL;

static void write_open_record(void);
static void own_window(void);
static int window_unsettled(void);

/* UX-57: flush what has been recorded so far and start a new window.
 * The measured alternative was compression: front-coding the arena
 * against the previous path - the only kind available to a streaming
 * hook - buys **1.41x** on a real path set (2.88x if the paths were
 * sorted, which they cannot be here). That moves the ceiling from
 * ~6,000 paths to ~8,500, which is below OPEN_SLOTS anyway, in
 * exchange for a format change and a decoder. Flushing removes the
 * ceiling entirely for the cost of an occasional write(), which is
 * why compression was measured and then not taken.
 *
 * Paths repeated across windows are re-recorded, which is harmless:
 * the parser unions them per element, so the final read set is exact
 * either way. */
static void flush_open_window(void) {
    write_open_record();
    memset(g_open_hashes, 0, sizeof(g_open_hashes));
    g_open_arena_used = 0;
    g_open_unique = 0;
    g_open_part++;
}

static unsigned long path_hash(const char *s) {
    /* FNV-1a. Never returns 0 - 0 marks an empty slot. */
    unsigned long h = 1469598103934665603UL;
    for (; *s; s++) {
        h ^= (unsigned char)*s;
        h *= 1099511628211UL;
    }
    return h ? h : 1;
}

/* UX-865: bumping the generation is the whole invalidation - no thread
 * re-reads `getcwd` until it next opens a relative path and notices
 * its own cached generation no longer matches. */
static void bump_cwd_generation(void) {
    atomic_fetch_add_explicit(&g_cwd_generation, 1, memory_order_release);
}

static const char *current_cwd(void) {
    unsigned gen = atomic_load_explicit(&g_cwd_generation, memory_order_acquire);
    if (!t_have_cwd || t_cwd_generation != gen) {
        if (getcwd(t_cwd, sizeof(t_cwd)) == NULL) {
            t_have_cwd = 0;
            return NULL;
        }
        t_cwd_generation = gen;
        t_have_cwd = 1;
    }
    return t_cwd;
}

/* UX-865: collapse `.` and `..` segments of an absolute path lexically,
 * writing the result into `out`. No filesystem access - no `stat`, no
 * `readlink` - so a symlinked segment is not resolved; that alias gap
 * stays a caveat (bst_native_build_tracer.py's declared-vs-used note),
 * not a bug here. `in` and `out` may not overlap. Returns 0 (record
 * nothing) rather than overflow on a path deeper than
 * MAX_PATH_SEGMENTS or longer than `outsz`. */
static int normalize_abs_path(const char *in, char *out, size_t outsz) {
    size_t marks[MAX_PATH_SEGMENTS];
    int n = 0;
    size_t pos = 0;
    if (outsz < 2) {
        return 0;
    }
    out[pos++] = '/';
    const char *p = in;
    while (*p == '/') {
        p++;
    }
    while (*p) {
        const char *seg = p;
        while (*p && *p != '/') {
            p++;
        }
        size_t seglen = (size_t)(p - seg);
        while (*p == '/') {
            p++;
        }
        if (seglen == 0 || (seglen == 1 && seg[0] == '.')) {
            continue;
        }
        if (seglen == 2 && seg[0] == '.' && seg[1] == '.') {
            if (n > 0) {
                n--;
                pos = marks[n];
            }
            continue;
        }
        if (n >= MAX_PATH_SEGMENTS) {
            return 0;
        }
        marks[n++] = pos;
        if (pos > 1) {
            if (pos + 1 >= outsz) {
                return 0;
            }
            out[pos++] = '/';
        }
        if (pos + seglen >= outsz) {
            return 0;
        }
        memcpy(out + pos, seg, seglen);
        pos += seglen;
    }
    out[pos] = '\0';
    return 1;
}

static void record_open(const char *path) {
    if (!g_record_opens || path == NULL || path[0] == '\0') {
        return;
    }
    char joined[PATH_MAX];
    char resolved[PATH_MAX];
    if (path[0] != '/') {
        /* UX-865: joined against the opener's own cwd rather than
         * dropped - a compiler handed `-I../staged/include` opens
         * exactly this, and without the join the read is lost. Every
         * way the join itself can fail (no cwd, too long, too deep) is
         * counted in `dropped` too - a read this element made but this
         * analysis could not record is exactly what `dropped` already
         * means for the arena-overflow case, and the declared-vs-used
         * analysis already refuses to trust a truncated read set. */
        const char *cwd = current_cwd();
        if (cwd == NULL) {
            COUNT(g_open_dropped);  /* getcwd failed - cannot join safely */
            return;
        }
        int written = snprintf(joined, sizeof(joined), "%s/%s", cwd, path);
        if (written <= 0 || (size_t)written >= sizeof(joined)) {
            COUNT(g_open_dropped);  /* joined path too long to record */
            return;
        }
        if (!normalize_abs_path(joined, resolved, sizeof(resolved))) {
            COUNT(g_open_dropped);  /* too deep for MAX_PATH_SEGMENTS/outsz */
            return;
        }
        path = resolved;
        COUNT(g_open_relative);
    }
    size_t len = strlen(path);
    if (len + 1 > OPEN_ARENA_BYTES) {
        /* A single path longer than a whole window. Cannot be recorded
         * by any windowing scheme, so it is counted rather than looped
         * on forever. PATH_MAX is 4096; this is unreachable in practice
         * and exists so the retry below is provably terminating. */
        COUNT(g_open_dropped);
        return;
    }
    /* Two attempts at most: the second runs against an empty window, in
     * which the path provably fits and a free slot provably exists. */
    for (int attempt = 0; attempt < 2; attempt++) {
        unsigned long h = path_hash(path);
        size_t slot = (size_t)(h & (OPEN_SLOTS - 1));
        for (size_t probe = 0; probe < OPEN_SLOTS; probe++) {
            size_t i = (slot + probe) & (OPEN_SLOTS - 1);
            if (g_open_hashes[i] == h) {
                return;  /* already recorded in this window */
            }
            if (g_open_hashes[i] == 0) {
                if (g_open_arena_used + len + 1 > OPEN_ARENA_BYTES) {
                    break;  /* arena full - flush and retry */
                }
                g_open_hashes[i] = h;
                memcpy(g_open_arena + g_open_arena_used, path, len);
                g_open_arena_used += len;
                g_open_arena[g_open_arena_used++] = '\n';
                g_open_unique++;
                return;
            }
        }
        /* Arena or table full. UX-57: a real freedesktop-sdk build
         * dropped 149,053 opens against 65,101 recorded here - a 70%
         * loss, and UX-46 refuses to draw any conclusion from a
         * truncated read set, so every heavy element was excluded from
         * declared-vs-used analysis. Write the window out and continue
         * instead of dropping. */
        if (attempt == 0) {
            flush_open_window();
        }
    }
    COUNT(g_open_dropped);  /* unreachable: kept so a future edit cannot silently lose paths */
}

/* UX-865: `openat`'s dirfd is only in play when `path` is relative and
 * `dirfd` is not AT_FDCWD - resolving that would need a directory-fd
 * to path lookup (`/proc/self/fd/N`), out of scope by the task's own
 * word, so it is counted and not joined against the process cwd,
 * which would be wrong. */
static void record_openat(int dirfd, const char *path) {
    if (path != NULL && path[0] != '/' && dirfd != AT_FDCWD) {
        if (!g_record_opens) {
            return;
        }
        COUNT(g_open_dirfd);
        return;
    }
    record_open(path);
}

/* Resolved lazily rather than in the constructor: the constructor may
 * itself run before the loader is ready to serve dlsym on some paths,
 * and a NULL here must mean "pass through", never "crash". */
static void *resolve(const char *name) {
    void *fn = dlsym(RTLD_NEXT, name);
    return fn;
}

int open(const char *path, int flags, ...) {
    mode_t mode = 0;
    if (flags & (O_CREAT | O_TMPFILE)) {
        va_list ap;
        va_start(ap, flags);
        mode = (mode_t)va_arg(ap, int);
        va_end(ap);
    }
    if (g_real_open == NULL) {
        g_real_open = (open_fn)resolve("open");
        if (g_real_open == NULL) {
            errno = ENOSYS;
            return -1;
        }
    }
    if (!g_in_hook) {
        int unsettled = window_unsettled(); /* UX-1788: its syscalls before the guard, which a vfork child shares */
        g_in_hook = 1;
        if (unsettled) {
            own_window();
        }
        record_open(path);
        g_in_hook = 0;
    }
    return g_real_open(path, flags, mode);
}

int open64(const char *path, int flags, ...) {
    mode_t mode = 0;
    if (flags & (O_CREAT | O_TMPFILE)) {
        va_list ap;
        va_start(ap, flags);
        mode = (mode_t)va_arg(ap, int);
        va_end(ap);
    }
    if (g_real_open64 == NULL) {
        g_real_open64 = (open_fn)resolve("open64");
        if (g_real_open64 == NULL) {
            return open(path, flags, mode);
        }
    }
    if (!g_in_hook) {
        int unsettled = window_unsettled(); /* UX-1788: its syscalls before the guard, which a vfork child shares */
        g_in_hook = 1;
        if (unsettled) {
            own_window();
        }
        record_open(path);
        g_in_hook = 0;
    }
    return g_real_open64(path, flags, mode);
}

int openat(int dirfd, const char *path, int flags, ...) {
    mode_t mode = 0;
    if (flags & (O_CREAT | O_TMPFILE)) {
        va_list ap;
        va_start(ap, flags);
        mode = (mode_t)va_arg(ap, int);
        va_end(ap);
    }
    if (g_real_openat == NULL) {
        g_real_openat = (openat_fn)resolve("openat");
        if (g_real_openat == NULL) {
            errno = ENOSYS;
            return -1;
        }
    }
    if (!g_in_hook) {
        int unsettled = window_unsettled(); /* UX-1788: its syscalls before the guard, which a vfork child shares */
        g_in_hook = 1;
        if (unsettled) {
            own_window();
        }
        record_openat(dirfd, path);
        g_in_hook = 0;
    }
    return g_real_openat(dirfd, path, flags, mode);
}

int openat64(int dirfd, const char *path, int flags, ...) {
    mode_t mode = 0;
    if (flags & (O_CREAT | O_TMPFILE)) {
        va_list ap;
        va_start(ap, flags);
        mode = (mode_t)va_arg(ap, int);
        va_end(ap);
    }
    if (g_real_openat64 == NULL) {
        g_real_openat64 = (openat_fn)resolve("openat64");
        if (g_real_openat64 == NULL) {
            return openat(dirfd, path, flags, mode);
        }
    }
    if (!g_in_hook) {
        int unsettled = window_unsettled(); /* UX-1788: its syscalls before the guard, which a vfork child shares */
        g_in_hook = 1;
        if (unsettled) {
            own_window();
        }
        record_openat(dirfd, path);
        g_in_hook = 0;
    }
    return g_real_openat64(dirfd, path, flags, mode);
}

/* UX-865: the cached cwd is only valid until the process moves, so
 * both ways it can move are interposed the same way `open` is - no
 * `g_in_hook` guard needed, since neither calls back into `open`. */
int chdir(const char *path) {
    if (g_real_chdir == NULL) {
        g_real_chdir = (chdir_fn)resolve("chdir");
        if (g_real_chdir == NULL) {
            errno = ENOSYS;
            return -1;
        }
    }
    int rc = g_real_chdir(path);
    if (rc == 0) {
        bump_cwd_generation();
    }
    return rc;
}

int fchdir(int fd) {
    if (g_real_fchdir == NULL) {
        g_real_fchdir = (fchdir_fn)resolve("fchdir");
        if (g_real_fchdir == NULL) {
            errno = ENOSYS;
            return -1;
        }
    }
    int rc = g_real_fchdir(fd);
    if (rc == 0) {
        bump_cwd_generation();
    }
    return rc;
}

static double monotonic_seconds(void) {
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (double)ts.tv_sec + (double)ts.tv_nsec / 1e9;
}

static double timeval_seconds(const struct timeval *tv) {
    return (double)tv->tv_sec + (double)tv->tv_usec / 1e6;
}

/* UX-45: real, kernel-measured CPU time for this process, read in the
 * destructor - the one place in the whole system with access to the
 * kernel's own accounting for a process that is about to exit. No
 * sampling, no estimation, and nothing added to any hot path: this runs
 * exactly once per process, beside an open/dprintf/close that already
 * costs far more.
 *
 * RUSAGE_SELF is this process; RUSAGE_CHILDREN is the summed CPU of
 * children it already reaped, which is what makes the figure meaningful
 * for `make` and `sh` wrappers that do no work themselves.
 *
 * A non-zero getrusage return emits the fields as absent rather than as
 * zero. An unmeasured CPU time and a genuinely-zero one are different
 * claims, and conflating them is exactly the failure mode UX-36 was
 * written about.
 */
/* Format the rusage fields into `buf`, returning how many bytes were
 * written (0 if getrusage failed, which emits the fields as absent
 * rather than as zero - an unmeasured CPU time and a genuinely-zero one
 * are different claims, and conflating them is exactly the failure mode
 * UX-36 was written about). */
static int format_rusage(char *buf, size_t size) {
    struct rusage self, children;
    if (getrusage(RUSAGE_SELF, &self) != 0) {
        return 0;
    }
    if (getrusage(RUSAGE_CHILDREN, &children) != 0) {
        int n = snprintf(buf, size, " utime=%.6f stime=%.6f maxrss_kb=%ld",
                         timeval_seconds(&self.ru_utime),
                         timeval_seconds(&self.ru_stime),
                         (long)self.ru_maxrss);
        return (n < 0 || (size_t)n >= size) ? 0 : n;
    }
    /* UX-63: ru_maxrss from the same struct already being read. Two
     * traps the consumer has to respect and this function cannot:
     * it is *kilobytes* on Linux (bytes on macOS), and it is a per-
     * process *peak*, not a sample - so summing it across processes
     * overstates any concurrent total, which is the mistake that would
     * make it look like a memory measurement it is not. Emitted in KiB
     * verbatim; the reader converts and refuses to sum. */
    /* UX-379: six more fields out of the struct that is already
     * populated. `UX-63` took `ru_maxrss` on exactly this argument and
     * the rest were left; they are the only measurement bga has of the
     * two axes it otherwise only models - what a process actually read
     * and wrote, and whether it was waiting or being preempted.
     *
     * Self only, unlike `cutime`/`cstime`. Children's CPU is published
     * because a `make` or `sh` wrapper does no work itself and its
     * subtree cost is the interesting figure; these counts are
     * different, because every child is traced too and reports its own,
     * so folding a parent's `RUSAGE_CHILDREN` copy in would count each
     * block and each fault twice.
     *
     * `inblock`/`oublock` are the kernel's 512-byte block-layer counts,
     * emitted verbatim - they are what actually reached the device, so
     * a read served from page cache is genuinely zero and that is the
     * fact worth keeping. The reader converts. */
    int n = snprintf(buf, size,
                     " utime=%.6f stime=%.6f cutime=%.6f cstime=%.6f"
                     " maxrss_kb=%ld cmaxrss_kb=%ld"
                     " inblock=%ld oublock=%ld majflt=%ld minflt=%ld"
                     " nvcsw=%ld nivcsw=%ld",
                     timeval_seconds(&self.ru_utime),
                     timeval_seconds(&self.ru_stime),
                     timeval_seconds(&children.ru_utime),
                     timeval_seconds(&children.ru_stime),
                     (long)self.ru_maxrss, (long)children.ru_maxrss,
                     (long)self.ru_inblock, (long)self.ru_oublock,
                     (long)self.ru_majflt, (long)self.ru_minflt,
                     (long)self.ru_nvcsw, (long)self.ru_nivcsw);
    return (n < 0 || (size_t)n >= size) ? 0 : n;
}

/* UX-1542: the last `--jobserver-auth=`/`--jobserver-fds=` word of MAKEFLAGS before any `--` and, when it
 * resolves to a FIFO (the `fifo:` path, or both fds one pipe), `@<dev>:<inode>`: a `-j` make's new pool differs
 * from its sandbox's in one or the other. Empty when MAKEFLAGS names no auth. Read at START only. */
static char g_jsauth[600];

/* One fd of an `R,W` pair, digits only and at most INT_MAX, as token.c's parse_pair reads it (UX-1516), or -1. */
static long fd_number(const char *s, const char *end) {
    long v = 0;
    if (s == end) {
        return -1;
    }
    for (; s < end; s++) {
        if (*s < '0' || *s > '9' || v > (INT_MAX - (*s - '0')) / 10) {
            return -1;
        }
        v = v * 10 + (*s - '0');
    }
    return v;
}

static void read_jobserver_auth(void) {
    g_jsauth[0] = '\0';
    const char *flags = getenv("MAKEFLAGS");
    if (flags == NULL) {
        return;
    }
    static const char *const keys[] = {"--jobserver-auth=", "--jobserver-fds="};
    const char *word = NULL;
    size_t len = 0;
    for (const char *p = flags; *p != '\0';) {
        while (*p == ' ' || *p == '\t' || *p == '\n') {
            p++;
        }
        const char *start = p;
        while (*p != '\0' && *p != ' ' && *p != '\t' && *p != '\n') {
            p++;
        }
        if (p - start == 2 && start[0] == '-' && start[1] == '-') {
            break; /* UX-1516: make's command-line variables follow, as token.c's last_auth reads them */
        }
        for (size_t k = 0; k < sizeof(keys) / sizeof(keys[0]); k++) {
            size_t klen = strlen(keys[k]);
            if ((size_t)(p - start) >= klen && strncmp(start, keys[k], klen) == 0) {
                word = start + klen;
                len = (size_t)(p - word);
            }
        }
    }
    if (word == NULL || len == 0 || len >= 512) {
        return;
    }
    char value[512];
    memcpy(value, word, len);
    value[len] = '\0';
    struct stat st;
    int have_ino = 0;
    if (strncmp(value, "fifo:", 5) == 0) {
        have_ino = stat(value + 5, &st) == 0 && S_ISFIFO(st.st_mode);
    } else {
        const char *comma = strchr(value, ',');
        long rfd = comma != NULL ? fd_number(value, comma) : -1;
        long wfd = comma != NULL ? fd_number(comma + 1, value + len) : -1;
        struct stat wst;
        /* Both ends one pipe: make closes them for a plain recipe, and a reused number may name another. */
        have_ino = rfd >= 0 && wfd >= 0 && fstat((int)rfd, &st) == 0 &&
                   fstat((int)wfd, &wst) == 0 && S_ISFIFO(st.st_mode) && st.st_dev == wst.st_dev &&
                   st.st_ino == wst.st_ino;
    }
    if (have_ino) {
        snprintf(g_jsauth, sizeof(g_jsauth), " jsauth=%s@%" PRIu64 ":%" PRIu64, value, (uint64_t)st.st_dev,
                 (uint64_t)st.st_ino);
    } else {
        snprintf(g_jsauth, sizeof(g_jsauth), " jsauth=%s", value);
    }
}

/* UX-1554: `cmd=`'s argv, words joined by one space, a byte that is whitespace, a control or `\` written
 * `\xHH`: a reader splits on ' ' and a word keeps its spaces. Streamed from /proc/self/cmdline into `out`
 * (`cap` bytes, never an escape split): 0 whole, 1 cut, 2 unread. */
#define ARGV_WHOLE 0
#define ARGV_CUT 1
#define ARGV_UNREAD 2
static int frame_argv(char *out, size_t cap, size_t *len) {
    static const char hex[] = "0123456789abcdef";
    char chunk[256];
    size_t at = 0;
    int sep = 0, state = ARGV_WHOLE;
    *len = 0;
    int cfd = open("/proc/self/cmdline", O_RDONLY);
    if (cfd < 0) {
        return ARGV_UNREAD;
    }
    for (;;) {
        ssize_t got = read(cfd, chunk, sizeof(chunk));
        if (got <= 0) {
            state = got < 0 ? ARGV_CUT : state;
            break;
        }
        for (ssize_t i = 0; i < got && state == ARGV_WHOLE; i++) {
            unsigned char c = (unsigned char)chunk[i];
            if (c == '\0') {
                if (sep) { /* an empty word: the separator before it */
                    if (at + 1 > cap) {
                        state = ARGV_CUT;
                        break;
                    }
                    out[at++] = ' ';
                }
                sep = 1; /* written before the next word, so the last terminator is none */
                continue;
            }
            int escaped = c <= ' ' || c == 0x7f || c == '\\';
            if (at + (size_t)sep + (escaped ? 4 : 1) > cap) {
                state = ARGV_CUT;
                break;
            }
            if (sep) {
                out[at++] = ' ';
                sep = 0;
            }
            if (escaped) {
                out[at++] = '\\';
                out[at++] = 'x';
                out[at++] = hex[c >> 4];
                out[at++] = hex[c & 15];
            } else {
                out[at++] = (char)c;
            }
        }
        if (state != ARGV_WHOLE) {
            break;
        }
    }
    close(cfd);
    *len = at;
    return state;
}

static void write_trace_line(const char *event, double ts, int with_rusage) {
    if (g_trace_log == NULL) {
        return;
    }
    /* UX-46: this function opens the trace log and /proc/self/cmdline
     * through our own interposed open(). Without the guard the hook
     * records its own bookkeeping as though the traced process had read
     * those files, which would then be matched against artifact
     * contents like any other read. */
    int outer = g_in_hook;
    g_in_hook = 1;
    int fd = open(g_trace_log, O_WRONLY | O_APPEND | O_CREAT, 0644);
    if (fd < 0) {
        g_in_hook = outer;
        return;
    }
    /* UX-379: 160 fitted the six fields `UX-45`/`UX-63` wrote with
     * little to spare; twelve need more. Oversized on purpose -
     * `format_rusage` returns 0 when the line does not fit, which
     * drops *every* field rather than the ones that overflowed. */
    char rusage[384];
    rusage[0] = '\0';
    if (with_rusage) {
        format_rusage(rusage, sizeof(rusage));
    }

    /* The whole line is composed into one buffer and written with a
     * single write(). This is load-bearing, not tidiness: the log is
     * opened O_APPEND and written concurrently by every traced process
     * in the build, and O_APPEND only guarantees atomicity per write().
     * An earlier version of this function emitted the line as three
     * dprintf calls, and a real 820-process capture came back with
     * three corrupted lines where two processes had interleaved
     * mid-record - producing nonsense element names like
     * `element=lib-c.bstSTART`. One record, one write.
     *
     * The rusage fields sit before `cmd=` because `cmd=` is last: it is
     * the only free-form field, so the parser reads it as "everything
     * after cmd=". `argv=` says it is framed (`frame_argv`) and whole
     * or cut. Anything appended after `cmd=` would be unparseable. */
    char line[8192];
    int head = snprintf(line, sizeof(line), "%s pid=%d ppid=%d ts=%.9f element=%s inv=%s%s%s argv=whole cmd=",
                        event, (int)g_pid, (int)getppid(), ts, g_element ? g_element : "unknown",
                        g_invocation ? g_invocation : "none", rusage, with_rusage ? "" : g_jsauth);
    size_t len = 0;
    if (head > 0 && (size_t)head < sizeof(line) - 1) { /* `frame_argv` cuts to the room left, even none */
        size_t framed;
        int state = frame_argv(line + head, sizeof(line) - 1 - (size_t)head, &framed);
        char *mark = line + head - strlen("whole cmd=");
        if (state == ARGV_CUT) { /* `cut` is two bytes shorter than `whole` */
            memcpy(mark, "cut cmd=", 8);
            memmove(mark + 8, line + head, framed);
            len = (size_t)head - 2 + framed;
        } else if (state == ARGV_UNREAD) {
            memcpy(mark, "unread cmd=", 11);
            len = (size_t)(mark - line) + 11;
        } else {
            len = (size_t)head + framed;
        }
        line[len++] = '\n';
    } else if (head > 0) {
        /* UX-1564: a head past the line cuts the element's name, then the invocation's (rusage and jsauth always
         * fit); no argv byte kept is a cut argv, never `whole`. */
        static const char inv_key[] = " inv=", cut[] = " argv=cut cmd=\n";
        const char *element = g_element ? g_element : "unknown";
        const char *inv = g_invocation ? g_invocation : "none";
        const char *words = with_rusage ? rusage : g_jsauth;
        size_t words_len = strlen(words);
        int fixed = snprintf(line, sizeof(line), "%s pid=%d ppid=%d ts=%.9f element=", event, (int)g_pid,
                             (int)getppid(), ts);
        size_t need = (size_t)fixed + (sizeof(inv_key) - 1) + words_len + (sizeof(cut) - 1);
        if (fixed > 0 && need < sizeof(line)) {
            size_t room = sizeof(line) - 1 - need;
            size_t inv_kept = strnlen(inv, room);
            size_t kept = strnlen(element, room - inv_kept);
            len = (size_t)fixed;
            memcpy(line + len, element, kept);
            len += kept;
            memcpy(line + len, inv_key, sizeof(inv_key) - 1);
            len += sizeof(inv_key) - 1;
            memcpy(line + len, inv, inv_kept);
            len += inv_kept;
            memcpy(line + len, words, words_len);
            len += words_len;
            memcpy(line + len, cut, sizeof(cut) - 1);
            len += sizeof(cut) - 1;
        }
    }
    if (len > 0) {
        ssize_t written = write(fd, line, len);
        (void)written;
    }
    close(fd);
    g_in_hook = outer;
}

/* UX-1241: a path another process of this sandbox already wrote is not
 * written again - the parser unions an element's paths. Any failure or a
 * crowded table writes the path: a repeat is harmless, a lost one is not. */
#ifndef SEEN_SLOTS
#define SEEN_SLOTS 32768  /* power of two; 256 KiB, left with the capture's scratch */
#endif
#define SEEN_MAX_PROBE 64
static _Atomic unsigned long *g_seen = NULL;
static int g_seen_tried = 0;

static void map_seen_table(void) {
    g_seen_tried = 1;
    const char *path = getenv("BST_TRACE_OPENS_SEEN");
    if (path == NULL || path[0] == '\0') {
        return;
    }
    int outer = g_in_hook;
    g_in_hook = 1;
    int fd = open(path, O_RDWR | O_CREAT | O_CLOEXEC, 0600);
    g_in_hook = outer;
    if (fd < 0) {
        return;
    }
    size_t bytes = (size_t)SEEN_SLOTS * sizeof(unsigned long);
    struct stat st;
    /* Every process extends to the same size, so racing ftruncates agree. */
    if (fstat(fd, &st) != 0 || ((size_t)st.st_size < bytes && ftruncate(fd, (off_t)bytes) != 0)) {
        close(fd);
        return;
    }
    void *table = mmap(NULL, bytes, PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0);
    close(fd);
    if (table != MAP_FAILED) {
        g_seen = (_Atomic unsigned long *)table;
    }
}

/* 1 when this process is the sandbox's first to write `h`, or when the
 * table cannot say. */
static int seen_first(unsigned long h) {
    size_t slot = (size_t)(h & (SEEN_SLOTS - 1));
    for (size_t probe = 0; probe < SEEN_MAX_PROBE; probe++) {
        _Atomic unsigned long *cell = &g_seen[(slot + probe) & (SEEN_SLOTS - 1)];
        unsigned long current = atomic_load_explicit(cell, memory_order_acquire);
        if (current == 0) {
            unsigned long expected = 0;
            if (atomic_compare_exchange_strong_explicit(cell, &expected, h, memory_order_acq_rel,
                                                        memory_order_acquire)) {
                return 1;
            }
            current = expected;
        }
        if (current == h) {
            return 0;
        }
    }
    return 1;
}

/* Compacts the arena to the paths no other process of this sandbox has
 * written yet, and returns how many remain. */
static unsigned keep_first_in_sandbox(void) {
    if (!g_seen_tried) {
        map_seen_table();
    }
    if (g_seen == NULL) {
        return g_open_unique;
    }
    size_t read = 0, kept_bytes = 0;
    unsigned kept = 0;
    while (read < g_open_arena_used) {
        char *start = g_open_arena + read;
        char *end = memchr(start, '\n', g_open_arena_used - read);
        size_t len = end ? (size_t)(end - start) + 1 : g_open_arena_used - read;
        if (end) {
            *end = '\0';
        }
        int first = seen_first(path_hash(start));
        if (end) {
            *end = '\n';
        }
        if (first) {
            memmove(g_open_arena + kept_bytes, start, len);
            kept_bytes += len;
            kept++;
        }
        read += len;
    }
    g_open_arena_used = kept_bytes;
    return kept;
}

/* UX-46: one OPEN record per process, listing the unique absolute paths
 * it opened. Written in the destructor as a single write() for the same
 * atomicity reason as write_trace_line, and only when something was
 * recorded - a process that opened nothing emits no record rather than
 * an empty one that would read as "opened nothing" when it may simply
 * have been killed. */
/* UX-1550: this image's identity, new at each exec, a fork child's its parent's; never AT_RANDOM (the canary). */
static uint64_t g_img = 0;
/* UX-1613: the pid the window is recorded for; a fork child takes its own at its first record. */
static pid_t g_open_pid = 0;
#ifndef MADV_WIPEONFORK
#define MADV_WIPEONFORK 18
#endif
/* One private page a fork child reads as zeros (Linux 4.14); NULL without it, and a pid comparison stands in. */
static volatile int *g_mark = NULL;
enum { MARK_PROCESS, MARK_WINDOW };
static uint64_t fresh_img(void);
/* The counters as the last record said them: a count-only open (a dirfd, a dropped path) is a record's news too. */
static unsigned g_open_said[3];

static int opens_pending(void) {
    return g_open_unique != 0 || g_open_said[0] != g_open_dropped || g_open_said[1] != g_open_relative ||
           g_open_said[2] != g_open_dirfd;
}

static void write_open_record(void) {
    if (!g_record_opens || g_trace_log == NULL || !opens_pending()) {
        return;
    }
    /* Held to the end: a signal handler's open meanwhile must not take a new identity under this record. */
    int outer = g_in_hook;
    g_in_hook = 1;
    int fd = open(g_trace_log, O_WRONLY | O_APPEND | O_CREAT, 0644);
    if (fd < 0) {
        g_in_hook = outer;
        return;
    }
    /* After the open, so a failed open marks nothing seen; the header goes
     * out even when nothing is left, carrying the process and its counts. */
    g_open_unique = keep_first_in_sandbox();
    /* One reading of the counters, said and recorded alike: another thread's open after it stays pending. */
    unsigned dropped = g_open_dropped, relative = g_open_relative, dirfd = g_open_dirfd;
    char header[280]; /* 256 before `img=` */
    /* UX-57: `part` distinguishes several windows written by one process
     * (see flush_open_window) from several processes. Appended rather
     * than inserted so a reader of older logs, where it is absent, keeps
     * working. UX-865: `relative`/`dirfd` appended the same way, for the
     * same reason. */
    int n = snprintf(header, sizeof(header),
                     "OPENS pid=%d element=%s inv=%s unique=%u dropped=%u"
                     " part=%u relative=%u dirfd=%u img=%016" PRIx64 "\n",
                     (int)g_open_pid, g_element ? g_element : "unknown",
                     g_invocation ? g_invocation : "none",
                     g_open_unique, dropped, g_open_part, relative, dirfd, g_img);
    if (n > 0 && (size_t)n < sizeof(header)) {
        g_open_said[0] = dropped;
        g_open_said[1] = relative;
        g_open_said[2] = dirfd;
        /* The arena is already newline-separated, so the paths go out
         * as one contiguous block. Each is prefixed by nothing: the
         * parser reads `unique` lines following the header. One writev,
         * so another process's append cannot land between the two. */
        struct iovec parts[2] = {{header, (size_t)n}, {g_open_arena, g_open_arena_used}};
        ssize_t w = writev(fd, parts, 2);
        (void)w;
    }
    close(fd);
    g_in_hook = outer;
}

/* UX-1613: a fork child's first record writes the window it copied under the identity it copied, then takes its
 * own; a window is always written under the identity it was recorded under. A forked page reads 0 (WIPEONFORK). */
enum { WINDOW_COPIED, WINDOW_OWNED, WINDOW_TAKING, WINDOW_LEFT }; /* g_mark[MARK_WINDOW]; a fork's copy reads 0 */
/* A take holds the word as the negated tid of its taker, so a waiter can ask whether that taker can still finish. */

#ifndef KCMP_VM
#define KCMP_VM 1
#endif
/* kcmp(KCMP_VM): 0 the same memory, 1 another, -1 unknown (no kcmp, a seccomp EPERM, or a pid this namespace hides). */
static int same_memory(pid_t a, pid_t b) {
#if defined(SYS_kcmp) && !defined(HOOK_NO_KCMP) /* a test builds the kcmp-less host's fallback */
    long same = syscall(SYS_kcmp, a, b, KCMP_VM, 0UL, 0UL);
    return same < 0 ? -1 : same != 0;
#else
    (void)a, (void)b;
    return -1;
#endif
}

/* UX-1788: one process of a memory takes its window, and a process that shares its parent's memory (the vfork child
 * of a fork child that has not opened yet) takes it under its parent's identity, unable to tell under its own. An
 * owner that execs or exits hands it to whoever still runs here. In the page's build the owner and its sharing
 * children read one word per open, so none makes a syscall inside the hook. */
static int g_taking = 0;     /* without the page: the tid of a take in progress */
static pid_t g_settled = 0;  /* without the page: the last process found sharing the owner's memory, or unable to tell */
static int g_left = 0;       /* without the page: the owner exec'd or exited */

static int *window_word(void) {
    return g_mark != NULL ? (int *)&g_mark[MARK_WINDOW] : &g_taking;
}

static int state_of(int word) {
    return g_mark != NULL ? (word < 0 ? WINDOW_TAKING : word) : (word != 0 ? WINDOW_TAKING : WINDOW_OWNED);
}

/* Whether a process has exited: a zombie answers kill, and its creator may be the one waiting on its take. */
static int has_exited(pid_t pid) {
    char path[48], stat[256];
    snprintf(path, sizeof(path), "/proc/%d/stat", (int)pid);
    long fd = syscall(SYS_openat, AT_FDCWD, path, O_RDONLY | O_CLOEXEC);
    if (fd < 0) {
        return 0; /* no /proc (a chroot) proves nothing: kill's ESRCH tells a process that is gone */
    }
    long n = syscall(SYS_read, (int)fd, stat, sizeof(stat) - 1);
    syscall(SYS_close, (int)fd);
    stat[n > 0 ? n : 0] = '\0';
    const char *end = strrchr(stat, ')');
    return end != NULL && (end[2] == 'Z' || end[2] == 'X');
}

static pid_t taker_of(int word) {
    return g_mark != NULL ? -word : word;
}

/* Whether the thread holding the word can still finish its take: alive, not a zombie, in my memory. A fork's copy
 * of a held word (pid-only) names a taker in another memory; without kcmp only the page's build can tell it, since
 * its fork child never reads a take. */

static int taker_runs_here(int word) {
    pid_t taker = taker_of(word), self = (pid_t)syscall(SYS_getpid);
    if ((kill(taker, 0) != 0 && errno == ESRCH) || has_exited(taker)) {
        return 0;
    }
    int same = same_memory(self, taker);
    return same == 0 || (same < 0 && g_mark != NULL);
}

/* A take in progress empties the window: record once it is new. A taker that cannot finish is released; one that
 * may (unknown, stopped, jumped out of its take) is waited for a second, then given up on: the opens beside it
 * record as main's fold does, a count at risk, never the build blocked. */
#define TAKE_CHECK 0.1    /* seconds between asking whether the taker can still finish */
#define TAKE_PATIENCE 1.0 /* seconds a take is waited for, once per held word */
static int g_abandoned = 0; /* the held word a waiter gave up on */

/* The window's state once no take is in progress, read once; WINDOW_TAKING only for a take given up on. */
static int settle_window(void) {
    int saved = errno;
    double since = 0, asked = 0;
    for (;;) {
        int word = __atomic_load_n(window_word(), __ATOMIC_ACQUIRE);
        if (state_of(word) != WINDOW_TAKING || word == __atomic_load_n(&g_abandoned, __ATOMIC_ACQUIRE)) {
            errno = saved;
            return state_of(word);
        }
        double now = monotonic_seconds();
        since = since != 0 ? since : now;
        asked = asked != 0 ? asked : now;
        if (now - asked >= TAKE_CHECK) {
            asked = now;
            if (!taker_runs_here(word)) {
                __atomic_compare_exchange_n(window_word(), &word, g_mark != NULL ? WINDOW_COPIED : 0, 0,
                                            __ATOMIC_ACQ_REL, __ATOMIC_ACQUIRE);
                continue;
            }
        }
        if (now - since >= TAKE_PATIENCE) {
            __atomic_store_n(&g_abandoned, word, __ATOMIC_RELEASE);
            continue;
        }
        if (now - since < TAKE_CHECK) {
            sched_yield();
        } else {
            struct timespec nap = {0, 1000000}; /* a stopped taker is waited for without a spin */
            nanosleep(&nap, NULL);
        }
    }
}

/* Whether this process may have to take the window, asked before the guard: one word in the page's build. */
static int window_unsettled(void) {
    if (!g_record_opens) {
        return 0;
    }
    int seen = settle_window();
    if (g_mark != NULL || seen == WINDOW_TAKING) {
        return seen == WINDOW_COPIED || seen == WINDOW_LEFT;
    }
    int saved = errno;
    pid_t self = (pid_t)syscall(SYS_getpid);
    errno = saved;
    pid_t owner = __atomic_load_n(&g_open_pid, __ATOMIC_ACQUIRE);
    return __atomic_load_n(&g_left, __ATOMIC_ACQUIRE) || (self != owner && self != g_settled);
}

/* The identity a taker of a copied window records under: a fork child of a fork child is likelier than a vfork one. */
static pid_t taker_identity(void) {
    pid_t self = (pid_t)syscall(SYS_getpid), parent = (pid_t)syscall(SYS_getppid);
    return same_memory(self, parent) == 0 ? parent : self;
}

static int claim_window(pid_t *who) {
    if (g_mark != NULL) {
        for (;;) {
            int seen = settle_window(); /* a copied or left word is its state */
            if (seen != WINDOW_COPIED && seen != WINDOW_LEFT) {
                return 0;
            }
            *who = seen == WINDOW_LEFT ? (pid_t)syscall(SYS_getpid) : taker_identity();
            if (__atomic_compare_exchange_n(&g_mark[MARK_WINDOW], &seen, -(int)syscall(SYS_gettid), 0, __ATOMIC_ACQ_REL,
                                            __ATOMIC_ACQUIRE)) {
                return 1;
            }
        }
    }
    int idle = 0;
    pid_t self = (pid_t)syscall(SYS_getpid);
    int tid = (int)syscall(SYS_gettid);
    if (!__atomic_compare_exchange_n(&g_taking, &idle, tid, 0, __ATOMIC_ACQ_REL, __ATOMIC_ACQUIRE)) {
        settle_window();
        return 0;
    }
    pid_t owner = g_open_pid;
    if (!g_left && (self == owner || self == g_settled || same_memory(self, owner) != 1)) {
        g_settled = self == owner ? g_settled : self;
        __atomic_store_n(&g_taking, 0, __ATOMIC_RELEASE);
        return 0;
    }
    *who = g_left ? self : taker_identity();
    return 1;
}

static void own_window(void) {
    int saved = errno; /* a failed write of the copy must not show through the program's open */
    pid_t who = 0;
    if (claim_window(&who)) {
        flush_open_window();
        g_open_part = 0;
        g_open_dropped = g_open_relative = g_open_dirfd = 0;
        g_open_said[0] = g_open_said[1] = g_open_said[2] = 0;
        g_img = fresh_img();
        __atomic_store_n(&g_open_pid, who, __ATOMIC_RELEASE);
        __atomic_store_n(&g_abandoned, 0, __ATOMIC_RELEASE);
        if (g_mark != NULL) {
            __atomic_store_n(&g_mark[MARK_WINDOW], WINDOW_OWNED, __ATOMIC_RELEASE);
        } else {
            g_left = 0;
            __atomic_store_n(&g_taking, 0, __ATOMIC_RELEASE);
        }
    }
    errno = saved;
}

/* 1 in the process the constructor ran in, or in the window's owner: neither a fork child nor a vfork child. */
static int is_mine(int which, pid_t pid) {
    return (g_mark == NULL || g_mark[which] != 0) && syscall(SYS_getpid) == pid;
}

/* UX-1550: an exec replaces the image before the destructor runs, so the opens so far are written first and the
 * window emptied (a failed exec writes none twice). Only the owner writes; leaving, it hands the window to whoever
 * still runs in this memory (UX-1788). */
static void leave_window(void) {
    if (!g_record_opens) { /* an inert preload asks the kernel nothing a program's seccomp filter may refuse */
        return;
    }
    int state = settle_window(), saved = errno; /* a take in flight publishes its owner first */
    pid_t owner = __atomic_load_n(&g_open_pid, __ATOMIC_ACQUIRE);
    if (is_mine(MARK_WINDOW, owner)) {
        if (opens_pending()) {
            flush_open_window();
        }
        if (g_mark != NULL) {
            __atomic_store_n(&g_mark[MARK_WINDOW], WINDOW_LEFT, __ATOMIC_RELEASE);
        } else {
            __atomic_store_n(&g_left, 1, __ATOMIC_RELEASE);
        }
    } else if (state == WINDOW_OWNED && opens_pending() &&
               ((kill(owner, 0) != 0 && errno == ESRCH) || has_exited(owner))) {
        flush_open_window(); /* an owner gone past the wrappers (a clone callback's return): under its identity */
    }
    errno = saved;
}

static void write_opens_before_exec(void) {
    leave_window();
}

/* A vfork child that leaves without exec hands its window back too; a raw exit_group, since dlsym takes locks the
 * parent's other threads may hold. */
void _exit(int status) {
    leave_window();
    for (;;) {
        syscall(SYS_exit_group, status);
    }
}

void _Exit(int status) { /* UX-1740: its own symbol, which `_exit`'s wrapper does not catch */
    _exit(status);
}

typedef int (*execve_fn)(const char *, char *const[], char *const[]);
typedef int (*execv_fn)(const char *, char *const[]);
typedef int (*fexecve_fn)(int, char *const[], char *const[]);
typedef int (*execveat_fn)(int, const char *, char *const[], char *const[], int);
static execve_fn g_real_execve = NULL;
static execv_fn g_real_execv = NULL;
static execv_fn g_real_execvp = NULL;
static execve_fn g_real_execvpe = NULL;
static fexecve_fn g_real_fexecve = NULL;
static execveat_fn g_real_execveat = NULL;

/* glibc's own exec family calls its internal __execve, never the PLT: each public one is wrapped. */
#define RESOLVE_OR_FAIL(slot, type, name)                \
    do {                                                 \
        if ((slot) == NULL) {                            \
            (slot) = (type)resolve(name);                \
            if ((slot) == NULL) {                        \
                errno = ENOSYS;                          \
                return -1;                               \
            }                                            \
        }                                                \
    } while (0)

int execve(const char *path, char *const argv[], char *const envp[]) {
    RESOLVE_OR_FAIL(g_real_execve, execve_fn, "execve");
    write_opens_before_exec();
    return g_real_execve(path, argv, envp);
}

int execv(const char *path, char *const argv[]) {
    RESOLVE_OR_FAIL(g_real_execv, execv_fn, "execv");
    write_opens_before_exec();
    return g_real_execv(path, argv);
}

int execvp(const char *file, char *const argv[]) {
    RESOLVE_OR_FAIL(g_real_execvp, execv_fn, "execvp");
    write_opens_before_exec();
    return g_real_execvp(file, argv);
}

int execvpe(const char *file, char *const argv[], char *const envp[]) {
    RESOLVE_OR_FAIL(g_real_execvpe, execve_fn, "execvpe");
    write_opens_before_exec();
    return g_real_execvpe(file, argv, envp);
}

int fexecve(int fd, char *const argv[], char *const envp[]) {
    RESOLVE_OR_FAIL(g_real_fexecve, fexecve_fn, "fexecve");
    write_opens_before_exec();
    return g_real_fexecve(fd, argv, envp);
}

int execveat(int dirfd, const char *path, char *const argv[], char *const envp[], int flags) {
    RESOLVE_OR_FAIL(g_real_execveat, execveat_fn, "execveat");
    write_opens_before_exec();
    return g_real_execveat(dirfd, path, argv, envp, flags);
}

/* `execl`'s list as an argv, the terminating NULL included, counted as glibc's own execl counts it. */
#define LIST_ARGV(arg, ap, argv)                                \
    size_t n = 1;                                               \
    va_list count;                                              \
    va_copy(count, ap);                                         \
    while (va_arg(count, const char *) != NULL) {               \
        n++;                                                    \
    }                                                           \
    va_end(count);                                              \
    char *argv[n + 1];                                          \
    argv[0] = (char *)(arg);                                    \
    for (size_t i = 1; i <= n; i++) {                           \
        argv[i] = va_arg(ap, char *);                           \
    }

int execl(const char *path, const char *arg, ...) {
    va_list ap;
    va_start(ap, arg);
    LIST_ARGV(arg, ap, argv);
    va_end(ap);
    return execv(path, argv);
}

int execlp(const char *file, const char *arg, ...) {
    va_list ap;
    va_start(ap, arg);
    LIST_ARGV(arg, ap, argv);
    va_end(ap);
    return execvp(file, argv);
}

int execle(const char *path, const char *arg, ...) {
    va_list ap;
    va_start(ap, arg);
    LIST_ARGV(arg, ap, argv);
    char *const *envp = va_arg(ap, char *const *);
    va_end(ap);
    return execve(path, argv, envp);
}

#ifndef GRND_NONBLOCK
#define GRND_NONBLOCK 0x0001
#endif
/* 8 bytes from getrandom; without it the clock and the pid, both in the log already: two images of one pid
 * collide only on one nanosecond reading, and then read as one (max). */
static uint64_t fresh_img(void) {
    int saved = errno; /* a failed getrandom must not leave errno set for the program's main */
    uint64_t img = 0;
    if (syscall(SYS_getrandom, &img, sizeof(img), GRND_NONBLOCK) != (long)sizeof(img)) {
        struct timespec ts;
        clock_gettime(CLOCK_MONOTONIC, &ts);
        img = ((uint64_t)ts.tv_sec * 1000000000u + (uint64_t)ts.tv_nsec) ^ ((uint64_t)getpid() << 40);
    }
    errno = saved;
    return img;
}

__attribute__((constructor)) static void bst_trace_start(void) {
    g_trace_log = getenv("BST_TRACE_LOG");
    g_element = getenv("BST_TRACE_ELEMENT");
    g_invocation = getenv("BST_TRACE_INVOCATION");
    /* Non-empty, not merely set: `BST_TRACE_OPENS=` in an env block is
     * how a caller turns a feature *off*, and getenv returns "" for it. */
    const char *opens = getenv("BST_TRACE_OPENS");
    g_record_opens = (opens != NULL && opens[0] != '\0');
    g_pid = getpid();
    g_open_pid = g_pid;
    g_img = fresh_img();
#ifndef HOOK_PID_ONLY /* a test builds the pre-4.14 kernel's fallback */
    void *page = mmap(NULL, (size_t)sysconf(_SC_PAGESIZE), PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
    if (page != MAP_FAILED && madvise(page, (size_t)sysconf(_SC_PAGESIZE), MADV_WIPEONFORK) == 0) {
        g_mark = (volatile int *)page;
        g_mark[MARK_PROCESS] = g_mark[MARK_WINDOW] = 1;
    } else if (page != MAP_FAILED) {
        munmap(page, (size_t)sysconf(_SC_PAGESIZE));
    }
#endif
    /* UX-1360: the binary this process runs is a read of whatever staged it - execve opens it in the kernel. */
    if (g_record_opens) {
        char exe[PATH_MAX];
        ssize_t n = readlink("/proc/self/exe", exe, sizeof(exe) - 1);
        if (n > 0) {
            exe[n] = '\0';
            record_open(exe);
        }
    }
    /* No rusage on START: a process that has just been exec'd has
     * consumed no CPU worth recording, and emitting a near-zero value
     * would invite it being read as a measurement. */
    read_jobserver_auth();
    write_trace_line("START", monotonic_seconds(), 0);
}

__attribute__((destructor)) static void bst_trace_end(void) {
    if (is_mine(MARK_PROCESS, g_pid)) { /* UX-1620: a fork child that exits has no START, so writes no END */
        write_trace_line("END", monotonic_seconds(), 1);
    }
    write_open_record();
}
