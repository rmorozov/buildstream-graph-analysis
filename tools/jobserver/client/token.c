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
 * UX-1517: an `acquire` row carries `want`, `got` and `wait_s`, on CLOCK_MONOTONIC.
 */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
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
#include <sys/stat.h>
#include <sys/types.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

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
#define TICK_NS 10000000L
#define GATE_FRESH_MS 750L /* three of PoolController's 0.25 s ticks: an older gate file reads red */

static const char *g_tool = "";
static const char *g_ledger;
static char g_pidns[256];
static char g_subpool[64]; /* UX-1543: a relay's rows name its child pipe, `dev:ino`, and its width */
static long g_width;
static long g_want = -1; /* UX-1517: the next `acquire` row's demand, and its wait: */
static int64_t g_wait_ns; /* 64 bits where `long` is 32 (i686, armv7l): 2.15 s of ns wraps it */

/* A write's own SIGPIPE or SIGXFSZ, blocked here, is its errno (EPIPE, EFBIG), never a signal held for the tool. */
static ssize_t quiet_write(int fd, const void *buf, size_t n)
{
    sigset_t before, own;
    sigemptyset(&before);
    sigpending(&before);
    ssize_t w = write(fd, buf, n);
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

static void say(const char *fmt, ...)
{
    char line[1024];
    va_list ap;
    va_start(ap, fmt);
    int n = vsnprintf(line, sizeof line, fmt, ap);
    va_end(ap);
    if (n > 0)
        quiet_write(2, line, (size_t)n < sizeof line ? (size_t)n : sizeof line - 1);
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

/* One row framed `\n{...}\n`, one O_APPEND write: 0 when it landed through its `}` (or there is no ledger),
 * -1 when it was refused. A shorter write is a prefix no reader parses; the next row's `\n` isolates it. */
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
    put(row, &n, ",\"element\":\"");
    const char *element = getenv("BST_TRACE_ELEMENT");
    put_json(row, &n, element ? element : "");
    if (*g_subpool) {
        put(row, &n, "\",\"subpool\":\"");
        put(row, &n, g_subpool);
        snprintf(num, sizeof num, "\",\"width\":%ld}\n", g_width);
        put(row, &n, num);
    } else {
        put(row, &n, "\"}\n");
    }
    if (n >= ROW_MAX - 1)
        return -1;
    /* A link is followed (the ledger may be one), but only to a regular file: a FIFO the sandbox linked here is
     * the vault or no reader at all, and a row written into it mints tokens or blocks (UX-1528 review 3). */
    int fd = open(g_ledger, O_WRONLY | O_APPEND | O_CREAT | O_CLOEXEC | O_NONBLOCK, 0666);
    if (fd < 0)
        return -1;
    struct stat st;
    if (fstat(fd, &st) != 0 || !S_ISREG(st.st_mode)) {
        close(fd);
        return -1;
    }
    ssize_t w = quiet_write(fd, row, n);
    close(fd);
    return w >= (ssize_t)n - 1 ? 0 : -1;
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
                                      "reopen failed", "auth too long"};
enum { TRUSTED, NO_AUTH, MALFORMED, MISSING_FIFO, NOT_FIFO, CLOSED_FD, NOT_PIPE, UNRELATED_PAIR, REOPEN_FAILED,
       TOO_LONG };
static int g_auth_long; /* last_auth found a last word of AUTH_MAX bytes or more */

/* The one trust rule (UX-1452): the auth names one FIFO, both ends of a pair alike; `id` is that FIFO. */
static int token_check(const char *auth, struct stat *id)
{
    if (strncmp(auth, "fifo:", 5) == 0) {
        if (!auth[5])
            return MALFORMED;
        return stat(auth + 5, id) != 0 ? MISSING_FIFO : S_ISFIFO(id->st_mode) ? TRUSTED : NOT_FIFO;
    }
    int r, w;
    struct stat ws;
    if (parse_pair(auth, &r, &w))
        return MALFORMED;
    if (fstat(r, id) || fstat(w, &ws))
        return CLOSED_FD;
    if (!S_ISFIFO(id->st_mode) || !S_ISFIFO(ws.st_mode))
        return NOT_PIPE;
    return same_fifo(id, &ws) ? TRUSTED : UNRELATED_PAIR;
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
    return fd;
}

/* The value of the last `--jobserver-auth=` or `--jobserver-fds=` word, as make's own clients read it. */
static const char *last_auth(const char *flags, char *out, int *fds)
{
    const char *found = NULL;
    size_t len = 0;
    while (flags && *flags) {
        while (*flags == ' ' || *flags == '\t' || *flags == '\n')
            flags++;
        const char *word = flags;
        while (*flags && *flags != ' ' && *flags != '\t' && *flags != '\n')
            flags++;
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
    if (!found || len >= AUTH_MAX)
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

/* UX-1517: one clock across sandboxes - a wall step never reads as a wait. */
static int64_t mono_ns(void)
{
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (int64_t)ts.tv_sec * INT64_C(1000000000) + ts.tv_nsec;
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

static void reraise(int sig)
{
    sigset_t one;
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
    fputs("usage: bga-token run --tool T --cap N --budget-ms M -- command [args...]\n"
          "       bga-token relay N [--mode ceiling|adaptive] [--argv0 NAME] -- command [args...]\n"
          "       bga-token as NAME -- command [args...]\n"
          "       bga-token check\n",
          stderr);
    return 2;
}

/* UX-1543: a relay's books. `bytes` are the parent tokens it holds, as read; `kept` are owed to the audit. */
struct relay {
    int vault, own, audited, adaptive, quiet;
    long width, held, kept, cap, floor;
    int64_t want_since; /* the first step that found demand unmet, or 0 */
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
        r->kept++;
    } else if (give_back(r->vault, &c, 1) != 0) {
        say("bga: %s: 1 token could not be written back\n", g_tool);
        r->kept++;
    }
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
    if (ledger_row("acquire", 1) != 0) { /* the token went home: the demand is still unmet, its wait runs on */
        if (give_back(r->vault, &c, 1) != 0)
            say("bga: %s: 1 token could not be written back\n", g_tool);
        return;
    }
    r->want_since = 0;
    r->bytes[r->held++] = c;
    if (give_back(r->own, &c, 1) != 0)
        relay_give(r);
}

/* Demand is the child pipe emptied: at most one idle token there, at most N-1 held unless borrowing. */
static void relay_step(struct relay *r)
{
    long idle = readable(r->own);
    if (r->held <= r->width - 1)
        r->quiet = 0;
    int borrow = r->held >= r->width - 1 && relay_borrows(r), returned = 0;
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
    if (idle == 0 && (r->held < r->width - 1 || borrow))
        relay_take(r);
    else
        r->want_since = 0; /* demand met: the next wait starts when the pipe next runs dry */
}

/* MAKEFLAGS less every auth and -j word, plus the child pipe's auth in the spelling the parent's was given, all
 * before a `--`: what follows it is make's command-line variables, kept as they are. */
static char *child_flags(const char *flags, int fds, int rd, int wr)
{
    size_t room = (flags ? strlen(flags) : 0) + 64;
    char *out = malloc(room), *at = out;
    const char *vars = NULL;
    if (!out)
        return NULL;
    while (flags && *flags) {
        while (*flags == ' ' || *flags == '\t' || *flags == '\n')
            flags++;
        const char *word = flags;
        while (*flags && *flags != ' ' && *flags != '\t' && *flags != '\n')
            flags++;
        if (flags - word == 2 && word[0] == '-' && word[1] == '-') {
            vars = word;
            break;
        }
        if (word == flags || !strncmp(word, "--jobserver-auth=", 17) || !strncmp(word, "--jobserver-fds=", 16) ||
            !strncmp(word, "-j", 2) || !strncmp(word, "--jobs", 6))
            continue;
        at += sprintf(at, " %.*s", (int)(flags - word), word);
    }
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

/* No sub-pool the relay can build: the command as given, its -jN already dropped, MAKEFLAGS' auth kept (UX-1560). */
static int relay_uncapped(char **cmd, const char *path, const sigset_t *old, const struct sigaction *chld)
{
    restore(old, chld);
    execvp(path, cmd);
    fprintf(stderr, "bga: %s: cannot run %s: %s\n", g_tool, path, strerror(errno));
    return 127;
}

/* `relay N`: a sub-pool of N-1 slots backed by the parent pool, one ledger row per parent token. */
static int relay_main(int argc, char **argv, const sigset_t *catch, const sigset_t *old, const struct sigaction *chld)
{
    struct relay r = {-1, -1, 0, 1, 0, 0, 0, 0, 0, 0, 0, NULL, NULL};
    const char *argv0 = NULL;
    int i = 3;
    if (argc < 3 || parse_int(argv[2], argv[2] + strlen(argv[2]), CAP_MAX, &r.width) || r.width < 2)
        return usage();
    for (; i < argc && strcmp(argv[i], "--") != 0; i += 2) {
        if (i + 1 >= argc)
            return usage();
        if (strcmp(argv[i], "--mode") == 0 && (!strcmp(argv[i + 1], "ceiling") || !strcmp(argv[i + 1], "adaptive")))
            r.adaptive = strcmp(argv[i + 1], "adaptive") == 0;
        else if (strcmp(argv[i], "--argv0") == 0)
            argv0 = argv[i + 1];
        else
            return usage();
    }
    if (i + 1 >= argc)
        return usage();
    char **cmd = argv + i + 1;
    const char *path = cmd[0];
    if (argv0)
        cmd[0] = (char *)argv0;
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
    r.cap = r.adaptive && BORROW_MAX > r.width - 1 ? BORROW_MAX : r.width - 1;
    r.bytes = malloc((size_t)r.cap);
    if (r.vault >= 0 && r.bytes && pipe(p) == 0 && !low_fd_moved(&p[0]) && !low_fd_moved(&p[1])) {
        snprintf(fdpath, sizeof fdpath, "/proc/self/fd/%d", p[0]);
        r.own = open(fdpath, O_RDWR | O_NONBLOCK | O_CLOEXEC);
        if (r.own >= 0 && (fstat(p[0], &ps) || fstat(r.own, &os) || !same_fifo(&ps, &os))) {
            close(r.own);
            r.own = -1;
        }
    }
    char *child_mf = r.own >= 0 ? child_flags(flags, fds, p[0], p[1]) : NULL;
    if (!child_mf) {
        /* A fifo goes down as the pair the relay's own child gets (make 4.2 stops on a fifo auth): the checked
         * vault, blocking and inherited - its own description, so make's are untouched. */
        int fl = r.vault >= 0 && strncmp(auth, "fifo:", 5) == 0 ? fcntl(r.vault, F_GETFL) : -1;
        if (fl >= 0 && !fcntl(r.vault, F_SETFL, fl & ~O_NONBLOCK) && !fcntl(r.vault, F_SETFD, 0) &&
            (child_mf = child_flags(flags, fds, r.vault, r.vault)))
            setenv("MAKEFLAGS", child_mf, 1);
        say("bga: %s: jobserver unavailable (%s): -j%ld not applied, joining the pool uncapped\n", g_tool,
            auth ? auth : "", r.width);
        ledger_row("unavailable", 0);
        return relay_uncapped(cmd, path, old, chld);
    }
    snprintf(g_subpool, sizeof g_subpool, "%" PRIu64 ":%" PRIu64, (uint64_t)ps.st_dev, (uint64_t)ps.st_ino);
    g_width = r.width;
    relay_take(&r); /* the lookahead: make's first extra job finds it */

    int sig = pending(catch), status = 0;
    pid_t child = sig ? -1 : fork();
    if (child == 0) {
        char relay[96];
        snprintf(relay, sizeof relay, "%ld@%s", r.width, g_subpool);
        setenv("MAKEFLAGS", child_mf, 1);
        setenv("BGA_TOKEN_RELAY", relay, 1); /* `N@dev:ino`: the doctor names the relay its pipe belongs to */
        unsetenv("BST_TRACE_JOBSERVER_LEDGER"); /* the subtree's tokens are the relay's: its rows alone count them */
        unsetenv("BST_TRACE_JOBSERVER_AUDITED");
        restore(old, chld);
        execvp(path, cmd);
        fprintf(stderr, "bga: %s: cannot run %s: %s\n", g_tool, path, strerror(errno));
        _exit(127);
    }
    close(p[0]);
    close(p[1]);
    if (child < 0 && !sig)
        say("bga: %s: cannot fork: %s\n", g_tool, strerror(errno));
    while (child > 0) {
        struct timespec tick = {0, TICK_NS};
        int s = sigtimedwait(catch, NULL, &tick);
        if (s > 0 && s != SIGCHLD) {
            sig = sig ? sig : s;
            kill(child, s);
        }
        if (waitpid(child, &status, WNOHANG) == child)
            break;
        relay_step(&r);
    }
    char sink[256];
    while (read(r.own, sink, sizeof sink) > 0)
        ;
    while (r.held > 0)
        relay_give(&r);
    sig = sig ? sig : pending(catch);
    if (sig)
        reraise(sig);
    int code = child < 0 ? 126 : WIFEXITED(status) ? WEXITSTATUS(status) : WIFSIGNALED(status) ? 128 + WTERMSIG(status) : 1;
    return r.kept && code == 0 ? 1 : code;
}

/* `as NAME`: the command with argv[0] NAME, so make's `$(MAKE)` names the wrapper on PATH, not the real path. */
static int as_main(int argc, char **argv, const sigset_t *old, const struct sigaction *chld)
{
    if (argc < 5 || strcmp(argv[3], "--") != 0)
        return usage();
    const char *path = argv[4];
    argv[4] = argv[2];
    restore(old, chld);
    execvp(path, argv + 4);
    fprintf(stderr, "bga: cannot run %s: %s\n", path, strerror(errno));
    return 127;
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

int main(int argc, char **argv)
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

    if (argc >= 2 && strcmp(argv[1], "relay") == 0)
        return relay_main(argc, argv, &catch, &old, &chld);
    if (argc >= 2 && strcmp(argv[1], "as") == 0)
        return as_main(argc, argv, &old, &chld);
    if (argc == 2 && strcmp(argv[1], "check") == 0)
        return check_main(&catch);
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
        fprintf(stderr, "bga: %s: cannot run %s: %s\n", g_tool, cmd[0], strerror(errno));
        _exit(127);
    }
    if (child < 0 && !sig)
        say("bga: %s: cannot fork: %s\n", g_tool, strerror(errno));
    while (child > 0) {
        int s = sigwaitinfo(&catch, NULL);
        if (s == SIGCHLD) {
            if (waitpid(child, &status, WNOHANG) == child)
                break;
        } else if (s > 0) {
            sig = sig ? sig : s;
            kill(child, s);
        } else if (errno != EINTR) {
            while (waitpid(child, &status, 0) < 0 && errno == EINTR)
                ;
            break;
        }
    }

    /* The owner's order (UX-1460 review): the row, then the bytes; a refused row under an auditor keeps them. */
    int kept = 0;
    if (acquired == 1 && ledger_row("release", held) != 0 && held > 0 && audited && strcmp(audited, "1") == 0) {
        say("bga: %s: the release row was refused; %ld token(s) left to the leak audit\n", g_tool, held);
        kept = 1;
    } else if (held > 0 && give_back(vault, buf, held) != 0) {
        say("bga: %s: %ld token(s) could not be written back\n", g_tool, held);
        kept = 1;
    }
    sig = sig ? sig : pending(&catch);
    if (sig)
        reraise(sig);
    int code = child < 0                ? 126
               : WIFEXITED(status)      ? WEXITSTATUS(status)
               : WIFSIGNALED(status)    ? 128 + WTERMSIG(status)
                                        : 1;
    return kept && code == 0 ? 1 : code;
}
