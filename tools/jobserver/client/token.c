/* UX-1512: bga-token, the jobserver client a token-holding wrapper execs.
 *
 * `bga-token run --tool T --cap N --budget-ms M -- wrapper args...`: the
 * wrapper keeps the argv work in shell and execs this in its own pid. It
 * takes up to N tokens from the pool `MAKEFLAGS` names, appends `acquire`,
 * forks the wrapper again with `BGA_TOKEN_GRANT=T:<this pid>:<width>`, waits
 * for it, appends `release`, then writes back exactly the bytes it read.
 * Every catchable signal whose default kills (`caught`, the realtime ones)
 * and CHLD stay blocked from the first instruction to exit, so no signal
 * lands between a read and its row or between a row and its bytes: one that
 * arrives is forwarded to the tool and re-raised once the books close. The
 * rows and their order are docs/design/jobserver-protocol.md;
 * static, like the spine, because a sandbox may have no dynamic loader.
 *
 * UX-1543: `relay N -- make ...` runs make on a pipe of its own backed by
 * the parent pool, at most N-1 tokens (adaptive: more while the parent has
 * one idle and the memory gate is green), one row per parent token; `as
 * NAME -- cmd` execs cmd with argv[0] NAME. UX-1516: `check` prints the
 * auth `run` would judge, its verdict and the gate, and takes no token.
 * UX-1853: `relay --attach POOL --ctl FD [--done FD] --life FD` runs the same relay on a pool a make minted.
 * UX-1859: `gate NAME -- PATH` exits 0 when jsgate.so, in a probe of PATH, says it would gate that make.
 * UX-1517: an `acquire` row carries `want`, `got` and `wait_s`, on CLOCK_MONOTONIC. UX-1651: `dtlto JSON` is
 * lld's ThinLTO distributor: a backend per slot lld holds, one more per token, one row pair per token; UX-3180: or on
 * the build farm, by the project's own trexe, on a seat of bga's lender.
 * UX-3182: `lend -- recc CC ...` asks bga's lender for a loan while recc's Execute() runs; it moves no token itself.
 */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <ftw.h>
#include <inttypes.h>
#include <limits.h>
#include <poll.h>
#include <sched.h>
#include <signal.h>
#include <stdarg.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <sys/prctl.h>
#include <sys/resource.h>
#include <sys/signalfd.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/syscall.h>
#include <sys/sysmacros.h>
#include <sys/types.h>
#include <sys/un.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

#include "trust.h"

/* glibc 2.17 (manylinux2014) has both; the fallbacks keep an older header building. */
#ifndef O_CLOEXEC
#define O_CLOEXEC 02000000
#endif
#ifndef SIGSTKFLT
#define SIGSTKFLT SIGHUP /* an arch without it: a repeat is a no-op */
#endif
#ifndef CPU_COUNT
#define CPU_COUNT(set) 1
#endif

#define CAP_MAX 999999L
#define ROW_MAX 8192
#define AUTH_MAX 512 /* the hook's `jsauth=` buffer: a longer word is no pool to either (UX-1516) */
#define BORROW_MAX 4096L /* the most tokens an adaptive relay holds at once */
#define SUBPOOL_FD 700 /* UX-1797: the lowest fd a `fifo:/proc/self/fd/N` sub-pool takes, below jsgate's 900 */
#define TICK_NS 10000000L
#define OFFER_NS INT64_C(1000000000) /* UX-2672: the longest pause between a relay's offers */
#define OFFER_TICKS 3 /* an offer's rest: past a busy scheduler's loop, inside the patch's 0.05 s grace */
#define YIELD_NS (5 * TICK_NS) /* UX-2760: how long a token is left to a waiting build */
#define HEED_NS (10 * OFFER_NS) /* UX-2760: how long a relay that gets no token heeds that build at all */
#ifndef SYS_close_range
#define SYS_close_range 436
#endif
#ifndef SYS_pwritev2
#define SYS_pwritev2 -1
#endif
#ifndef WRITE_NOWAIT
#define WRITE_NOWAIT 0x8 /* RWF_NOWAIT: pipes take it from Linux 6.5 */
#endif
#define GATE_FRESH_MS 750L /* three of PoolController's 0.25 s ticks: an older gate file reads red */

static const char *g_tool = "";
static const char *g_ledger;
static char g_pidns[256];
static char g_subpool[64]; /* UX-1543: a relay's rows name its child pipe, `dev:ino`, and its width */
static char g_fifo[64];    /* UX-1721: the FIFO its vault reads, `dev:ino`, named on each acquire and release row */
static long g_width, g_most; /* the most tokens a relay held at once */
static const char *g_make; /* UX-1856: the `attached` row's make, `pid:start:t[:r,w]` as the gate measured it */
static long g_want = -1; /* UX-1517: the next `acquire` row's demand, and its wait: */
static int64_t g_wait_ns; /* 64 bits where `long` is 32 (i686, armv7l): 2.15 s of ns wraps it */

/* A write's own SIGPIPE or SIGXFSZ, blocked here, is its errno (EPIPE, EFBIG), never a signal held for the tool. */
#define WRITE_SPLICE -1
static ssize_t quiet_pwrite(int fd, const void *buf, size_t n, int flags)
{
    sigset_t before, own;
    sigemptyset(&before);
    sigpending(&before);
    struct iovec part = {(void *)buf, n};
    ssize_t w = flags == WRITE_SPLICE ? syscall(SYS_vmsplice, fd, &part, 1L, SPLICE_F_NONBLOCK)
                : flags               ? syscall(SYS_pwritev2, fd, &part, 1L, -1L, -1L, flags)
                                      : write(fd, buf, n);
    int e = errno, s = w < 0 && e == EPIPE ? SIGPIPE : w < 0 && e == EFBIG ? SIGXFSZ : 0;
    if (s && !sigismember(&before, s)) {
        struct timespec zero = {0, 0};
        sigemptyset(&own);
        sigaddset(&own, s);
        sigtimedwait(&own, NULL, &zero);
    }
    errno = e;
    return w;
}

static ssize_t quiet_write(int fd, const void *buf, size_t n)
{
    return quiet_pwrite(fd, buf, n, 0);
}

/* UX-1517: one clock across sandboxes - a wall step never reads as a wait. */
static int64_t mono_ns(void)
{
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (int64_t)ts.tv_sec * INT64_C(1000000000) + ts.tv_nsec;
}

#define SAY_NS INT64_C(1000000000)
static int64_t g_said; /* what this process has waited for room in stderr */

static void say_nap(void)
{
    struct timespec nap = {0, 10000000}; /* never poll(): a pipe's POLLOUT is no promise of room for this line */
    int64_t began = mono_ns();
    nanosleep(&nap, NULL);
    g_said += mono_ns() - began;
}

/* `write` to a stderr that has no write which does not wait, from a child that is killed when SAY_NS is spent: a timer would be
 * the caller's own. No signal reaches the child, and its end sends none; it goes with this process, so it holds no pool fd past it. */
static ssize_t write_child(const char *line, size_t n)
{
    sigset_t all, mask;
    pid_t me = getpid();
    sigfillset(&all);
    sigprocmask(SIG_SETMASK, &all, &mask);
    long child = syscall(SYS_clone, 0L, 0L, 0L, 0L, 0L);
    if (child == 0) {
        ssize_t w = 0;
        prctl(PR_SET_PDEATHSIG, SIGKILL);
        for (; n && getppid() == me && (w = write(2, line, n)) > 0; n -= (size_t)w)
            line += w;
        syscall(SYS_exit_group, n ? 1L : 0L);
    }
    int e = errno, status = 0;
    sigprocmask(SIG_SETMASK, &mask, NULL);
    errno = e;
    if (child < 0)
        return -1;
    while (waitpid((pid_t)child, &status, __WALL | WNOHANG) == 0) {
        if (g_said >= SAY_NS)
            kill((pid_t)child, SIGKILL);
        say_nap();
    }
    errno = EIO; /* killed or refused: what it had not written is dropped */
    return WIFEXITED(status) && WEXITSTATUS(status) == 0 ? (ssize_t)n : -1;
}

/* `write` to stderr that returns EAGAIN where it would wait, whatever filled it: O_NONBLOCK on fd 2 is every other writer's
 * too, so where the kernel has no such write for it (a terminal, an older pipe) it goes through a description of its own. */
static ssize_t write_now(const struct stat *to, const char *line, size_t n)
{
    mode_t kind = to->st_mode;
    int master = S_ISCHR(kind) && to->st_rdev == makedev(5, 2); /* a pty's: a second open is another pty */
    if (S_ISSOCK(kind))
        return send(2, line, n, MSG_DONTWAIT | MSG_NOSIGNAL);
    if (S_ISREG(kind))
        return quiet_write(2, line, n);
    ssize_t w = quiet_pwrite(2, line, n, WRITE_NOWAIT);
    if (w >= 0 || errno == EAGAIN || errno == EPIPE || errno == EBADF)
        return w;
    int fd = master ? -1 : open("/proc/self/fd/2", O_WRONLY | O_NONBLOCK | O_NOCTTY | O_CLOEXEC);
    struct pollfd err = {.fd = 2, .events = POLLOUT};
    if (fd < 0 && S_ISCHR(kind)) { /* another user's terminal, as under su: asked first; another writer may fill it between */
        int room = poll(&err, 1, 0) == 1 && (err.revents & POLLOUT);
        errno = EAGAIN;
        return room && g_said < SAY_NS ? write_child(line, n) : -1; /* a line there costs a nap at the least */
    }
    if (fd < 0) { /* no /proc and a kernel before 6.5: a page the pipe keeps, so it is never written again */
        char *page = S_ISFIFO(kind) ? mmap(NULL, 4096, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0) : MAP_FAILED;
        return page == MAP_FAILED ? -1 : quiet_pwrite(2, memcpy(page, line, n), n, WRITE_SPLICE);
    }
    w = quiet_write(fd, line, n);
    close(fd);
    return w;
}

/* A line for a human. UX-3668: over its life a process waits SAY_NS in all for a stderr with no room,
 * then drops what still finds none: what a line says of a token is in the ledger too, or is the leak audit's. */
static void say(const char *fmt, ...)
{
    char line[1024];
    va_list ap;
    va_start(ap, fmt);
    int n = vsnprintf(line, sizeof line, fmt, ap);
    va_end(ap);
    struct stat to;
    if (n <= 0 || fstat(2, &to) != 0)
        return;
    size_t len = (size_t)n < sizeof line ? (size_t)n : sizeof line - 1;
    sigset_t own, before; /* a line said after the caller's mask is back ends no exit 127 with its own SIGPIPE */
    sigemptyset(&own);
    sigaddset(&own, SIGPIPE);
    sigaddset(&own, SIGXFSZ);
    sigprocmask(SIG_BLOCK, &own, &before);
    for (size_t at = 0; at < len;) {
        ssize_t w = write_now(&to, line + at, len - at); /* a socket or a terminal may take a part */
        if (w > 0)
            at += (size_t)w;
        else if (w == 0 || errno != EAGAIN || g_said >= SAY_NS)
            break;
        else
            say_nap();
    }
    sigprocmask(SIG_SETMASK, &before, NULL);
}

static void put(char *row, size_t *n, const char *s)
{
    while (*s && *n < ROW_MAX - 1)
        row[(*n)++] = *s++;
}

/* A JSON string body: an element name may hold a quote. */
static void put_json(char *row, size_t *n, const char *s)
{
    char esc[8];
    for (; *s; s++) {
        unsigned char c = (unsigned char)*s;
        if (c == '"' || c == '\\') {
            esc[0] = '\\';
            esc[1] = (char)c;
            esc[2] = 0;
            put(row, n, esc);
        } else if (c < 0x20) {
            snprintf(esc, sizeof esc, "\\u%04x", c);
            put(row, n, esc);
        } else if (*n < ROW_MAX - 1) {
            row[(*n)++] = (char)c;
        }
    }
}

/* UX-1643: one byte beside the ledger per landed `acquire` row, so a truncate that erases an unread row is counted;
 * a byte refused costs the count alone, which reads low and is never read as an erasure. */
static void count_acquire(void)
{
    char path[PATH_MAX];
    if (snprintf(path, sizeof path, "%s.acquires", g_ledger) >= (int)sizeof path)
        return;
    int fd = open(path, O_WRONLY | O_APPEND | O_CREAT | O_CLOEXEC | O_NONBLOCK | O_NOFOLLOW, 0666);
    if (fd < 0)
        return;
    struct stat st;
    if (fstat(fd, &st) == 0 && S_ISREG(st.st_mode))
        (void)quiet_write(fd, ".", 1);
    close(fd);
}

/* One row framed `\n{...}\n`, one O_APPEND write: 0 when it landed through its `}` (or there is no ledger),
 * -1 and errno when it was refused. A shorter write (errno 0: its cause is the next row's to name) is a prefix no
 * reader parses; the next row's `\n` isolates it. */
static int ledger_row(const char *kind, long tokens)
{
    if (!g_ledger || !*g_ledger)
        return 0;
    struct timespec ts;
    if (clock_gettime(CLOCK_REALTIME, &ts) != 0)
        ts.tv_sec = ts.tv_nsec = 0;
    char row[ROW_MAX], num[96];
    size_t n = 0;
    put(row, &n, "\n{\"event\":\"");
    put(row, &n, kind);
    put(row, &n, "\",\"tool\":\"");
    put_json(row, &n, g_tool);
    snprintf(num, sizeof num, "\",\"pid\":%ld,\"tokens\":%ld", (long)getpid(), tokens);
    put(row, &n, num);
    if (g_want >= 0 && g_wait_ns >= 0 && strcmp(kind, "acquire") == 0) { /* a clock gone back: no wait, not 0 */
        snprintf(num, sizeof num, ",\"want\":%ld,\"got\":%ld,\"wait_s\":%" PRId64 ".%09" PRId64, g_want, tokens,
                 g_wait_ns / INT64_C(1000000000), g_wait_ns % INT64_C(1000000000));
        put(row, &n, num);
    }
    snprintf(num, sizeof num, ",\"t\":%" PRId64 ".%09ld,\"inv\":\"", (int64_t)ts.tv_sec, (long)ts.tv_nsec);
    put(row, &n, num);
    const char *inv = getenv("BST_TRACE_INVOCATION");
    put_json(row, &n, inv ? inv : "");
    put(row, &n, "\",\"pidns\":\"");
    put_json(row, &n, g_pidns);
    put(row, &n, "\"");
    char me[32]; /* UX-1534: `_common.sh` exports `pid:starttime`; an ancestor's pid, or no number, writes none */
    snprintf(me, sizeof me, "%ld:", (long)getpid());
    const char *start = getenv("BGA_TOKEN_START");
    const char *digits = start && strncmp(start, me, strlen(me)) == 0 ? start + strlen(me) : "";
    if (*digits >= '1' && *digits <= '9' && strlen(digits) < 19 && strspn(digits, "0123456789") == strlen(digits)) {
        put(row, &n, ",\"start\":");
        put(row, &n, digits);
    }
    if (*g_fifo && (strcmp(kind, "acquire") == 0 || strcmp(kind, "release") == 0)) {
        put(row, &n, ",\"fifo\":\"");
        put(row, &n, g_fifo);
        put(row, &n, "\"");
    }
    if (g_make && strcmp(kind, "attached") == 0) {
        put(row, &n, ",\"make\":\"");
        put(row, &n, g_make);
        put(row, &n, "\"");
    }
    put(row, &n, ",\"element\":\"");
    const char *element = getenv("BST_TRACE_ELEMENT");
    put_json(row, &n, element ? element : "");
    if (*g_subpool) {
        put(row, &n, "\",\"subpool\":\"");
        put(row, &n, g_subpool);
        snprintf(num, sizeof num, "\",\"width\":%ld,\"held\":%ld}\n", g_width, g_most);
        put(row, &n, num);
    } else {
        put(row, &n, "\"}\n");
    }
    if (n >= ROW_MAX - 1) {
        errno = E2BIG;
        return -1;
    }
    /* A link is followed (the ledger may be one), but only to a regular file: a FIFO the sandbox linked here is
     * the vault or no reader at all, and a row written into it mints tokens or blocks (UX-1528 review 3). */
    int fd = open(g_ledger, O_WRONLY | O_APPEND | O_CREAT | O_CLOEXEC | O_NONBLOCK, 0666);
    if (fd < 0)
        return -1;
    struct stat st;
    if (fstat(fd, &st) != 0 || !S_ISREG(st.st_mode)) {
        close(fd);
        errno = EINVAL;
        return -1;
    }
    ssize_t w = quiet_write(fd, row, n);
    int why = w < 0 ? errno : 0;
    close(fd);
    if (w < (ssize_t)n - 1) {
        errno = why;
        return -1;
    }
    if (strcmp(kind, "acquire") == 0)
        count_acquire();
    return 0;
}

/* UX-1864: field 22 of `path`'s stat line, which must be `pid`'s (in state `want` under `ppid` when `want` is
 * set), less this time namespace's boottime offset (USER_HZ 100); 0 unread, another's or part of a tick. */
