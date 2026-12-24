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
#include <link.h>
#include <stdarg.h>
#include <stdatomic.h>
#include <string.h>
#include <fcntl.h>
#include <inttypes.h>
#include <pthread.h>
#include <sched.h>
#include <signal.h>
#include <stdlib.h>
#include <sys/mman.h>
#include <sys/resource.h>
#include <sys/stat.h>
#include <sys/syscall.h>
#include <sys/uio.h>
#include <sys/wait.h>
#include <ucontext.h>
#include <time.h>
#include <unistd.h>

#ifdef __GLIBC__
/* glibc >= 2.38 headers bind strto* to __isoc23_*, which older sandboxes lack; base 10 reads the same in both. */
extern long hook_strtol(const char *, char **, int) __asm__("strtol");
extern int64_t hook_strtoll(const char *, char **, int) __asm__("strtoll");
extern uint64_t hook_strtoull(const char *, char **, int) __asm__("strtoull");
#define strtol hook_strtol
#define strtoll hook_strtoll
#define strtoull hook_strtoull
#endif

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
 *   2. Never recurse. The hook's own calls are raw system calls, so none
 *      meets a wrapper; anybody else's open is recorded (UX-3010).
 *   3. Bounded memory and bounded work per call. A cmake configure opens
 *      thousands of files, most of them repeatedly.
 *
 * Paths are deduplicated in-process by a fixed open-addressing hash set
 * and stored in a bump arena, then written once in the destructor -
 * a per-open write() would dominate the traced build's own runtime.
 */
/* UX-57: both were raised ~4x and, more importantly, stopped being a
 * ceiling at all (see write_out). The raise is close to free:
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
/* UX-3003: how often an opener looks again for a window another holds: an append is over sooner, a write is not waited for. */
#ifndef OPEN_TRIES
#define OPEN_TRIES 200
#endif

static int g_record_opens = 0;
/* UX-1788: one window per memory, installed once and never handed over. Its pid and img are fixed at install
 * (UX-1613: a window is written under the identity it was recorded under); a fork child installs a fresh one at its
 * first open and leaves the copy it inherited untouched, so no actor ever waits on another or empties shared state
 * it does not own. UX-865: relative/dirfd/dropped are running totals, re-emitted in every part. */
struct window {
    unsigned long hashes[OPEN_SLOTS];
    char arena[OPEN_ARENA_BYTES];
    size_t arena_used;
    unsigned dropped, part, relative, dirfd;
    unsigned said[3]; /* the counters as the last record said them: a count-only open is a record's news too */
    pid_t pid;
    uint64_t img;
    unsigned long pidns; /* the namespace `pid` is a number in: a pid read in another one names nobody */
    int busy;            /* UX-3003: held to append, or to write and empty; whoever finds it held writes its own path */
    int left;            /* the owner's threads that are leaving or have left this memory past their last write */
};
static char g_sent[OPEN_ARENA_BYTES];        /* a holder's copy of its arena while it writes: no mapping, no stack */
static int g_sent_taken = 0;
static struct window g_first;                /* the constructor's */
static struct window *g_window = &g_first;   /* the last installed: the pid-only build's pointer, a fork's copy */
static struct window **g_slot = NULL;        /* on the WIPEONFORK page: NULL in a fork child until it installs */

static struct window *window(void) {
    return g_slot != NULL ? __atomic_load_n(g_slot, __ATOMIC_ACQUIRE) : __atomic_load_n(&g_window, __ATOMIC_ACQUIRE);
}
/* UX-1787: processes sharing this memory open concurrently, so a count is one atomic add. */
#define COUNT(counter) __atomic_fetch_add(&(counter), 1u, __ATOMIC_RELAXED)

typedef int (*open_fn)(const char *, int, ...);
typedef int (*openat_fn)(int, const char *, int, ...);
static open_fn g_real_open = NULL;
static open_fn g_real_open64 = NULL;
static openat_fn g_real_openat = NULL;
static openat_fn g_real_openat64 = NULL;

/* `at` is the stack where the program called the hook, the same for every name it calls from there; NULL for the last
 * chance of what a block writes, which is always tried. */
#define CALLED_AT ((char *)__builtin_dwarf_cfa())
static int write_out(struct window *w, char *at);
static void write_block(struct window *w, char *lines, size_t used, char *at);
static void write_alone(struct window *w, unsigned long h, const char *path, size_t len, char *at);
static void place_window(char *at);
static void lost_without_a_call(void);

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
static void empty_window(struct window *w) { /* by the window's holder, once it is written */
    for (size_t i = 0; i < OPEN_SLOTS; i++) {
        __atomic_store_n(&w->hashes[i], 0, __ATOMIC_RELAXED);
    }
    __atomic_store_n(&w->arena_used, 0, __ATOMIC_SEQ_CST); /* before the holder reads `left` again */
    w->part++;
}

static unsigned long path_hash(const char *path, size_t *len) {
    /* FNV-1a. Never returns 0 - 0 marks an empty slot. */
    unsigned long h = 1469598103934665603UL;
    const char *s = path;
    for (; *s; s++) {
        h ^= (unsigned char)*s;
        h *= 1099511628211UL;
    }
    *len = (size_t)(s - path);
    return h > 3 ? h : 4; /* 1 to 3 are the tables' own */
}

/* Not libc's name, in an open or a block: a program that owns `strlen` and opens a file there would never come back. */
static size_t length(const char *text) {
    size_t len = 0;
    while (text[len] != '\0') {
        __asm__ volatile("" : : "r"(len)); /* or the compiler writes the call back in */
        len++;
    }
    return len;
}

static int same_text(const char *a, const char *b) {
    for (; *a != '\0' && *a == *b; a++, b++) {
    }
    return *a == *b;
}

/* The same for libc's copies, which a program may own and ready in a constructor after this one's: `to` is no higher
 * than `from` where they overlap. */
static void copy(char *to, const char *from, size_t len) {
    for (size_t i = 0; i < len; i++) {
        to[i] = from[i];
        __asm__ volatile("" : : : "memory");
    }
}

/* UX-865: `path` joined to the kernel's cwd in `out`, its `.` and `..` collapsed lexically with no filesystem access,
 * so a symlinked segment is not resolved: that alias gap stays a caveat of declared-vs-used. 0 when it does not fit. */
static int join_path(char *out, size_t size, const char *path) {
    size_t used = length(out);
    used -= used == 1; /* the root's own slash */
    for (const char *p = path; *p;) {
        size_t len = 0;
        while (p[len] != '\0' && p[len] != '/') {
            len++;
        }
        if (len == 2 && p[0] == '.' && p[1] == '.') {
            while (used > 0 && out[--used] != '/') {
            }
        } else if (len > 0 && !(len == 1 && p[0] == '.')) {
            if (used + 1 + len >= size) {
                return 0;
            }
            out[used++] = '/';
            copy(out + used, p, len);
            used += len;
        }
        p += len + (p[len] == '/');
    }
    if (used == 0) {
        out[used++] = '/';
    }
    out[used] = '\0';
    return 1;
}

/* UX-3012: room for one path, off the program's stack: a static page by one exchange; NULL with none free (more openers
 * at once than pages, or handlers that jumped away with them). */
#ifndef PATH_PAGES
#define PATH_PAGES 16
#endif
static char g_pages[PATH_PAGES][PATH_MAX];
static int g_page_taken[PATH_PAGES];

static char *take_page(void) {
    for (int i = 0; i < PATH_PAGES; i++) {
        if (!__atomic_load_n(&g_page_taken[i], __ATOMIC_RELAXED) && !__atomic_exchange_n(&g_page_taken[i], 1, __ATOMIC_ACQUIRE)) {
            return g_pages[i];
        }
    }
    return NULL;
}

static void give_page(const char *page) {
    __atomic_store_n(&g_page_taken[(size_t)(page - g_pages[0]) / PATH_MAX], 0, __ATOMIC_RELEASE);
}

/* A cell holds a path's hash with the low bit saying where its line is: set, in the log; clear, in the arena. */
#define LANDED(h) ((h) | 1UL)
#define IN_ARENA(h) ((h) & ~1UL)

/* The slot of `h`, or the empty one it goes to; NULL in a full table. */
static unsigned long *slot_of(struct window *w, unsigned long h) {
    for (size_t probe = 0; probe < OPEN_SLOTS; probe++) {
        unsigned long *cell = &w->hashes[((h >> 1) + probe) & (OPEN_SLOTS - 1)];
        unsigned long held = __atomic_load_n(cell, __ATOMIC_ACQUIRE);
        if (LANDED(held) == LANDED(h) || held == 0) {
            return cell;
        }
    }
    return NULL;
}

#ifndef APPEND_COPY /* a test stops the program inside an append */
#define APPEND_COPY copy
#endif

/* By the window's holder. A writer reads whole lines, and a hash never comes before its line. */
static int keep_line(struct window *w, unsigned long h, const char *path, size_t len) {
    unsigned long *cell = slot_of(w, h);
    size_t at = w->arena_used;
    unsigned long held = cell != NULL ? __atomic_load_n(cell, __ATOMIC_ACQUIRE) : 0;
    if (LANDED(held) == LANDED(h)) { /* read again: a landed path of another's may have taken the empty cell */
        return 1;
    }
    if (cell == NULL || at + len + 1 > OPEN_ARENA_BYTES) {
        return 0;
    }
    APPEND_COPY(w->arena + at, path, len);
    w->arena[at + len] = '\n';
    __atomic_store_n(&w->arena_used, at + len + 1, __ATOMIC_SEQ_CST);
    __atomic_store_n(cell, IN_ARENA(h), __ATOMIC_RELEASE);
    return 1;
}

/* UX-3003: with `left` set the leaving write may be past this line, so the opener writes it itself: the leaver sets
 * `left` and then reads the arena, the opener adds its line and then reads `left`. */
static int has_left(struct window *w) {
    return __atomic_load_n(&w->left, __ATOMIC_SEQ_CST);
}

/* An open that is counted and not named; once the owner has left, no later block would say it. */
static void count(struct window *w, unsigned *counter, char *at) {
    __atomic_fetch_add(counter, 1u, __ATOMIC_SEQ_CST);
    if (has_left(w) && g_trace_log != NULL) {
        write_block(w, w->arena, 0, at);
    }
}