static uint64_t proc_start(const char *path, long pid, char want, long ppid)
{
    char stat[1024], offsets[256];
    int fd = open(path, O_RDONLY | O_CLOEXEC);
    ssize_t n = fd < 0 ? -1 : read(fd, stat, sizeof stat - 1);
    if (fd >= 0)
        close(fd);
    stat[n > 0 ? n : 0] = 0;
    char *at;
    const char *p = strrchr(stat, ')');
    if (n <= 0 || strtol(stat, &at, 10) != pid || *at != ' ' || !p || p[1] != ' ')
        return 0;
    p += 2;
    if (want && (p[0] != want || p[1] != ' ' || strtol(p + 2, &at, 10) != ppid || *at != ' '))
        return 0;
    for (int field = 3; field < 22; field++)
        if (!(p = strchr(p, ' ')) || !*++p)
            return 0;
    if (*p < '0' || *p > '9')
        return 0;
    errno = 0;
    uint64_t start = (uint64_t)strtoull(p, &at, 10);
    if (errno || *at != ' ')
        return 0;
    int64_t sec = 0, nsec = 0;
    fd = open("/proc/self/timens_offsets", O_RDONLY | O_CLOEXEC);
    n = fd < 0 ? -1 : read(fd, offsets, sizeof offsets - 1);
    if (fd >= 0)
        close(fd);
    offsets[n > 0 ? n : 0] = 0;
    const char *line = n > 0 ? strstr(offsets, "boottime ") : NULL;
    if (line) {
        char *end;
        sec = strtoll(line + 9, &at, 10);
        nsec = strtoll(at, &end, 10);
        if (at == line + 9 || end == at)
            return 0;
    }
    int64_t ticks = sec * 100 + nsec / 10000000;
    if (nsec % 10000000 || (ticks > 0 && (uint64_t)ticks >= start))
        return 0;
    return start - (uint64_t)ticks;
}

/* A zombie child's start, read before it is reaped; 0 when this /proc is not this namespace's. */
static uint64_t child_start(pid_t child)
{
    char path[48];
    if (!proc_start("/proc/self/stat", getpid(), 0, 0))
        return 0;
    snprintf(path, sizeof path, "/proc/%ld/stat", (long)child);
    return proc_start(path, child, 'Z', getpid());
}

/* UX-1658: the hook's END is a destructor, so a child that leaves by a signal writes none, and one that leaves by
 * `_exit` (lld) a reading at most (UX-4321); its reaper writes one in the hook's line shape. The tracer takes it only
 * for a record still open. `peak_kb` is the larger of its own peak and its reaped children's (UX-3044), 0 unread. */
static void trace_end(pid_t pid, pid_t ppid, uint64_t start, long peak_kb, const char *src, const char *how)
{
    const char *log = getenv("BST_TRACE_LOG");
    struct timespec ts;
    if (!log || !*log || pid <= 0 || clock_gettime(CLOCK_MONOTONIC, &ts) != 0)
        return;
    const char *element = getenv("BST_TRACE_ELEMENT"), *inv = getenv("BST_TRACE_INVOCATION");
    element = element ? element : "unknown"; /* the hook's defaults: a key it shares */
    inv = inv ? inv : "none";
    static const char inv_key[] = " inv=", tail[] = " argv=unread cmd=\n";
    char start_word[32] = "", peak_word[32] = "", words[128], line[ROW_MAX];
    if (start)
        snprintf(start_word, sizeof start_word, " start=%" PRIu64, start);
    if (peak_kb > 0)
        snprintf(peak_word, sizeof peak_word, " maxrss_kb=%ld", peak_kb);
    int words_len = snprintf(words, sizeof words, "%s src=%s exit=%s%s", peak_word, src, how, start_word);
    int fixed = snprintf(line, sizeof line, "END pid=%ld ppid=%ld ts=%" PRId64 ".%09ld element=", (long)pid,
                         (long)ppid, (int64_t)ts.tv_sec, (long)ts.tv_nsec);
    if (fixed <= 0 || words_len <= 0 || words_len >= (int)sizeof words)
        return;
    size_t need = (size_t)fixed + (sizeof inv_key - 1) + (size_t)words_len + (sizeof tail - 1);
    if (need >= sizeof line)
        return;
    /* UX-1865: past the line, cut as the hook's UX-1564 head does: the invocation to the room, the element after. */
    size_t room = sizeof line - 1 - need, inv_kept = strnlen(inv, room), kept = strnlen(element, room - inv_kept);
    size_t n = (size_t)fixed;
    memcpy(line + n, element, kept);
    n += kept;
    memcpy(line + n, inv_key, sizeof inv_key - 1);
    n += sizeof inv_key - 1;
    memcpy(line + n, inv, inv_kept);
    n += inv_kept;
    memcpy(line + n, words, (size_t)words_len);
    n += (size_t)words_len;
    memcpy(line + n, tail, sizeof tail - 1);
    n += sizeof tail - 1;
    int fd = open(log, O_WRONLY | O_APPEND | O_CREAT | O_CLOEXEC | O_NONBLOCK, 0644);
    if (fd < 0)
        return;
    struct stat st;
    if (fstat(fd, &st) == 0 && S_ISREG(st.st_mode))
        (void)quiet_write(fd, line, n);
    close(fd);
}

static void copy_over(pid_t pid);

/* UX-1864: an exited child (`who`, or any at 0) seen by waitid(WNOWAIT), its `src=reap` END written while its pid
 * and /proc entry are still its own, then reaped into `status`: its pid, 0 none ready (WNOHANG), -1 errno. */
static pid_t reap(pid_t who, int options, int *status)
{
    siginfo_t si;
    memset(&si, 0, sizeof si);
    long used[36] = {0}; /* the raw call, for the rusage glibc's waitid leaves out: the kernel's own, two pairs of longs */
    const int maxrss = 4; /* and then this; libc's struct is another one on 32 bits with a 64-bit time_t */
    if (syscall(SYS_waitid, who ? P_PID : P_ALL, who, &si, WEXITED | WNOWAIT | options, used) != 0) {
        if (errno == EINTR || errno == ECHILD)
            return -1;
        struct rusage peak;
        pid_t done; /* a filter refuses waitid: reap by wait4 as before UX-1864, the END with no start */
        while ((done = wait4(who ? who : -1, status, options, &peak)) < 0 && errno == EINTR)
            ;
        if (done > 0) {
            char how[32];
            if (WIFSIGNALED(*status))
                snprintf(how, sizeof how, "signal:%d", WTERMSIG(*status));
            else
                snprintf(how, sizeof how, "%d", WIFEXITED(*status) ? WEXITSTATUS(*status) : -1);
            trace_end(done, getpid(), 0, peak.ru_maxrss, "reap", how);
        }
        return done;
    }
    if (si.si_pid == 0)
        return 0;
    const char *log = getenv("BST_TRACE_LOG");
    if (log && *log) {
        char how[32];
        if (si.si_code == CLD_KILLED || si.si_code == CLD_DUMPED)
            snprintf(how, sizeof how, "signal:%d", si.si_status);
        else
            snprintf(how, sizeof how, "%d", si.si_code == CLD_EXITED ? si.si_status : -1);
        trace_end(si.si_pid, getpid(), child_start(si.si_pid), used[maxrss], "reap", how);
    }
    copy_over(si.si_pid);
    while (waitpid(si.si_pid, status, 0) < 0)
        if (errno != EINTR)
            return -1;
    return si.si_pid;
}

static int same_fifo(const struct stat *a, const struct stat *b)
{
    return a->st_dev == b->st_dev && a->st_ino == b->st_ino;
}

static int parse_int(const char *s, const char *end, long max, long *out)
{
    long v = 0;
    if (s == end)
        return -1;
    for (; s < end; s++) {
        if (*s < '0' || *s > '9' || v > (max - (*s - '0')) / 10)
            return -1;
        v = v * 10 + (*s - '0');
    }
    *out = v;
    return 0;
}

static int parse_pair(const char *auth, int *r, int *w)
{
    const char *comma = strchr(auth, ',');
    long a, b;
    if (!comma || parse_int(auth, comma, INT_MAX, &a) || parse_int(comma + 1, comma + strlen(comma), INT_MAX, &b))
        return -1;
    *r = (int)a;
    *w = (int)b;
    return 0;
}

/* UX-1516: token_check's verdicts by number, as `check` names them; 0 is trusted. */
static const char *const REFUSAL[] = {"trusted",    "no auth",   "malformed auth", "missing fifo",
                                      "not a fifo", "closed fd", "not a pipe",     "unrelated pipe pair",
                                      "reopen failed", "auth too long", "wrong end"};
enum { TRUSTED, NO_AUTH, MALFORMED, MISSING_FIFO, NOT_FIFO, CLOSED_FD, NOT_PIPE, UNRELATED_PAIR, REOPEN_FAILED,
       TOO_LONG, WRONG_END };
static int g_auth_long; /* last_auth found a last word of AUTH_MAX bytes or more */

/* UX-1797: a `fifo:/proc/self/fd/N` auth names this process's fd N, so it must be the pipe its relay named. */
static int relays_pipe(const struct stat *id)
{
    const char *relay = getenv("BGA_TOKEN_RELAY"), *at = relay ? strchr(relay, '@') : NULL;
    char have[48];
    if (!at)
        return 1;
    snprintf(have, sizeof have, "%" PRIu64 ":%" PRIu64, (uint64_t)id->st_dev, (uint64_t)id->st_ino);
    return strcmp(at + 1, have) == 0;
}

/* The one trust rule (UX-1452, UX-2059): one FIFO, a pair by trust.h's pair_trusted; `id` is that FIFO. */
static int token_check(const char *auth, struct stat *id)
{
    if (strncmp(auth, "fifo:", 5) == 0) {
        if (!auth[5])
            return MALFORMED;
        if (stat(auth + 5, id) != 0)
            return MISSING_FIFO;
        if (!S_ISFIFO(id->st_mode))
            return NOT_FIFO;
        return strncmp(auth + 5, "/proc/self/fd/", 14) == 0 && !relays_pipe(id) ? UNRELATED_PAIR : TRUSTED;
    }
    int r, w;
    struct stat ws;
    if (parse_pair(auth, &r, &w))
        return MALFORMED;
    if (fstat(r, id) || fstat(w, &ws))
        return CLOSED_FD;
    if (!S_ISFIFO(id->st_mode) || !S_ISFIFO(ws.st_mode))
        return NOT_PIPE;
    if (!pool_same(id, &ws))
        return UNRELATED_PAIR;
    return pair_trusted(r, w, id, &ws, fcntl(r, F_GETFL), fcntl(w, F_GETFL)) ? TRUSTED : WRONG_END;
}

/* UX-2059: `relay --attach`'s pool is make's own, named by the gate from the fd make wrote its seed to: identity alone. */
static int attach_check(const char *spec, struct stat *id)
{
    int r, w;
    struct stat ws;
    if (strncmp(spec, "fifo:", 5) == 0)
        return token_check(spec, id);
    if (parse_pair(spec, &r, &w))
        return MALFORMED;
    if (fstat(r, id) || fstat(w, &ws))
        return CLOSED_FD;
    return pool_same(id, &ws) ? TRUSTED : NOT_PIPE;
}

/* UX-1855: a ledger books only the pool the shim injected, `BST_TRACE_JOBSERVER_POOL=dev:ino`; any other is a copy
 * whose tokens are its make's, so no row names them and the audit refunds none. Unset or empty: every trusted pool
 * books, as before the shim named one (an older shim, a harness). A value that is no `dev:ino` matches no pool. */
static void book_injected_only(const struct stat *id)
{
    const char *want = getenv("BST_TRACE_JOBSERVER_POOL");
    char have[48];
    snprintf(have, sizeof have, "%" PRIu64 ":%" PRIu64, (uint64_t)id->st_dev, (uint64_t)id->st_ino);
    if (want && *want && strcmp(want, have) != 0)
        g_ledger = NULL;
}

/* An fd on 0-2 moved to the lowest free fd >= 3, close-on-exec, the old one closed; -1 when none is free. */
static int above_stdio(int fd)
{
    if (fd < 0 || fd > 2)
        return fd;
    int moved = fcntl(fd, F_DUPFD_CLOEXEC, 3);
    close(fd);
    return moved;
}

/* A fresh description of the checked FIFO (UX-1337: never the one make shares), or -1 if it is not that FIFO. */
static int vault_open(const char *auth, const struct stat *id)
{
    char path[64];
    const char *p = auth + 5;
    int r, w;
    if (strncmp(auth, "fifo:", 5) != 0) {
        if (parse_pair(auth, &r, &w))
            return -1;
        snprintf(path, sizeof path, "/proc/self/fd/%d", r);
        p = path;
    }
    int fd = open(p, O_RDWR | O_NONBLOCK | O_CLOEXEC);
    struct stat st;
    if (fd < 0)
        return -1;
    if (fstat(fd, &st) != 0 || !same_fifo(&st, id)) {
        close(fd);
        return -1;
    }
    snprintf(g_fifo, sizeof g_fifo, "%" PRIu64 ":%" PRIu64, (uint64_t)st.st_dev, (uint64_t)st.st_ino);
    return above_stdio(fd);
}

/* The value of the last `--jobserver-auth=` or `--jobserver-fds=` word, as make's own clients read it. */
static const char *last_auth(const char *flags, char *out, int *fds)
{
    const char *found = NULL, *word;
    size_t len = 0;
    while ((word = flag_word(&flags))) {
        if (flags - word == 2 && word[0] == '-' && word[1] == '-')
            break; /* make's command-line variables follow: a value is never an auth (UX-1543) */
        size_t skip = 0;
        if (strncmp(word, "--jobserver-auth=", 17) == 0)
            skip = 17;
        else if (strncmp(word, "--jobserver-fds=", 16) == 0)
            skip = 16;
        if (skip) {
            found = word + skip;
            len = (size_t)(flags - found);
            if (fds)
                *fds = skip == 16;
        }
    }
    g_auth_long = found && len >= AUTH_MAX;
    if (!found || len >= AUTH_MAX || !plain_word(found, len))
        return NULL;
    memcpy(out, found, len);
    out[len] = 0;
    return out;
}

static long count_or(const char *s, long max, long fallback)
{
    long v;
    return s && parse_int(s, s + strlen(s), max, &v) == 0 && v > 0 ? v : fallback;
}

static long cpus(void)
{
    cpu_set_t set;
    if (sched_getaffinity(0, sizeof set, &set) == 0 && CPU_COUNT(&set) > 0)
        return CPU_COUNT(&set);
    long n = sysconf(_SC_NPROCESSORS_ONLN);
    return n > 0 ? n : 1;
}

static int64_t mono_ms(void)
{
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (int64_t)ts.tv_sec * 1000 + ts.tv_nsec / 1000000;
}

/* Up to `cap` bytes in one read, waiting at most `budget` ms for the first; another client's win is a retry.
 * `g_wait_ns` is first poll to the read that took them, or to the deadline. */
static long take(int fd, char *buf, long cap, long budget)
{
    int64_t start = mono_ns(), deadline = mono_ms() + budget;
    g_want = cap;
    for (;;) {
        int64_t left = deadline - mono_ms();
        g_wait_ns = mono_ns() - start;
        if (left < 0)
            return 0;
        struct pollfd p = {fd, POLLIN, 0};
        int r = poll(&p, 1, left > INT_MAX ? INT_MAX : (int)left);
        if (r < 0 && errno != EINTR)
            return 0;
        if (r <= 0)
            continue;
        ssize_t n = read(fd, buf, (size_t)cap);
        g_wait_ns = mono_ns() - start;
        if (n > 0)
            return n;
        if (n == 0 || (errno != EAGAIN && errno != EINTR))
            return 0;
    }
}

static int give_back(int fd, const char *buf, long n)
{
    int tries = 0;
    while (n > 0) {
        ssize_t w = write(fd, buf, (size_t)n);
        if (w > 0) {
            buf += w;
            n -= w;
        } else if (w < 0 && errno == EAGAIN && tries++ < 100) {
            struct pollfd p = {fd, POLLOUT, 0};
            poll(&p, 1, 100);
        } else if (!(w < 0 && errno == EINTR)) {
            return -1;
        }
    }
    return 0;
}

/* A held signal other than CHLD, consumed, or 0. */
static int pending(const sigset_t *catch)
{
    sigset_t only = *catch;
    struct timespec zero = {0, 0};
    sigdelset(&only, SIGCHLD);
    int s = sigtimedwait(&only, NULL, &zero);
    return s > 0 ? s : 0;
}

/* UX-1861: this pid's own END, for the wrapper START that exec'd into the static token; exec keeps its start. */
static void trace_self(const char *how)
{
    const char *log = getenv("BST_TRACE_LOG");
    if (log && *log) /* untraced: no syscall after the last look for a signal */
        trace_end(getpid(), getppid(), proc_start("/proc/self/stat", getpid(), 0, 0), 0, "self", how);
}

static void reraise(int sig)
{
    sigset_t one;
    char how[32];
    snprintf(how, sizeof how, "signal:%d", sig);
    trace_self(how);
    signal(sig, SIG_DFL);
    kill(getpid(), sig);
    sigemptyset(&one);
    sigaddset(&one, sig);
    sigprocmask(SIG_UNBLOCK, &one, NULL);
    _exit(128 + sig);
}

/* A signal ignored on entry stays ignored, as a shell's trap left it (nohup's HUP). */
static void hold(sigset_t *set, int sig)
{
    struct sigaction sa;
    if (sigaction(sig, NULL, &sa) == 0 && sa.sa_handler != SIG_IGN)
        sigaddset(set, sig);
}

static int usage(void)
{
    say("usage: bga-token run --tool T --cap N --budget-ms M -- command [args...]\n"
          "       bga-token relay N [--mode ceiling|adaptive] [--style fifo|pair] [--argv0 NAME] -- command [args...]\n"
          "       bga-token relay --attach R,W|fifo:PATH --ctl FD [--done FD] --life FD\n"
          "       bga-token as NAME [--hold] -- command [args...]\n"
          "       bga-token check\n"
          "       bga-token gate NAME -- PATH\n"
          "       bga-token dtlto [--slots=N] [--cap=N] [--compiler=PATH] [--submit-ms=N] JSON\n"
          "       bga-token lend -- recc command [args...]\n");
    return 2;
}

/* UX-1543: a relay's books. `bytes` are the parent tokens it holds, as read. */
struct relay {
    int vault, own, audited, adaptive, quiet;
    long width, held, cap, floor;
    int64_t want_since; /* the first step that found demand unmet, or 0 */
    int64_t offer_at, offer_gap; /* UX-2672: no offer before the first; the pause the last one earned */
    int64_t rests_since, heeds_since, deaf_until; /* UX-2760: relay_yields' clocks */
    int offered, refused; /* ticks an offered token may still rest in the vault; the last acquire row was refused */
    char reads[48];       /* fdinfo of the fd a make jsgate may not be in reads its pool from; "" when it cannot block */
    char *bytes;
    const char *gate;
};