struct in_block {
    char *at;
    int level;
};
/* UX-3010: the block this storage is in, by its frame, or was in when a handler jumped. Volatile: glibc says
 * `syscall` never comes back into this file, and a trap does. */
static __thread volatile struct in_block t_in_block;
enum { AT_THE_MASK = 9 }; /* the level while the mask is asked for, and after no answer: a handler there asks nothing */

static void set_block(const struct in_block *b) {
    t_in_block.level = b->level;
    t_in_block.at = b->at;
}

/* Whether what is found may be asking still. A handler on an alternate stack can be above it too, but not this near: the
 * hook's own frames below its call need more, down to that stack's end. */
enum { NEAR = 256 };
static int asking(const char *at) {
    return t_in_block.level == AT_THE_MASK && (at < t_in_block.at || at - t_in_block.at >= NEAR);
}

/* UX-3100: the kernel lays the frame of the code a signal interrupted above every frame of its handler. It is looked for on
 * the main thread's stack alone, whose end the kernel told: all of it is there to read, and nothing need be asked. */
enum { FRAME_REACH = 16384 };
/* One page that an image shares with the fork children it makes: looks left at a word another process may hold, and
 * REFUSED_UNSAID where there is no table. */
struct family {
    int patience, unsaid;
};
static struct family *g_family = NULL;

static uintptr_t g_stack_top = 0; /* the name of the file executed, over the main thread's stack; 0 when unread */

static int on_the_main_stack(const char *at) {
    return (uintptr_t)at < g_stack_top && g_stack_top - (uintptr_t)at < 32 << 20;
}

/* The kernel's layout beside its `ucontext`: the siginfo, filled in for SA_SIGINFO alone, and what the frame needs. */
#if defined(__x86_64__)
enum { INFO_AT = 304, FRAME_ENDS = 304 + 128 };
#elif defined(__aarch64__)
enum { INFO_AT = -128, FRAME_ENDS = sizeof(ucontext_t) };
#else
enum { INFO_AT = 0, FRAME_ENDS = sizeof(ucontext_t) };
#endif

/* The call's number where a system call was interrupted or trapped, or what it returned; -1: no such frame. */
static long call_of(const ucontext_t *u) {
#if defined(__x86_64__)
    const greg_t *r = u->uc_mcontext.gregs;
    if (u->uc_flags < 64 && u->uc_link == NULL && r[REG_RIP] != 0 && r[REG_RCX] == r[REG_RIP] && (r[REG_CSGSFS] & 0xffff) == 0x33) {
        return r[REG_RAX] >= 0 && r[REG_RAX] < 1024 ? (long)r[REG_RAX] : 1024;
    }
#elif defined(__aarch64__)
    const mcontext_t *m = &u->uc_mcontext;
    if (u->uc_flags < 64 && u->uc_link == NULL && m->pc != 0 && (m->pc & 3) == 0 && (m->pstate & 0x1f) == 0 && m->regs[8] < 1024) {
        return (long)m->regs[8];
    }
#endif
    (void)u;
    return -1;
}

/* The next such frame at or above `*p`, which moves past it, within reach of `at`. */
static const ucontext_t *next_frame(const char *at, const char **p) {
    const char *from = (const char *)(((uintptr_t)at + 15) & ~(uintptr_t)15) + (INFO_AT < 0 ? -INFO_AT : 0);
    for (*p = *p == NULL ? from : *p; *p - at < FRAME_REACH && (uintptr_t)*p + FRAME_ENDS <= g_stack_top; *p += 16) {
        if (call_of((const ucontext_t *)*p) >= 0) {
            *p += 16;
            return (const ucontext_t *)(*p - 16);
        }
    }
    return NULL;
}

#define HOLDS_SIGSYS(mask) (((mask) >> (SIGSYS - 1) & 1) != 0)

/* What the hook is about to do, and whether it makes the call `nr` for it. */
enum doing { AN_END, A_WINDOW, A_NEW_WINDOW };
static int makes(enum doing what, long nr) {
    switch (nr) {
    case SYS_openat: case SYS_close: case SYS_getpid: case SYS_rt_sigprocmask:
        return 1;
    case SYS_read: case SYS_getppid:
        return what != A_WINDOW;
    case SYS_write: case SYS_getrusage:
        return what == AN_END;
    case SYS_writev: case SYS_newfstatat:
        return what != AN_END;
    case SYS_mmap: case SYS_munmap: case SYS_getrandom:
#ifdef SYS_kcmp
    case SYS_kcmp:
#endif
        return what == A_NEW_WINDOW;
    }
    return 0;
}

/* Whether `at` is in the handler of a trap that the hook would meet again, with SIGSYS blocked: the kernel would end the
 * program there, with another exit than its own. The trap says so itself, or SIGSYS alone was blocked since. The mask is asked
 * for only below a frame that may be one. */
static int traps_again(const char *at, enum doing what) {
    uint64_t now = 0, then;
    int saved = errno, asked = 0, found = 0;
    const char *p = NULL;
    for (const ucontext_t *u; on_the_main_stack(at) && !found && (u = next_frame(at, &p)) != NULL;) {
        long nr = call_of(u);
        const siginfo_t *info = (const siginfo_t *)((const char *)u + INFO_AT);
        int told = info->si_signo == SIGSYS, said = told && info->si_code == 1 && info->si_syscall == nr; /* a filter's */
        if (!makes(what, nr) || (told && !said) || (nr == SYS_rt_sigprocmask && !said)) {
            continue;
        }
        if (nr != SYS_rt_sigprocmask && !asked++ && syscall(SYS_rt_sigprocmask, SIG_BLOCK, NULL, &now, sizeof(now)) != 0) {
            break;
        }
        copy((char *)&then, (const char *)&u->uc_sigmask, sizeof(then));
        found = nr == SYS_rt_sigprocmask || (HOLDS_SIGSYS(now) && (said || (now & ~then) == 1ULL << (SIGSYS - 1)));
    }
    errno = saved;
    return found;
}

/* In the handler of a trapped call of the hook's, for all it can tell: one more trap would end the program here. */
static int in_a_trap(const char *at) {
    uint64_t mask = ~(uint64_t)0;
    if (t_in_block.at == NULL) {
        return traps_again(at, A_NEW_WINDOW);
    }
    return asking(at) || (t_in_block.level != AT_THE_MASK &&
                          (syscall(SYS_rt_sigprocmask, SIG_BLOCK, NULL, &mask, sizeof(mask)) != 0 || HOLDS_SIGSYS(mask)));
}

/* How deep a block, or a call for the cwd, is that starts at `at` and finds `word` taken; 0: it must not. One deeper is as far
 * as a trap's handler with SA_NODEFER goes; one above is a jump's, or on a stack of its own, and starts anew. Past that, or
 * while the mask is asked for, another process on this storage may hold the word, and soon lets it go; a trap's handler and a
 * jump leave it as it is. */
static int deeper(const volatile struct in_block *word, struct in_block *was, const char *at) {
    for (;;) {
        *was = (struct in_block){word->at, word->level};
        if (was->at == NULL || (at >= was->at && at - was->at < NEAR)) { /* the same frame: past a jump */
            return 1;
        }
        if (was->level != AT_THE_MASK && (at >= was->at || was->level < 2)) {
            return at >= was->at ? 1 : 2;
        }
        if (g_family == NULL || __atomic_load_n(&g_family->patience, __ATOMIC_RELAXED) <= 0 ||
            __atomic_fetch_sub(&g_family->patience, 1, __ATOMIC_RELAXED) <= 0) {
            return 0;
        }
    }
}

/* Whoever finds it held looks again for a moment, then goes without. */
static int take_window(struct window *w) {
    for (int tries = 0; tries < OPEN_TRIES; tries++) {
        if (!__atomic_load_n(&w->busy, __ATOMIC_RELAXED) && !__atomic_exchange_n(&w->busy, 1, __ATOMIC_SEQ_CST)) {
            return 1;
        }
    }
    return 0;
}

static void record_path(struct window *w, const char *path, char *at) {
    size_t len;
    unsigned long h = path_hash(path, &len), *cell = slot_of(w, h);
    if (len + 1 > OPEN_ARENA_BYTES) { /* no window holds it */
        count(w, &w->dropped, at);
        return;
    }
    unsigned long held = cell != NULL ? __atomic_load_n(cell, __ATOMIC_ACQUIRE) : 0;
    if (held == LANDED(h) || (held == IN_ARENA(h) && !has_left(w))) {
        return; /* in the log, or recorded in this window, and whoever leaves later reads it there */
    }
    int kept = 0, full = 1, first = t_in_block.at == NULL;
    /* Arena or table full. UX-57: a real freedesktop-sdk build
     * dropped 149,053 opens against 65,101 recorded here - a 70%
     * loss, and UX-46 refuses to draw any conclusion from a
     * truncated read set, so every heavy element was excluded from
     * declared-vs-used analysis. Write the window out and continue
     * instead of dropping. */
    for (int pass = 0; pass < 2 && full; pass++) {
        if (first) { /* a jump out of the append leaves the lock taken: the word says so to later blocks */
            set_block(&(struct in_block){at, 1});
        }
        int taken = take_window(w);
        if (taken) {
            kept = !has_left(w) && keep_line(w, h, path, len);
            __atomic_store_n(&w->busy, 0, __ATOMIC_RELEASE);
        }
        if (first) {
            set_block(&(struct in_block){NULL, 0});
        }
        full = taken && !kept && !has_left(w) && pass == 0 && write_out(w, at);
    }
    if (!kept || has_left(w)) {
        write_alone(w, h, path, len, at);
    }
}

/* UX-865: joined against the opener's own cwd rather than dropped - a compiler handed `-I../staged/include` opens
 * exactly this. A join that fails is counted in `dropped`, and declared-vs-used trusts no truncated read set.
 * UX-3011: the kernel is asked each time: a cache would be one for two processes on one thread-local storage. */
/* A filter may trap it, and the handler open a relative path: the word of this call alone, for two processes on one
 * storage make it most of the time. One that finds it goes on where SIGSYS is let in, one deeper. */
static int read_cwd(char *room, char *at) {
    static __thread volatile struct in_block t_in_cwd;
    struct in_block was;
    uint64_t mask = ~(uint64_t)0;
    int level = deeper(&t_in_cwd, &was, at);
    was = (struct in_block){at >= was.at && at - was.at < NEAR ? NULL : was.at, 1};
    if (level == 0 || (was.at != NULL && (syscall(SYS_rt_sigprocmask, SIG_BLOCK, NULL, &mask, sizeof(mask)) != 0 || HOLDS_SIGSYS(mask)))) {
        return 0;
    }
    t_in_cwd.level = level;
    t_in_cwd.at = at;
    long got = syscall(SYS_getcwd, room, PATH_MAX);
    t_in_cwd.level = was.level;
    t_in_cwd.at = was.at;
    return got > 0 && room[0] == '/'; /* a cwd outside the root reads `(unreachable)/..` */
}

static void record_joined(struct window *w, const char *path, char *room, char *at) {
    int saved = errno;
    if (read_cwd(room, at) && join_path(room, PATH_MAX, path)) {
        COUNT(w->relative);
        record_path(w, room, at);
    } else {
        count(w, &w->dropped, at);
    }
    errno = saved;
}

__attribute__((noinline)) static void record_on_the_stack(struct window *w, const char *path, char *at) {
    char room[PATH_MAX];
    record_joined(w, path, room, at);
}

static void record_relative(struct window *w, const char *path, char *at) {
    char *page = take_page();
    if (page != NULL) {
        record_joined(w, path, page, at);
        give_page(page);
    } else {
        record_on_the_stack(w, path, at);
    }
}

static void record_open(const char *path, char *at) {
    if (!g_record_opens || path == NULL || path[0] == '\0') {
        return;
    }
    struct window *w = window();
    if (w == NULL) { /* place_window had none to give */
        lost_without_a_call();
    } else if (path[0] == '/') {
        record_path(w, path, at);
    } else {
        record_relative(w, path, at);
    }
}

/* UX-865: `openat`'s dirfd is only in play when `path` is relative and
 * `dirfd` is not AT_FDCWD - resolving that would need a directory-fd
 * to path lookup (`/proc/self/fd/N`), out of scope by the task's own
 * word, so it is counted and not joined against the process cwd,
 * which would be wrong. */
static void record_openat(int dirfd, const char *path, char *at) {
    if (path != NULL && path[0] != '/' && dirfd != AT_FDCWD) {
        if (!g_record_opens) {
            return;
        }
        struct window *w = window();
        if (w != NULL) {
            count(w, &w->dirfd, at);
        } else {
            lost_without_a_call();
        }
        return;
    }
    record_open(path, at);
}

/* At the first call of a name that `resolve_all` did not look up; NULL
 * must mean "pass through", never "crash". */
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
    place_window(CALLED_AT);
    record_open(path, CALLED_AT);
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
    place_window(CALLED_AT);
    record_open(path, CALLED_AT);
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
    place_window(CALLED_AT);
    record_openat(dirfd, path, CALLED_AT);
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
    place_window(CALLED_AT);
    record_openat(dirfd, path, CALLED_AT);
    return g_real_openat64(dirfd, path, flags, mode);
}

/* snprintf's `%s`, and `%d` `%u` `%x` with `0<width>` and `l`s: glibc's own takes 1.3 KiB of the program's stack (UX-3012). */
__attribute__((format(__printf__, 3, 4))) static int put(char *out, size_t size, const char *f, ...) {
    size_t n = 0;
    va_list ap;
    va_start(ap, f);
    for (; *f != '\0'; f++) {
        char digits[24];
        const char *text = f;
        size_t len = 1;
        if (*f == '%') {
            size_t width = 0;
            int longs = 0;
            for (f++; *f >= '0' && *f <= '9'; f++) {
                width = width * 10 + (size_t)(*f - '0');
            }
            for (; *f == 'l'; f++) {
                longs++;
            }
            if (*f == 's') {
                text = va_arg(ap, const char *);
                len = length(text);
            } else {
                int64_t v = longs > 1 ? va_arg(ap, int64_t) : longs ? va_arg(ap, long) : va_arg(ap, int);
                uint64_t left = (uint64_t)v;
                int minus = *f == 'd' && v < 0;
                unsigned base = *f == 'x' ? 16 : 10;
                if (minus) {
                    left = -left;
                } else if (*f != 'd' && longs < 2) {
                    left = longs ? (unsigned long)v : (unsigned)v;
                }
                len = 0;
                do {
                    digits[sizeof(digits) - ++len] = "0123456789abcdef"[left % base];
                    left /= base;
                } while (left != 0 || len < width);
                if (minus) {
                    digits[sizeof(digits) - ++len] = '-'; /* past the width: no caller gives a negative one */
                }
                text = digits + sizeof(digits) - len;
            }
        }
        for (size_t i = 0; i < len; i++, n++) {
            if (n + 1 < size) {
                out[n] = text[i];
            }
        }
    }
    va_end(ap);
    if (size > 0) {
        out[n < size ? n : size - 1] = '\0';
    }
    return (int)n;
}