static long readable(int fd)
{
    int n = 0;
    return ioctl(fd, FIONREAD, &n) == 0 && n > 0 ? n : 0;
}

static const char *const GATE[] = {"none", "green", "missing", "red", "stale"};
enum { GATE_NONE, GATE_GREEN, GATE_MISSING, GATE_RED, GATE_STALE };

/* The controller's memory gate: no gate named is no controller (the pool alone caps); a named one is green only
 * when a regular file says `green` and was written within GATE_FRESH_MS. `age` is its age in ms when read. */
static int gate_state(const char *path, int64_t *age)
{
    char buf[8] = {0};
    struct stat st;
    struct timespec now;
    if (!path || !*path)
        return GATE_NONE;
    int fd = open(path, O_RDONLY | O_NONBLOCK | O_CLOEXEC);
    if (fd < 0)
        return GATE_MISSING;
    ssize_t n = fstat(fd, &st) == 0 && S_ISREG(st.st_mode) ? read(fd, buf, sizeof buf - 1) : -1;
    close(fd);
    if (n < 0 || clock_gettime(CLOCK_REALTIME, &now) != 0)
        return GATE_MISSING;
    *age = ((int64_t)now.tv_sec - st.st_mtim.tv_sec) * 1000 + (now.tv_nsec - st.st_mtim.tv_nsec) / 1000000;
    if (n < 5 || strncmp(buf, "green", 5) != 0)
        return GATE_RED;
    return *age >= -GATE_FRESH_MS && *age <= GATE_FRESH_MS ? GATE_GREEN : GATE_STALE;
}

static int gate_green(const char *path)
{
    int64_t age = 0;
    int state = gate_state(path, &age);
    return state == GATE_NONE || state == GATE_GREEN;
}

/* UX-2760: `<gate>.waits` reads `1` while a patched bst's ready build under its floor waits for a token. Only on the
 * pool the ledger books (a nested relay's parent is a pipe bst never reads). `lower` writes `0` instead. */
static int build_waits(const struct relay *r, int lower)
{
    char path[PATH_MAX], c = 0;
    struct stat st;
    if (!g_ledger || !r->gate || !*r->gate || snprintf(path, sizeof path, "%s.waits", r->gate) >= (int)sizeof path)
        return 0;
    int fd = open(path, (lower ? O_WRONLY : O_RDONLY) | O_NONBLOCK | O_NOFOLLOW | O_CLOEXEC);
    int said = fd >= 0 && fstat(fd, &st) == 0 && S_ISREG(st.st_mode) &&
               (lower ? pwrite(fd, "0", 1, 0) == 1 : read(fd, &c, 1) == 1 && c == '1');
    if (fd >= 0)
        close(fd);
    return said;
}

/* UX-2760: 1 while the relay leaves the vault to that build. A token nobody took for YIELD_NS ends it: the byte is stale
 * or bst busy, and is lowered for every relay (a live bst says it again at its next refusal). HEED_NS with no token for
 * this relay ends it here alone. Either way it is not heard here for OFFER_NS, so no byte starves a make. */
static int relay_yields(struct relay *r)
{
    int64_t now = mono_ns();
    if (now < r->deaf_until || !build_waits(r, 0)) {
        r->rests_since = r->heeds_since = 0;
        return 0;
    }
    if (!r->heeds_since)
        r->heeds_since = now;
    if (readable(r->vault) == 0)
        r->rests_since = 0;
    else if (!r->rests_since)
        r->rests_since = now;
    int stale = r->rests_since && now - r->rests_since >= YIELD_NS;
    if (stale || now - r->heeds_since >= HEED_NS) {
        if (stale)
            build_waits(r, 1);
        r->deaf_until = now + OFFER_NS;
        r->rests_since = r->heeds_since = 0;
        return 0;
    }
    return 1;
}

/* Past N only while the parent has an idle token and the gate is green (adaptive). After the relay sent a
 * borrowed token home the vault's idle count includes it: only a count above that floor is someone else's. */
static int relay_borrows(struct relay *r)
{
    long idle = r->adaptive && r->held < r->cap ? readable(r->vault) : 0;
    if (r->quiet && idle > r->floor)
        r->quiet = 0;
    else if (r->quiet && idle < r->floor)
        r->floor = idle;
    return !r->quiet && idle > 0 && gate_green(r->gate);
}

/* One token home: its `release` row, then the parent byte it was read as (UX-1460's order). */
static void relay_give(struct relay *r)
{
    char c = r->bytes[--r->held];
    if (ledger_row("release", 1) != 0 && r->audited) {
        say("bga: %s: the release row was refused; 1 token left to the leak audit\n", g_tool);
    } else if (give_back(r->vault, &c, 1) != 0) {
        say("bga: %s: 1 token could not be written back\n", g_tool);
    }
}

/* UX-1933: said once a process: with no row no token is taken, so its tool stays as wide as what it already holds. Never
 * a stall, nor tokens: a stderr with no room is asked again at the next refusal, and one that is the vault never written. */
static void say_refused(int why, int vault, long now)
{
    static int said;
    struct stat a, b;
    char line[1024];
    if (said || !why || fstat(2, &a) != 0 || fstat(vault, &b) != 0 || (a.st_dev == b.st_dev && a.st_ino == b.st_ino))
        return;
    int n = snprintf(line, sizeof line,
                     "bga: %s: the ledger %.200s refuses rows (errno %d: %s), so no token is taken: %ld at once until it accepts one\n",
                     g_tool, g_ledger, why, strerror(why), now);
    if (n > 0)
        said = write_now(&a, line, (size_t)n < sizeof line ? (size_t)n : sizeof line - 1) > 0;
}

/* One parent token: read, its `acquire` row, then a copy into the child pipe; a refused row sends it home. */
static void relay_take(struct relay *r)
{
    char c;
    if (r->held >= r->cap)
        return; /* unreachable from relay_step: it takes only below N-1, or borrowing below cap */
    if (!r->want_since)
        r->want_since = mono_ns();
    if (read(r->vault, &c, 1) != 1)
        return;
    g_want = 1;
    g_wait_ns = mono_ns() - r->want_since;
    long most = g_most; /* the row counts its own token, unless it is refused */
    g_most = r->held + 1 > g_most ? r->held + 1 : g_most;
    r->refused = ledger_row("acquire", 1) != 0;
    if (r->refused) { /* the token went home: the demand is still unmet, its wait runs on */
        int why = errno;
        g_most = most;
        if (give_back(r->vault, &c, 1) != 0)
            say("bga: %s: 1 token could not be written back\n", g_tool);
        say_refused(why, r->vault, r->held + 1);
        return;
    }
    r->want_since = 0;
    r->bytes[r->held++] = c;
    if (give_back(r->own, &c, 1) != 0)
        relay_give(r);
    int64_t first = mono_ns() + 2 * TICK_NS; /* make reads this copy before an offer may */
    r->offer_at = r->offer_at > first ? r->offer_at : first;
}

/* UX-2672: a make that would block in read() of its pool reaps nothing while it waits, its children's tokens held: an
 * offer takes the byte its pselect saw. Upstream 4.2 reads so where no jsgate reads for it. A flag /proc does not show
 * is taken for one that blocks. */
static int make_blocks(const char *fdinfo)
{
    char buf[256];
    if (!*fdinfo)
        return 0;
    int fd = open(fdinfo, O_RDONLY | O_CLOEXEC);
    ssize_t n = fd >= 0 ? read(fd, buf, sizeof buf - 1) : -1;
    close(fd);
    buf[n > 0 ? n : 0] = 0;
    const char *flags = strstr(buf, "flags:");
    return !flags || !(strtol(flags + 6, NULL, 8) & O_NONBLOCK);
}

/* UX-2672: a copy won from make goes home for another waiter. A refused row puts it back: the token is still held. */
static void relay_offer(struct relay *r)
{
    char copy, c = r->bytes[r->held - 1];
    if (read(r->own, &copy, 1) != 1)
        return; /* make took it first */
    if (ledger_row("release", 1) != 0) {
        give_back(r->own, &copy, 1);
        r->offer_at = mono_ns() + OFFER_NS;
        return;
    }
    r->held--;
    r->want_since = 0; /* a token came back into the pipe, as relay_step would have seen */
    r->offered = OFFER_TICKS;
    r->rests_since = 0; /* what rests next is this offer */
    if (give_back(r->vault, &c, 1) != 0)
        say("bga: %s: 1 token could not be written back\n", g_tool);
}

/* One tick, cut short by `other`: 1 when it is readable. make's returned tokens never pass the vault, so with that
 * empty the relay waits on make's pool too, as a client would, and offers what it wins; the offer rests there for up to
 * OFFER_TICKS. Taken: the next one the sooner the more this relay holds. Left: nobody waits, and the pause doubles. */
static int relay_tick(struct relay *r, int other)
{
    int due = !r->offered && r->held > 0 && mono_ns() >= r->offer_at && readable(r->vault) == 0;
    if (due && make_blocks(r->reads)) { /* at its start a make has not set the flag yet */
        r->offer_at = mono_ns() + OFFER_NS / 16;
        due = 0;
    }
    int short_of = !r->offered && r->want_since && !r->refused && !relay_yields(r);
    struct pollfd p[3] = {{other, POLLIN, 0}, {due ? r->own : -1, POLLIN, 0}, {short_of ? r->vault : -1, POLLIN, 0}};
    int ready = poll(p, 3, (int)(TICK_NS / 1000000));
    if (r->offered) {
        int64_t twice = r->offer_gap * 2;
        int taken = readable(r->vault) == 0;
        if (!taken && --r->offered > 0)
            return ready > 0 && p[0].revents != 0;
        r->offer_gap = taken ? OFFER_NS / (r->held + 1) : twice < OFFER_NS ? twice : OFFER_NS;
        r->offer_at = mono_ns() + r->offer_gap;
        r->offered = 0;
    } else if (ready > 0 && p[1].revents & POLLIN) {
        relay_offer(r);
    }
    return ready > 0 && p[0].revents != 0;
}

/* Demand is the child pipe emptied: at most one idle token there, at most N-1 held unless borrowing. */
static void relay_step(struct relay *r)
{
    long idle = readable(r->own);
    if (r->held <= r->width - 1)
        r->quiet = 0;
    int asks = r->held >= r->width - 1 && relay_borrows(r), borrow = asks && !relay_yields(r), returned = 0;
    char sink;
    while (idle > (r->held <= r->width - 1 || borrow ? 1 : 0) && r->held > 0 && read(r->own, &sink, 1) == 1) {
        returned |= !borrow && r->held > r->width - 1 && idle == 1;
        idle--;
        relay_give(r);
    }
    if (returned) { /* a borrowed lookahead went home first: the idle token now in the vault is ours */
        r->quiet = 1;
        r->floor = readable(r->vault);
    }
    if (idle == 0 && (r->held < r->width - 1 || borrow)) {
        asks = 1;
        if (borrow || !relay_yields(r))
            relay_take(r);
        else if (!r->want_since)
            r->want_since = mono_ns();
    } else
        r->want_since = 0; /* demand met: the next wait starts when the pipe next runs dry */
    if (!asks) /* a step's own reading, never a gap in time: a throttled relay's gaps are not its rest */
        r->rests_since = 0;
    if (idle > 0) /* make has a copy left: nothing is wanted */
        r->heeds_since = 0;
}

/* UX-1910: one parent token home, behind its `release` row, or by a plain write when `rows` is 0 (an acquire the
 * holder's ledger refused: no row follows it). */
static void relay_home(struct relay *r, int rows)
{
    if (rows)
        relay_give(r);
    else if (give_back(r->vault, &r->bytes[--r->held], 1) != 0)
        say("bga: %s: 1 token could not be written back\n", g_tool);
}

/* The copies idle in the pool read back, never more than are held: how many, each one a token to send home. */
static long relay_readback(struct relay *r)
{
    char sink[256];
    ssize_t got;
    long back = 0;
    while (back < r->held && (got = read(r->own, sink, (size_t)(r->held - back < 256 ? r->held - back : 256))) > 0)
        back += got;
    return back;
}

/* UX-1910: the stop's tail, feeding nothing: a token home per copy read back, the rest once `life` hangs up (no
 * process the make forked is left to hold a copy); out at held 0, with the first caught signal. */
static int relay_tail(struct relay *r, int life, int rows, const sigset_t *catch, int sig)
{
    while (r->held > 0) {
        struct pollfd p[2] = {{r->own, POLLIN, 0}, {life, 0, 0}};
        poll(p, 2, (int)(TICK_NS / 1000000));
        for (long back = relay_readback(r); back > 0; back--)
            relay_home(r, rows);
        while ((life < 0 || (p[1].revents & (POLLHUP | POLLERR))) && r->held > 0)
            relay_home(r, rows);
        int s = pending(catch);
        sig = sig ? sig : s;
    }
    return sig;
}

/* UX-1910: stdio on /dev/null, so a relay waiting on L never holds make's stdout or stderr pipe. */
static void quiet_stdio(void)
{
    int null = open("/dev/null", O_RDWR | O_CLOEXEC);
    for (int fd = 0; fd < 3 && null >= 0; fd++)
        if (fd != null)
            dup2(null, fd);
    if (null > 2)
        close(null);
}

/* UX-1910: the holder, relay_main's detached tail. Vault, pool, life and the hand pipe at 3-6, stdio on /dev/null,
 * nothing else; `g` read (relay_main's release landed), its acquire under its own pid and start, then the tail. */
static void holder(struct relay *r, int life, int hand, const sigset_t *catch)
{
    int keep[4] = {r->vault, r->own, life, hand}, moved[4];
    for (int i = 0; i < 4; i++)
        moved[i] = fcntl(keep[i], F_DUPFD_CLOEXEC, 7);
    for (int i = 0; i < 4; i++)
        if (moved[i] < 0 || dup3(moved[i], 3 + i, O_CLOEXEC) != 3 + i)
            _exit(0); /* no `g` read: relay_main's rows are the audit's */
    quiet_stdio();
    if (syscall(SYS_close_range, 7, ~0U, 0) != 0)
        for (int fd = 7; fd < 65536; fd++)
            close(fd);
    r->vault = 3, r->own = 4;
    char g = 0, me[48];
    ssize_t k;
    while ((k = read(6, &g, 1)) < 0 && errno == EINTR)
        ;
    if (k != 1 || g != 'g')
        _exit(0); /* EOF without `g`: relay_main's rows stay open, or its release landed and the tokens are lost */
    close(6);
    snprintf(me, sizeof me, "%ld:%" PRIu64, (long)getpid(), proc_start("/proc/self/stat", getpid(), 0, 0));
    setenv("BGA_TOKEN_START", me, 1);
    g_want = -1;
    int rows = ledger_row("acquire", r->held) == 0; /* refused: held with no row, home by plain writes */
    int sig = relay_tail(r, 5, rows, catch, 0);
    if (sig)
        reraise(sig);
    _exit(0);
}

/* UX-1910: relay_main's tail after its reap. Held tokens go to a detached holder in the protocol's lose-not-mint
 * order: the holder forked, relay_main's release, `g` once that row landed, then the holder's acquire. */
static int relay_handoff(struct relay *r, int life, const sigset_t *catch)
{
    struct pollfd p = {life, 0, 0};
    int hand[2];
    for (long back = relay_readback(r); back > 0; back--)
        relay_give(r);
    if (r->held > 0 && life >= 0 && poll(&p, 1, 0) == 1 && (p.revents & (POLLHUP | POLLERR)))
        life = -1; /* nothing left to hold a copy */
    if (r->held <= 0 || life < 0 || pipe2(hand, O_CLOEXEC) != 0)
        return relay_tail(r, life, 1, catch, 0); /* no hand pipe: the tail in the foreground, J1 kept */
    pid_t mid = fork();
    if (mid == 0) {
        close(hand[1]);
        if (fork() == 0)
            holder(r, life, hand[0], catch);
        _exit(0);
    }
    close(hand[0]);
    if (mid < 0) {
        close(hand[1]);
        return relay_tail(r, life, 1, catch, 0);
    }
    while (waitpid(mid, NULL, 0) < 0 && errno == EINTR)
        ;
    long held = r->held;
    r->held = 0;
    if (ledger_row("release", held) != 0 && r->audited) {
        say("bga: %s: the release row was refused; %ld tokens left to the leak audit\n", g_tool, held);
    } else if (quiet_write(hand[1], "g", 1) != 1) {
        say("bga: %s: the holder is gone; %ld tokens lost until the sandbox exits\n", g_tool, held);
    }
    close(hand[1]);
    return 0;
}

/* An ungated make opens a `fifo:` auth read end first onto its lowest free fds: with two or more of 0-2 closed, all
 * but one get an inherited /dev/null the wrong way round (0 write-only, 1-2 read-only), so the write end lands above
 * 2, reads and writes still fail EBADF, and 4.2-4.3's -O never sees both streams gone. Left closed: 1, else 2. */
static void stdio_hold(void)
{
    int closed = 0;
    for (int k = 0; k < 3; k++)
        closed |= fcntl(k, F_GETFD) < 0 ? 1 << k : 0;
    int keep = closed & 2 ? 2 : closed & 4 ? 4 : 1;
    for (int k = 0; k < 3 && (closed & (closed - 1)); k++)
        if ((closed & ~keep) >> k & 1) {
            int null = open("/dev/null", k ? O_RDONLY : O_WRONLY);
            if (null >= 0 && null != k)
                dup2(null, k), close(null);
        }
}

/* MAKEFLAGS less every auth and -j word, plus the child pipe's auth in the spelling the parent's was given (or
 * `fifo:/proc/self/fd/SUB` when SUB >= 0), all before a `--`: what follows it is make's command-line variables. */