#define TV "%ld.%06ld"
#define TV_ARGS(tv) (long)(tv).tv_sec, (long)(tv).tv_usec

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
    if (syscall(SYS_getrusage, RUSAGE_SELF, &self) != 0) {
        return 0;
    }
    if (syscall(SYS_getrusage, RUSAGE_CHILDREN, &children) != 0) {
        int n = put(buf, size, " utime=" TV " stime=" TV " maxrss_kb=%ld",
                         TV_ARGS(self.ru_utime),
                         TV_ARGS(self.ru_stime),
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
    int n = put(buf, size,
                     " utime=" TV " stime=" TV " cutime=" TV " cstime=" TV
                     " maxrss_kb=%ld cmaxrss_kb=%ld"
                     " inblock=%ld oublock=%ld majflt=%ld minflt=%ld"
                     " nvcsw=%ld nivcsw=%ld",
                     TV_ARGS(self.ru_utime),
                     TV_ARGS(self.ru_stime),
                     TV_ARGS(children.ru_utime),
                     TV_ARGS(children.ru_stime),
                     (long)self.ru_maxrss, (long)children.ru_maxrss,
                     (long)self.ru_inblock, (long)self.ru_oublock,
                     (long)self.ru_majflt, (long)self.ru_minflt,
                     (long)self.ru_nvcsw, (long)self.ru_nivcsw);
    return (n < 0 || (size_t)n >= size) ? 0 : n;
}

/* UX-1864: ` start=<ticks>`, this process's start time on the initial time namespace's clock; "" when unread. */
static char g_start[32];

/* A small /proc file into `buf`, NUL-ended: raw calls, so a refusal sets no errno a program sees; -1 unread. */
static long read_proc(const char *path, char *buf, size_t cap) {
    struct in_block was = {t_in_block.at, t_in_block.level};
    if (was.at == NULL) { /* a filter may trap these too, and the handler's open ask for a block */
        set_block(&(struct in_block){(char *)&was, 1});
    }
    long n = -1, fd = syscall(SYS_openat, AT_FDCWD, path, O_RDONLY | O_CLOEXEC);
    if (fd >= 0) {
        n = syscall(SYS_read, (int)fd, buf, cap - 1);
        syscall(SYS_close, (int)fd);
    }
    set_block(&was);
    if (fd < 0) {
        return -1;
    }
    buf[n > 0 ? n : 0] = '\0';
    return n;
}

/* Field `n` (3 or later) of a stat line, after the last `)`; NULL when the line is short. */
static const char *stat_field(const char *stat, int n) {
    const char *p = strrchr(stat, ')');
    for (int field = 2; p != NULL && field < n; field++) {
        p = strchr(p + 1, ' ');
    }
    return p != NULL ? p + 1 : NULL;
}

/* Field 22 of a stat line that is `pid`'s, after the last `)` (comm may hold one), less this time namespace's
 * boottime offset (USER_HZ 100); 0 when either is unread or the offset is part of a tick. */
static uint64_t stat_start(const char *stat, const char *offsets, long pid) {
    char *at;
    const char *p = strrchr(stat, ')');
    if (strtol(stat, &at, 10) != pid || *at != ' ' || p == NULL || p[1] != ' ') {
        return 0;
    }
    p += 2;
    for (int field = 3; field < 22; field++) {
        p = strchr(p, ' ');
        if (p == NULL) {
            return 0;
        }
        p++;
    }
    if (*p < '0' || *p > '9') {
        return 0;
    }
    errno = 0;
    uint64_t start = (uint64_t)strtoull(p, &at, 10);
    int64_t sec = 0, nsec = 0;
    const char *line = offsets != NULL ? strstr(offsets, "boottime ") : NULL;
    if (errno != 0 || *at != ' ') {
        return 0;
    }
    if (line != NULL) {
        char *end;
        sec = strtoll(line + 9, &at, 10);
        nsec = strtoll(at, &end, 10);
        if (at == line + 9 || end == at) {
            return 0;
        }
    }
    int64_t ticks = sec * 100 + nsec / 10000000;
    if (nsec % 10000000 != 0 || (ticks > 0 && (uint64_t)ticks >= start)) {
        return 0;
    }
    return start - (uint64_t)ticks;
}

static void read_start(void) {
    int saved = errno;
    char stat[1024], offsets[256];
    int timens = read_proc("/proc/self/timens_offsets", offsets, sizeof(offsets)) > 0;
    uint64_t start = read_proc("/proc/self/stat", stat, sizeof(stat)) > 0
                         ? stat_start(stat, timens ? offsets : NULL, syscall(SYS_getpid))
                         : 0;
    g_start[0] = '\0';
    if (start != 0) {
        put(g_start, sizeof(g_start), " start=%" PRIu64, start);
    }
    errno = saved;
}

/* UX-2283: one CLOCK_MONOTONIC_RAW reading (no NTP slew) taken with the caller on the CPU, and its counters. */
#ifndef SCHEDSTAT_PATH
#define SCHEDSTAT_PATH "/proc/self/schedstat"
#endif
#ifndef TIMENS_PATH
#define TIMENS_PATH "/proc/self/timens_offsets"
#endif
#ifndef SCHED_SLACK_NS
#define SCHED_SLACK_NS 10000 /* getrusage's microseconds against schedstat's nanoseconds */
#endif
struct sched_snap {
    uint64_t run, runq, at;
    int64_t cpu_us;
    long tns_len;
    char tns[256];
};
static struct sched_snap g_began;
/* UX-3084: a window, or why there is none, which END says: off the CPU at every try, a reading refused or empty. */
enum { SNAP_NONE, SNAP_OK, SNAP_MOVED, SNAP_UNREAD };
static int g_began_ok = SNAP_NONE;
#ifndef SNAP_TRIES
#define SNAP_TRIES 8
#endif

static int cpu_us(int64_t *us) { /* getrusage folds the caller's current slice into schedstat's first field */
    struct rusage r;
    if (syscall(SYS_getrusage, RUSAGE_SELF, &r) != 0) { /* a program may own the name */
        return 0;
    }
    *us = ((int64_t)r.ru_utime.tv_sec + r.ru_stime.tv_sec) * 1000000 + r.ru_utime.tv_usec + r.ru_stime.tv_usec;
    return 1;
}

/* Run ns, run-queue ns and arrivals; 0 when unread or malformed. */
static int read_schedstat(uint64_t v[3]) {
    char text[96];
    if (read_proc(SCHEDSTAT_PATH, text, sizeof(text)) <= 0) {
        return 0;
    }
    const char *p = text;
    for (int i = 0; i < 3; i++) {
        const char *first = p;
        for (v[i] = 0; *p >= '0' && *p <= '9'; p++) {
            if (v[i] > (UINT64_MAX - 9) / 10) {
                return 0;
            }
            v[i] = v[i] * 10 + (uint64_t)(*p - '0');
        }
        if (p == first || *p++ != (i < 2 ? ' ' : '\n')) {
            return 0;
        }
    }
    return 1;
}

/* Equal waits and arrivals on both sides of the clock: the caller never left the CPU across it. `late` takes the
 * run time after the clock (START), else before it (END), so a window never holds more run than span. START folds
 * the slice in by a raw stat read: a program's own getrusage would run before its main. */
static int take_snap(struct sched_snap *s, int late) {
    uint64_t a[3], b[3];
    char stat[64];
    struct timespec ts;
    s->tns_len = read_proc(TIMENS_PATH, s->tns, sizeof(s->tns));
    int state = SNAP_MOVED;
    for (int tries = 0; tries < SNAP_TRIES; tries++) {
        if ((!late && !cpu_us(&s->cpu_us)) || !read_schedstat(a) || clock_gettime(CLOCK_MONOTONIC_RAW, &ts) != 0 ||
            (late && read_proc("/proc/self/stat", stat, sizeof(stat)) <= 0) || !read_schedstat(b)) {
            return SNAP_UNREAD;
        }
        if (b[2] == 0) { /* `0 0 0`: this kernel does not account */
            return SNAP_UNREAD;
        }
        if (a[0] == 0 || b[0] == 0) { /* not folded in yet: the next reading may be */
            state = SNAP_UNREAD;
        } else if (a[1] == b[1] && a[2] == b[2]) {
            s->run = late ? b[0] : a[0];
            s->runq = a[1];
            s->at = (uint64_t)ts.tv_sec * 1000000000u + (uint64_t)ts.tv_nsec;
            return SNAP_OK;
        }
    }
    return state;
}

/* END's ` run_ns= runq_ns= span_ns=` over this image and ` life_runq_ns=` since the fork, or ` sched=<why not>` unless the leader's
 * CPU since the fork is the group's (no other thread worked, in an earlier image either) and the clock's time namespace never moved. */
static void format_sched(char *buf, size_t size) {
    static struct sched_snap now; /* off a small signal stack, as write_trace_line's line */
    int saved = errno;
    buf[0] = '\0';
    int state = __atomic_load_n(&g_began_ok, __ATOMIC_ACQUIRE);
    if (state == SNAP_OK) {
        state = take_snap(&now, 0);
    }
    errno = saved;
    if (state != SNAP_OK) {
        put(buf, size, " sched=%s", state == SNAP_MOVED ? "moved" : "unread");
        return;
    }
    if (now.run < g_began.run || now.runq < g_began.runq || now.at < g_began.at ||
        now.tns_len != g_began.tns_len || !same_text(now.tns, g_began.tns) ||
        now.cpu_us * 1000 > (int64_t)now.run + SCHED_SLACK_NS) {
        put(buf, size, " sched=other");
        return;
    }
    int n = put(buf, size,
                     " run_ns=%" PRIu64 " runq_ns=%" PRIu64 " span_ns=%" PRIu64 " life_runq_ns=%" PRIu64,
                     now.run - g_began.run, now.runq - g_began.runq, now.at - g_began.at, now.runq);
    if (n < 0 || (size_t)n >= size) {
        buf[0] = '\0';
    }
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
    copy(value, word, len);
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
        put(g_jsauth, sizeof(g_jsauth), " jsauth=%s@%" PRIu64 ":%" PRIu64, value, (uint64_t)st.st_dev,
                 (uint64_t)st.st_ino);
    } else {
        put(g_jsauth, sizeof(g_jsauth), " jsauth=%s", value);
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
    long cfd = syscall(SYS_openat, AT_FDCWD, "/proc/self/cmdline", O_RDONLY | O_CLOEXEC);
    if (cfd < 0) {
        return ARGV_UNREAD;
    }
    for (;;) {
        long got = syscall(SYS_read, (int)cfd, chunk, sizeof(chunk));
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
    syscall(SYS_close, (int)cfd);
    *len = at;
    return state;
}

/* UX-3002: past `ulimit -f` the kernel sends SIGXFSZ to the thread that writes, and the program would die of the hook's
 * write. Signals are held back in this thread meanwhile, so no handler leaves or execs with the mask; on EFBIG that one
 * is taken back, unless it was pending before: then it is the program's. Not held: what a fault or a seccomp trap
 * raises, for the kernel ends a program that blocks one. */
#define XFSZ_BIT (1ULL << (SIGXFSZ - 1))
#define FAULT_BITS (1ULL << (SIGSYS - 1) | 1ULL << (SIGSEGV - 1) | 1ULL << (SIGBUS - 1) | 1ULL << (SIGILL - 1) | \
                    1ULL << (SIGFPE - 1) | 1ULL << (SIGTRAP - 1))
struct held_signals {
    uint64_t old;
    int held, was_pending, saved_errno;
    struct in_block outer;
};

static void hold_signals(struct held_signals *h) {
    uint64_t all = ~FAULT_BITS, pending = 0;
    h->old = 0;
    h->held = syscall(SYS_rt_sigprocmask, SIG_BLOCK, &all, &h->old, sizeof(all)) == 0;
    if (h->old & XFSZ_BIT) {
        syscall(SYS_rt_sigpending, &pending, sizeof(pending));
    }
    h->was_pending = (pending & XFSZ_BIT) != 0;
}

/* After the held call that returned `result`. */
static void take_back(const struct held_signals *h, long result) {
    if (h->held && result < 0 && errno == EFBIG && !h->was_pending) {
        uint64_t only = XFSZ_BIT;
        long now[4] = {0, 0, 0, 0}; /* a zero timeout in either width */
        syscall(SYS_rt_sigtimedwait, &only, NULL, now, sizeof(only));
        errno = EFBIG;
    }
}

static void release_signals(const struct held_signals *h) {
    if (h->held) {
        syscall(SYS_rt_sigprocmask, SIG_SETMASK, &h->old, NULL, sizeof(h->old));
    }
}

/* Whether a block may be tried from `at`, or from the frame `h`, which it is then in. One
 * that finds another is a handler that interrupted it, perhaps for a trap; or past a jump, from a frame no lower; or another
 * process on this storage. A trap's handler has SIGSYS blocked, and one more trap would end the program; with SA_NODEFER it
 * goes one deeper. */
static int enter_block(struct held_signals *h, char *at) {
    struct in_block here = {.at = at != NULL ? at : (char *)h, .level = 1};
    uint64_t mask = ~(uint64_t)0; /* the kernel's own never has SIGKILL's bit: a handler that says 0 filled in nothing */
    h->outer = (struct in_block){t_in_block.at, t_in_block.level};
    int found = h->outer.at != NULL, judged = at != NULL && found;
    if (judged && (here.level = deeper(&t_in_block, &h->outer, at)) == 0) {
        return 0;
    }
    set_block(&(struct in_block){here.at, AT_THE_MASK}); /* before any call a filter may trap */
    int answered = syscall(SYS_rt_sigprocmask, SIG_BLOCK, NULL, &mask, sizeof(mask)) == 0 && (mask >> (SIGKILL - 1) & 1) == 0;
    if (at != NULL && (judged ? !answered || HOLDS_SIGSYS(mask) : answered && HOLDS_SIGSYS(mask) && traps_again(at, A_WINDOW))) {
        set_block(&h->outer);
        return 0;
    }
    if (found && here.at >= h->outer.at) { /* past a jump, or a block that goes on: its own trap's handler may go one deeper */
        h->outer.level = 1;
    }
    if (answered) { /* else a handler in this block asks nothing: it would be the second trap */
        set_block(&here);
    }
    return 1;
}

#define LOG_FLAGS (O_WRONLY | O_APPEND | O_CREAT | O_CLOEXEC)

/* Each call a block makes is asked first in a form that does nothing and fails, so a filter that traps one enters its
 * handler under the program's own mask; one that answers an open or a write is believed in nothing. */
static int hold_block(struct held_signals *h, long nr) {
    syscall(SYS_close, -1);
    if (syscall(SYS_openat, AT_FDCWD, "", LOG_FLAGS, 0644) != -1 || syscall(nr, -1, NULL, 0L) != -1) {
        return 0;
    }
    hold_signals(h);
    return 1;
}

/* Every block of paths goes between these two. 0 when it must not be tried: the caller says so. */
static int begin_block(struct held_signals *h, char *at) {
    h->saved_errno = errno;
    if (enter_block(h, at)) {
        if (hold_block(h, SYS_writev)) {
            return 1;
        }
        set_block(&h->outer);
    }
    errno = h->saved_errno;
    return 0;
}

static void end_block(struct held_signals *h) {
    release_signals(h); /* in the block still: this call may be trapped too */
    set_block(&h->outer);
    errno = h->saved_errno;
}

/* Every write the hook makes to the log, in a block. */
static long write_log(const struct held_signals *h, int fd, const struct iovec *parts, int n) {
    /* a lone buffer by `write`: a filter may allow no `writev` */
    long written = n == 1 ? syscall(SYS_write, fd, parts[0].iov_base, parts[0].iov_len) : syscall(SYS_writev, fd, parts, n);
    take_back(h, written);
    return written;
}

/* Raw, as every call the hook makes itself: libc's `open`, `read` and `close` end a thread with a cancel pending there. */
static int open_log(void) {
    return (int)syscall(SYS_openat, AT_FDCWD, g_trace_log, LOG_FLAGS, 0644);
}

static int g_single = 0; /* write_end: the caller is its group's only thread, so its leader */

static void write_trace_line(const char *event, int with_rusage) {
    if (g_trace_log == NULL) {
        return;
    }
    struct held_signals h;
    int saved = errno;
    enter_block(&h, NULL); /* before the calls that fill the line */
    struct timespec now;
    clock_gettime(CLOCK_MONOTONIC, &now);
    /* UX-379: 160 fitted the six fields `UX-45`/`UX-63` wrote with
     * little to spare; twelve need more. Oversized on purpose -
     * `format_rusage` returns 0 when the line does not fit, which
     * drops *every* field rather than the ones that overflowed. */
    static char rusage[512]; /* static as `line` is, and for the same writers */
    rusage[0] = '\0';
    if (with_rusage) {
        size_t used = (size_t)format_rusage(rusage, 384); /* the rest is format_sched's: neither drops the other */
        if (g_single && used > 0) {
            format_sched(rusage + used, sizeof(rusage) - used);
        }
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
    static char line[8192]; /* off a small signal stack: only the constructor and write_end's winner write it */
    int head = put(line, sizeof(line), "%s pid=%d ppid=%d ts=%ld.%09ld element=%s inv=%s%s%s%s argv=whole cmd=",
                        event, (int)g_pid, (int)syscall(SYS_getppid), (long)now.tv_sec, now.tv_nsec, g_element ? g_element : "unknown",
                        g_invocation ? g_invocation : "none", rusage, with_rusage ? "" : g_jsauth, g_start);
    size_t len = 0;
    if (head > 0 && (size_t)head < sizeof(line) - 1) { /* `frame_argv` cuts to the room left, even none */
        size_t framed;
        int state = frame_argv(line + head, sizeof(line) - 1 - (size_t)head, &framed);
        char *mark = line + head - strlen("whole cmd=");
        if (state == ARGV_CUT) { /* `cut` is two bytes shorter than `whole` */
            copy(mark, "cut cmd=", 8);
            copy(mark + 8, line + head, framed);
            len = (size_t)head - 2 + framed;
        } else if (state == ARGV_UNREAD) {
            copy(mark, "unread cmd=", 11);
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
        size_t words_len = strlen(words), start_len = strlen(g_start);
        int fixed = put(line, sizeof(line), "%s pid=%d ppid=%d ts=%ld.%09ld element=", event, (int)g_pid,
                             (int)syscall(SYS_getppid), (long)now.tv_sec, now.tv_nsec);
        size_t need = (size_t)fixed + (sizeof(inv_key) - 1) + words_len + start_len + (sizeof(cut) - 1);
        if (fixed > 0 && need < sizeof(line)) {
            size_t room = sizeof(line) - 1 - need;
            size_t inv_kept = strnlen(inv, room);
            size_t kept = strnlen(element, room - inv_kept);
            len = (size_t)fixed;
            copy(line + len, element, kept);
            len += kept;
            copy(line + len, inv_key, sizeof(inv_key) - 1);
            len += sizeof(inv_key) - 1;
            copy(line + len, inv, inv_kept);
            len += inv_kept;
            copy(line + len, words, words_len);
            len += words_len;
            copy(line + len, g_start, start_len);
            len += start_len;
            copy(line + len, cut, sizeof(cut) - 1);
            len += sizeof(cut) - 1;
        }
    }
    int held = len > 0 && hold_block(&h, SYS_write);
    if (held) {
        int fd = open_log();
        if (fd >= 0) {
            write_log(&h, fd, &(struct iovec){line, len}, 1);
            syscall(SYS_close, fd);
        }
        release_signals(&h);
    }
    set_block(&h.outer);
    errno = saved;
}

/* UX-1241: a path another process of this sandbox already wrote is not
 * written again - the parser unions an element's paths. Any failure or a
 * crowded table writes the path: a repeat is harmless, a lost one is not. */
#ifndef SEEN_SLOTS
#define SEEN_SLOTS 32768  /* power of two; 256 KiB on the sandbox's own tmpfs (UX-3004) */
#endif
#define SEEN_MAX_PROBE 64
#define REFUSED_SAID 1UL  /* the slot that says a refused block of this sandbox is in the log */
#define REFUSED_UNSAID 2UL /* ... and that one was lost where no file could be made (UX-3010) */
static _Atomic unsigned long *g_seen = NULL;
static char g_refused_path[PATH_MAX]; /* on the capture's disk: it is read once the sandbox and its table are gone */

/* UX-3000: every page is allocated before one is touched: a hole on a full disk is a SIGBUS in the program we watch. */
static int allocate(int fd, size_t bytes) {
    struct stat st;
    if (fstat(fd, &st) != 0) {
        return 0;
    }
    if ((size_t)st.st_size >= bytes) { /* only a finished fallocate leaves the whole size */
        return 1;
    }
    struct held_signals h;
    hold_signals(&h);
#if __SIZEOF_LONG__ == 8
    long result = syscall(SYS_fallocate, fd, 0, 0L, (long)bytes);
#else /* each 64-bit argument as its two halves, little end first */
    long result = syscall(SYS_fallocate, fd, 0, 0L, 0L, (long)bytes, 0L);
#endif
    take_back(&h, result);
    release_signals(&h);
    return result == 0;
}

/* From the constructor alone: a program may later lose its descriptors, its environment or the right to call these. */
static void map_seen_table(const char *path, const char *refused) {
    if (refused != NULL && strlen(refused) < sizeof(g_refused_path)) {
        strcpy(g_refused_path, refused);
    }
    if (path == NULL || path[0] == '\0') {
        return;
    }
    int fd = (int)syscall(SYS_openat, AT_FDCWD, path, O_RDWR | O_CREAT | O_CLOEXEC, 0600);
    if (fd < 0) {
        return;
    }
    size_t bytes = (size_t)SEEN_SLOTS * sizeof(unsigned long);
    void *table = allocate(fd, bytes) ? mmap(NULL, bytes, PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0) : MAP_FAILED;
    if (table != MAP_FAILED) {
        g_seen = (_Atomic unsigned long *)table;
    }
    syscall(SYS_close, fd);
}

/* Whether the sandbox's table holds `h`; with `add`, holds it from here on. A crowded table answers no. */
static int seen(unsigned long h, int add) {
    size_t slot = (size_t)(h & (SEEN_SLOTS - 1));
    for (size_t probe = 0; probe < SEEN_MAX_PROBE; probe++) {
        _Atomic unsigned long *cell = &g_seen[(slot + probe) & (SEEN_SLOTS - 1)];
        unsigned long current = atomic_load_explicit(cell, memory_order_acquire);
        if (current == 0 && (!add || atomic_compare_exchange_strong_explicit(cell, &current, h, memory_order_acq_rel,
                                                                             memory_order_acquire))) {
            return 0;
        }
        if (current == h) {
            return 1;
        }
    }
    return 0;
}

static unsigned g_unplaced = 0; /* opens a fork child lost before it had a window */

static void lost_without_a_call(void) {
    struct window *w = window();
    COUNT(*(w != NULL ? &w->dropped : &g_unplaced));
    if (g_seen != NULL) {
        seen(REFUSED_UNSAID, 1);
    } else if (g_family != NULL) {
        __atomic_store_n(&g_family->unsaid, 1, __ATOMIC_RELEASE);
    }
}

/* Compacts `lines` to the paths the table does not hold and returns the bytes left; with `add`, only adds each. */
static size_t unseen_lines(char *lines, size_t used, int add) {
    size_t kept = 0;
    for (size_t read = 0; read < used;) {
        char *start = lines + read, *end = start;
        while (end < lines + used && *end != '\n') {
            end++;
        }
        if (end == lines + used) {
            break;
        }
        size_t len = (size_t)(end - start) + 1;
        *end = '\0';
        size_t path_len;
        int held = seen(path_hash(start, &path_len), add);
        *end = '\n';
        if (!add && !held) {
            copy(lines + kept, start, len);
            kept += len;
        }
        read += len;
    }
    return kept;
}

/* UX-2680: an empty file says a block of this sandbox was refused: a name takes no data block, so a
 * full disk holds it, and it is never taken back. Only calls a window's write already makes, but at the fd limit. */
static int refused_file(int make) {
    if (g_refused_path[0] == '\0') {
        return 0;
    }
    int fd = (int)syscall(SYS_openat, AT_FDCWD, g_refused_path, O_RDONLY | O_CLOEXEC | (make ? O_CREAT : 0), 0600);
    if (fd >= 0) {
        syscall(SYS_close, fd);
    } else if (make && (errno == EMFILE || errno == ENFILE)) {
        syscall(SYS_mknodat, AT_FDCWD, g_refused_path, S_IFREG | 0600, 0);
    }
    return fd >= 0;
}

/* UX-46: one OPEN record per process, listing the unique absolute paths
 * it opened. Written in the destructor as a single write() for the same
 * atomicity reason as write_trace_line, and only when something was
 * recorded - a process that opened nothing emits no record rather than
 * an empty one that would read as "opened nothing" when it may simply
 * have been killed. */
#ifndef MADV_WIPEONFORK
#define MADV_WIPEONFORK 18
#endif
/* One private page a fork child reads as zeros (Linux 4.14); NULL without it, and a pid comparison stands in. */
static volatile int *g_mark = NULL;
enum { MARK_PROCESS };
/* UX-1550: a window's img is new at each install and exec; never AT_RANDOM (the canary). */
static uint64_t fresh_img(void);
static unsigned long my_pidns(void);
static int pidns_of(const struct window *w);

static int opens_pending(struct window *w) {
    return __atomic_load_n(&w->arena_used, __ATOMIC_SEQ_CST) != 0 || w->said[0] != w->dropped || w->said[1] != w->relative || w->said[2] != w->dirfd;
}

enum { HEAD_PARTS = 6 };

/* One block: `used` bytes of whole lines and, with `alone`, one more without its newline; 1 once it landed whole.
 * The holder's write (snapshot 0) leaves out what its sandbox has logged and says its counters; any other process's
 * (snapshot 1) stores nothing in the window or the table, so a second write of one window under its one key folds away
 * (max, union). UX-2680: a path is marked seen, and a counter said, only once the block carrying it has landed whole;
 * a refused one, anyone's, leaves the refused file, and the next to land says so. */
static int write_lines(const struct held_signals *h, struct window *w, int snapshot, char *lines, size_t used, int alone) {
    int fd = open_log();
    if (fd < 0) {
        refused_file(1);
        return 0;
    }
    size_t left = used;
    int copied = !snapshot && g_seen != NULL && !__atomic_exchange_n(&g_sent_taken, 1, __ATOMIC_ACQUIRE);
    if (copied) { /* a copy: a process sharing this memory may be reading the arena */
        copy(g_sent, lines, used);
        lines = g_sent;
        left = unseen_lines(lines, used, 0);
    }
    unsigned unique = (unsigned)alone;
    for (size_t at = 0; at < left; at++) {
        unique += lines[at] == '\n'; /* the lines sent, so the block says exactly what it carries */
    }
    /* One reading of the counters, said and recorded alike: another thread's open after it stays pending. */
    unsigned said[3] = {w->dropped, w->relative, w->dirfd};
    /* The first header promises a path that never comes: the reader counts one block of this element cut short. */
    int unsaid = g_family != NULL && __atomic_exchange_n(&g_family->unsaid, 0, __ATOMIC_ACQ_REL);
    int refused = unsaid || ((g_seen == NULL || !seen(REFUSED_SAID, 0)) && ((g_seen != NULL && seen(REFUSED_UNSAID, 0)) || refused_file(0)));
    const char *element = g_element ? g_element : "unknown", *inv = g_invocation ? g_invocation : "none";
    char pid[40], count[24], rest[112]; /* small, for a small signal stack; the names go out from where they are */
    int pid_len = put(pid, sizeof(pid), "OPENS pid=%d element=", (int)w->pid);
    int count_len = put(count, sizeof(count), " unique=%u", unique);
    /* UX-57: `part` distinguishes several windows written by one process
     * (see write_out) from several processes. Appended rather
     * than inserted so a reader of older logs, where it is absent, keeps
     * working. UX-865: `relative`/`dirfd` appended the same way, for the
     * same reason. */
    int rest_len = put(rest, sizeof(rest), " dropped=%u part=%u relative=%u dirfd=%u img=%016" PRIx64 "\n",
                       said[0], w->part, said[1], said[2], w->img);
    struct iovec parts[2 * HEAD_PARTS + 2];
    size_t bytes = left + (size_t)alone;
    int n = 0;
    for (int real = !refused; real < 2; real++) {
        parts[n++] = (struct iovec){pid, (size_t)pid_len};
        parts[n++] = (struct iovec){(char *)element, length(element)};
        parts[n++] = (struct iovec){" inv=", 5};
        parts[n++] = (struct iovec){(char *)inv, length(inv)};
        parts[n++] = real ? (struct iovec){count, (size_t)count_len} : (struct iovec){" unique=1", 9};
        parts[n++] = (struct iovec){rest, (size_t)rest_len};
        for (int i = n - HEAD_PARTS; i < n; i++) {
            bytes += parts[i].iov_len;
        }
    }
    /* The arena is already newline-separated, so the paths go out
     * as one contiguous block. Each is prefixed by nothing: the
     * parser reads `unique` lines following the header. One writev,
     * so another process's append cannot land between them. */
    parts[n++] = (struct iovec){lines, left};
    parts[n++] = (struct iovec){"\n", (size_t)alone};
    long written = write_log(h, fd, parts, n);
    if (written == (long)bytes) {
        if (copied) {
            unseen_lines(lines, left, 1);
        }
        if (refused && g_seen != NULL) {
            seen(REFUSED_SAID, 1);
        }
        for (int i = 0; i < 3 && !snapshot; i++) {
            w->said[i] = said[i];
        }
    } else if (written <= 0) { /* a short one is a cut the reader sees */
        refused_file(1);
        if (unsaid) {
            __atomic_store_n(&g_family->unsaid, 1, __ATOMIC_RELEASE);
        }
    }
    if (copied) {
        __atomic_store_n(&g_sent_taken, 0, __ATOMIC_RELEASE);
    }
    syscall(SYS_close, fd);
    return written == (long)bytes;
}

static int can_write(void) {
    return g_record_opens && g_trace_log != NULL;
}

/* A block that stores nothing in the window: a snapshot of its arena, or its counters alone. */
static void write_block(struct window *w, char *lines, size_t used, char *at) {
    struct held_signals h;
    if (!can_write()) {
        return;
    }
    if (begin_block(&h, at)) {
        write_lines(&h, w, 1, lines, used, 0);
        end_block(&h);
    } else {
        lost_without_a_call();
    }
}

static void write_snapshot(struct window *w) {
    if (w != NULL && opens_pending(w)) {
        write_block(w, w->arena, __atomic_load_n(&w->arena_used, __ATOMIC_SEQ_CST), NULL);
    }
}

/* Writes the window and empties it, every signal held till its lock is given back; 0 when another thread has it. */
static int write_out(struct window *w, char *at) {
    struct held_signals h;
    if (!can_write() || !begin_block(&h, at)) {
        return 0;
    }
    int taken = take_window(w);
    if (taken) {
        if (opens_pending(w)) { /* a reset with nothing pending would erase what a sharer records meanwhile */
            write_lines(&h, w, 0, w->arena, w->arena_used, 0);
            empty_window(w);
        }
        __atomic_store_n(&w->busy, 0, __ATOMIC_RELEASE);
    }
    end_block(&h);
    return taken;
}

/* The path is in the log: said in the window's table, near its place or not at all, and trusted there from any state. */
static void mark_landed(struct window *w, unsigned long h) {
    for (size_t probe = 0; probe < SEEN_MAX_PROBE; probe++) {
        unsigned long *cell = &w->hashes[((h >> 1) + probe) & (OPEN_SLOTS - 1)];
        unsigned long held = __atomic_load_n(cell, __ATOMIC_ACQUIRE);
        if ((held == 0 || held == IN_ARENA(h)) &&
            __atomic_compare_exchange_n(cell, &held, LANDED(h), 0, __ATOMIC_ACQ_REL, __ATOMIC_ACQUIRE)) {
            return;
        }
        if (held == LANDED(h)) {
            return;
        }
    }
}

/* UX-3003: one path as a block of its own, under the window's identity: from an opener that did not get the window. */
static void write_alone(struct window *w, unsigned long h, const char *path, size_t len, char *at) {
    if (!can_write()) {
        return;
    }
    int landed = g_seen != NULL && seen(h, 0);
    struct held_signals held;
    if (!landed && begin_block(&held, at)) {
        landed = write_lines(&held, w, 1, (char *)path, len, 1);
        if (landed && g_seen != NULL) {
            seen(h, 1);
        }
        end_block(&held);
    } else if (!landed) {
        lost_without_a_call();
    }
    if (landed) {
        mark_landed(w, h);
    }
}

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

/* A process's state letter from /proc, 0 with none (a chroot): one read, raw. */
static char proc_state(pid_t pid) {
    char path[48], stat[256];
    put(path, sizeof(path), "/proc/%d/stat", (int)pid);
    long fd = syscall(SYS_openat, AT_FDCWD, path, O_RDONLY | O_CLOEXEC);
    if (fd < 0) {
        return 0;
    }
    long n = syscall(SYS_read, (int)fd, stat, sizeof(stat) - 1);
    syscall(SYS_close, (int)fd);
    stat[n > 0 ? n : 0] = '\0';
    const char *end = strrchr(stat, ')');
    return end != NULL && end[1] == ' ' ? end[2] : 0;
}

/* A thread of `leader`'s group other than the leader, 0 with none: a leader gone by pthread_exit is a zombie with
 * no memory while its group still runs in it. */
static pid_t other_thread(pid_t leader) {
    char path[48], buf[512];
    put(path, sizeof(path), "/proc/%d/task", (int)leader);
    long fd = syscall(SYS_openat, AT_FDCWD, path, O_RDONLY | O_DIRECTORY | O_CLOEXEC);
    pid_t found = 0;
    long n;
    while (fd >= 0 && found == 0 && (n = syscall(SYS_getdents64, (int)fd, buf, sizeof(buf))) > 0) {
        for (long at = 0; at < n && found == 0;) {
            unsigned short len = *(unsigned short *)(buf + at + 16);
            long tid = strtol(buf + at + 19, NULL, 10);
            found = tid > 0 && tid != leader ? (pid_t)tid : 0;
            at += len;
        }
    }
    if (fd >= 0) {
        syscall(SYS_close, (int)fd);
    }
    return found;
}

/* Whether `pid` has no memory of its own, by /proc/<pid>/stat's vsize (field 23): a leader past exit_mm, zombie or
 * not. 0 when unread, or when this /proc is another namespace's, whose numbers name other processes (UX-2311). */
static int memory_dropped(pid_t pid) {
    char path[48], stat[512], self[24];
    put(path, sizeof(path), "/proc/%d/stat", (int)pid);
    long fd = syscall(SYS_openat, AT_FDCWD, path, O_RDONLY | O_CLOEXEC);
    if (fd < 0) {
        return 0;
    }
    long n = syscall(SYS_read, (int)fd, stat, sizeof(stat) - 1);
    syscall(SYS_close, (int)fd);
    stat[n > 0 ? n : 0] = '\0';
    const char *at = strrchr(stat, ')');
    for (int field = 2; at != NULL && field < 23; field++) {
        at = strchr(at + 1, ' ');
    }
    if (at == NULL || strtoull(at + 1, NULL, 10) != 0) {
        return 0;
    }
    long r = syscall(SYS_readlinkat, AT_FDCWD, "/proc/self", self, sizeof(self) - 1);
    return r > 0 && (self[r] = '\0', strtol(self, NULL, 10) == (long)syscall(SYS_getpid));
}

/* Whether any thread of `leader`'s group but the leader shares my memory by kcmp: only a 0 is proof, since a thread
 * past its own exit_mm reads 1 (UX-2311). */
static int group_shares(pid_t self, pid_t leader) {
    char path[48], buf[512];
    put(path, sizeof(path), "/proc/%d/task", (int)leader);
    long fd = syscall(SYS_openat, AT_FDCWD, path, O_RDONLY | O_DIRECTORY | O_CLOEXEC);
    int shares = 0;
    long n;
    while (fd >= 0 && !shares && (n = syscall(SYS_getdents64, (int)fd, buf, sizeof(buf))) > 0) {
        for (long at = 0; at < n && !shares;) {
            unsigned short len = *(unsigned short *)(buf + at + 16);
            long tid = strtol(buf + at + 19, NULL, 10);
            shares = tid > 0 && tid != leader && tid != self && same_memory(self, (pid_t)tid) == 0;
            at += len;
        }
    }
    if (fd >= 0) {
        syscall(SYS_close, (int)fd);
    }
    return shares;
}

/* kcmp against the owner's memory, and when it calls the owner another memory and the owner has none of its own (a
 * leader gone by pthread_exit, zombie or still exiting), against every other thread of its group. 0 the same, 1
 * another, -1 unknown. */
static int owner_memory(pid_t self, pid_t owner) {
    int same = same_memory(self, owner);
    return same == 1 && memory_dropped(owner) && group_shares(self, owner) ? 0 : same;
}

static pid_t g_forked = 0; /* a child of the fork wrapper: its memory is its own, kcmp or none */

/* Whether the window's owner has provably left this memory: it said so, I am a fork child, it is gone (ESRCH), a
 * zombie with no thread left, or another memory by kcmp. No answer (kcmp refused, a pid in another namespace) is no
 * proof: the owner writes it itself. */
static int owner_gone(struct window *w) {
    pid_t self = (pid_t)syscall(SYS_getpid);
    if (__atomic_load_n(&w->left, __ATOMIC_ACQUIRE) || (self == g_forked && self != w->pid)) {
        return 1;
    }
    if (pidns_of(w) != 1) { /* a pid read in another namespace, or one not known, proves nothing */
        return 0;
    }
    if (syscall(SYS_kill, w->pid, 0) != 0 && errno == ESRCH) {
        return 1;
    }
    char state = proc_state(w->pid);
    if ((state == 'Z' || state == 'X') && other_thread(w->pid) == 0) {
        return 1;
    }
    return owner_memory(self, w->pid) == 1;
}

/* The identity a fresh window records under: a vfork child of a fork child that has not opened yet shares its
 * parent's memory and records as its parent; without kcmp a process records as itself (UX-1789). */
static pid_t fresh_identity(void) {
    pid_t self = (pid_t)syscall(SYS_getpid), parent = (pid_t)syscall(SYS_getppid);
    return owner_memory(self, parent) == 0 ? parent : self;
}

static pid_t g_settled = 0; /* without the page: the last process found sharing the window's memory, or folding */

/* One CAS installs a fresh window where `expected` still stands; a loser unmaps its candidate and takes the
 * winner's. The winner writes the copy it inherited, storing nothing, so a parent that leaves past the wrappers
 * (daemon's internal `_exit`) keeps its opens. With no memory for a fresh one, the copy is installed instead:
 * main's fold under the parent's identity. */
static void install_window(struct window **where, struct window *expected) {
    struct window *copy = __atomic_load_n(&g_window, __ATOMIC_ACQUIRE);
    struct window *fresh = mmap(NULL, sizeof(*fresh), PROT_READ | PROT_WRITE,
                                MAP_PRIVATE | MAP_ANONYMOUS | MAP_NORESERVE, -1, 0);
    struct window *w = fresh != MAP_FAILED ? fresh : g_window;
    if (fresh != MAP_FAILED) {
        fresh->pid = fresh_identity();
        fresh->img = fresh_img();
        fresh->pidns = my_pidns();
        fresh->dropped = __atomic_exchange_n(&g_unplaced, 0, __ATOMIC_RELAXED);
    } else {
        __atomic_store_n(&g_settled, (pid_t)syscall(SYS_getpid), __ATOMIC_RELAXED);
    }
    if (__atomic_compare_exchange_n(where, &expected, w, 0, __ATOMIC_ACQ_REL, __ATOMIC_ACQUIRE)) {
        __atomic_store_n(&g_window, w, __ATOMIC_RELEASE);
        if (w != copy) {
            write_snapshot(copy);
        }
    } else if (fresh != MAP_FAILED) {
        munmap(fresh, sizeof(*fresh));
    }
}

/* Before an open records: the page's build reads one word, and installs once per memory at a fork child's first
 * open; without the page, a process that is neither the window's owner nor known to share its memory installs. */
static void place_window(char *at) {
    if (!g_record_opens) {
        return;
    }
    int saved = errno;
    if (g_slot != NULL) {
        if (__atomic_load_n(g_slot, __ATOMIC_ACQUIRE) == NULL && !in_a_trap(at)) {
            install_window(g_slot, NULL);
        }
    } else {
        struct window *w = __atomic_load_n(&g_window, __ATOMIC_ACQUIRE);
        pid_t self = (pid_t)syscall(SYS_getpid);
        if (self != w->pid && self != __atomic_load_n(&g_settled, __ATOMIC_RELAXED)) {
            if (in_a_trap(at) || (self != g_forked && owner_memory(self, w->pid) != 1)) {
                __atomic_store_n(&g_settled, self, __ATOMIC_RELAXED); /* sharing, or no answer: main's fold */
            } else {
                install_window(&g_window, w);
            }
        }
    }
    errno = saved;
}

/* 1 in the process the constructor ran in, or in the window's owner: neither a fork child nor a vfork child. */
static int is_mine(int which, pid_t pid) {
    return (g_mark == NULL || g_mark[which] != 0) && syscall(SYS_getpid) == pid;
}

/* UX-1550: an exec or `_exit` leaves the image before any destructor: the owner writes its window and empties it
 * (a failed exec writes none twice); any other process writes it, storing nothing, unless its owner provably still
 * runs here to write it itself. */
static void leave_window(void) {
    if (!g_record_opens) { /* an inert preload asks the kernel nothing a program's seccomp filter may refuse */
        return;
    }
    int saved = errno;
    if (window() == NULL && __atomic_load_n(&g_unplaced, __ATOMIC_RELAXED) != 0) { /* its count is all this child has */
        if (traps_again((char *)&saved, A_WINDOW)) {
            lost_without_a_call();
            return;
        }
        place_window((char *)&saved);
    }
    struct window *w = window();
    if (w != NULL) {
        pid_t self = (pid_t)syscall(SYS_getpid);
        int ns = self == w->pid ? pidns_of(w) : -1;
        if (ns == 1) {
            __atomic_fetch_add(&w->left, 1, __ATOMIC_SEQ_CST); /* before the write: who opens later writes it itself */
            int out = !opens_pending(w);
            if (!out && traps_again((char *)&saved, A_WINDOW)) {
                lost_without_a_call();
                out = 1;
            }
            if (!out) {
                out = write_out(w, NULL);
            }
            if (!out) {
                write_snapshot(w); /* another thread's, and it may die with the process before it writes */
            }
        } else if (opens_pending(w) && (ns == 0 || ((g_slot != NULL || self == g_settled) && owner_gone(w)))) {
            /* the owner unconfirmed, or installed here and its owner gone: nothing emptied */
            if (traps_again((char *)&saved, A_WINDOW)) {
                lost_without_a_call();
            } else {
                write_snapshot(w);
            }
        }
    }
    errno = saved;
}

/* A failed exec returns to the owner, still in its memory; another of its threads may be leaving all the same. */
static int exec_returned(int result) {
    struct window *w = g_record_opens ? window() : NULL;
    int saved = errno;
    if (w != NULL && (pid_t)syscall(SYS_getpid) == w->pid && pidns_of(w) == 1 && has_left(w)) {
        __atomic_fetch_sub(&w->left, 1, __ATOMIC_SEQ_CST);
    }
    errno = saved;
    return result;
}

static void write_opens_before_exec(void) {
    leave_window();
}

static int g_end_taken = 0;
static int g_threaded = 0;
static __thread int t_exiting = 0;

/* One END per image, by whichever of `_exit` and the destructor exchanges first; a loser never waits. */
static void write_end(int single) {
    if (!__atomic_exchange_n(&g_end_taken, 1, __ATOMIC_ACQ_REL)) {
        g_single = single;
        write_trace_line("END", 1);
    }
}

/* The caller is its group's only thread, so its leader: stat's pid and num_threads (a dead leader still counts). */
static int one_thread(void) {
    char stat[512];
    const char *threads;
    return read_proc("/proc/self/stat", stat, sizeof(stat)) > 0 && strtol(stat, NULL, 10) == (long)g_pid &&
           (threads = stat_field(stat, 20)) != NULL && strtol(threads, NULL, 10) == 1;
}

/* ... and, for pid 1 alone, in the constructor's pid namespace (a CLONE_NEWPID child reads pid 1 in its own). */
static int alone(void) {
    return one_thread() && (g_pid != 1 || (g_first.pidns != 0 && my_pidns() == g_first.pidns));
}

typedef int (*pthread_create_fn)(pthread_t *, const pthread_attr_t *, void *(*)(void *), void *);
static pthread_create_fn g_real_pthread_create = NULL;

/* A process that ever made a thread through the PLT leaves `_exit`'s END to its reaper, unread. */
int pthread_create(pthread_t *thread, const pthread_attr_t *attr, void *(*start)(void *), void *arg) {
    __atomic_store_n(&g_threaded, 1, __ATOMIC_RELEASE);
    if (g_real_pthread_create == NULL) {
#ifndef HOOK_PTHREAD_NO_NEXT /* a test takes the fallback: glibc before 2.34 with libpthread loaded RTLD_LOCAL */
        g_real_pthread_create = (pthread_create_fn)resolve("pthread_create");
#endif
        void *lib = g_real_pthread_create == NULL ? dlopen("libpthread.so.0", RTLD_LAZY | RTLD_NOLOAD) : NULL;
        if (lib != NULL) {
            g_real_pthread_create = (pthread_create_fn)dlsym(lib, "pthread_create");
        }
    }
    if (g_real_pthread_create == NULL) {
        return EAGAIN;
    }
    return g_real_pthread_create(thread, attr, start, arg);
}

/* A vfork child that leaves without exec hands its window back too; a raw exit_group, since dlsym takes locks the
 * parent's other threads may hold. */
void _exit(int status) {
    if (g_trace_log != NULL && is_mine(MARK_PROCESS, g_pid) && !traps_again((char *)&status, AN_END) && !t_exiting++) {
        if (!__atomic_load_n(&g_threaded, __ATOMIC_ACQUIRE) && alone()) {
            write_end(1);
        } else {
            t_exiting = 0; /* a CLONE_VM child shares this TLS: its refusal must not spend its parent's turn */
        }
    }
    leave_window();
    for (;;) {
        syscall(SYS_exit_group, status);
    }
}

void _Exit(int status) { /* UX-1740: its own symbol, which `_exit`'s wrapper does not catch */
    _exit(status);
}

typedef pid_t (*fork_fn)(void);
static fork_fn g_real_fork = NULL;

/* No atfork handler (UX-1550): the wrapper marks only a child of this call, after the fork returns. */
pid_t fork(void) {
    if (g_real_fork == NULL && (g_real_fork = (fork_fn)resolve("fork")) == NULL) {
        errno = ENOSYS;
        return -1;
    }
    pid_t child = g_real_fork();
    if (child == 0 && g_record_opens) { /* an inert preload asks the kernel nothing */
        g_forked = (pid_t)syscall(SYS_getpid);
    }
    return child;
}

typedef int (*daemon_fn)(int, int);
static daemon_fn g_real_daemon = NULL;
static void *resolve(const char *name);

/* glibc's daemon leaves its parent by an internal `_exit` past the wrapper: the parent writes its window first. */
int daemon(int nochdir, int noclose) {
    if (g_real_daemon == NULL && (g_real_daemon = (daemon_fn)resolve("daemon")) == NULL) {
        errno = ENOSYS;
        return -1;
    }
    leave_window();
    int result = g_real_daemon(nochdir, noclose);
    if (result != 0) {
        exec_returned(0); /* no fork: the owner stays */
    }
    return result;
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
    return exec_returned(g_real_execve(path, argv, envp));
}

int execv(const char *path, char *const argv[]) {
    RESOLVE_OR_FAIL(g_real_execv, execv_fn, "execv");
    write_opens_before_exec();
    return exec_returned(g_real_execv(path, argv));
}

int execvp(const char *file, char *const argv[]) {
    RESOLVE_OR_FAIL(g_real_execvp, execv_fn, "execvp");
    write_opens_before_exec();
    return exec_returned(g_real_execvp(file, argv));
}

int execvpe(const char *file, char *const argv[], char *const envp[]) {
    RESOLVE_OR_FAIL(g_real_execvpe, execve_fn, "execvpe");
    write_opens_before_exec();
    return exec_returned(g_real_execvpe(file, argv, envp));
}

int fexecve(int fd, char *const argv[], char *const envp[]) {
    RESOLVE_OR_FAIL(g_real_fexecve, fexecve_fn, "fexecve");
    write_opens_before_exec();
    return exec_returned(g_real_fexecve(fd, argv, envp));
}

int execveat(int dirfd, const char *path, char *const argv[], char *const envp[], int flags) {
    RESOLVE_OR_FAIL(g_real_execveat, execveat_fn, "execveat");
    write_opens_before_exec();
    return exec_returned(g_real_execveat(dirfd, path, argv, envp, flags));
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

/* The inode of my pid namespace, 0 with no /proc: a raw call, so a seccomp refusal sets no errno a program sees. */
static unsigned long my_pidns(void) {
    struct stat st;
    return syscall(SYS_newfstatat, AT_FDCWD, "/proc/self/ns/pid", &st, 0) == 0 ? (unsigned long)st.st_ino : 0;
}

/* Whether `w`'s pid is a number in my namespace: 1 yes (or /proc unread both times), -1 no, 0 unknown (unread
 * on one side: /proc mounted over, or a sharer that hid it). */
static int pidns_of(const struct window *w) {
    unsigned long mine = my_pidns();
    return mine == w->pidns ? 1 : mine == 0 || w->pidns == 0 ? 0 : -1;
}

extern struct r_debug _r_debug __attribute__((weak)); /* glibc's list of what is loaded; musl has none by this name */

/* Whether the hook's `dlsym` is libc's: one of a program's or another preload's may not be ready in a constructor. The list
 * is read where the loader, mapped at `loader`, holds it: a program may own that name too. */
static int dlsym_is_libcs(uintptr_t loader) {
    const struct link_map *in = NULL;
    int its_own = loader != 0 && (uintptr_t)&_r_debug > loader && (uintptr_t)&_r_debug - loader < 1 << 20 &&
                  _r_debug.r_ldbase == loader;
    for (const struct link_map *m = its_own ? _r_debug.r_map : NULL; m != NULL; m = m->l_next) {
        if (m->l_addr <= (uintptr_t)dlsym && (in == NULL || m->l_addr > in->l_addr)) {
            in = m;
        }
    }
    const char *name = in != NULL && in->l_name != NULL ? in->l_name : "";
    for (const char *p = name; *p != '\0'; p++) {
        name = *p == '/' ? p + 1 : name;
    }
    return same_text(name, "libc.so.6") || same_text(name, "libdl.so.2");
}

/* UX-3101: `dlsym` takes the loader's lock, which two processes on one thread-local storage own alike: every name is
 * looked up before the program runs. `execveat` and `pthread_create` are not in every libc, and a miss allocates. */
static void resolve_all(void) {
    int saved = errno;
    unsigned long told[64] = {0}; /* pairs: what the kernel told the program at its start */
    uintptr_t loader = 0;
    long n = read_proc("/proc/self/auxv", (char *)told, sizeof(told));
    for (long i = 0; i + 1 < n / (long)sizeof(told[0]); i += 2) {
        if (told[i] == 7) { /* AT_BASE */
            loader = told[i + 1];
        } else if (told[i] == 31) { /* AT_EXECFN */
            g_stack_top = told[i + 1];
        }
    }
    errno = saved;
    if (!dlsym_is_libcs(loader)) {
        return;
    }
    g_real_open = (open_fn)resolve("open");
    g_real_open64 = (open_fn)resolve("open64");
    g_real_openat = (openat_fn)resolve("openat");
    g_real_openat64 = (openat_fn)resolve("openat64");
    g_real_fork = (fork_fn)resolve("fork");
    g_real_daemon = (daemon_fn)resolve("daemon");
    g_real_execve = (execve_fn)resolve("execve");
    g_real_execv = (execv_fn)resolve("execv");
    g_real_execvp = (execv_fn)resolve("execvp");
    g_real_execvpe = (execve_fn)resolve("execvpe");
    g_real_fexecve = (fexecve_fn)resolve("fexecve");
}

__attribute__((constructor)) static void bst_trace_start(void) {
    g_trace_log = getenv("BST_TRACE_LOG");
    if (g_trace_log != NULL) {
        resolve_all();
    }
    g_element = getenv("BST_TRACE_ELEMENT");
    g_invocation = getenv("BST_TRACE_INVOCATION");
    /* Non-empty, not merely set: `BST_TRACE_OPENS=` in an env block is
     * how a caller turns a feature *off*, and getenv returns "" for it. */
    const char *opens = getenv("BST_TRACE_OPENS");
    g_record_opens = (opens != NULL && opens[0] != '\0');
    if (g_record_opens && g_trace_log != NULL) {
        int saved = errno;
        map_seen_table(getenv("BST_TRACE_OPENS_SEEN"), getenv("BST_TRACE_OPENS_REFUSED"));
        void *page = mmap(NULL, sizeof(*g_family), PROT_READ | PROT_WRITE, MAP_SHARED | MAP_ANONYMOUS, -1, 0);
        if (page != MAP_FAILED) {
            g_family = page;
            g_family->patience = 10000 * OPEN_TRIES;
        }
        errno = saved;
    }
    g_pid = getpid();
    g_first.pid = g_pid;
    g_first.img = fresh_img();
    g_first.pidns = my_pidns();
#ifndef HOOK_PID_ONLY /* a test builds the pre-4.14 kernel's fallback */
    void *page = mmap(NULL, (size_t)sysconf(_SC_PAGESIZE), PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
    if (page != MAP_FAILED && madvise(page, (size_t)sysconf(_SC_PAGESIZE), MADV_WIPEONFORK) == 0) {
        g_mark = (volatile int *)page;
        g_mark[MARK_PROCESS] = 1;
        g_slot = (struct window **)((char *)page + 64);
        *g_slot = &g_first;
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
            record_open(exe, CALLED_AT);
        }
    }
    /* No rusage on START: a process that has just been exec'd has
     * consumed no CPU worth recording, and emitting a near-zero value
     * would invite it being read as a measurement. */
    read_jobserver_auth();
    if (g_trace_log != NULL) {
        read_start();
    }
    write_trace_line("START", 0);
    if (g_trace_log != NULL) {
        int saved = errno;
        __atomic_store_n(&g_began_ok, take_snap(&g_began, 1), __ATOMIC_RELEASE);
        errno = saved;
    }
}

__attribute__((destructor)) static void bst_trace_end(void) {
    /* UX-1620: a fork child that exits writes no END */
    if (g_trace_log != NULL && is_mine(MARK_PROCESS, g_pid) && !traps_again((char *)__builtin_frame_address(0), AN_END) && !t_exiting++) {
        /* not pid 1: a CLONE_VM|CLONE_NEWPID child, pid 1 too, would write its parent's words */
        write_end(!__atomic_load_n(&g_threaded, __ATOMIC_ACQUIRE) && g_pid != 1 && one_thread());
    }
    leave_window();
}