static char *child_flags(const char *flags, int fds, int rd, int wr, int sub)
{
    size_t room = (flags ? strlen(flags) : 0) + 64;
    char *out = malloc(room), *at = out;
    const char *vars = NULL, *word;
    if (!out)
        return NULL;
    while ((word = flag_word(&flags))) {
        if (flags - word == 2 && word[0] == '-' && word[1] == '-') {
            vars = word;
            break;
        }
        if (!strncmp(word, "--jobserver-auth=", 17) || !strncmp(word, "--jobserver-fds=", 16) ||
            !strncmp(word, "-j", 2) || !strncmp(word, "--jobs", 6))
            continue;
        at += sprintf(at, " %.*s", (int)(flags - word), word);
    }
    if (sub >= 0)
        at += sprintf(at, " --jobserver-auth=fifo:/proc/self/fd/%d", sub);
    else
        at += sprintf(at, " --jobserver-%s=%d,%d", fds ? "fds" : "auth", rd, wr);
    if (vars)
        sprintf(at, " %s", vars);
    return out;
}

static int low_fd_moved(int *fd)
{
    if (*fd >= 3)
        return 0;
    int moved = fcntl(*fd, F_DUPFD, 3);
    close(*fd);
    *fd = moved;
    return moved < 0;
}

static void restore(const sigset_t *old, const struct sigaction *chld)
{
    sigaction(SIGCHLD, chld, NULL);
    sigprocmask(SIG_SETMASK, old, NULL);
}

#define PROBE_MS 1000

/* UX-1859: the probe's write end at 900 or above, else 64 below the soft limit (jsgate.c's high()); inheritable. */
static int probe_fd(int fd)
{
    long soft = sysconf(_SC_OPEN_MAX); /* the soft RLIMIT_NOFILE */
    int hi = fcntl(fd, F_DUPFD, 900);
    if (hi < 0 && soft > 0 && soft <= INT_MAX)
        hi = fcntl(fd, F_DUPFD, soft > 74 ? (int)soft - 64 : 10);
    return hi;
}

/* UX-1859: PATH as NAME with `--bga-jsgate-probe`, BGA_JSGATE_PROBE=fd:pid: the byte jsgate.so writes within PROBE_MS
 * from its constructor in this process's own child (`g`, `l`, `n`), or 0. */
static char probe_says(const char *name, const char *path, const sigset_t *old, const struct sigaction *chld)
{
    const char *pre = getenv("LD_PRELOAD"), *sw = getenv("BST_TRACE_JSGATE");
    int named = 0, p[2], status;
    char byte = 0;
    for (const char *at = pre; at && *at; at += strcspn(at, " :"), at += *at != 0) {
        size_t len = strcspn(at, " :");
        named |= len >= 10 && !strncmp(at + len - 10, "/jsgate.so", 10);
    }
    if (!named || (sw && !strcmp(sw, "off")) || pipe2(p, O_CLOEXEC))
        return 0;
    pid_t me = getpid(), probe = fork();
    if (probe == 0) {
        char var[64], *av[] = {(char *)name, "--bga-jsgate-probe", NULL};
        restore(old, chld);
        prctl(PR_SET_PDEATHSIG, SIGKILL);
        int null = open("/dev/null", O_RDWR), fd = probe_fd(p[1]);
        if (getppid() != me || null < 0 || fd < 0 || dup2(null, 0) < 0 || dup2(null, 1) < 0 || dup2(null, 2) < 0)
            _exit(127);
        snprintf(var, sizeof var, "%d:%ld", fd, (long)me);
        setenv("BGA_JSGATE_PROBE", var, 1);
        execv(path, av);
        _exit(127);
    }
    close(p[1]);
    int64_t until = mono_ms() + PROBE_MS;
    if (probe > 0) {
        struct pollfd pf = {p[0], POLLIN, 0};
        int64_t left;
        while ((left = until - mono_ms()) > 0 && poll(&pf, 1, (int)left) < 0 && errno == EINTR)
            ;
        if (pf.revents && read(p[0], &byte, 1) != 1)
            byte = 0;
        while (waitpid(probe, &status, WNOHANG) == 0) { /* its own exit within the deadline keeps its END */
            if (mono_ms() >= until) {
                kill(probe, SIGKILL);
                waitpid(probe, &status, 0);
                break;
            }
            struct timespec tick = {0, 1000000L};
            nanosleep(&tick, NULL);
        }
    }
    close(p[0]);
    return byte;
}

/* UX-2393: stdio_hold for a make jsgate is not loaded in; where it is, jsgate lifts and fills at make's own calls. */
static int must_hold(const char *name, const char *path, const sigset_t *old, const struct sigaction *chld)
{
    int closed = 0;
    for (int k = 0; k < 3; k++)
        closed += fcntl(k, F_GETFD) < 0;
    if (closed < 2)
        return 0;
    char says = probe_says(name, path, old, chld);
    return says != 'g' && says != 'l';
}

/* No sub-pool the relay can build: the command as given, its -jN already dropped, MAKEFLAGS' auth kept (UX-1560). */
static int relay_uncapped(char **cmd, const char *path, const sigset_t *old, const struct sigaction *chld)
{
    restore(old, chld);
    execvp(path, cmd);
    say("bga: %s: cannot run %s: %s\n", g_tool, path, strerror(errno));
    return 127;
}

/* `relay N`: a sub-pool of N-1 slots backed by the parent pool, one ledger row per parent token. */
static int relay_main(int argc, char **argv, const sigset_t *catch, const sigset_t *old, const struct sigaction *chld)
{
    struct relay r = {.vault = -1, .own = -1, .adaptive = 1, .offer_gap = OFFER_NS / 16};
    const char *argv0 = NULL;
    int i = 3, fifo = 0, sub = -1;
    if (argc < 3 || parse_int(argv[2], argv[2] + strlen(argv[2]), CAP_MAX, &r.width) || r.width < 2)
        return usage();
    for (; i < argc && strcmp(argv[i], "--") != 0; i += 2) {
        if (i + 1 >= argc)
            return usage();
        if (strcmp(argv[i], "--mode") == 0 && (!strcmp(argv[i + 1], "ceiling") || !strcmp(argv[i + 1], "adaptive")))
            r.adaptive = strcmp(argv[i + 1], "adaptive") == 0;
        else if (strcmp(argv[i], "--argv0") == 0)
            argv0 = argv[i + 1];
        else if (strcmp(argv[i], "--style") == 0 && (!strcmp(argv[i + 1], "fifo") || !strcmp(argv[i + 1], "pair")))
            fifo = strcmp(argv[i + 1], "fifo") == 0;
        else
            return usage();
    }
    if (i + 1 >= argc)
        return usage();
    char **cmd = argv + i + 1;
    const char *path = cmd[0];
    if (argv0)
        cmd[0] = (char *)argv0;
    const char *base = strrchr(cmd[0], '/');
    int hold = must_hold(base ? base + 1 : cmd[0], path, old, chld); /* before any fd of the relay's opens */
    g_tool = "make-relay";
    g_ledger = getenv("BST_TRACE_JOBSERVER_LEDGER");
    const char *audited = getenv("BST_TRACE_JOBSERVER_AUDITED");
    r.audited = audited && strcmp(audited, "1") == 0;
    r.gate = getenv("BST_TRACE_JOBSERVER_GATE");
    ssize_t ns = readlink("/proc/self/ns/pid", g_pidns, sizeof g_pidns - 1);
    g_pidns[ns > 0 ? ns : 0] = 0;

    char auth_buf[AUTH_MAX], fdpath[64];
    int fds = 0, p[2] = {-1, -1};
    const char *flags = getenv("MAKEFLAGS");
    const char *auth = last_auth(flags, auth_buf, &fds);
    struct stat id, ps, os;
    r.vault = auth && token_check(auth, &id) == 0 ? vault_open(auth, &id) : -1;
    if (r.vault >= 0)
        book_injected_only(&id);
    r.cap = r.adaptive && BORROW_MAX > r.width - 1 ? BORROW_MAX : r.width - 1;
    r.bytes = malloc((size_t)r.cap);
    if (r.vault >= 0 && r.bytes && pipe(p) == 0 && (low_fd_moved(&p[0]) || low_fd_moved(&p[1]))) {
        close(p[0]); /* one end left on 0-2 is a stdio the child would inherit */
        close(p[1]);
        p[0] = p[1] = -1;
    }
    if (p[0] >= 0) {
        snprintf(fdpath, sizeof fdpath, "/proc/self/fd/%d", p[0]);
        r.own = above_stdio(open(fdpath, O_RDWR | O_NONBLOCK | O_CLOEXEC));
        if (r.own >= 0 && (fstat(p[0], &ps) || fstat(r.own, &os) || !same_fifo(&ps, &os))) {
            close(r.own);
            r.own = -1;
        }
    }
    if (auth && strncmp(auth, "fifo:", 5) != 0)
        fifo = 0; /* brk402: a pair in is a pair out, so `fd:EL` still serves a make < 4.4 reached by path */
    if (r.own >= 0 && fifo) { /* UX-1797: an fd every descendant inherits; a description the relay never uses */
        int fresh = open(fdpath, O_RDWR | O_CLOEXEC), err = errno;
        char mine[48];
        struct stat at;
        snprintf(mine, sizeof mine, "fifo:/proc/self/fd/%d", SUBPOOL_FD);
        /* UX-1942: fd N at every depth, over a free N or this relay's own vault; another holder's N is left alone */
        int free_n = fstat(SUBPOOL_FD, &at) != 0, vault_n = !free_n && !strcmp(auth, mine); /* token_check stat'd it */
        if (fresh == SUBPOOL_FD)
            sub = fresh, fresh = -1;
        else if (fresh >= 0)
            sub = free_n || vault_n ? dup3(fresh, SUBPOOL_FD, O_CLOEXEC) : fcntl(fresh, F_DUPFD_CLOEXEC, SUBPOOL_FD);
        err = fresh >= 0 ? errno : err;
        if (fresh >= 0)
            close(fresh);
        if (sub < 0)
            say("bga: %s: the sub-pool cannot be offered as fifo (%s): make gets the pair %d,%d; a plain line gets no "
                "pool (make hands it -2,-2)\n",
                g_tool, strerror(err), p[0], p[1]);
        else {
            close(p[0]);
            close(p[1]);
            p[0] = p[1] = -1;
        }
    }
    int life[2] = {-1, -1}, hi;
    if (r.own >= 0 && pipe2(life, O_CLOEXEC) == 0) {
        if ((hi = fcntl(life[1], F_DUPFD_CLOEXEC, 900)) >= 0) /* UX-1910: L, fd >= 900 */
            close(life[1]), life[1] = hi;
        else
            life[1] = above_stdio(life[1]); /* never the child's stdio */
        life[0] = above_stdio(life[0]);
    }
    if (r.own >= 0 && (life[0] < 0 || life[1] < 0)) { /* no L off stdio: no sub-pool, never a tail with L lost */
        close(life[0]);
        close(life[1]);
        close(r.own);
        close(p[0]);
        close(p[1]);
        close(sub);
        life[0] = life[1] = r.own = p[0] = p[1] = sub = -1;
    }
    char *child_mf = r.own >= 0 ? child_flags(flags, fds, p[0], p[1], sub) : NULL;
    if (!child_mf) {
        close(life[0]); /* UX-2065: the command inherits its pool, never a sub-pool that did not open */
        close(life[1]);
        close(r.own);
        close(p[0]);
        close(p[1]);
        close(sub);
        /* A fifo goes down as the pair the relay's own child gets (make 4.2 stops on a fifo auth): the checked
         * vault, blocking and inherited - its own description, so make's are untouched. */
        int fl = r.vault >= 0 && strncmp(auth, "fifo:", 5) == 0 ? fcntl(r.vault, F_GETFL) : -1;
        if (fl >= 0 && !fcntl(r.vault, F_SETFL, fl & ~O_NONBLOCK) && !fcntl(r.vault, F_SETFD, 0) &&
            (child_mf = child_flags(flags, fds, r.vault, r.vault, -1)))
            setenv("MAKEFLAGS", child_mf, 1);
        say("bga: %s: jobserver unavailable (%s): -j%ld not applied, joining the pool uncapped\n", g_tool,
            auth ? auth : "", r.width);
        ledger_row("unavailable", 0);
        return relay_uncapped(cmd, path, old, chld);
    }
    snprintf(g_subpool, sizeof g_subpool, "%" PRIu64 ":%" PRIu64, (uint64_t)ps.st_dev, (uint64_t)ps.st_ino);
    g_width = r.width;
    if (!relay_yields(&r))
        relay_take(&r); /* the lookahead: make's first extra job finds it */

    int sig = pending(catch), status = 0;
    pid_t child = sig ? -1 : fork();
    if (child == 0) {
        char relay[96], pool[128];
        snprintf(relay, sizeof relay, "%ld@%s", r.width, g_subpool);
        setenv("MAKEFLAGS", child_mf, 1);
        setenv("BGA_TOKEN_RELAY", relay, 1); /* `N@dev:ino`: the doctor names the relay its pipe belongs to */
        /* UX-1844: the subtree's pool by name is this one, for a make whose MAKEFLAGS lost it */
        snprintf(pool, sizeof pool, "%s:/proc/%ld/fd/%d", g_subpool, (long)getppid(), r.own);
        setenv("BGA_POOL", pool, 1);
        if (g_ledger && *g_ledger)
            setenv("BGA_ATTACHED", g_ledger, 1); /* its gates' `attached` rows alone */
        unsetenv("BST_TRACE_JOBSERVER_LEDGER"); /* the subtree's tokens are the relay's: its rows alone count them */
        unsetenv("BST_TRACE_JOBSERVER_AUDITED");
        if (hold)
            stdio_hold();
        if (sub >= 0)
            fcntl(sub, F_SETFD, 0); /* the child alone: make never learns fd N, so every descendant keeps it */
        if (life[1] >= 0)
            fcntl(life[1], F_SETFD, 0); /* every process make forks holds L */
        restore(old, chld);
        execvp(path, cmd);
        say("bga: %s: cannot run %s: %s\n", g_tool, path, strerror(errno));
        _exit(127);
    }
    close(p[0]);
    close(p[1]);
    if (sub >= 0)
        close(sub);
    if (life[1] >= 0)
        close(life[1]);
    if (child < 0 && !sig)
        say("bga: %s: cannot fork: %s\n", g_tool, strerror(errno));
    if (sub < 0)
        snprintf(r.reads, sizeof r.reads, "/proc/%ld/fdinfo/%d", (long)child, p[0]);
    int woken = above_stdio(signalfd(-1, catch, SFD_CLOEXEC | SFD_NONBLOCK)); /* -1: a signal waits out its tick */
    while (child > 0) {
        struct timespec now = {0, 0};
        relay_tick(&r, woken);
        int s = sigtimedwait(catch, NULL, &now);
        if (s > 0 && s != SIGCHLD) {
            sig = sig ? sig : s;
            kill(child, s);
        }
        if (reap(child, WNOHANG, &status) == child)
            break;
        if (!r.offered)
            relay_step(&r);
    }
    close(woken);
    if (!g_ledger && (g_ledger = getenv("BGA_ATTACHED"))) { /* below a relay: its tokens have no row, its bound one */
        ledger_row("attached", 0);
        g_ledger = NULL;
    }
    int late = relay_handoff(&r, life[0], catch);
    sig = sig ? sig : late ? late : pending(catch);
    if (sig)
        reraise(sig);
    int code = child < 0 ? 126 : WIFEXITED(status) ? WEXITSTATUS(status) : WIFSIGNALED(status) ? 128 + WTERMSIG(status) : 1;
    return code; /* UX-3666: a token owed to the audit is said and booked, never make's failure */
}

/* UX-1853: `n` more `+` on ctl, each a seed byte make wrote. The width always grows (the refill is make's count);
 * the held cap only as far as the buffer could. */
static void attach_widen(struct relay *r, long n)
{
    r->width = r->width > CAP_MAX - n ? CAP_MAX : r->width + n;
    g_width = r->width;
    long cap = r->adaptive && BORROW_MAX > r->width - 1 ? BORROW_MAX : r->width - 1;
    char *bytes = cap > r->cap ? realloc(r->bytes, (size_t)cap) : r->bytes;
    if (bytes) {
        r->bytes = bytes;
        r->cap = cap > r->cap ? cap : r->cap;
    }
}

/* Up to `n` `+` into a non-blocking fd without waiting: a full pipe is a shortfall, never a stall (J4). */
static long put_plus(int fd, long n)
{
    char plus[256];
    memset(plus, '+', sizeof plus);
    while (n > 0) {
        ssize_t w = write(fd, plus, (size_t)(n > (long)sizeof plus ? (long)sizeof plus : n));
        if (w > 0)
            n -= w;
        else if (!(w < 0 && errno == EINTR))
            break;
    }
    return n;
}

static int fd_arg(const char *s, long *out)
{
    return parse_int(s, s + strlen(s), INT_MAX, out) == 0 && fcntl((int)*out, F_GETFD) != -1 ? 0 : -1;
}

/* `relay --attach POOL --ctl FD [--done FD] --life FD`: relay_step on a pool make minted, the vault MAKEFLAGS' auth.
 * `r` on done once the refusals pass. A `+` on ctl widens by one; any other byte, ctl EOF or a signal stops: the idle
 * copies read back, the `attached` row, done closed on the stop byte (else at exit), then relay_tail. */
static int attach_main(int argc, char **argv, const sigset_t *catch)
{
    struct relay r = {.vault = -1, .own = -1, .width = 1, .offer_gap = OFFER_NS / 16};
    const char *spec = NULL, *mode = getenv("BST_TRACE_JOBSERVER_SUBPOOL");
    long ctl = -1, done = -1, life = -1;
    int ar = -1, aw = -1, fed = 0;
    for (int i = 2; i < argc; i += 2) {
        if (i + 1 >= argc)
            return usage();
        if (strcmp(argv[i], "--attach") == 0 && !spec)
            spec = argv[i + 1];
        else if (strcmp(argv[i], "--ctl") == 0 && ctl < 0 && fd_arg(argv[i + 1], &ctl) == 0)
            ;
        else if (strcmp(argv[i], "--done") == 0 && done < 0 && fd_arg(argv[i + 1], &done) == 0)
            ;
        else if (strcmp(argv[i], "--life") == 0 && life < 0 && fd_arg(argv[i + 1], &life) == 0)
            ;
        else
            return usage();
    }
    if (spec && strncmp(spec, "fifo:", 5) != 0 && parse_pair(spec, &ar, &aw) != 0)
        return usage();
    if (!spec || ctl < 0 || ctl == done || ctl == ar || ctl == aw || (done >= 0 && (done == ar || done == aw)) ||
        life < 0 || life == ctl || life == done || life == ar || life == aw) /* UX-1910: L is required */
        return usage();
    r.adaptive = !(mode && strcmp(mode, "ceiling") == 0); /* `_common.sh`'s reading: anything else is adaptive */
    g_tool = "make-relay";
    g_ledger = getenv("BST_TRACE_JOBSERVER_LEDGER");
    const char *audited = getenv("BST_TRACE_JOBSERVER_AUDITED");
    r.audited = audited && strcmp(audited, "1") == 0;
    r.gate = getenv("BST_TRACE_JOBSERVER_GATE");
    ssize_t ns = readlink("/proc/self/ns/pid", g_pidns, sizeof g_pidns - 1);
    g_pidns[ns > 0 ? ns : 0] = 0;

    struct stat aid, id;
    if (attach_check(spec, &aid) != TRUSTED) {
        say("bga: %s: cannot attach to %s\n", g_tool, spec);
        return 2;
    }
    /* ar and aw are open now, so no move lands on them; a move that fails refuses before `r` */
    if ((ctl = above_stdio((int)ctl)) < 0 || (done >= 0 && (done = above_stdio((int)done)) < 0) ||
        (life = above_stdio((int)life)) < 0)
        return 2;
    if ((r.own = vault_open(spec, &aid)) < 0) {
        say("bga: %s: cannot attach to %s\n", g_tool, spec);
        return 2;
    }
    char auth_buf[AUTH_MAX];
    const char *auth = last_auth(getenv("MAKEFLAGS"), auth_buf, NULL);
    r.vault = auth && token_check(auth, &id) == 0 ? vault_open(auth, &id) : -1;
    if (r.vault >= 0 && same_fifo(&id, &aid)) { /* a refill into the vault mints width-1 tokens (J2) */
        say("bga: %s: the attached pool %s is the vault\n", g_tool, spec);
        return 2;
    }
    struct stat cs;
    if (r.vault >= 0 && ((fstat((int)ctl, &cs) == 0 && same_fifo(&cs, &id)) ||
                         (done >= 0 && fstat((int)done, &cs) == 0 && same_fifo(&cs, &id)))) {
        say("bga: %s: --ctl or --done is the vault\n", g_tool); /* a ctl read off the vault eats its tokens */
        return 2;
    }
    const char *ledger = g_ledger ? g_ledger : getenv("BGA_ATTACHED"); /* UX-1856: the `attached` row moves no token, so a copy's relay names its make too */
    if (r.vault >= 0)
        book_injected_only(&id);
    if (ar >= 0) /* make's read-to-EOF ends only when no copy of its write end is left here */
        close(ar);
    if (aw >= 0 && aw != ar)
        close(aw);
    if (r.vault < 0) { /* no pool to copy from: make's own seed goes through, as with no gate */
        say("bga: %s: jobserver unavailable (%s): the attached pool keeps its own width\n", g_tool, auth ? auth : "");
        ledger_row("unavailable", 0);
    }
    snprintf(g_subpool, sizeof g_subpool, "%" PRIu64 ":%" PRIu64, (uint64_t)aid.st_dev, (uint64_t)aid.st_ino);
    g_width = r.width;
    if (done >= 0 && write((int)done, "r", 1) != 1)
        return 2; /* the gate gave up on us: it sends no `+`, so nothing is held */

    int stop = 0, sig = 0;
    while (!stop) {
        char buf[256];
        if (relay_tick(&r, (int)ctl)) {
            ssize_t k = read((int)ctl, buf, sizeof buf);
            long plus = 0;
            if (k == 0 || (k < 0 && errno != EINTR && errno != EAGAIN))
                stop = -1;
            for (ssize_t j = 0; j < k && !stop; j++) {
                if (buf[j] == '+')
                    plus++;
                else
                    stop = 1;
            }
            if (plus)
                attach_widen(&r, plus);
            fed |= plus > 0;
            if (plus && r.vault < 0)
                put_plus(r.own, plus);
        }
        if (!stop && (sig = pending(catch)) != 0)
            stop = -1;
        if (!stop && !r.offered && r.vault >= 0 && r.width >= 2)
            relay_step(&r);
    }
    long back = relay_readback(&r); /* our copies make returned, never a byte of its own seed */
    const char *made = getenv("BGA_JSGATE_MAKE"); /* a `+` read: the gate took our `r`, and a vault fed its make */
    if (fed && r.vault >= 0 && made && *made && strlen(made) < 64 && strspn(made, "0123456789:,") == strlen(made)) {
        const char *rows = g_ledger;
        g_make = made;
        g_ledger = ledger; /* J5 for a nested mint; J2/S1 hold: no token row of a copy's lands on its ledger */
        ledger_row("attached", 0); /* refused: silent, and the make reads as an escape */
        g_ledger = rows;
    }
    if (done >= 0 && stop > 0)
        close((int)done); /* make waits from here on no row: its count is the gate's */
    while (back-- > 0)
        relay_give(&r);
    if (sig)
        say("bga: %s: signal %d: feeding stops; %ld tokens held until make's children leave\n", g_tool, sig, r.held);
    if (r.held > 0)
        quiet_stdio(); /* the tail may outlive make: its stdio is make's, a pipe a reader waits on */
    sig = relay_tail(&r, (int)life, 1, catch, sig); /* ctl EOF or a signal: done stays open, the relay alive */
    close(r.own);
    sig = sig ? sig : pending(catch);
    if (sig)
        reraise(sig);
    return 0;
}

/* `as NAME [--hold] --`: the command with argv[0] NAME, so make's `$(MAKE)` names the wrapper on PATH, not the real
 * path; `--hold` (an ungated make) runs stdio_hold first. */
static int as_main(int argc, char **argv, const sigset_t *old, const struct sigaction *chld)
{
    int hold = argc >= 4 && strcmp(argv[3], "--hold") == 0;
    if (hold)
        argv[3] = argv[2], argv++, argc--;
    if (argc < 5 || strcmp(argv[3], "--") != 0)
        return usage();
    const char *path = argv[4];
    argv[4] = argv[2];
    unsetenv("BGA_JSGATE_PROBE"); /* UX-1859: the prober's alone; a caller's never reaches make */
    if (hold && must_hold(argv[2], path, old, chld))
        stdio_hold();
    restore(old, chld);
    execvp(path, argv + 4);
    say("bga: cannot run %s: %s\n", path, strerror(errno));
    return 127;
}

/* UX-1859: `gate NAME -- PATH`: 0 only when jsgate will feed the pool PATH mints. */
static int gate_main(int argc, char **argv, const sigset_t *catch, const sigset_t *old, const struct sigaction *chld)
{
    if (argc != 5 || strcmp(argv[3], "--") != 0)
        return usage();
    char says = probe_says(argv[2], argv[4], old, chld);
    int sig = pending(catch);
    if (sig)
        reraise(sig);
    return says != 'g';
}

/* A value `check` echoes, its control bytes and `\` as `\xHH`: one value never reads as two lines or fields. */
static void put_text(const char *s)
{
    for (; s && *s; s++) {
        unsigned char c = (unsigned char)*s;
        if (c < 0x20 || c == 0x7f || c == '\\')
            printf("\\x%02x", c);
        else
            putchar(c);
    }
}

/* UX-1516: `check` judges MAKEFLAGS' auth as `run` and `relay` do and stops before any read: the vault's readable
 * count is all it takes, so a signal at any instruction leaves the pool as it found it. */
static int check_main(const sigset_t *catch)
{
    char auth_buf[AUTH_MAX];
    struct stat id;
    long idle = -1;
    int64_t age = 0;
    const char *auth = last_auth(getenv("MAKEFLAGS"), auth_buf, NULL);
    int why = g_auth_long ? TOO_LONG : !auth || !*auth ? NO_AUTH : token_check(auth, &id);
    int vault = why ? -1 : vault_open(auth, &id);
    if (!why && vault < 0)
        why = REOPEN_FAILED;
    if (vault >= 0) {
        idle = readable(vault);
        close(vault);
    }
    const char *gate = getenv("BST_TRACE_JOBSERVER_GATE");
    int state = gate_state(gate, &age);
    fputs("auth\t", stdout);
    put_text(auth);
    printf("\nverdict\t%s\n", REFUSAL[why]);
    if (!why)
        printf("fifo\t%" PRIu64 ":%" PRIu64 "\nidle\t%ld\n", (uint64_t)id.st_dev, (uint64_t)id.st_ino, idle);
    printf("gate\t%s\t", GATE[state]);
    put_text(gate);
    printf("\t%" PRId64 "\n", age);
    int unsaid = fflush(stdout) != 0 || ferror(stdout); /* an answer nobody got is no verdict: exit 3 */
    int sig = pending(catch);
    if (sig)
        reraise(sig);
    return unsaid ? 3 : why ? 1 : 0;
}

/* UX-1651: lld's DTLTO job file, read whole; the args, and for the farm the inputs and outputs, are kept. */
#define JSON_DEPTH 256
struct strv {
    char **v;
    long n, room;
};
struct job {
    struct strv args, in, out;
    int here, done; /* a backend of it was started on this host; its outputs are lld's */
};
struct json {
    const char *at, *end, *start, *why;
    long where, njobs, jroom;
    int depth, have_common, have_jobs, farm;
    struct job common, *jobs;
    struct strv *cur;
};
enum { J_SKIP, J_ROOT, J_COMMON, J_JOBS, J_JOB, J_ARGS, J_ARG };

static int json_fail(struct json *j, const char *why)
{
    if (!j->why) {
        j->why = why;
        j->where = (long)(j->at - j->start);
    }
    return -1;
}

static int strv_push(struct strv *s, char *item)
{
    if (s->n + 1 >= s->room) {
        long room = s->room ? s->room * 2 : 16;
        char **v = realloc(s->v, (size_t)room * sizeof *v);
        if (!v)
            return -1;
        s->v = v;
        s->room = room;
    }
    s->v[s->n++] = item;
    s->v[s->n] = NULL;
    return 0;
}

static void json_ws(struct json *j)
{
    while (j->at < j->end && (*j->at == ' ' || *j->at == '\t' || *j->at == '\n' || *j->at == '\r'))
        j->at++;
}

static int json_lit(struct json *j, const char *word)
{
    size_t n = strlen(word);
    if ((size_t)(j->end - j->at) < n || memcmp(j->at, word, n) != 0)
        return json_fail(j, "unknown literal");
    j->at += n;
    return 0;
}

static int json_digits(struct json *j)
{
    if (j->at >= j->end || *j->at < '0' || *j->at > '9')
        return json_fail(j, "expected a digit");
    while (j->at < j->end && *j->at >= '0' && *j->at <= '9')
        j->at++;
    return 0;
}

static int json_number(struct json *j)
{
    if (*j->at == '-')
        j->at++;
    if (j->at < j->end && *j->at == '0')
        j->at++;
    else if (json_digits(j))
        return -1;
    if (j->at < j->end && *j->at == '.' && (j->at++, json_digits(j)))
        return -1;
    if (j->at < j->end && (*j->at == 'e' || *j->at == 'E')) {
        j->at++;
        if (j->at < j->end && (*j->at == '+' || *j->at == '-'))
            j->at++;
        return json_digits(j);
    }
    return 0;
}

static int json_hex4(struct json *j, unsigned *cp)
{
    *cp = 0;
    if (j->end - j->at < 4)
        return json_fail(j, "short \\u escape");
    for (int k = 0; k < 4; k++, j->at++) {
        char c = *j->at;
        int d = c >= '0' && c <= '9' ? c - '0' : c >= 'a' && c <= 'f' ? c - 'a' + 10 : c >= 'A' && c <= 'F' ? c - 'A' + 10 : -1;
        if (d < 0)
            return json_fail(j, "bad \\u escape");
        *cp = *cp * 16 + (unsigned)d;
    }
    return 0;
}

/* A string with every escape decoded, `\u` surrogate pairs to UTF-8; `out` NULL reads and drops it. */
static int json_string(struct json *j, char **out)
{
    const char *q = ++j->at;
    while (q < j->end && *q != '"')
        q += *q == '\\' ? 2 : 1;
    char *buf = out ? malloc((size_t)(q - j->at) + 1) : NULL; /* decoded is never longer than raw */
    size_t n = 0;
    if (out && !buf)
        return json_fail(j, "out of memory");
    while (j->at < j->end) {
        unsigned char c = (unsigned char)*j->at;
        unsigned cp = c;
        if (c == '"') {
            j->at++;
            if (buf) {
                buf[n] = 0;
                *out = buf;
            }
            return 0;
        }
        if (c < 0x20) {
            free(buf);
            return json_fail(j, "control byte in a string");
        }
        if (c != '\\') {
            j->at++;
            if (buf)
                buf[n++] = (char)c;
            continue;
        }
        if (j->end - j->at < 2)
            break;
        const char *esc = j->at;
        char e = j->at[1];
        j->at += 2;
        static const char named[] = "\"\\/bfnrt", as[] = "\"\\/\b\f\n\r\t";
        const char *plain = e ? strchr(named, e) : NULL;
        if (plain) {
            if (buf)
                buf[n++] = as[plain - named];
            continue;
        }
        if (e != 'u' || json_hex4(j, &cp)) {
            free(buf);
            j->at = esc;
            return json_fail(j, "bad escape");
        }
        if (cp >= 0xD800 && cp <= 0xDBFF) {
            unsigned lo;
            if (j->end - j->at < 2 || j->at[0] != '\\' || j->at[1] != 'u' || (j->at += 2, json_hex4(j, &lo)) ||
                lo < 0xDC00 || lo > 0xDFFF) {
                free(buf);
                return json_fail(j, "unpaired surrogate");
            }
            cp = 0x10000 + ((cp - 0xD800) << 10) + (lo - 0xDC00);
        } else if ((cp >= 0xDC00 && cp <= 0xDFFF) || cp == 0) {
            free(buf);
            return json_fail(j, cp ? "unpaired surrogate" : "NUL in a string");
        }
        if (!buf)
            continue;
        if (cp < 0x80) {
            buf[n++] = (char)cp;
        } else if (cp < 0x800) {
            buf[n++] = (char)(0xC0 | cp >> 6);
            buf[n++] = (char)(0x80 | (cp & 0x3F));
        } else if (cp < 0x10000) {
            buf[n++] = (char)(0xE0 | cp >> 12);
            buf[n++] = (char)(0x80 | (cp >> 6 & 0x3F));
            buf[n++] = (char)(0x80 | (cp & 0x3F));
        } else {
            buf[n++] = (char)(0xF0 | cp >> 18);
            buf[n++] = (char)(0x80 | (cp >> 12 & 0x3F));
            buf[n++] = (char)(0x80 | (cp >> 6 & 0x3F));
            buf[n++] = (char)(0x80 | (cp & 0x3F));
        }
    }
    free(buf);
    return json_fail(j, "unterminated string");
}

static int json_value(struct json *j, int what);

static int json_object(struct json *j, int what)
{
    j->at++;
    json_ws(j);
    if (j->at < j->end && *j->at == '}')
        return j->at++, 0;
    for (;;) {
        char *key = NULL;
        json_ws(j);
        if (j->at >= j->end || *j->at != '"')
            return json_fail(j, "expected a key");
        if (json_string(j, &key))
            return -1;
        json_ws(j);
        int sub = J_SKIP;
        struct job *of = what == J_COMMON ? &j->common : what == J_JOB ? &j->jobs[j->njobs - 1] : NULL;
        struct strv *list = !of                            ? NULL
                            : strcmp(key, "args") == 0    ? &of->args
                            : !j->farm                    ? NULL
                            : strcmp(key, "inputs") == 0  ? &of->in
                            : strcmp(key, "outputs") == 0 ? &of->out
                                                          : NULL;
        if (what == J_ROOT && strcmp(key, "common") == 0)
            sub = J_COMMON;
        else if (what == J_ROOT && strcmp(key, "jobs") == 0)
            sub = J_JOBS;
        else if (list)
            sub = J_ARGS;
        free(key);
        if (j->at >= j->end || *j->at != ':')
            return json_fail(j, "expected ':'");
        j->at++;
        if (list) {
            j->cur = list;
            j->cur->n = 0;
            j->have_common |= list == &j->common.args;
        }
        j->have_jobs |= sub == J_JOBS;
        if (json_value(j, sub))
            return -1;
        json_ws(j);
        if (j->at < j->end && *j->at == ',') {
            j->at++;
            continue;
        }
        if (j->at < j->end && *j->at == '}')
            return j->at++, 0;
        return json_fail(j, "expected ',' or '}'");
    }
}

static int json_array(struct json *j, int what)
{
    j->at++;
    json_ws(j);
    if (what == J_JOBS)
        j->njobs = 0;
    if (j->at < j->end && *j->at == ']')
        return j->at++, 0;
    for (;;) {
        int sub = what == J_JOBS ? J_JOB : what == J_ARGS ? J_ARG : J_SKIP;
        if (sub == J_JOB) {
            if (j->njobs >= j->jroom) {
                long room = j->jroom ? j->jroom * 2 : 64;
                struct job *v = realloc(j->jobs, (size_t)room * sizeof *v);
                if (!v)
                    return json_fail(j, "out of memory");
                j->jobs = v;
                j->jroom = room;
            }
            memset(&j->jobs[j->njobs++], 0, sizeof *j->jobs);
        }
        if (json_value(j, sub))
            return -1;
        json_ws(j);
        if (j->at < j->end && *j->at == ',') {
            j->at++;
            continue;
        }
        if (j->at < j->end && *j->at == ']')
            return j->at++, 0;
        return json_fail(j, "expected ',' or ']'");
    }
}

static int json_value(struct json *j, int what)
{
    json_ws(j);
    if (j->at >= j->end)
        return json_fail(j, "unexpected end");
    char c = *j->at, want = what == J_ROOT || what == J_COMMON || what == J_JOB ? '{'
                           : what == J_JOBS || what == J_ARGS              ? '['
                           : what == J_ARG                                 ? '"'
                                                                           : 0;
    if (want && c != want)
        return json_fail(j, want == '{' ? "expected an object" : want == '[' ? "expected an array" : "expected a string");
    if (j->depth >= JSON_DEPTH)
        return json_fail(j, "nested too deep");
    j->depth++;
    int r;
    char *s = NULL;
    if (c == '{')
        r = json_object(j, what);
    else if (c == '[')
        r = json_array(j, what);
    else if (c == '"')
        r = json_string(j, what == J_ARG ? &s : NULL) || (s && strv_push(j->cur, s) && json_fail(j, "out of memory"));
    else if (c == 't' || c == 'f' || c == 'n')
        r = json_lit(j, c == 't' ? "true" : c == 'f' ? "false" : "null");
    else if (c == '-' || (c >= '0' && c <= '9'))
        r = json_number(j);
    else
        r = json_fail(j, "unexpected byte");
    j->depth--;
    return r;
}

/* The file whole; 0, or -1 with `why` and `where` set. */
static int json_read(struct json *j, const char *path)
{
    size_t n = 0, room = 1 << 16;
    char *buf = malloc(room);
    int fd = open(path, O_RDONLY | O_CLOEXEC);
    const char *lend = getenv("BGA_LEND");
    memset(j, 0, sizeof *j);
    j->farm = lend && *lend; /* with no farm a malformed list of files is not this reader's to refuse */
    if (fd < 0 || !buf) {
        j->why = strerror(errno);
        if (fd >= 0)
            close(fd);
        return -1;
    }
    for (;;) {
        if (n == room) {
            char *more = realloc(buf, room *= 2);
            if (!more) {
                j->why = "out of memory";
                close(fd);
                return -1;
            }
            buf = more;
        }
        ssize_t r = read(fd, buf + n, room - n);
        if (r < 0 && errno == EINTR)
            continue;
        if (r < 0) {
            j->why = strerror(errno);
            close(fd);
            return -1;
        }
        if (r == 0)
            break;
        n += (size_t)r;
    }
    close(fd);
    j->start = j->at = buf;
    j->end = buf + n;
    if (json_value(j, J_ROOT))
        return -1;
    json_ws(j);
    if (j->at != j->end)
        return json_fail(j, "trailing bytes");
    if (!j->have_common)
        return json_fail(j, "no common.args");
    return j->have_jobs ? 0 : json_fail(j, "no jobs");
}

#define SEAT_MS 1000    /* a lender that says nothing for so long is not asked again */
#define SUBMIT_MS 30000 /* a submission holds a place here: past this it is a bad end */
#define FARM_MS 2000    /* a cancellation, and all that a dead link still says to the farm */
#define FDS_KEPT 8      /* the descriptors that seats leave to the ledger and to what else this process opens */
#define ARG_BYTES 131072 /* the kernel's longest argument (MAX_ARG_STRLEN) */
#define RECC_FILES 4

/* UX-3393: the `k`th file recc reads its settings from, in its order; 0 where it has no name. */
static int recc_file(const char *recc, int k, char *path)
{
    char real[PATH_MAX];
    const char *home = getenv("HOME"), *dir = getenv("RECC_CONFIG_DIRECTORY"), *at = realpath(recc, real) ? real : recc;
    const char *slash = strrchr(at, '/'); /* recc's `<prefix>/../etc/recc`: `/etc/recc` for /usr/bin/recc */
    int n = -1;
    if (k == 0 && slash)
        n = snprintf(path, PATH_MAX, "%.*s/../../etc/recc/recc.conf", (int)(slash - at), at);
    else if (k == 1 && home && *home)
        n = snprintf(path, PATH_MAX, "%s/.recc/recc.conf", home);
    else if (k == 2 && dir && *dir)
        n = snprintf(path, PATH_MAX, "%s/recc.conf", dir);
    else if (k == 3)
        n = snprintf(path, PATH_MAX, "./recc/recc.conf");
    return n > 0 && n < PATH_MAX;
}

static int lender_connect(void);
static int lender_say(int s, char what);

/* A child of `dtlto`: a backend, on this host alone or while the farm has it too; or a trexe: a submission, on a place here,
 * then on its seat the wait for its operation, or that operation's end. The first three hold a slot or a token. */
struct backend {
    pid_t pid;
    long job;
    enum { HERE, BOTH, SUBMIT, AWAY, CANCEL } at;
    int seat, said;
    int64_t until; /* when it is ended, or 0 */
    char *op;
};

/* What every trexe of a link is told. `dir`, in the build directory so that a rename is enough, is the only place where the farm
 * or a backend run beside it writes: a file is lld's once the distributor moves it. */
static struct {
    char trexe[PATH_MAX], cwd[PATH_MAX], dir[32];
    struct strv link, env;
    pid_t janitor;
    int alive; /* the janitor reads its end, and before it each copy's pid, then -pid */
    int quit;  /* what failed beside the farm's clients is tried again without them */
} g_farm = {.alive = -1};

static void farm_tell(pid_t pid)
{
    (void)send(g_farm.alive, &pid, sizeof pid, MSG_NOSIGNAL | MSG_DONTWAIT);
}

/* A copy beside the farm's leads a group. That is ended, and the janitor told, before the leader is reaped: then its pid may be another's. */
static void copy_over(pid_t pid)
{
    if (g_farm.alive < 0 || getpgid(pid) != pid)
        return;
    kill(-pid, SIGKILL);
    farm_tell(-pid);
}

static void farm_quit(void)
{
    if (!g_farm.quit)
        say("bga: dtlto: this link ends its clients of the farm: what failed beside them is tried once more, and the rest runs on this host\n");
    g_farm.quit = 1;
}

static char *text(const char *fmt, ...) __attribute__((format(printf, 1, 2)));
static char *text(const char *fmt, ...)
{
    char *s = NULL;
    va_list ap;
    va_start(ap, fmt);
    if (vasprintf(&s, fmt, ap) < 0)
        s = NULL;
    va_end(ap);
    return s;
}

static int farm_word(struct strv *to, char *word)
{
    return word && strv_push(to, word) == 0;
}

/* recc's settings (without RECC_) as trexe's options. One of a pair is the other's too where that is not set, as in recc. */
static const struct {
    const char *recc, *trexe;
} FARM_SET[] = {{"CAS_SERVER", "cas-remote"}, {"ACTION_CACHE_SERVER", "ac-remote"}, {"CAS_INSTANCE", "cas-instance"},
                {"ACTION_CACHE_INSTANCE", "ac-instance"}, {"SERVER", "remote"}, {"INSTANCE", "instance"},
                {"SERVER_CERT", "server-cert"}, {"CLIENT_KEY", "client-key"}, {"CLIENT_CERT", "client-cert"},
                {"ACCESS_TOKEN_PATH", "access-token"}, {"RETRY_LIMIT", "retry-limit"}, {"RETRY_DELAY", "retry-delay"},
                {"REQUEST_TIMEOUT", "request-timeout"}, {"MIN_THROUGHPUT", "min-throughput"}, {"KEEPALIVE_TIME", "keepalive-time"},
                {"ACTION_SALT", "salt"}, {"CAS_DIGEST_FUNCTION", "digest-function"}};
#define FARM_PAIRED 4
/* Those that say nothing of an action. Any setting that is in neither keeps the link on this host. */
static const char FARM_SKIP[] = " FALLBACK_TO_LOCAL CONFIG_DIRECTORY LINK PROJECT_ROOT DEPS_GLOBAL_PATHS NO_PATH_REWRITE PRESERVE_ENV"
                                " USE_JOBSERVER CACHE_UPLOAD_LOCAL_BUILD MAX_THREADS VERBOSE LOG_LEVEL LOG_DIRECTORY LOG_PROGRESS"
                                " LOG_STDERR_DIRECTORY ENABLE_METRICS METRICS_FILE METRICS_UDP_SERVER STATSD_FORMAT ";

/* A setting's name, with no RECC_, and its value. Whether trexe can be told it. */
static int farm_setting(const char *name, const char *value, char **platform)
{
    char key[80];
    if (strncmp(name, "REMOTE_PLATFORM_", 16) == 0) { /* trexe reads a list, cut at each `,` */
        *platform = text("%s%s%s", *platform ? *platform : "--platform-properties=", *platform ? "," : "", name + 16);
        return *platform && !strchr(name, ',');
    }
    if (!*value) /* off; but an instance's empty name is one */
        return !strstr(name, "_INSTANCE=");
    snprintf(key, sizeof key, " %.*s ", (int)(value - 1 - name), name);
    if (strncmp(name, "METRICS_TAG_", 12) == 0 || strstr(FARM_SKIP, key))
        return 1;
    for (size_t k = 0; k < sizeof FARM_SET / sizeof FARM_SET[0]; k++) {
        if (strncmp(name, FARM_SET[k].recc, strlen(FARM_SET[k].recc)) != 0 || name[strlen(FARM_SET[k].recc)] != '=')
            continue;
        if (k < FARM_PAIRED)
            snprintf(key, sizeof key, "RECC_%s", FARM_SET[k ^ 1].recc);
        const char *other = k < FARM_PAIRED ? getenv(key) : "set", *scheme = "";
        if (strstr(FARM_SET[k].trexe, "remote") && strncmp(value, "http://", 7) != 0 && strncmp(value, "https://", 8) != 0 &&
            strncmp(value, "unix:", 5) != 0)
            scheme = "http://"; /* as recc reads `host:port`; trexe refuses it */
        return farm_word(&g_farm.link, text("--%s=%s%s", FARM_SET[k].trexe, scheme, value)) &&
               ((other && *other) || farm_word(&g_farm.link, text("--%s=%s%s", FARM_SET[k ^ 1].trexe, scheme, value)));
    }
    return 0;
}

/* bga's own preloads alone, beside its token client: the farm has none of them. */
static int farm_preload(const char *list)
{
    const char *token = getenv("BGA_TOKEN"), *slash = token ? strrchr(token, '/') : NULL;
    while (*(list += strspn(list, ": "))) {
        size_t n = strcspn(list, ": ");
        if (!(slash && strncmp(list, token, (size_t)(slash - token) + 1) == 0) && !(n == 10 && strncmp(list, "libdl.so.2", n) == 0))
            return 0;
        list += n;
    }
    return 1;
}

/* The text of an action is UTF-8, or no farm takes it. */
static int utf8(const unsigned char *p)
{
    while (*p) {
        int more = *p < 0x80 ? 0 : *p < 0xC2 ? -1 : *p < 0xE0 ? 1 : *p < 0xF0 ? 2 : *p < 0xF5 ? 3 : -1;
        int least = *p == 0xE0 ? 0xA0 : *p == 0xF0 ? 0x90 : 0x80, most = *p == 0xED ? 0x9F : *p == 0xF4 ? 0x8F : 0xBF;
        if (more < 0 || (more > 0 && (p[1] < least || p[1] > most)))
            return 0;
        for (p++; more > 0; more--, p++)
            if ((*p & 0xC0) != 0x80)
                return 0;
    }
    return 1;
}

/* One variable of the element: a setting, a part of the action, or bga's and make's, which name this host's pool. Whether
 * trexe can be told it exactly. */
static int farm_variable(char **env, long at, char **platform)
{
    static const char *const ours[] = {"BGA_", "BST_TRACE_", "MAKEFLAGS=", "MFLAGS=", "MAKELEVEL="};
    char *word = env[at], *value = strchr(word, '=');
    for (size_t k = 0; k < sizeof ours / sizeof ours[0]; k++)
        if (strncmp(word, ours[k], strlen(ours[k])) == 0)
            return 1;
    if (!value || value == word)
        return 0;
    value++;
    for (long k = 0; k < at; k++) /* named twice: trexe takes the last one, getenv the first */
        if (strncmp(env[k], word, (size_t)(value - word)) == 0)
            return 0;
    if (strncmp(word, "LD_PRELOAD=", 11) == 0)
        return farm_preload(value);
    if (strncmp(word, "RECC_", 5) == 0)
        return farm_setting(word + 5, value, platform);
    return utf8((const unsigned char *)word) && strlen(word) + sizeof "--env=" <= ARG_BYTES &&
           farm_word(&g_farm.env, text("--env=%s", word));
}

/* A word lld itself writes in `common.args`, or one that was compared: any other may name a file that nobody sends. */
static int farm_arg(const struct strv *a, long k)
{
    static const char *const ok[] = {"-c", "-faddrsig", "-ffunction-sections", "-fdata-sections", "-fpic",
                                     "-Wno-unused-command-line-argument"};
    static const char *const starts[] = {"--target=", "-O", "-march=", "-mtune=", "-fprofile-sample-use="};
    const char *w = a->v[k], *llvm = "-no-pgo-warn-mismatch";
    for (size_t i = 0; i < sizeof ok / sizeof ok[0]; i++)
        if (strcmp(w, ok[i]) == 0)
            return 1;
    for (size_t i = 0; i < sizeof starts / sizeof starts[0]; i++)
        if (strncmp(w, starts[i], strlen(starts[i])) == 0)
            return !strstr(w, "native"); /* the farm's processor is not this one */
    return strcmp(w, "-mllvm") == 0 ? k + 1 < a->n && strcmp(a->v[k + 1], llvm) == 0
                                    : strcmp(w, llvm) == 0 && strcmp(a->v[k - 1], "-mllvm") == 0;
}

/* Where `word` is among a job's outputs, or -1. */
static long farm_output(const struct job *job, const char *word)
{
    long k = job->out.n - 1;
    while (k >= 0 && strcmp(job->out.v[k], word) != 0)
        k--;
    return k;
}

/* Whether a file of the link's directory can be renamed to `out`. The kernel compares the mounts before it refuses a `.`. */
static int farm_near(const char *out)
{
    const char *slash = strrchr(out, '/');
    char *to = text("%.*s.", slash ? (int)(slash + 1 - out) : 0, out);
    int far = !to || (rename(".", to) != 0 && errno == EXDEV);
    free(to);
    return !far;
}

/* A job whose files trexe cannot be told, or NULL: it cuts an input at `:`, and an output stays below its directory. A backend
 * beside the farm's writes elsewhere, so each output must be a word of its command. */
static const char *farm_file(const struct job *job)
{
    long named = 0;
    for (long i = 0; i < job->in.n; i++)
        if (strchr(job->in.v[i], ':'))
            return job->in.v[i];
    for (long i = 0; i < job->out.n; i++)
        if (*job->out.v[i] == '/' || strstr(job->out.v[i], ".."))
            return job->out.v[i];
        else if (!farm_near(job->out.v[i]))
            return text("%s is on another filesystem", job->out.v[i]);
    for (long i = 0; i < job->args.n; i++)
        named += farm_output(job, job->args.v[i]) >= 0;
    return named > 0 && named == job->out.n ? NULL : "a backend whose command does not name its output";
}

static int farm_unlink(const char *path, const struct stat *st, int type, struct FTW *at)
{
    (void)st, (void)type, (void)at;
    return remove(path) && 0;
}

/* The link's directory, and a child in a session of its own that, once this process is gone, however it ends, ends the copies
 * that are left and removes it. */
static int farm_directory(long jobs)
{
    int end[2];
    pid_t pid, *copies = calloc((size_t)jobs + 1, sizeof *copies);
    strcpy(g_farm.dir, "bga-dtlto-XXXXXX");
    if (!copies || !getcwd(g_farm.cwd, sizeof g_farm.cwd) || strchr(g_farm.cwd, ':') ||
        socketpair(AF_UNIX, SOCK_SEQPACKET | SOCK_CLOEXEC, 0, end) != 0)
        return 0;
    if (!mkdtemp(g_farm.dir) || (g_farm.janitor = fork()) < 0) {
        rmdir(g_farm.dir);
        return 0;
    }
    if (g_farm.janitor > 0) {
        close(end[0]);
        free(copies);
        g_farm.alive = end[1];
        return 1;
    }
    setsid();
    close(end[1]);
    while (recv(end[0], &pid, sizeof pid, 0) == (ssize_t)sizeof pid) {
        long k = 0;
        while (k < jobs && copies[k] != (pid < 0 ? -pid : 0))
            k++;
        copies[k] = pid < 0 ? 0 : pid;
    }
    for (long k = 0; k < jobs; k++)
        if (copies[k])
            kill(-copies[k], SIGKILL);
    for (int k = 0; k < 100 && access(g_farm.dir, F_OK) == 0; k++) { /* a compiler may still write there */
        nftw(g_farm.dir, farm_unlink, 8, FTW_DEPTH | FTW_PHYS);
        poll(NULL, 0, 10);
    }
    _exit(0);
}

/* The janitor's work is done once it has ended. */
static void farm_close(void)
{
    close(g_farm.alive);
    g_farm.alive = -1;
    waitpid(g_farm.janitor, NULL, 0);
}

/* Whether this link's backends may go to the farm: by the trexe beside the project's own recc, past bga's wrapper. */
static int farm_open(const struct json *j)
{
    extern char **environ;
    char recc[PATH_MAX] = "", at[PATH_MAX], *platform = NULL;
    const char *path = getenv("PATH"), *server = getenv("RECC_SERVER"), *why = NULL;
    const char *back = getenv("RECC_FALLBACK_TO_LOCAL");
    if (!j->farm)
        return 0;
    while (path && *path && !*recc) {
        size_t n = strcspn(path, ":");
        if (snprintf(at, sizeof at, "%.*s/recc", (int)n, path) >= (int)sizeof at || access(at, X_OK) != 0 ||
            !realpath(at, recc) || strcmp(recc + (strlen(recc) > 10 ? strlen(recc) - 10 : 0), "/farm/recc") == 0)
            *recc = 0;
        path += n + (path[n] == ':');
    }
    if (*recc)
        snprintf(g_farm.trexe, sizeof g_farm.trexe, "%.*s/trexe", (int)(strrchr(recc, '/') - recc), recc);
    if (access(g_farm.trexe, X_OK) != 0)
        why = *recc ? "no trexe beside recc" : "no recc on PATH";
    else if (!server || !*server)
        why = "no RECC_SERVER";
    else if (!back || !*back)
        why = "no RECC_FALLBACK_TO_LOCAL";
    for (int k = 0; !why && k < RECC_FILES; k++)
        why = recc_file(recc, k, at) && access(at, F_OK) == 0 ? at : NULL;
    for (long k = 0; !why && environ[k]; k++)
        why = farm_variable(environ, k, &platform) ? NULL : text("%.*s", (int)strcspn(environ[k], "="), environ[k]);
    for (long k = 1; !why && k < j->common.args.n; k++)
        why = farm_arg(&j->common.args, k) ? NULL : j->common.args.v[k];
    for (long k = 0; !why && k < j->njobs; k++)
        why = farm_file(&j->jobs[k]);
    for (long k = 0; !why && k < j->common.in.n; k++)
        why = strchr(j->common.in.v[k], ':') ? j->common.in.v[k] : NULL;
    siginfo_t si;
    if (!why && waitid(P_ALL, 0, &si, WEXITED | WNOHANG | WNOWAIT) != 0 && errno != ECHILD)
        why = "waitid is refused here"; /* the janitor would not hear which groups have ended */
    if (!why && ((platform && !farm_word(&g_farm.link, platform)) || !farm_directory(j->njobs)))
        why = "no directory for the farm's files here";
    if (why)
        say("bga: dtlto: this link's backends are compiled here, not by the farm: %.300s\n", why);
    return !why;
}

/* The lender's seat: its connection, or -1. An answer, never a wait; `*open` is 0 when none came at all. */
static int farm_seat(int *open)
{
    int s = lender_connect();
    char c = 'a';
    struct pollfd p = {s, POLLIN, 0};
    struct rlimit most;
    if (s >= 0 && getrlimit(RLIMIT_NOFILE, &most) == 0 && (rlim_t)s + FDS_KEPT >= most.rlim_cur) {
        close(s);
        return -1;
    }
    if (s >= 0 && lender_say(s, 'T') == 0)
        while (c == 'a' && (*open = poll(&p, 1, SEAT_MS) > 0) && recv(s, &c, 1, 0) == 1)
            ;
    if (c == 'g')
        return s;
    if (!*open)
        say("bga: dtlto: bga gives no answer: the rest of this link runs on this host\n");
    if (s >= 0)
        close(s);
    return -1;
}

/* trexe's command as `b->at` says. */
static int farm_command(const struct json *j, const struct backend *b, struct strv *a)
{
    const struct job *job = &j->jobs[b->job];
    const struct strv *in[] = {&j->common.in, &job->in}, *args[] = {&j->common.args, &job->args};
    int ok = farm_word(a, g_farm.trexe);
    for (long k = 0; k < g_farm.link.n; k++)
        if (b->at != AWAY || strncmp(g_farm.link.v[k], "--request-timeout=", 18) != 0) /* it would bound the whole wait */
            ok &= farm_word(a, g_farm.link.v[k]);
    if (b->at == CANCEL)
        return ok && farm_word(a, text("--operation=%s", b->op)) && farm_word(a, "--cancel");
    ok &= farm_word(a, text("--d=%s", g_farm.dir));
    if (b->at == AWAY)
        return ok && farm_word(a, text("--operation=%s", b->op)) && farm_word(a, "--wait");
    ok &= farm_word(a, "--no-wait") && farm_word(a, text("--working-dir=%s", g_farm.cwd + 1));
    for (int s = 0; s < 2; s++)
        for (long k = 0; k < in[s]->n; k++) {
            const char *w = in[s]->v[k];
            ok &= farm_word(a, *w == '/' ? text("--input-path=%s:%s", w, w) : text("--input-path=%s:%s/%s", w, g_farm.cwd, w));
        }
    for (long k = 0; k < job->out.n; k++)
        ok &= farm_word(a, text("--output-path=%s", job->out.v[k]));
    for (long k = 0; k < g_farm.env.n; k++)
        ok &= farm_word(a, g_farm.env.v[k]);
    for (int s = 0; s < 2; s++)
        for (long k = 0; k < args[s]->n; k++)
            ok &= farm_word(a, args[s]->v[k]);
    return ok;
}

/* The file a submission prints its operation into. */
static int farm_said(const struct backend *b)
{
    char path[64];
    snprintf(path, sizeof path, "%s/op-%ld", g_farm.dir, b->job);
    return open(path, O_RDWR | O_CREAT | O_EXCL | O_CLOEXEC, 0600);
}

/* A trexe that gets no command, or no exec, is one more bad end. */
static int farm_start(const struct json *j, struct backend *b, long submit_ms, const sigset_t *old, const struct sigaction *chld)
{
    struct strv a = {NULL, 0, 0};
    sigset_t mask = *old;
    pid_t me = getpid();
    b->until = b->at == AWAY ? 0 : mono_ms() + (b->at == SUBMIT ? submit_ms : FARM_MS);
    if ((b->pid = fork()) != 0)
        return b->pid > 0;
    if (b->at != CANCEL) {
        prctl(PR_SET_PDEATHSIG, SIGKILL);
    } else { /* a cancellation outlives a distributor that is ended, and ends by itself */
        signal(SIGALRM, SIG_DFL);
        sigdelset(&mask, SIGALRM);
        alarm(FARM_MS / 1000);
    }
    if (getppid() == me && farm_command(j, b, &a) && (b->at != SUBMIT || dup2(b->said, 1) == 1)) {
        restore(&mask, chld);
        execv(a.v[0], a.v);
    }
    _exit(127);
}

/* The operation a submission printed, unless its result is `there`. One too long for trexe's argument could not be cancelled. */
static int farm_op(struct backend *b, int there)
{
    static char line[ARG_BYTES - sizeof "--operation=" + 2]; /* the longest, a byte that says "longer", and the end */
    ssize_t n = there ? 0 : pread(b->said, line, sizeof line - 1, 0);
    close(b->said);
    line[n > 0 ? n : 0] = 0;
    line[strcspn(line, "\n")] = 0;
    if (strlen(line) == sizeof line - 1) {
        say("bga: dtlto: a backend on the farm is not cancelled: the name of its operation is too long\n");
        return 0;
    }
    return *line && (b->op = strdup(line));
}

/* Where a backend that runs here while the farm has it too writes output `k`. */
static char *farm_beside(long job, long k)
{
    return text("%s/here-%ld-%ld", g_farm.dir, job, k);
}

/* Whether each output of `b` is there and none is empty (clang exits 0 on an input it lacks, and leaves an empty object); with
 * `move`, each is moved to where lld reads it. */
static int farm_take(const struct json *j, const struct backend *b, int move)
{
    const struct strv *out = &j->jobs[b->job].out;
    struct stat st;
    int ok = 1;
    for (long k = 0; ok && k < out->n; k++) {
        char *from = b->at == BOTH ? farm_beside(b->job, k) : text("%s/%s", g_farm.dir, out->v[k]);
        ok = from && (move ? rename(from, out->v[k]) == 0 : stat(from, &st) == 0 && S_ISREG(st.st_mode) && st.st_size > 0);
        free(from);
    }
    return ok;
}

/* One backend: common.args then its own, the entry mask and CHLD back, no pool fd (the vault is O_CLOEXEC). `beside` the farm's,
 * it writes in the link's directory and leads a group, which the janitor ends where this process cannot. */
static pid_t dtlto_spawn(const struct json *j, long k, int beside, const sigset_t *old, const struct sigaction *chld)
{
    const struct strv *job = &j->jobs[k].args, *common = &j->common.args;
    char **args = malloc((size_t)(common->n + job->n + 1) * sizeof *args);
    if (!args)
        return -1;
    memcpy(args, common->v, (size_t)common->n * sizeof *args);
    if (job->n)
        memcpy(args + common->n, job->v, (size_t)job->n * sizeof *args);
    args[common->n + job->n] = NULL;
    pid_t p = fork();
    if (p > 0 && beside)
        setpgid(p, p);
    if (p == 0) {
        if (beside && setpgid(0, 0) == 0)
            farm_tell(getpid());
        if (beside)
            signal(SIGTTOU, SIG_IGN), signal(SIGTTIN, SIG_IGN); /* a group of its own is a terminal's background */
        for (char **a = args + common->n; beside && *a; a++)
            if (farm_output(&j->jobs[k], *a) >= 0 && !(*a = farm_beside(k, farm_output(&j->jobs[k], *a))))
                _exit(127);
        restore(old, chld);
        execvp(args[0], args);
        say("bga: %s: cannot run %s: %s\n", g_tool, args[0], strerror(errno));
        _exit(127);
    }
    free(args);
    return p;
}

/* Ends each child that nobody waits for: past its time, or its backend is done, or the farm's clients have to `end`. A copy gets TERM
 * and FARM_MS: it may be deaf, or stopped by a terminal. The ms until the next one's time, or -1. */
static int farm_due(const struct json *j, struct backend *v, long running, int stop, int64_t end)
{
    int64_t now = mono_ms(), next = -1;
    for (struct backend *b = v; b < v + running; b++) {
        int done = j->jobs[b->job].done;
        if (b->at == BOTH && !b->until && (done || stop)) {
            kill(-b->pid, SIGTERM);
            b->until = now + FARM_MS;
        }
        int64_t left = b->until ? (end && end < b->until && b->at != BOTH ? end : b->until) - now : 1;
        if (b->at == AWAY ? done || end : left <= 0)
            kill(b->at == BOTH ? -b->pid : b->pid, SIGKILL);
        else if (b->until && (next < 0 || left < next))
            next = left;
    }
    return (int)next;
}

/* `dtlto`: lld's ThinLTO distributor. The `--slots` lld holds run a backend each; every further one runs on a
 * token read from the pool, one `acquire` row per token; a freed slot starts the next pending backend, and a
 * token goes home once none is pending. Held slots are never written to the pool. UX-3180: with a farm a backend goes there
 * while the lender has a seat; submitting it takes a slot or a token, waiting for it takes the seat alone. */
static int dtlto_main(int argc, char **argv, const sigset_t *catch, const sigset_t *old, const struct sigaction *chld)
{
    /* lld gone, its slots are make's again: SIGTERM (caught) ends the backends and returns the tokens (UX-1651). */
    pid_t parent = getppid();
    prctl(PR_SET_PDEATHSIG, SIGTERM);
    if (getppid() != parent)
        kill(getpid(), SIGTERM);
    long slots = 1, cap = cpus(), submit_ms = SUBMIT_MS;
    const char *compiler = NULL, *file = NULL;
    for (int i = 2; i < argc; i++) {
        const char *a = argv[i], *end = a + strlen(a);
        if (strncmp(a, "--slots=", 8) == 0 && parse_int(a + 8, end, CAP_MAX, &slots) == 0 && slots > 0)
            continue;
        if (strncmp(a, "--cap=", 6) == 0 && parse_int(a + 6, end, CAP_MAX, &cap) == 0)
            continue;
        if (strncmp(a, "--submit-ms=", 12) == 0 && parse_int(a + 12, end, CAP_MAX, &submit_ms) == 0)
            continue;
        if (strncmp(a, "--compiler=", 11) == 0 && a[11])
            compiler = a + 11;
        else if (i == argc - 1 && strncmp(a, "--", 2) != 0)
            file = a;
        else
            return usage();
    }
    if (!file)
        return usage();
    g_tool = "dtlto";
    struct json j;
    if (json_read(&j, file)) {
        if (j.start)
            say("bga: dtlto: %s: malformed at byte %ld: %s\n", file, j.where, j.why);
        else
            say("bga: dtlto: cannot read %s: %s\n", file, j.why);
        return 2;
    }
    struct strv *common = &j.common.args;
    if (common->n == 0 || !*common->v[0]) {
        if (!compiler) {
            say("bga: dtlto: %s: common.args[0] is empty and no --compiler= names one\n", file);
            return 2;
        }
        if (common->n)
            common->v[0] = (char *)compiler;
        else if (strv_push(common, (char *)compiler))
            return 2;
    }
    g_ledger = getenv("BST_TRACE_JOBSERVER_LEDGER");
    const char *audited = getenv("BST_TRACE_JOBSERVER_AUDITED");
    ssize_t ns = readlink("/proc/self/ns/pid", g_pidns, sizeof g_pidns - 1);
    g_pidns[ns > 0 ? ns : 0] = 0;
    if (cap > j.njobs - slots)
        cap = j.njobs > slots ? j.njobs - slots : 0; /* a token past the last backend is never read */
    int sent = farm_open(&j), farm = sent;

    struct relay r = {.vault = -1, .own = -1, .audited = audited && strcmp(audited, "1") == 0, .cap = cap};
    char auth_buf[AUTH_MAX];
    const char *flags = getenv("MAKEFLAGS"), *auth = last_auth(flags, auth_buf, NULL);
    struct stat id;
    r.vault = auth && token_check(auth, &id) == 0 ? vault_open(auth, &id) : -1;
    if (r.vault >= 0)
        book_injected_only(&id);
    r.bytes = malloc((size_t)cap + 1);
    struct backend *v = calloc((size_t)j.njobs * 2 + 1, sizeof *v); /* a job has one child here and one trexe at most */
    long *queue = calloc((size_t)j.njobs + 1, sizeof *queue), queued = j.njobs;
    if (!r.bytes || !v || !queue)
        return 2;
    if (r.vault < 0) { /* a serial make's recipe gets no auth: its slots alone; outside make, the cap too */
        say("bga: dtlto: jobserver unavailable (%s): running on %ld slot(s)\n", auth ? auth : "",
            flags ? slots : slots + cap);
        ledger_row("unavailable", 0);
        slots += flags ? 0 : cap;
        r.cap = 0;
    }

    for (long k = 0; k < queued; k++)
        queue[k] = k;
    long next = 0, running = 0, used = 0; /* `used`: the children that hold a slot or a token */
    long seats = 0, copies = 0; /* the farm's clients that live, one a seat; the copies beside them */
    int sig = pending(catch), stop = sig != 0, failed = 0, backoff = 0;
    int64_t want_since = 0, end = 0;
    int sigfd = signalfd(-1, catch, SFD_NONBLOCK | SFD_CLOEXEC); /* a token or a signal, whichever first */
    for (;;) {
        int hold; /* nothing starts: the link is over, or it quits the farm and a process of that is left */
        while (!(hold = stop || (g_farm.quit && seats + copies > 0)) && used < slots + r.held) {
            if (g_farm.quit && sent) {
                farm_close();
                sent = farm = 0;
            }
            struct backend b = {.job = -1, .at = sent ? BOTH : HERE, .seat = -1, .said = -1};
            if (next < queued) {
                b.job = queue[next++];
                if (j.jobs[b.job].done)
                    continue; /* by the farm, after its copy here had failed */
                if (farm && !j.jobs[b.job].here && (b.seat = farm_seat(&farm)) >= 0) {
                    if ((b.said = farm_said(&b)) >= 0)
                        b.at = SUBMIT;
                    else
                        close(b.seat); /* no file for its answer: this host's fault, and not the farm's */
                }
            } else if (used < slots) { /* a slot is idle: the last one sent is the likeliest to wait for the farm */
                b.at = BOTH;
                for (long k = 0; k < running; k++)
                    if (v[k].at == AWAY && !j.jobs[v[k].job].here && v[k].job > b.job)
                        b.job = v[k].job;
            }
            if (b.job < 0)
                break;
            j.jobs[b.job].here = b.at != SUBMIT;
            b.pid = b.at == SUBMIT ? -1 : dtlto_spawn(&j, b.job, b.at == BOTH, old, chld);
            if (b.at == SUBMIT ? !farm_start(&j, &b, submit_ms, old, chld) : b.pid < 0) {
                say("bga: dtlto: cannot fork: %s\n", strerror(errno));
                if (b.at == SUBMIT) {
                    close(b.said);
                    close(b.seat);
                }
                if (sent) { /* the farm's processes, the janitor too, may be what is too many */
                    farm_quit();
                    queue[--next] = b.job; /* each job that is not done was taken from here, so there is room */
                } else {
                    failed = stop = 1;
                }
                continue;
            }
            copies += b.at == BOTH;
            seats += b.at == SUBMIT;
            v[running++] = b;
            used++;
        }
        int want = !hold && next < queued && r.held < r.cap;
        char c;
        if (!want)
            want_since = 0;
        else if (!want_since)
            want_since = mono_ns();
        if (want && !backoff && read(r.vault, &c, 1) == 1) {
            g_want = 1;
            g_wait_ns = mono_ns() - want_since;
            if (ledger_row("acquire", 1) == 0) {
                r.bytes[r.held++] = c;
                want_since = 0;
            } else { /* no row, no holder: the byte goes home and the demand waits a tick */
                int why = errno;
                if (give_back(r.vault, &c, 1) != 0)
                    say("bga: dtlto: 1 token could not be written back\n");
                say_refused(why, r.vault, slots + r.held);
                backoff = 1;
            }
            continue;
        }
        while (r.held > 0 && (hold || next >= queued) && r.held > used - slots)
            relay_give(&r);
        if (running == 0 && (stop || next >= queued))
            break;
        end = !hold ? 0 : end ? end : mono_ms() + FARM_MS;
        int left = farm_due(&j, v, running, stop, end);
        struct timespec tick = {0, TICK_NS}, zero = {0, 0}, due = {left / 1000, left % 1000 * 1000000L};
        int s;
        if (want && !backoff) {
            struct pollfd pv[2] = {{r.vault, POLLIN, 0}, {sigfd, POLLIN, 0}};
            poll(pv, sigfd >= 0 ? 2 : 1, sigfd >= 0 ? left : (int)(TICK_NS / 1000000));
            s = sigtimedwait(catch, NULL, &zero);
        } else {
            s = sigtimedwait(catch, NULL, want ? &tick : left >= 0 ? &due : NULL);
            backoff = 0;
        }
        if (s > 0 && s != SIGCHLD) {
            sig = sig ? sig : s;
            stop = 1;
            for (long k = 0; k < running; k++)
                if (v[k].at == HERE) /* a copy's group gets its TERM below */
                    kill(v[k].pid, s);
        }
        int status;
        pid_t gone;
        while ((gone = reap(0, WNOHANG, &status)) > 0) {
            long k = 0;
            while (k < running && v[k].pid != gone)
                k++;
            if (k == running)
                continue;
            struct backend b = v[k];
            struct job *job = &j.jobs[b.job];
            v[k] = v[--running];
            used -= b.at <= SUBMIT;
            copies -= b.at == BOTH;
            int ok = WIFEXITED(status) && WEXITSTATUS(status) == 0, over = b.at == CANCEL;
            if (b.at <= BOTH) {
                int good = !job->done && ok && (b.at == HERE || (farm_take(&j, &b, 0) && farm_take(&j, &b, 1)));
                if (good) {
                    job->done = 1;
                } else if (!job->done && !stop && b.at == BOTH) { /* the farm's processes may have had what it lacked */
                    farm_quit();
                    queue[--next] = b.job;
                } else if (!job->done) {
                    failed = stop = 1; /* the running ones finish; nothing new starts */
                }
                continue;
            }
            int there = ok && !over && farm_take(&j, &b, 0); /* a cached result, whose compiler may have printed too */
            int named = b.at == SUBMIT && farm_op(&b, there);
            if (named && ok && !stop && !g_farm.quit) {
                b.at = AWAY;
                if (farm_start(&j, &b, submit_ms, old, chld)) {
                    v[running++] = b;
                    continue;
                }
                say("bga: dtlto: cannot fork: %s\n", strerror(errno));
                farm_quit();
            }
            if (!over) {
                over = b.at == SUBMIT && !named; /* nothing to cancel */
                if (!job->done && !stop && there && farm_take(&j, &b, 1)) {
                    over = job->done = 1;
                } else if (!job->done && !stop) {
                    if (farm && !g_farm.quit)
                        say("bga: dtlto: a backend came back from the farm with no good result: it and the rest of this link run on this host\n");
                    if (!g_farm.quit) {
                        farm = 0;
                        lender_say(b.seat, 'B');
                    }
                    if (!job->here) {
                        queue[--next] = b.job;
                        if (g_farm.quit && next + 1 < queued) { /* below the one that failed: it may be a real error */
                            queue[next] = queue[next + 1];
                            queue[next + 1] = b.job;
                        }
                    }
                    job->here = 1;
                }
                b.at = CANCEL;
            }
            if (!over && farm_start(&j, &b, submit_ms, old, chld)) {
                v[running++] = b;
                continue;
            }
            if (!over)
                say("bga: dtlto: a backend on the farm is not cancelled: cannot fork: %s\n", strerror(errno));
            close(b.seat);
            seats--;
        }
    }
    for (long k = 0; k < j.njobs; k++)
        failed |= !j.jobs[k].done;
    if (sent)
        farm_close();
    while (r.held > 0)
        relay_give(&r);
    sig = sig ? sig : pending(catch);
    if (sig)
        reraise(sig);
    return failed;
}

/* UX-3182: recc's own setting `name` (with no RECC_), 1 when on: the environment over `recc.conf`, whose last file
 * and last line win (recc/env.cpp). A line is `key=value`, its key in any case; empty is off. */
static int recc_conf(const char *path, const char *name, int on)
{
    char line[4096];
    size_t len = strlen(name);
    FILE *f = fopen(path, "re");
    while (f && fgets(line, sizeof line, f))
        if (strncasecmp(line, name, len) == 0 && line[len] == '=')
            on = line[len + 1] && line[len + 1] != '\n';
    if (f)
        fclose(f);
    return on;
}

static int recc_has(const char *recc, const char *name)
{
    char key[64], path[PATH_MAX];
    snprintf(key, sizeof key, "RECC_%s", name);
    const char *env = getenv(key);
    if (env)
        return *env != 0;
    int on = 0;
    for (int k = 0; k < RECC_FILES; k++)
        on = recc_file(recc, k, path) ? recc_conf(path, name, on) : on;
    return on;
}

#define LENDER_MS 3000  /* an `a` comes within its 100 ms tick */
#define CANCEL_MS 2000  /* recc's own call to CancelOperation */

/* The lender's socket, or -1: no wait, so a full queue or a lender that is gone is "no loan". */
static int lender_connect(void)
{
    const char *path = getenv("BGA_LEND");
    struct sockaddr_un at = {.sun_family = AF_UNIX};
    if (!path || !*path || strlen(path) >= sizeof at.sun_path)
        return -1;
    strcpy(at.sun_path, path);
    int s = socket(AF_UNIX, SOCK_SEQPACKET | SOCK_NONBLOCK | SOCK_CLOEXEC, 0);
    if (s >= 0 && connect(s, (struct sockaddr *)&at, sizeof at) != 0) {
        close(s);
        return -1;
    }
    return s;
}

static int lender_say(int s, char what)
{
    char said[1024];
    const char *element = getenv("BST_TRACE_ELEMENT"), *inv = getenv("BST_TRACE_INVOCATION");
    int n = snprintf(said, sizeof said, "%c%.512s\t%.64s", what, element ? element : "", inv ? inv : "");
    return s >= 0 && send(s, said, (size_t)n, MSG_NOSIGNAL) == n ? 0 : -1;
}

/* The hand-back: the next make job may start only once this returns. End of file, an error or any byte but `a` is an
 * answer. `a` says the lender heard this client: with none in LENDER_MS there is no loan to wait for. A signal is not
 * waited out, the lender is owed the token. */
static int lender_settle(int s, const sigset_t *catch, int sigfd)
{
    char c = 0;
    int heard = 0;
    int64_t end = mono_ms() + LENDER_MS;
    if (lender_say(s, 'R') != 0)
        return 0;
    while (heard || mono_ms() < end) {
        struct pollfd p[2] = {{s, POLLIN, 0}, {sigfd, POLLIN, 0}};
        if (poll(p, sigfd >= 0 ? 2 : 1, heard && sigfd >= 0 ? -1 : 100) < 0 && errno != EINTR)
            return 0;
        int sig = pending(catch);
        if (sig)
            return sig;
        if (p[0].revents && !(recv(s, &c, 1, 0) < 0 && (errno == EAGAIN || errno == EINTR))) {
            if (c != 'a')
                return 0;
            heard = 1;
            c = 0;
        }
    }
    return 0;
}

/* `lend -- RECC CC ...`: recc writes a byte to a private pipe as its Execute() starts, and this asks for a loan; it
 * leaves the byte, which recc reads back when Execute() ends. A signal goes to recc, which cancels its call, and this ends
 * as recc does; past CANCEL_MS it ends of the signal, and recc with it. Neither waits for the token: it is owed. */
static int lend_main(int argc, char **argv, const sigset_t *catch, const sigset_t *old, const struct sigaction *chld)
{
    if (argc < 5 || strcmp(argv[2], "--") != 0)
        return usage();
    char **cmd = argv + 3, auth[AUTH_MAX], flags[64];
    static const char *const here[] = {"CACHE_ONLY", "COMPILE_CACHE_ONLY", "RUNNER_COMMAND", "VERIFY"};
    const char *lender = getenv("BGA_LEND");
    int lends = lender && *lender && last_auth(getenv("MAKEFLAGS"), auth, NULL), slot[2], status = 0, sig = 0;
    for (size_t k = 0; lends && k < sizeof here / sizeof here[0]; k++)
        lends = !recc_has(cmd[0], here[k]); /* these compile on this host while Execute() runs */
    if (!lends || pipe2(slot, O_CLOEXEC) != 0) {
        restore(old, chld);
        execvp(cmd[0], cmd);
        say("bga: recc: cannot run %s: %s\n", cmd[0], strerror(errno));
        return 127;
    }
    int fallback = recc_has(cmd[0], "FALLBACK_TO_LOCAL"), sigfd = signalfd(-1, catch, SFD_NONBLOCK | SFD_CLOEXEC);
    pid_t me = getpid(), child = fork();
    if (child == 0) {
        prctl(PR_SET_PDEATHSIG, SIGKILL);
        if (getppid() != me)
            _exit(127);
        int fd = fcntl(slot[1], F_DUPFD, 3); /* recc opens it by name, both ways */
        snprintf(flags, sizeof flags, "--jobserver-auth=fifo:/proc/self/fd/%d", fd);
        setenv("MAKEFLAGS", flags, 1);
        setenv("RECC_USE_JOBSERVER", "1", 1);
        setenv("RECC_FALLBACK_TO_LOCAL", "", 1); /* recc's own would run before the token is back */
        restore(old, chld);
        execvp(cmd[0], cmd);
        say("bga: recc: cannot run %s: %s\n", cmd[0], strerror(errno));
        _exit(127);
    }
    int lent = -1, asks = child > 0, ends = 0;
    int64_t until = 0;
    while (child > 0) {
        struct pollfd p[2] = {{sigfd, POLLIN, 0}, {slot[0], POLLIN, 0}};
        poll(p, asks ? 2 : 1, sigfd >= 0 && !ends ? -1 : 100);
        if ((sig = pending(catch)) != 0) {
            kill(child, sig);
            until = ends ? until : mono_ms() + CANCEL_MS;
            ends = sig;
            asks = 0;
        }
        if (ends && mono_ms() >= until)
            reraise(ends); /* PDEATHSIG ends recc; the lender reads this connection's end */
        if (asks && p[1].revents) {
            asks = 0;
            if ((lent = lender_connect()) >= 0 && lender_say(lent, 'L') != 0) {
                close(lent);
                lent = -1;
            }
        }
        struct timespec zero = {0, 0};
        sigset_t one;
        sigemptyset(&one);
        sigaddset(&one, SIGCHLD);
        sigtimedwait(&one, NULL, &zero);
        if (reap(child, WNOHANG, &status) == child)
            break;
    }
    if (child < 0) {
        say("bga: recc: cannot fork: %s\n", strerror(errno));
        return 126;
    }
    int died = WIFSIGNALED(status) ? WTERMSIG(status) : 0, code = WEXITSTATUS(status);
    int failed = !died && !ends && (code == 101 || code == 102); /* recc's own two: the farm, not the compiler */
    if (failed && !fallback) {
        lent = lent >= 0 ? lent : lender_connect();
        lender_say(lent, 'F');
    }
    if (lent >= 0 && !ends && (sig = lender_settle(lent, catch, sigfd)) != 0)
        reraise(sig);
    if (died)
        reraise(died);
    if (failed && fallback) {
        restore(old, chld);
        execvp(cmd[1], cmd + 1);
        say("bga: recc: cannot run %s: %s\n", cmd[1], strerror(errno));
        return 127;
    }
    return code;
}

static int dispatch(int argc, char **argv)
{
    /* signal(7)'s Term and Core defaults but KILL and the synchronous faults (SEGV BUS ILL FPE TRAP SYS). */
    static const int caught[] = {SIGHUP,  SIGINT,  SIGQUIT,   SIGABRT, SIGUSR1, SIGUSR2, SIGPIPE, SIGALRM,
                                 SIGTERM, SIGSTKFLT, SIGXCPU, SIGXFSZ, SIGVTALRM, SIGPROF, SIGIO, SIGPWR};
    sigset_t catch, old;
    struct sigaction chld;
    sigemptyset(&catch);
    sigaddset(&catch, SIGCHLD);
    for (size_t k = 0; k < sizeof caught / sizeof caught[0]; k++)
        hold(&catch, caught[k]);
    for (int s = SIGRTMIN; s <= SIGRTMAX; s++)
        hold(&catch, s);
    sigprocmask(SIG_BLOCK, &catch, &old);
    sigaction(SIGCHLD, NULL, &chld);
    signal(SIGCHLD, SIG_DFL);

    if (argc >= 3 && strcmp(argv[1], "relay") == 0 && strncmp(argv[2], "--", 2) == 0)
        return attach_main(argc, argv, &catch);
    if (argc >= 2 && strcmp(argv[1], "relay") == 0)
        return relay_main(argc, argv, &catch, &old, &chld);
    if (argc >= 2 && strcmp(argv[1], "as") == 0)
        return as_main(argc, argv, &old, &chld);
    if (argc == 2 && strcmp(argv[1], "check") == 0)
        return check_main(&catch);
    if (argc >= 2 && strcmp(argv[1], "gate") == 0)
        return gate_main(argc, argv, &catch, &old, &chld);
    if (argc >= 2 && strcmp(argv[1], "dtlto") == 0)
        return dtlto_main(argc, argv, &catch, &old, &chld);
    if (argc >= 2 && strcmp(argv[1], "lend") == 0)
        return lend_main(argc, argv, &catch, &old, &chld);
    const char *cap_s = NULL, *budget_s = NULL;
    int i = 2;
    if (argc < 2 || strcmp(argv[1], "run") != 0)
        return usage();
    for (; i < argc && strcmp(argv[i], "--") != 0; i += 2) {
        if (i + 1 >= argc)
            return usage();
        if (strcmp(argv[i], "--tool") == 0)
            g_tool = argv[i + 1];
        else if (strcmp(argv[i], "--cap") == 0)
            cap_s = argv[i + 1];
        else if (strcmp(argv[i], "--budget-ms") == 0)
            budget_s = argv[i + 1];
        else
            return usage();
    }
    if (i + 1 >= argc)
        return usage();
    char **cmd = argv + i + 1;
    long cap = count_or(cap_s, CAP_MAX, cpus());
    long budget = 50;
    if (budget_s && parse_int(budget_s, budget_s + strlen(budget_s), 86400000L, &budget) != 0)
        budget = 50;
    g_ledger = getenv("BST_TRACE_JOBSERVER_LEDGER");
    const char *audited = getenv("BST_TRACE_JOBSERVER_AUDITED");
    ssize_t ns = readlink("/proc/self/ns/pid", g_pidns, sizeof g_pidns - 1);
    g_pidns[ns > 0 ? ns : 0] = 0;

    char auth_buf[AUTH_MAX];
    const char *auth = last_auth(getenv("MAKEFLAGS"), auth_buf, NULL);
    struct stat id;
    int vault = auth && token_check(auth, &id) == 0 ? vault_open(auth, &id) : -1;
    if (vault >= 0)
        book_injected_only(&id);
    char *buf = vault >= 0 ? malloc((size_t)cap) : NULL;
    long held = 0;
    int acquired = 0; /* 0 no pool, 1 the `acquire` row landed, 2 it was refused: none owed */
    if (vault >= 0 && !buf) {
        close(vault);
        vault = -1;
    }
    if (vault < 0) {
        say("bga: %s: jobserver unavailable (%s): running on the implicit token\n", g_tool, auth ? auth : "");
        ledger_row("unavailable", 0);
    } else {
        held = take(vault, buf, cap, budget);
        acquired = ledger_row("acquire", held) == 0 ? 1 : 2;
    }

    char grant[512];
    snprintf(grant, sizeof grant, "%s:%ld:%ld", g_tool, (long)getpid(), held + 1);
    int sig = pending(&catch), status = 0;
    pid_t child = sig ? -1 : fork();
    if (child == 0) {
        setenv("BGA_TOKEN_GRANT", grant, 1);
        sigaction(SIGCHLD, &chld, NULL);
        sigprocmask(SIG_SETMASK, &old, NULL);
        execvp(cmd[0], cmd);
        say("bga: %s: cannot run %s: %s\n", g_tool, cmd[0], strerror(errno));
        _exit(127);
    }
    if (child < 0 && !sig)
        say("bga: %s: cannot fork: %s\n", g_tool, strerror(errno));
    while (child > 0) {
        int s = sigwaitinfo(&catch, NULL);
        if (s == SIGCHLD) {
            if (reap(child, WNOHANG, &status) == child)
                break;
        } else if (s > 0) {
            sig = sig ? sig : s;
            kill(child, s);
        } else if (errno != EINTR) {
            while (reap(child, 0, &status) < 0 && errno == EINTR)
                ;
            break;
        }
    }

    /* The owner's order (UX-1460 review): the row, then the bytes; a refused row under an auditor keeps them,
     * and no token's fate is the tool's exit (UX-3666). */
    if (acquired == 1 && ledger_row("release", held) != 0 && held > 0 && audited && strcmp(audited, "1") == 0) {
        say("bga: %s: the release row was refused; %ld token(s) left to the leak audit\n", g_tool, held);
    } else if (held > 0 && give_back(vault, buf, held) != 0) {
        say("bga: %s: %ld token(s) could not be written back\n", g_tool, held);
    }
    sig = sig ? sig : pending(&catch);
    if (sig)
        reraise(sig);
    int code = child < 0                ? 126
               : WIFEXITED(status)      ? WEXITSTATUS(status)
               : WIFSIGNALED(status)    ? 128 + WTERMSIG(status)
                                        : 1;
    return code;
}

int main(int argc, char **argv)
{
    int code = dispatch(argc, argv);
    char how[16];
    snprintf(how, sizeof how, "%d", code & 0xff);
    trace_self(how);
    return code;
}
