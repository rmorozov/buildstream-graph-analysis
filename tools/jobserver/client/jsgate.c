/* UX-1854: bga-jsgate.so, an LD_PRELOAD that feeds the pool a make mints from the pool it inherited.
 *
 * Identity: it acts only in `make`/`gmake` whose MAKEFLAGS names an auth (the last one before `--`), or, when that is
 * hidden or dead, whose BGA_POOL does (UX-1844: a name that is no pool any more leaves make one job), and whose
 * environment names BGA_TOKEN and no BST_TRACE_JOBSERVER_SUBPOOL=off (its own pool beside ours). That auth is
 * reopened at construction, before main (4.3 closes the inherited fds when it resets), as its own description,
 * O_CLOEXEC, at fd 900 or above.
 * Seed: the latest pipe/pipe2, or mkfifo of a GMfifo path, is the candidate pool; its fds are known by inode. Every
 * write(w, "+", 1) to it while make holds no token it read from it is swallowed. A return needs a prior read.
 * Attach: the first swallowed byte double-forks `$BGA_TOKEN relay --attach W,W --ctl C --done D --life L`, its first
 * fork with no exit signal so make never sees a child; MAKEFLAGS names the reopened auth as the vault. The relay answers
 * `r` on done within ANSWER_MS of the socketpair, or make runs on its own slot, one line. Each swallowed byte
 * is one `+` on ctl, never waited on: one unsent is owed. After `r` the gate never ungates: a relay gone (a failed
 * send, done hung up before a pool read) is said once, its copies drained, and make's returns swallowed.
 * Stop: make's close(w) closes its L (every process make forks holds one), sends every owed `+`, then a stop byte,
 * and waits for done to reach EOF (the relay has read its copies back) through at most ANSWER_MS of the relay's
 * silence, saying a relay that did not answer. From then on make's reads of its pool, by inode in its own pid, answer
 * `+` up to its seed and then EOF: its exit count is the gate's, whatever the relay does.
 * Pair (UX-1856, UX-1799's residual): a make whose main object holds "GNU Make" and "jobserver-auth" but no
 * "jobserver-style" (4.2-4.3) and whose own argv, read whole from /proc/self/cmdline, sets no width by make 4.4.1's
 * getopt table (bga_make_scan; doubt is a width) gets MAKEFLAGS' `fifo:` auth rewritten in place to `N,N`, N its own
 * O_RDWR description at 900 or above, the one fd whose CLOEXEC is cleared; no FIFO, no fd or no room leaves it, and
 * make stops on `fifo:` as before. No gate fd ever takes a number the auth names: make may close it, or re-exec on it.
 * Noinherit (UX-2054, SV 58232 by hand): then a 4.2-4.3 whose named fds pass trust.h's pair_trusted sets FD_CLOEXEC
 * on each above 2 when it is 4.3 (".EXTRA_PREREQS": its pre_child(1) re-opens them for `+` children) or its argv
 * surely sets a width.
 * Cut (UX-3783): a make whose argv surely sets a width loses the auth from its flags before main, or it reads it twice.
 * Trust (UX-2059): an inherited `R,W` is a pool only by pair_trusted (R reads, W writes, R == W only O_RDWR), here,
 * in reopen() and in token_check alike. Lift (UX-2063): a FIFO a GNU make's pipe, open or dup puts on a fd 0-2 closed
 * at start moves above 2; 4.2-4.3 with fds 1+2 closed get fd 2 read-only on /dev/null, closed to
 * their parse of a pair (UX-2393).
 * Lent (UX-3066): tokens make itself read from the inherited pool are counted, and go home as it dies by a signal it
 * catches: 4.4's handler closes that pool, their tokens unreturned. The handler first sets its signal to default; ours
 * goes there instead, so its own last kill() and a second such signal while it waits both send them home, then end it.
 * Reset line (UX-2758): `-jN forced in submake: ...` over the pool the shim injected (BST_TRACE_JOBSERVER_POOL) is not
 * printed: the same make outside a capture has no pool to reset. Over another make's pool it is, as there.
 * The relay and its stop protocol: docs/design/jobserver-protocol.md (`relay --attach`).
 * Meter (UX-3742): make, and a ninja that joins it, count the tokens they read from the pool the shim injected and the
 * time in their wait for one, and write both at their end (`client`, `client_end`). No byte moves for it.
 * Name (UX-1856): the relay alone gets BGA_JSGATE_MAKE=pid:start:t[:r,w], this image as the hook's START binds it.
 * Probe (UX-1859): `make --bga-jsgate-probe` under BGA_JSGATE_PROBE=fd:ppid writes `g` (gated GNU make),
 * `l` (loaded in one, no pool) or `n`, exits. */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <errno.h>
#include <fcntl.h>
#include <limits.h>
#include <link.h>
#include <poll.h>
#include <signal.h>
#include <stdarg.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/resource.h>
#include <sys/select.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/syscall.h>
#include <sys/uio.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

#include "trust.h"

#ifndef SYS_close_range
#define SYS_close_range 436
#endif
#ifndef SYS_pwritev2
#define SYS_pwritev2 -1
#endif
#ifndef WRITE_NOWAIT
#define WRITE_NOWAIT 0x8 /* RWF_NOWAIT: pipes take it from Linux 6.5 */
#endif
#define SAY_NS 1000000000LL
#define FD_FLOOR 900
#define AUTH_MAX 4096
#define MARK "BGA_JSGATE_VAULT"
#define ARGS_MAX (128 * 1024)
#define TICK_MS 10 /* how often the stop wait looks for the relay's progress */
#define ANSWER_MS 1000 /* every wait on the relay: its `r`, and its silence inside the stop */

static ssize_t (*r_write)(int, const void *, size_t);
static ssize_t (*r_read)(int, void *, size_t);
static ssize_t (*r_read_chk)(int, void *, size_t, size_t);
static int (*r_close)(int);
static int (*r_pipe)(int[2]);
static int (*r_pipe2)(int[2], int);
static int (*r_mkfifo)(const char *, mode_t);
static int (*r_open)(const char *, int, ...), (*r_openat)(int, const char *, int, ...), (*r_dup)(int);
static int (*r_fcntl)(int, int, ...);
static void (*(*r_signal)(int, void (*)(int)))(int);
static int (*r_fputs)(const char *, FILE *);
static int (*r_pselect)(int, fd_set *, fd_set *, fd_set *, const struct timespec *, const sigset_t *);
static int (*r_ppoll)(struct pollfd *, nfds_t, const struct timespec *, const sigset_t *);
static int (*r_execvp)(const char *, char *const *);
static int (*r_open_2)(const char *, int), (*r_openat_2)(int, const char *, int);

static int g_on;             /* identity held and the gate not yet stopped */
static int g_par = -1;       /* the inherited pool, our own description: the relay's vault */
static char *g_token;        /* $BGA_TOKEN, absolute when it resolved */
static pid_t g_pid;          /* the make this gate belongs to; a vfork child shares its memory */
static sigset_t g_start;     /* make's mask at its seed, after it reset the launcher's: blocked there says nothing */
static int g_cand, g_frozen; /* a candidate pool is noted; frozen at the first swallowed byte */
static dev_t g_dev;
static ino_t g_ino;
static int g_r = -1, g_w = -1; /* fds known to be the candidate's ends */
static int g_ours;             /* the inherited pool is the one the shim injected */
static long g_lent;            /* tokens make itself read from the inherited pool and holds */
static long g_seeded, g_held;  /* seed bytes swallowed; tokens make read from its pool and holds */
static int g_ctl = -1, g_done = -1, g_life = -1; /* UX-1910: g_life, L's write end, held by all make forks */
static pid_t g_relay;
static long g_owed;                         /* `+` a full ctl did not take yet */
static int g_dead;                          /* the relay went after its `r` */
static char g_said_dead[128], g_said_stop[160]; /* formatted at the spawn: a fatal handler formats nothing */
static int g_said_dead_n, g_said_stop_n;
static int g_armed;     /* make's stop has run: its pool reads are counted, never disarmed in this image */
static long g_counted;  /* `+` the counted reads gave back */
static int g_ninja;     /* no make: the meter alone acts here */
static int g_blind;     /* this make has no pselect: its wait is inside a read, unmeasured */
static struct {         /* UX-3742, in ns; `held` tokens since `at` */
    long long at, held_ns, wait_ns, first, from;
    long held, peak;
    int open, want; /* its `client` row is written; ninja's last read found no token */
} g_meter;
static char g_make[80]; /* UX-1856: `BGA_JSGATE_MAKE=pid:start:t`, "" when the start was unread */

/* UX-2045: musl 1.2.4 answers no dlsym for the LFS names, whose plain ones are 64-bit there */
static void *next64(const char *name, const char *plain)
{
    void *at = dlsym(RTLD_NEXT, name);
    return at ? at : dlsym(RTLD_NEXT, plain);
}

static void resolve(void)
{
    r_write = (ssize_t(*)(int, const void *, size_t))dlsym(RTLD_NEXT, "write");
    r_read = (ssize_t(*)(int, void *, size_t))dlsym(RTLD_NEXT, "read");
    r_read_chk = (ssize_t(*)(int, void *, size_t, size_t))dlsym(RTLD_NEXT, "__read_chk");
    r_fcntl = (int (*)(int, int, ...))dlsym(RTLD_NEXT, "fcntl");
    r_close = (int (*)(int))dlsym(RTLD_NEXT, "close");
    r_pipe = (int (*)(int[2]))dlsym(RTLD_NEXT, "pipe");
    r_pipe2 = (int (*)(int[2], int))dlsym(RTLD_NEXT, "pipe2");
    r_mkfifo = (int (*)(const char *, mode_t))dlsym(RTLD_NEXT, "mkfifo");
    r_open = (int (*)(const char *, int, ...))next64("open64", "open");
    r_openat = (int (*)(int, const char *, int, ...))next64("openat64", "openat");
    r_dup = (int (*)(int))dlsym(RTLD_NEXT, "dup");
    r_pselect = (int (*)(int, fd_set *, fd_set *, fd_set *, const struct timespec *, const sigset_t *))dlsym(RTLD_NEXT,
                                                                                                           "pselect");
    r_ppoll = (int (*)(struct pollfd *, nfds_t, const struct timespec *, const sigset_t *))dlsym(RTLD_NEXT, "ppoll");
    r_execvp = (int (*)(const char *, char *const *))dlsym(RTLD_NEXT, "execvp");
    r_signal = (void (*(*)(int, void (*)(int)))(int))dlsym(RTLD_NEXT, "signal");
    r_fputs = (int (*)(const char *, FILE *))dlsym(RTLD_NEXT, "fputs");
    r_open_2 = (int (*)(const char *, int))dlsym(RTLD_NEXT, "__open64_2");
    r_openat_2 = (int (*)(int, const char *, int))dlsym(RTLD_NEXT, "__openat64_2");
    dlerror(); /* the names musl lacks: their message is no failure of the program's own next dlsym */
}

/* The value of the last `--jobserver-auth=`/`--jobserver-fds=` word before `--`, as token.c's last_auth reads it; with
 * `cut`, the last one that starts before *cut (NULL: any), which then points at it, a value of no use as "". */
static const char *last_auth(const char *flags, char *out, const char **cut)
{
    const char *found = NULL, *before = cut ? *cut : NULL, *word;
    size_t len = 0;
    while ((word = flag_word(&flags))) {
        if ((flags - word == 2 && word[0] == '-' && word[1] == '-') || (before && word >= before))
            break;
        size_t skip = !strncmp(word, "--jobserver-auth=", 17) ? 17 : !strncmp(word, "--jobserver-fds=", 16) ? 16 : 0;
        if (skip) {
            found = word + skip;
            len = (size_t)(flags - found);
            if (cut)
                *cut = word;
        }
    }
    if (found && cut && (len >= AUTH_MAX || !plain_word(found, len)))
        len = 0;
    if (!found || (!len && !cut) || len >= AUTH_MAX || !plain_word(found, len))
        return NULL;
    memcpy(out, found, len);
    out[len] = 0;
    return out;
}

/* A decimal fd ending at `end`, or -1. */
static int fd_word(const char *s, const char *end)
{
    long v = 0;
    if (s == end)
        return -1;
    for (; s < end; s++)
        if (*s < '0' || *s > '9' || (v = v * 10 + (*s - '0')) > INT_MAX)
            return -1;
    return (int)v;
}

static int g_lift; /* bit k: fd k was closed when a GNU make started */
static pid_t g_fill; /* the make whose closed fd 2 is our /dev/null */
static int g_asked; /* its last fcntl: 1 F_SETFL of fd 2, 2 output_init's look at fd 1 after it, 3 an fd found open */
static int g_sniped; /* UX-2672: this make is a 4.2: a pool read that finds nothing would block, or end it on EAGAIN */
static int g_named[2] = {-1, -1}; /* the fds MAKEFLAGS' auth names: make may close them, so no gate fd lands there */

static dev_t g_adev; /* the inherited auth's FIFO, known before g_par is */
static ino_t g_aino;
static int g_aset;

static int is_at(const struct stat *e, int fd)
{
    struct stat st;
    return fd >= 0 && fstat(fd, &st) == 0 && st.st_dev == e->st_dev && st.st_ino == e->st_ino;
}

/* fd 2 is a pool, the vault, ctl, done or L, any file the gate knows: its bytes there would be tokens. */
static int stderr_is_ours(void)
{
    struct stat e;
    if (fstat(2, &e) != 0)
        return 1;
    if ((g_aset && e.st_dev == g_adev && e.st_ino == g_aino) || (g_cand && e.st_dev == g_dev && e.st_ino == g_ino))
        return 1;
    int fds[] = {g_par, g_ctl, g_done, g_life, g_r, g_w, g_named[0], g_named[1]};
    for (size_t i = 0; i < sizeof fds / sizeof *fds; i++)
        if (is_at(&e, fds[i]))
            return 1;
    return 0;
}

static long long g_said; /* ns this process has waited for room in stderr */

static void say_nap(void)
{
    struct timespec a, b;
    clock_gettime(CLOCK_MONOTONIC, &a);
    poll(NULL, 0, TICK_MS);
    clock_gettime(CLOCK_MONOTONIC, &b);
    g_said += (b.tv_sec - a.tv_sec) * 1000000000LL + (b.tv_nsec - a.tv_nsec) + 1;
}

/* Where no write on fd 2 can refuse to wait: from a child that sends make no signal, killed when the second is spent (token.c's
 * write_child). */
static ssize_t say_child(const char *line, size_t n)
{
    sigset_t all, mask;
    pid_t me = getpid();
    int status = 0;
    sigfillset(&all);
    sigprocmask(SIG_SETMASK, &all, &mask); /* the child runs none of make's handlers */
    long child = syscall(SYS_clone, 0UL, 0UL, 0UL, 0UL, 0UL);
    if (child == 0) {
        ssize_t k = 0;
        syscall(SYS_prctl, 1L /* PR_SET_PDEATHSIG */, (long)SIGKILL, 0L, 0L, 0L);
        for (; n && getppid() == me && (k = syscall(SYS_write, 2, line, n)) > 0; n -= (size_t)k)
            line += k;
        syscall(SYS_exit_group, n ? 1L : 0L);
    }
    sigprocmask(SIG_SETMASK, &mask, NULL);
    while (child > 0 && waitpid((pid_t)child, &status, __WALL | WNOHANG) == 0) {
        if (g_said >= SAY_NS)
            kill((pid_t)child, SIGKILL);
        say_nap();
    }
    errno = EIO; /* killed or refused: the rest of the line is dropped, and its signal was the child's */
    return child > 0 && status == 0 ? (ssize_t)n : -1;
}

/* A write on fd 2 that returns EAGAIN where it would wait; O_NONBLOCK there would be every other writer's too. */
static ssize_t say_now(mode_t kind, const char *line, size_t n)
{
    struct iovec part = {(void *)line, n};
    if (S_ISREG(kind))
        return r_write(2, line, n);
    if (S_ISSOCK(kind))
        return send(2, line, n, MSG_DONTWAIT | MSG_NOSIGNAL);
    ssize_t k = syscall(SYS_pwritev2, 2L, &part, 1L, -1L, -1L, (long)WRITE_NOWAIT);
    if (k >= 0 || errno == EAGAIN || errno == EPIPE || errno == EBADF)
        return k;
    return say_child(line, n); /* a terminal, or a pipe before Linux 6.5 */
}

/* Every byte the gate writes for a human: never into a pool (UX-1859), nor at the price of make's life: the signal of a
 * refused write is held back and taken (UX-2758), and a stderr with no room costs SAY_NS a process, then the line (UX-3960). */
static void say(const char *line, size_t n)
{
    static const int own[] = {SIGPIPE, SIGXFSZ};
    struct timespec now = {0, 0};
    sigset_t both, old, was, one;
    struct stat to;
    if (stderr_is_ours() || fstat(2, &to) != 0)
        return;
    sigemptyset(&both);
    sigaddset(&both, SIGPIPE);
    sigaddset(&both, SIGXFSZ);
    sigprocmask(SIG_BLOCK, &both, &old);
    sigemptyset(&was);
    sigpending(&was);
    ssize_t k;
    while (((k = say_now(to.st_mode, line, n)) > 0 && (n -= (size_t)k)) || (k < 0 && errno == EAGAIN && g_said < SAY_NS))
        k > 0 ? (void)(line += k) : say_nap();
    int e = k < 0 ? errno : 0;
    for (int i = 0; i < 2; i++)
        if (e == (i ? EFBIG : EPIPE) && !sigismember(&was, own[i])) {
            sigemptyset(&one);
            sigaddset(&one, own[i]);
            sigtimedwait(&one, NULL, &now);
        }
    sigprocmask(SIG_SETMASK, &old, NULL);
}

/* Said once, wherever the gate gives up after identity held. */
static int g_pairing; /* inside to_pair: a failed high() costs the pair, not the gate */

static void ungated(void)
{
    static const char line[] = "bga: jsgate: the gate cannot start; this make runs ungated\n";
    static const char pair[] = "bga: jsgate: no fd for the pair; this make keeps its fifo: auth\n";
    static int said[2];
    char own[96]; /* UX-1859: past identity the gate fails closed */
    int n = snprintf(own, sizeof own, "bga: jsgate: the gate cannot start; make %d runs on its own slot\n", (int)getpid());
    if (!said[g_pairing]++)
        g_pairing ? say(pair, sizeof pair - 1) : g_on ? say(own, (size_t)n) : say(line, sizeof line - 1);
}

/* `fd` moved to 900 or above, O_CLOEXEC; when no fd there is free, to 64 below the soft limit (never below 10). */

static int dup_from(int fd, int from)
{
    int hi = r_fcntl(fd, F_DUPFD_CLOEXEC, from);
    while (hi >= 0 && (hi == g_named[0] || hi == g_named[1])) {
        int next = r_fcntl(fd, F_DUPFD_CLOEXEC, hi + 1);
        r_close(hi);
        hi = next;
    }
    return hi;
}

static int dup_high(int fd)
{
    struct rlimit rl;
    int hi = fd >= 0 ? dup_from(fd, FD_FLOOR) : -1;
    if (fd >= 0 && hi < 0 && getrlimit(RLIMIT_NOFILE, &rl) == 0 && rl.rlim_cur <= INT_MAX)
        hi = dup_from(fd, rl.rlim_cur > 74 ? (int)rl.rlim_cur - 64 : 10);
    return hi;
}

static int high(int fd)
{
    int hi = dup_high(fd);
    if (fd >= 0 && hi < 0)
        ungated();
    if (fd >= 0)
        r_close(fd);
    return hi;
}

/* token.c's trust rule (trust.h's pair_trusted); reopened through the path, never make's description. */
static int reopen(const char *auth)
{
    char path[AUTH_MAX + 16];
    const char *comma = strchr(auth, ',');
    struct stat a, b;
    int r = comma ? fd_word(auth, comma) : -1, w = comma ? fd_word(comma + 1, comma + strlen(comma)) : -1;
    if (!strncmp(auth, "fifo:", 5))
        snprintf(path, sizeof path, "%s", auth + 5);
    else if (r >= 0 && w >= 0 && !fstat(r, &a) && !fstat(w, &b) &&
             pair_trusted(r, w, &a, &b, r_fcntl(r, F_GETFL), r_fcntl(w, F_GETFL)))
        snprintf(path, sizeof path, "/proc/self/fd/%d", r);
    else
        return -1;
    int fd = (int)syscall(SYS_openat, AT_FDCWD, path, O_RDWR | O_NONBLOCK | O_CLOEXEC); /* not the hook's open */
    if (fd < 0)
        return -1;
    if (fstat(fd, &a) != 0 || !S_ISFIFO(a.st_mode)) {
        r_close(fd);
        return -1;
    }
    g_adev = a.st_dev, g_aino = a.st_ino, g_aset = 1;
    return high(fd);
}

/* A decimal number ending at `stop` or the string's end, advanced past; -1 when there is none. */
static long long number(const char **s, char stop)
{
    long long v = 0;
    const char *p = *s;
    for (; *p >= '0' && *p <= '9' && v < (1LL << 59); p++)
        v = v * 10 + (*p - '0');
    if (p == *s || *p != stop)
        return -1;
    *s = p + (stop != 0);
    return v;
}

/* MARK, left by this gate's stop when make execs itself: `fd:dev:ino` of the vault, kept open across the exec. */
static int from_mark(void)
{
    const char *m = getenv(MARK);
    struct stat st;
    long long fd = m ? number(&m, ':') : -1, dev = fd >= 0 ? number(&m, ':') : -1, ino = dev >= 0 ? number(&m, 0) : -1;
    unsetenv(MARK);
    if (ino < 0 || fd > INT_MAX || fstat((int)fd, &st) != 0 || !S_ISFIFO(st.st_mode) ||
        (long long)st.st_dev != dev || (long long)st.st_ino != ino)
        return -1;
    g_adev = st.st_dev, g_aino = st.st_ino, g_aset = 1;
    return high((int)fd);
}

/* The main object (dl_iterate_phdr's first entry: a loader-run make's own image, not ld.so): bit 1 "GNU Make",
 * 2 "jobserver-auth" (4.2's spelling, the pair's reader), 4 "jobserver-style" (4.4 reads `fifo:`), 8 ".EXTRA_PREREQS"
 * (4.3 on); -1 unread. */
static const char *const MARKS[] = {"GNU Make", "jobserver-auth", "jobserver-style", ".EXTRA_PREREQS", "pselect"};

static int image_scan(struct dl_phdr_info *info, size_t size, void *out)
{
    (void)size;
    *(int *)out = 0;
    for (int i = 0; i < info->dlpi_phnum; i++) {
        const ElfW(Phdr) *ph = &info->dlpi_phdr[i];
        for (int m = 0; m < 5 && ph->p_type == PT_LOAD && (ph->p_flags & PF_R); m++)
            if (memmem((const void *)(info->dlpi_addr + ph->p_vaddr), ph->p_filesz, MARKS[m], strlen(MARKS[m])))
                *(int *)out |= 1 << m;
    }
    return 1;
}

/* make 4.4.1's long options (bga_make_longs, _common.sh): group, then `r` when it takes the next word. */
static const char *const LONGS[] = {
    "always-make:B:", "assume-new:W:r", "assume-old:o:r", "check-symlink-times:L:", "debug:D:", "directory:C:r",
    "dry-run:n:", "environment-overrides:e:", "eval:E:r", "file:f:r", "help:h:", "ignore-errors:i:",
    "include-dir:I:r", "jobs:j:", "jobserver-auth:A:r", "jobserver-fds:F:r", "jobserver-style:Y:r", "just-print:n:",
    "keep-going:k:", "load-average:l:", "makefile:f:r", "max-load:l:", "new-file:W:r", "no-builtin-rules:r:",
    "no-builtin-variables:R:", "no-keep-going:S:", "no-print-directory:P:", "no-silent:Q:", "old-file:o:r",
    "output-sync:O:", "print-data-base:p:", "print-directory:w:", "question:q:", "quiet:s:", "recon:n:",
    "shuffle:U:", "silent:s:", "stop:S:", "sync-mutex:M:r", "touch:t:", "trace:T:", "version:v:",
    "warn-undefined-variables:V:", "what-if:W:r", NULL};

/* `--name[=v]` as getopt_long reads it: its entry, or NULL when unknown or ambiguous (two groups). */
static const char *long_entry(const char *name, size_t len)
{
    const char *hit = NULL;
    for (const char *const *e = LONGS; *e; e++)
        if ((size_t)(strchr(*e, ':') - *e) == len && !strncmp(*e, name, len))
            return *e;
    for (const char *const *e = LONGS; *e; e++) {
        if ((size_t)(strchr(*e, ':') - *e) < len || strncmp(*e, name, len))
            continue;
        if (hit && strcmp(strchr(hit, ':'), strchr(*e, ':')))
            return NULL;
        hit = *e;
    }
    return hit;
}

/* 1 when make's own options (cmdline's last argc-1 words: a loader-run make's leads with ld.so's) set a width, by
 * make 4.4.1's getopt; 2 for an unread or cut cmdline, or any word in doubt. argc -1 (UX-2045): all but the first. */
static int may_set_width(int argc)
{
    long n = 0, k = 0, room = ARGS_MAX;
    char *buf = malloc((size_t)room), *more = NULL;
    int fd = buf ? (int)syscall(SYS_openat, AT_FDCWD, "/proc/self/cmdline", O_RDONLY | O_CLOEXEC) : -1;
    while (fd >= 0 && n < room && (k = syscall(SYS_read, fd, buf + n, room - n)) > 0)
        if ((n += k) == room && (more = malloc((size_t)room * 2))) { /* no realloc: what musl 1.1 exports is listed */
            memcpy(more, buf, (size_t)n);
            free(buf);
            buf = more, room *= 2;
        }
    if (fd >= 0)
        syscall(SYS_close, fd);
    int words = 0, eat = 0, width = fd < 0 || k < 0 || n >= room || n == 0 || buf[n - 1] || !argc ? 2 : 0;
    for (long i = 0; !width && i < n; i++)
        words += !buf[i];
    argc = argc < 0 ? words : argc;
    width = width ? width : argc > words ? 2 : 0;
    const char *w = buf;
    for (int skip = words - argc + 1; !width && skip > 0; skip--)
        w += strlen(w) + 1;
    for (; !width && w < buf + n; w += strlen(w) + 1) {
        if (eat) {
            eat = 0;
        } else if (!strcmp(w, "--")) {
            break;
        } else if (w[0] == '-' && w[1] == '-') {
            const char *eq = strchr(w, '='), *e = long_entry(w + 2, eq ? (size_t)(eq - w - 2) : strlen(w + 2));
            const char *g = e ? strchr(e, ':') + 1 : NULL;
            width = !e ? 2 : g[0] == 'j';
            eat = !width && !eq && g[2] == 'r';
        } else if (w[0] == '-' && w[1]) {
            size_t at = 0; /* strcspn by hand: the preloads link only what musl 1.1 exports */
            while (w[1 + at] && !strchr("jCfIoWElO", w[1 + at]))
                at++;
            width = w[1 + at] == 'j';
            eat = !width && w[1 + at] && strchr("CfIoWE", w[1 + at]) && !w[2 + at];
        }
    }
    free(buf);
    return width;
}

/* MAKEFLAGS' switch words in place, as bga_fifo_pair rewrites them: every auth word gone, `--jobserver-auth=N,N`
 * last, the variables from the blank before ` -- ` byte for byte; never longer than it was. */
static void to_pair(const char *auth)
{
    char *flags = getenv("MAKEFLAGS"), word[48];
    struct stat st;
    size_t len = flags ? strlen(flags) : 0, o = 0;
    char *out = flags ? malloc(len + sizeof word) : NULL;
    int fd = out ? (int)syscall(SYS_openat, AT_FDCWD, auth + 5, O_RDWR | O_CLOEXEC) : -1; /* not the hook's open */
    if (fd >= 0 && (fstat(fd, &st) != 0 || !S_ISFIFO(st.st_mode))) {
        r_close(fd);
        fd = -1;
    }
    if (fd >= 0)
        g_adev = st.st_dev, g_aino = st.st_ino, g_aset = 1;
    g_pairing = 1;
    fd = fd >= 0 ? high(fd) : -1;
    g_pairing = 0;
    const char *p = flags, *tail = flags + len, *start;
    while (fd >= 0 && (start = flag_word(&p))) {
        if (p - start == 2 && start[0] == '-' && start[1] == '-') {
            tail = start - 1;
            break;
        }
        if (!strncmp(start, "--jobserver-auth=", 17) || !strncmp(start, "--jobserver-fds=", 16))
            continue;
        if (o)
            out[o++] = ' ';
        memcpy(out + o, start, (size_t)(p - start));
        o += (size_t)(p - start);
    }
    int n = snprintf(word, sizeof word, "%s--jobserver-auth=%d,%d", o ? " " : "", fd, fd);
    if (fd >= 0 && tail >= flags && o + (size_t)n + strlen(tail) <= len && r_fcntl(fd, F_SETFD, 0) == 0) {
        memcpy(out + o, word, (size_t)n);
        memcpy(out + o + n, tail, strlen(tail) + 1);
        memcpy(flags, out, strlen(out) + 1);
    } else if (fd >= 0) {
        r_close(fd);
    }
    free(out);
}

/* A small /proc file into `buf`, NUL-ended, by raw calls as hook.c's read_proc: -1 unread. */
static long read_self(const char *path, char *buf, size_t cap)
{
    long fd = syscall(SYS_openat, AT_FDCWD, path, O_RDONLY | O_CLOEXEC);
    if (fd < 0)
        return -1;
    long n = syscall(SYS_read, (int)fd, buf, cap - 1);
    syscall(SYS_close, (int)fd);
    buf[n > 0 ? n : 0] = 0;
    return n;
}

/* A signed decimal at *s past any blanks, then past the blanks after it; *ok cleared when there is none. No strtol:
 * glibc 2.38's C23 names would raise the gate's floor above GLIBC_2.34. */
static long long signed_word(const char **s, int *ok)
{
    const char *p = *s;
    long long v = 0;
    while (*p == ' ' || *p == '\t')
        p++;
    int neg = *p == '-';
    const char *digits = p += neg;
    for (; *p >= '0' && *p <= '9' && v < (1LL << 59); p++)
        v = v * 10 + (*p - '0');
    *ok = *ok && p > digits && !(*p >= '0' && *p <= '9');
    while (*p == ' ' || *p == '\t' || *p == '\n')
        p++;
    *s = p;
    return neg ? -v : v;
}

/* hook.c's stat_start (UX-1864): field 22 of our own stat less the boottime offset in ticks; 0 unread. */
static unsigned long long self_start(void)
{
    char stat[1024], offsets[256];
    int ok = 1, timens = read_self("/proc/self/timens_offsets", offsets, sizeof offsets) > 0;
    const char *p = read_self("/proc/self/stat", stat, sizeof stat) > 0 ? strrchr(stat, ')') : NULL, *q = stat;
    if (!p || signed_word(&q, &ok) != (long long)syscall(SYS_getpid) || !ok || q[-1] != ' ' || p[1] != ' ')
        return 0;
    p += 2;
    for (int field = 3; field < 22; field++)
        if (!(p = strchr(p, ' ')) || !*++p)
            return 0;
    if (*p < '0' || *p > '9')
        return 0;
    long long start = signed_word(&p, &ok), sec = 0, nsec = 0;
    const char *line = timens ? strstr(offsets, "boottime ") : NULL;
    if (!ok || p[-1] != ' ')
        return 0;
    if (line) {
        line += 9;
        sec = signed_word(&line, &ok);
        nsec = signed_word(&line, &ok);
        if (!ok)
            return 0;
    }
    long long ticks = sec * 100 + nsec / 10000000;
    if (nsec % 10000000 || (ticks > 0 && ticks >= start))
        return 0;
    return (unsigned long long)(start - ticks);
}

/* This image's name for its relay's `attached` row, taken before the hook's constructor stamps its START. */
static void stamp(void)
{
    int saved = errno;
    struct timespec ts;
    unsigned long long start = self_start();
    if (start && clock_gettime(CLOCK_MONOTONIC, &ts) == 0)
        snprintf(g_make, sizeof g_make, "BGA_JSGATE_MAKE=%ld:%llu:%lld", (long)getpid(), start,
                 (long long)ts.tv_sec * 1000000000LL + ts.tv_nsec);
    errno = saved;
}

static char **g_argv, **g_envp; /* argv where libc hands it over; environ as make starts: argv lies below it */
static void jsgate_body(int argc);
static int is_vault(int fd);

/* 1 when the one word past argv[0] is PROBE; with no argv (argc -1), when cmdline's last one is. */
#define PROBE "--bga-jsgate-probe"
static int probed(int argc, char **argv)
{
    char line[4096];
    if (argc >= 0)
        return argc == 2 && !strcmp(argv[1], PROBE);
    long n = read_self("/proc/self/cmdline", line, sizeof line), at = n - (long)sizeof PROBE;
    return at > 0 && n < (long)sizeof line - 1 && !line[at - 1] && !strcmp(line + at, PROBE);
}

/* UX-1859: the prober's own child, by ppid, argv and a write-only FIFO, gets `g` when this image is a gated GNU make, `l`
 * (UX-2393) when it is one with no pool to gate: jsgate still lifts and fills there. */
static void probe(int argc, char **argv, const char *var)
{
    long long fd = number(&var, ':'), pid = fd < 0 ? -1 : number(&var, 0); /* strtol is 2.38's __isoc23 here */
    struct stat st;
    int image = 0;
    if (!probed(argc, argv) || getppid() != pid || fd < 0 || fd > INT_MAX ||
        fstat((int)fd, &st) || !S_ISFIFO(st.st_mode) || (r_fcntl((int)fd, F_GETFL) & O_ACCMODE) != O_WRONLY)
        return;
    dl_iterate_phdr(image_scan, &image);
    char c = (image & 3) != 3 ? 'n' : g_on ? 'g' : 'l';
    r_write((int)fd, &c, 1);
    exit(0);
}

__attribute__((constructor)) static void jsgate_init(int argc, char **argv, char **envp)
{
    const char *name = program_invocation_short_name, *var = getenv("BGA_JSGATE_PROBE");
    char mine[64] = "";
    g_envp = environ;
    int made = name && (!strcmp(name, "make") || !strcmp(name, "gmake"));
    if (argc < 0 || (uintptr_t)envp != (uintptr_t)argv + ((size_t)argc + 1) * sizeof *argv)
        argc = -1, argv = NULL; /* musl passes a constructor nothing */
    g_argv = argv;
    if (made && var) { /* a `#!` pin's shell passes it on to its make */
        snprintf(mine, sizeof mine, "%s", var);
        unsetenv("BGA_JSGATE_PROBE");
    }
    jsgate_body(argc);
    if (*mine)
        probe(argc, argv, mine);
}

/* UX-1844: the pool the capture injected, by the shim's own name for it, when no word of make's own names a live one: a
 * command-line MAKEFLAGS hides the auth from every make below. Its inode decides, never the path alone. */
static int injected(void)
{
    const char *named = getenv("BGA_POOL"), *path = named ? strchr(named, ':') : NULL; /* dev:ino:path */
    char id[64] = "";
    struct stat st;
    path = path ? strchr(path + 1, ':') : NULL;
    int fd = path ? (int)syscall(SYS_openat, AT_FDCWD, path + 1, O_RDWR | O_NONBLOCK | O_CLOEXEC) : -1;
    if (fd >= 0 && fstat(fd, &st) == 0 && S_ISFIFO(st.st_mode))
        snprintf(id, sizeof id, "%llu:%llu:", (unsigned long long)st.st_dev, (unsigned long long)st.st_ino);
    if (fd >= 0 && (!*id || strncmp(named, id, strlen(id)))) {
        r_close(fd);
        fd = -1;
    }
    if (fd < 0)
        return -1;
    g_adev = st.st_dev, g_aino = st.st_ino, g_aset = 1;
    return high(fd);
}

/* What make skips as white space. */
static int white(char c)
{
    return c == ' ' || (c >= '\t' && c <= '\r');
}

/* 1 at the start of a word of the flags value `s`: a blank behind an odd run of backslashes is inside one. */
static int starts(const char *s, const char *p)
{
    const char *q = p - 1;
    if (p == s)
        return 1;
    while (q > s && q[-1] == '\\')
        q--;
    return white(p[-1]) && !((p - 1 - q) & 1);
}

/* An assignment to MAKEFLAGS or GNUMAKEFLAGS, or to a name that make expands first. Make takes blanks around the name;
 * inside a flags value (`in`) a word ends at the first one with no backslash. */
static int sets_flags(const char *word, int in)
{
    if (!strncmp(word, "--e", 3) && strchr(word, '=')) /* --eval=TEXT, or as much of it as names it */
        word = strchr(word, '=') + 1;
    else if (!strncmp(word, "-E", 2))
        word += 2;
    const char *end = word, *stop;
    while (*end && *end != '=' && !(in && white(*end)))
        end += in && *end == '\\' && end[1] ? 2 : 1;
    if (*end != '=')
        return 0;
    if (memchr(word, '$', (size_t)(end - word)))
        return 1;
    for (stop = end; stop > word && (strchr("+:?!\\", stop[-1]) || white(stop[-1]));)
        stop--;
    while (*word == '\\' || white(*word))
        word++;
    word += !strncmp(word, "GNU", 3) ? 3 : 0;
    return stop - word == 9 && !memcmp(word, "MAKEFLAGS", 9);
}

/* Whether a word of the flags value may set make's flags again: an assignment to them, or an --eval that names them anywhere. */
static int evals_flags(const char *word)
{
    const char *next = word;
    if (!strncmp(word, "--e", 3) || !strncmp(word, "-E", 2))
        for (flag_word(&next); next-- > word;)
            if (!strncmp(next, "MAKEFLAGS", 9))
                return 1;
    return sets_flags(word, 1);
}

/* The auth words of `s` out, in place: by blanks, its length kept, with `pad`. Past ` -- `, only out of such an assignment;
 * of the environment's flags (no `pad`) only a word that is one, or one inside an --eval that sets flags (UX-3661).
 * 1 when nothing but blanks is left. */
static int cut_auth(char *s, int pad)
{
    int tail = 0, mine = 1, bare = 1;
    char *out = s;
    for (char *p = s; p && *p;) {
        char was = p == s ? ' ' : p[-1];
        if (white(was) && !tail && p[0] == '-' && p[1] == '-' && (white(p[2]) || !p[2]))
            tail = 1, mine = 0;
        else if (tail && starts(s, p))
            mine = sets_flags(p, 1);
        else if (!tail && !pad && starts(s, p) && was != '\n')
            mine = evals_flags(p) || !strncmp(p, "--jobserver-", 12);
        if (mine && (white(was) || was == '=') &&
            (!strncmp(p, "--jobserver-auth=", 17) || !strncmp(p, "--jobserver-fds=", 16)))
            for (; *p && !white(*p) && *p != '\\'; p++)
                if (pad)
                    *out++ = ' ';
        bare &= !*p || white(*p);
        if (*p)
            *out++ = *p++;
    }
    if (out)
        *out = 0;
    return bare;
}

/* argv as make will read it, below the start's environ (musl hands a constructor none); NULL when it is not there. */
static char **args(void)
{
    if (g_argv)
        return g_argv;
    uintptr_t *at = (uintptr_t *)g_envp - 2, n = 0; /* argc, argv, NULL, envp */
    if (!g_envp || at[1])
        return NULL;
    while (at[0] != n && at[0] > 65536 * 64)
        at--, n++;
    return at[0] == n ? (char **)at + 1 : NULL;
}

/* A command-line assignment to make's flags, on argv or handed down in them: its value is what make reads again. */
static int assigns(void)
{
    const char *in[] = {getenv("MAKEFLAGS"), getenv("GNUMAKEFLAGS")};
    for (int i = 0; i < 2; i++)
        for (const char *p = in[i]; p && *p; p++)
            if (starts(in[i], p) && sets_flags(p, 1))
                return 1;
    for (char **a = args(); a && *a; a++)
        if (sets_flags(*a, 0))
            return 1;
    return 0;
}

/* UX-3783: make's own -jN resets the inherited jobserver, but it can read the word again after that (`MAKEFLAGS+=-k`) and
 * is left with no jobserver and no limit: the word goes wherever make finds it. A value left blank goes too: 4.4.1 dies
 * on `MAKEFLAGS+=` with nothing over an empty one. */
static void hide(void)
{
    for (char **a = args(); a && *a; a++)
        if (sets_flags(*a, 0))
            cut_auth(*a, 1);
    if (cut_auth(getenv("MAKEFLAGS"), 0))
        unsetenv("MAKEFLAGS");
    if (cut_auth(getenv("GNUMAKEFLAGS"), 0))
        unsetenv("GNUMAKEFLAGS");
}

static int our_pool(void)
{
    char now[64];
    const char *ours = getenv("BST_TRACE_JOBSERVER_POOL");
    snprintf(now, sizeof now, "%llu:%llu", (unsigned long long)g_adev, (unsigned long long)g_aino);
    return g_par >= 0 && ours && !strcmp(ours, now);
}

static void jsgate_body(int argc)
{
    char auth[AUTH_MAX];
    const char *name = program_invocation_short_name, *token = getenv("BGA_TOKEN");
    int image = -1, width = -1;
    struct stat a, b;
    resolve();
    if (name && !strcmp(name, "ninja") && last_auth(getenv("MAKEFLAGS"), auth, NULL) && !strncmp(auth, "fifo:", 5)) {
        g_ninja = 1;
        g_par = reopen(auth);
        g_pid = getpid();
        g_ours = our_pool();
        stamp();
    }
    if (!name || (strcmp(name, "make") && strcmp(name, "gmake")))
        return;
    /* make's own pool never sits on a stdio fd closed now: lift() moves it as make's call returns */
    for (int k = 0; k < 3; k++)
        g_lift |= r_fcntl(k, F_GETFD) < 0 ? 1 << k : 0;
    if (g_lift && (dl_iterate_phdr(image_scan, &image), (image & 3) != 3))
        g_lift = 0;
    /* 4.2-4.3 with fds 1 and 2 closed recurse on any message under -O: read-only fd 2 answers F_GETFD, writes EBADF */
    if ((g_lift & 6) == 6 && (image & 7) == 3) {
        int null = (int)syscall(SYS_openat, AT_FDCWD, "/dev/null", O_RDONLY | O_CLOEXEC);
        g_fill = null == 2 || (null >= 0 && syscall(SYS_dup3, null, 2, O_CLOEXEC) == 2) ? getpid() : 0;
        if (null >= 0 && null != 2)
            r_close(null);
    }
    const char *last = last_auth(getenv("MAKEFLAGS"), auth, NULL);
    /* only an image that is GNU make 4.2-4.3 by its own strings: anything else may never parse the pair */
    if (last && !strncmp(auth, "fifo:", 5) && (dl_iterate_phdr(image_scan, &image), (image & 7) == 3) &&
        !(width = may_set_width(argc)))
        to_pair(auth);
    char now[AUTH_MAX], *comma = last_auth(getenv("MAKEFLAGS"), now, NULL) ? strchr(now, ',') : NULL;
    if (comma) {
        g_named[0] = fd_word(now, comma);
        g_named[1] = fd_word(comma + 1, comma + strlen(comma));
    }
    if (g_named[0] >= 0 && image < 0)
        dl_iterate_phdr(image_scan, &image);
    /* SV 58232 by hand: 4.3 re-opens a named fd for `+` children alone; under a width no make reads it */
    if (g_named[0] >= 0 && g_named[1] >= 0 && (image & 7) == 3 &&
        ((image & 8) || (width < 0 ? (width = may_set_width(argc)) : width) == 1) && !fstat(g_named[0], &a) &&
        !fstat(g_named[1], &b) &&
        pair_trusted(g_named[0], g_named[1], &a, &b, r_fcntl(g_named[0], F_GETFL), r_fcntl(g_named[1], F_GETFL)))
        for (int i = 0; i < 2; i++)
            if (g_named[i] > 2)
                r_fcntl(g_named[i], F_SETFD, FD_CLOEXEC);
    const char *policy = getenv("BST_TRACE_JOBSERVER_SUBPOOL"); /* `off`: a make's own -jN mints a pool beside ours */
    int gates = token && *token && !(policy && !strcmp(policy, "off"));
    g_par = from_mark(); /* make re-exec'd itself: its old auth may name the pool it closed */
    if (g_par < 0 && last)
        g_par = reopen(auth);
    /* UX-2391: a last word that names no live pool leaves the last FIFO that is one, as make's own -jN still mints: not
     * past `-2,-2`, a make's own refusal, nor to a pair, whose numbers may since be another pipe's */
    for (const char *at = NULL; g_par < 0 && last_auth(getenv("MAKEFLAGS"), auth, &at) && strcmp(auth, "-2,-2");)
        g_par = strncmp(auth, "fifo:", 5) ? -1 : reopen(auth);
    if (g_par < 0)
        g_par = injected();
    if (image < 0)
        dl_iterate_phdr(image_scan, &image);
    g_ours = our_pool();
    /* under `off` too; another make's word only where make can read it twice, or its line on the reset is lost */
    if ((image & 3) == 3 && (width < 0 ? (width = may_set_width(argc)) : width) == 1 && (g_ours || assigns())) {
        for (int i = 0; i < 2; i++)
            if (g_named[i] > 2 && is_vault(g_named[i]))
                r_fcntl(g_named[i], F_SETFD, FD_CLOEXEC);
        hide();
    }
    const char *lost = getenv("BGA_POOL"); /* named and gone: no seed, so make's own slot */
    if (g_par < 0 && !(gates && lost && *lost))
        return;
    g_pid = getpid();
    g_blind = image < 0 || !(image & 16);
    if (g_ours)
        stamp(); /* `off` leaves the gate alone and the meter on */
    if (!gates)
        return;
    char abs[PATH_MAX]; /* UX-2018: x86_64's unversioned realpath is the 2.2.5 one, which refuses NULL */
    g_token = strdup(realpath(token, abs) ? abs : token); /* make -C moves the cwd before the seed */
    g_sniped = (image & 31) == 19; /* with no pselect its read is the wait itself */
    g_on = g_token != NULL;
    if (g_on && !*g_make)
        stamp();
}

/* `fd`, a FIFO on a stdio fd closed at make's start: its lowest free number above 2, same FD_CLOEXEC; else `fd`. */
static int lift(int fd)
{
    struct stat st;
    if (fd < 0 || fd > 2 || !(g_lift >> fd & 1) || fstat(fd, &st) != 0 || !S_ISFIFO(st.st_mode))
        return fd;
    int cl = r_fcntl(fd, F_GETFD), hi = cl < 0 ? -1 : dup_from(fd, 3); /* fails open: plain make's placement */
    if (hi < 0 || (!(cl & FD_CLOEXEC) && r_fcntl(hi, F_SETFD, 0) != 0)) {
        if (hi >= 0)
            r_close(hi);
        return fd;
    }
    r_close(fd);
    return hi;
}

static int lift_open(int fd)
{
    int e = errno, r = lift(fd);
    errno = e;
    return r;
}

int open(const char *path, int flags, ...)
{
    mode_t mode = 0;
    if (flags & (O_CREAT | O_TMPFILE)) {
        va_list ap;
        va_start(ap, flags);
        mode = (mode_t)va_arg(ap, int);
        va_end(ap);
    }
    if (!r_open)
        resolve();
    return lift_open(r_open(path, flags, mode));
}
int open64(const char *path, int flags, ...) __attribute__((alias("open")));

int openat(int dir, const char *path, int flags, ...)
{
    mode_t mode = 0;
    if (flags & (O_CREAT | O_TMPFILE)) {
        va_list ap;
        va_start(ap, flags);
        mode = (mode_t)va_arg(ap, int);
        va_end(ap);
    }
    if (!r_openat)
        resolve();
    return lift_open(r_openat(dir, path, flags, mode));
}
int openat64(int dir, const char *path, int flags, ...) __attribute__((alias("openat")));
/* glibc's own: keeps its fortify abort and stays off the PLT, so the hook sees what it saw before */
int __open_2(const char *path, int flags)
{
    if (!r_open_2)
        resolve();
    return lift_open(r_open_2 ? r_open_2(path, flags) : r_open(path, flags));
}
int __open64_2(const char *path, int flags) __attribute__((alias("__open_2")));
int __openat_2(int dir, const char *path, int flags)
{
    if (!r_openat_2)
        resolve();
    return lift_open(r_openat_2 ? r_openat_2(dir, path, flags) : r_openat(dir, path, flags));
}
int __openat64_2(int dir, const char *path, int flags) __attribute__((alias("__openat_2")));

int dup(int fd)
{
    if (!r_dup)
        resolve();
    return lift_open(r_dup(fd));
}

static int same(int fd)
{
    struct stat st;
    return fd >= 0 && fstat(fd, &st) == 0 && st.st_dev == g_dev && st.st_ino == g_ino;
}

static void note(int fd, int rd, int wr)
{
    struct stat st;
    if (!g_on || g_frozen || fstat(fd, &st) != 0)
        return;
    g_dev = st.st_dev;
    g_ino = st.st_ino;
    g_cand = 1;
    g_r = rd;
    g_w = wr;
}

int pipe(int fds[2])
{
    if (!r_pipe)
        resolve();
    int rc = r_pipe(fds);
    if (rc == 0)
        fds[0] = lift(fds[0]), fds[1] = lift(fds[1]);
    if (rc == 0)
        note(fds[0], fds[0], fds[1]);
    return rc;
}

int pipe2(int fds[2], int flags)
{
    if (!r_pipe2)
        resolve();
    int rc = r_pipe2(fds, flags);
    if (rc == 0)
        fds[0] = lift(fds[0]), fds[1] = lift(fds[1]);
    if (rc == 0)
        note(fds[0], fds[0], fds[1]);
    return rc;
}

int mkfifo(const char *path, mode_t mode)
{
    if (!r_mkfifo)
        resolve();
    int rc = r_mkfifo(path, mode);
    const char *base = strrchr(path, '/');
    base = base ? base + 1 : path;
    if (rc == 0 && g_on && !g_frozen && !strncmp(base, "GMfifo", 6)) {
        int fd = (int)syscall(SYS_openat, AT_FDCWD, path, O_RDONLY | O_NONBLOCK | O_CLOEXEC);
        if (fd >= 0) {
            note(fd, -1, -1);
            r_close(fd);
        }
    }
    return rc;
}

/* The relay's fds survive its exec; every other fd above 2 is closed (a held write end would hold make's exit). */
static void keep_only(const int *keep, int n)
{
    int lo = 3;
    for (int i = 0; i < n; i++) {
        r_fcntl(keep[i], F_SETFD, 0);
        if (keep[i] > lo && syscall(SYS_close_range, lo, keep[i] - 1, 0) != 0) {
            for (int fd = lo; fd < keep[i]; fd++)
                syscall(SYS_close, fd);
        }
        lo = keep[i] + 1 > lo ? keep[i] + 1 : lo;
    }
    if (syscall(SYS_close_range, lo, UINT_MAX, 0) != 0) {
        struct rlimit rl;
        long top = getrlimit(RLIMIT_NOFILE, &rl) == 0 && rl.rlim_cur < 65536 ? (long)rl.rlim_cur : 65536;
        for (long fd = lo; fd < top; fd++)
            syscall(SYS_close, (int)fd);
    }
}

static void sort_fds(int *fds, int n)
{
    for (int i = 1; i < n; i++)
        for (int j = i; j > 0 && fds[j - 1] > fds[j]; j--) {
            int t = fds[j];
            fds[j] = fds[j - 1];
            fds[j - 1] = t;
        }
}

/* The grandchild: default handlers, an empty mask, only its fds, then the relay; an exec failure is `e` and its
 * errno on done. */
static void relay_exec(char **argv, char **envp, int *keep, int n, int done)
{
    struct sigaction dfl = {.sa_handler = SIG_DFL}, cur;
    sigset_t none;
    for (int sig = 1; sig < NSIG; sig++)
        if (sigaction(sig, NULL, &cur) == 0 && cur.sa_handler != SIG_IGN && cur.sa_handler != SIG_DFL)
            sigaction(sig, &dfl, NULL);
    sigemptyset(&none);
    sigprocmask(SIG_SETMASK, &none, NULL);
    if (stderr_is_ours() || r_fcntl(2, F_GETFD) != 0) { /* its diagnostics are tokens there too; a closed 2 its next open */
        int null = (int)syscall(SYS_openat, AT_FDCWD, "/dev/null", O_WRONLY);
        if (null >= 0 && null != 2 && syscall(SYS_dup3, null, 2, 0) == 2 && null > 2)
            syscall(SYS_close, null);
    }
    keep_only(keep, n);
    syscall(SYS_execve, argv[0], argv, envp);
    char said[1 + sizeof(int)] = {'e'};
    int err = errno;
    memcpy(said + 1, &err, sizeof err);
    syscall(SYS_write, done, said, sizeof said);
    syscall(SYS_exit_group, 127);
}

static char **relay_env(const char *flags, const char *made)
{
    size_t n = 0, k = 0;
    while (environ && environ[n])
        n++;
    char **envp = malloc((n + 3) * sizeof *envp);
    if (!envp)
        return NULL;
    for (size_t i = 0; i < n; i++)
        if (strncmp(environ[i], "MAKEFLAGS=", 10) && strncmp(environ[i], "MFLAGS=", 7) &&
            strncmp(environ[i], "BGA_JSGATE_MAKE=", 16)) /* an ancestor's make is not ours */
            envp[k++] = environ[i];
    envp[k++] = (char *)flags;
    if (*made)
        envp[k++] = (char *)made;
    envp[k] = NULL;
    return envp;
}

static long ms_since(const struct timespec *t0)
{
    struct timespec t1;
    clock_gettime(CLOCK_MONOTONIC, &t1);
    return (t1.tv_sec - t0->tv_sec) * 1000 + (t1.tv_nsec - t0->tv_nsec) / 1000000;
}

/* `relay --attach W,W` on make's write end, double-forked: 0 once the relay answered `r` within ANSWER_MS of the
 * socketpair; -1 on `e`, EOF or the deadline, every spawn fd closed and no `+` ever sent. */
static int spawn(int w)
{
    int sv[2] = {-1, -1}, done[2] = {-1, -1}, st[2] = {-1, -1}, life[2] = {-1, -1}, status = 0, aw = -1;
    char spec[32], ctl[16], dn[16], lf[16], flags[64], made[sizeof g_make + 32] = "", said = 0;
    struct timespec t0;
    clock_gettime(CLOCK_MONOTONIC, &t0);
    if (socketpair(AF_UNIX, SOCK_STREAM | SOCK_CLOEXEC, 0, sv) || r_pipe2(done, O_CLOEXEC) || r_pipe2(st, O_CLOEXEC) ||
        r_pipe2(life, O_CLOEXEC))
        goto fail;
    int *mine[] = {&sv[1], &done[1], &st[0], &st[1], &life[0]}; /* above 2: relay_exec's /dev/null on fd 2 overwrites */
    for (size_t i = 0; i < sizeof mine / sizeof *mine; i++)
        if (*mine[i] <= 2) {
            int up = dup_from(*mine[i], 3);
            r_close(*mine[i]);
            if ((*mine[i] = up) < 0)
                goto fail;
        }
    sv[0] = high(sv[0]); /* make's ends move before the relay exists, so a failure leaves none behind */
    done[0] = high(done[0]);
    life[1] = high(life[1]);
    aw = w > 2 ? w : dup_from(w, 3); /* the relay's fd 2 is never its pool: /dev/null takes it when make's is */
    if (sv[0] < 0 || done[0] < 0 || life[1] < 0 || aw < 0)
        goto fail;
    snprintf(spec, sizeof spec, "%d,%d", aw, aw);
    snprintf(ctl, sizeof ctl, "%d", sv[1]);
    snprintf(dn, sizeof dn, "%d", done[1]);
    snprintf(flags, sizeof flags, "MAKEFLAGS= --jobserver-auth=%d,%d", g_par, g_par);
    snprintf(lf, sizeof lf, "%d", life[0]);
    char *argv[] = {g_token, "relay", "--attach", spec, "--ctl", ctl, "--done", dn, "--life", lf, NULL};
    if (*g_make && g_r >= 0) /* a pipe: the word make hands its children */
        snprintf(made, sizeof made, "%s:%d,%d", g_make, g_r, w);
    else if (*g_make)
        snprintf(made, sizeof made, "%s", g_make);
    char **envp = relay_env(flags, made);
    int keep[] = {aw, g_par, sv[1], done[1], life[0]};
    sort_fds(keep, 5);
    if (!envp)
        goto fail;
    sigset_t all, old;
    sigfillset(&all);
    sigprocmask(SIG_SETMASK, &all, &old); /* no make handler runs in a copy of make */
    pid_t mid = (pid_t)syscall(SYS_clone, 0UL, 0UL, 0UL, 0UL, 0UL); /* exit signal 0: make's wait never sees it */
    if (mid == 0) {
        pid_t relay = (pid_t)syscall(SYS_clone, (unsigned long)SIGCHLD, 0UL, 0UL, 0UL, 0UL);
        if (relay == 0)
            relay_exec(argv, envp, keep, 5, done[1]);
        syscall(SYS_write, st[1], &relay, sizeof relay);
        syscall(SYS_exit_group, relay < 0 ? 1 : 0);
    }
    sigprocmask(SIG_SETMASK, &old, NULL);
    free(envp);
    r_close(sv[1]);
    r_close(done[1]);
    r_close(st[1]);
    r_close(life[0]);
    if (aw != w)
        r_close(aw);
    sv[1] = done[1] = st[1] = life[0] = aw = -1;
    if (mid < 0)
        goto fail;
    while (waitpid(mid, &status, __WALL) < 0 && errno == EINTR)
        ;
    if (!WIFEXITED(status) || WEXITSTATUS(status) != 0 || r_read(st[0], &g_relay, sizeof g_relay) != sizeof g_relay)
        goto fail;
    struct pollfd p = {done[0], POLLIN, 0};
    long left;
    while ((left = ANSWER_MS - ms_since(&t0)) > 0 && poll(&p, 1, (int)left) < 0 && errno == EINTR)
        ;
    if (poll(&p, 1, 0) != 1 || r_read(done[0], &said, 1) != 1 || said != 'r')
        goto fail;
    g_said_dead_n = snprintf(g_said_dead, sizeof g_said_dead, "bga: jsgate: relay %d is gone; make %d goes on inside "
                             "the pool\n", (int)g_relay, (int)g_pid);
    g_said_stop_n = snprintf(g_said_stop, sizeof g_said_stop, "bga: jsgate: relay %d did not answer the stop in %d ms; "
                             "make %d counts its ", (int)g_relay, ANSWER_MS, (int)g_pid);
    r_close(st[0]);
    r_fcntl(life[1], F_SETFD, 0); /* every process make forks from here holds L; the relay's POLLHUP is their end */
    g_ctl = sv[0];
    g_done = done[0];
    g_life = life[1];
    return 0;
fail:
    if (aw >= 0 && aw != w)
        r_close(aw);
    for (int i = 0; i < 2; i++) {
        if (sv[i] >= 0)
            r_close(sv[i]);
        if (done[i] >= 0)
            r_close(done[i]);
        if (st[i] >= 0)
            r_close(st[i]);
        if (life[i] >= 0)
            r_close(life[i]);
    }
    return -1;
}

/* Once, after `r`: the relay is gone. Its copies idle in the pool are drained through a description of our own. */
static void died(int pool)
{
    char path[32], sink[256];
    if (g_dead)
        return;
    g_dead = 1;
    say(g_said_dead, (size_t)g_said_dead_n);
    snprintf(path, sizeof path, "/proc/self/fd/%d", pool);
    int fd = (int)syscall(SYS_openat, AT_FDCWD, path, O_RDONLY | O_NONBLOCK | O_CLOEXEC);
    while (fd >= 0 && r_read(fd, sink, sizeof sink) > 0)
        ;
    if (fd >= 0)
        r_close(fd);
}

/* The owed `+` onto ctl without waiting; a full ctl keeps them owed, a hung-up one is the relay gone. */
static void flush_owed(int ctl, int pool)
{
    while (g_owed > 0 && !g_dead && ctl >= 0) {
        if (send(ctl, "+", 1, MSG_NOSIGNAL | MSG_DONTWAIT) == 1)
            g_owed--;
        else if (errno == EPIPE || errno == ECONNRESET)
            died(pool);
        else if (errno != EINTR)
            return;
    }
}

static int reopened(int fd, int flags)
{
    char path[32];
    snprintf(path, sizeof path, "/proc/self/fd/%d", fd);
    return (int)syscall(SYS_openat, AT_FDCWD, path, flags | O_NONBLOCK | O_CLOEXEC);
}

static int plain(const char *s)
{
    while ((unsigned char)*s >= ' ' && *s != '"' && *s != '\\')
        s++;
    return !*s;
}

/* UX-3921: `alone`, the row of a make that failed closed: its pool, `fd`, never held a token, so its one job is its own
 * slot. A row that cannot be written leaves the make named an escape. */
static void ledger_row(const char *kind, int fd, const char *more)
{
    const char *path = getenv("BST_TRACE_JOBSERVER_LEDGER"), *inv = getenv("BST_TRACE_INVOCATION");
    const char *element = getenv("BST_TRACE_ELEMENT");
    char row[1024], word[32] = "";
    struct timespec now = {0, 0};
    struct stat st;
    if (!path || !*path)
        path = getenv("BGA_ATTACHED");
    if (!path || !*path || !inv || !element || !plain(inv) || !plain(element) || !*g_make ||
        fstat(fd, &st) != 0)
        return;
    clock_gettime(CLOCK_REALTIME, &now);
    if (g_r >= 0)
        snprintf(word, sizeof word, ":%d,%d", g_r, fd);
    int n = snprintf(row, sizeof row,
                     "\n{\"event\":\"%s\",\"tool\":\"%s\",\"pid\":%d,\"tokens\":0,\"t\":%lld.%09ld,\"inv\":\"%s\","
                     "\"make\":\"%s%s\",\"element\":\"%s\",\"subpool\":\"%llu:%llu\",\"width\":1%s}\n",
                     kind, g_ninja ? "ninja" : "make", (int)getpid(), (long long)now.tv_sec, now.tv_nsec, inv, strchr(g_make, '=') + 1, word, element,
                     (unsigned long long)st.st_dev, (unsigned long long)st.st_ino, more);
    if (n >= (int)sizeof row)
        return;
    int to = (int)syscall(SYS_openat, AT_FDCWD, path, O_WRONLY | O_APPEND | O_CREAT | O_CLOEXEC | O_NONBLOCK, 0666);
    struct sigaction ign = {.sa_handler = SIG_IGN}, was;
    if (to < 0)
        return;
    if (fstat(to, &st) == 0 && S_ISREG(st.st_mode) && sigaction(SIGXFSZ, &ign, &was) == 0) { /* a limit kills no make */
        syscall(SYS_write, to, row, (size_t)n);
        sigaction(SIGXFSZ, &was, NULL);
    }
    r_close(to);
}

static long long mono_ns(void)
{
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return t.tv_sec * 1000000000LL + t.tv_nsec;
}

/* A signal's handler ends make inside its wait: the time up to it counts too. */
static void waited(long long now)
{
    g_meter.wait_ns += g_meter.from ? now - g_meter.from : 0;
    g_meter.from = 0;
}

/* `by` tokens more in this process, read from or written to the pool on `fd`; the first call writes the `client` row. */
static long long metered(int fd, long by)
{
    int saved = errno;
    char more[64];
    if (!g_ours) /* a pool that another make minted: its relay's rows say what it took from ours */
        return 0;
    long long now = mono_ns();
    g_meter.held_ns += g_meter.held * (now - g_meter.at);
    g_meter.at = now;
    g_meter.held += by;
    if (g_meter.held > g_meter.peak)
        g_meter.peak = g_meter.held;
    if (!g_meter.open) {
        g_meter.open = 1;
        g_meter.first = now;
        snprintf(more, sizeof more, ",\"at_ns\":%lld", now);
        ledger_row("client", g_par >= 0 ? g_par : fd, more);
    }
    errno = saved;
    return now;
}

static void meter_end(void)
{
    char more[256], wait[24] = "null";
    if (!g_meter.open || getpid() != g_pid)
        return;
    long long now = metered(-1, 0);
    waited(now);
    if (!g_blind)
        snprintf(wait, sizeof wait, "%lld", g_meter.wait_ns);
    snprintf(more, sizeof more, ",\"at_ns\":%lld,\"end_ns\":%lld,\"held_ns\":%lld,\"held_max\":%ld,\"wait_ns\":%s",
             g_meter.first, now, g_meter.held_ns, g_meter.peak, wait);
    ledger_row("client_end", g_par, more);
    g_meter.open = 0; /* what follows, if anything does, is a span of its own */
    g_meter.held_ns = g_meter.wait_ns = 0;
    g_meter.peak = g_meter.held;
}

static ssize_t swallow(int fd)
{
    if (!g_frozen) {
        g_frozen = 1;
        g_w = fd;
        sigprocmask(SIG_BLOCK, NULL, &g_start);
        if (g_par < 0 || spawn(fd) != 0) { /* UX-1859: fail closed - the seed swallowed, the stop still armed: make's own slot */
            ungated();
            ledger_row("alone", fd, "");
            g_dead = 1;
        }
    }
    g_seeded++;
    g_owed += !g_dead;
    flush_owed(g_ctl, fd);
    return 1;
}

/* UX-2393: our fd 2 is there for make's STREAM_OK, which asks for it after a fd 1 it found closed, or after other calls.
 * The parse of a pair asks for it right after the pair's first fd, found open, or, as that first fd, right after
 * output_init: there it is the closed fd it was, and the pair is refused as plain make refuses it. */
static int asked(int fd, int cmd, void *arg)
{
    if (!r_fcntl)
        resolve();
    if (!g_fill || getpid() != g_fill)
        return r_fcntl(fd, cmd, arg);
    int before = g_asked, k = -1;
    g_asked = 0;
    if (cmd == F_GETFD && fd == 2 && before >= 2)
        errno = EBADF;
    else
        k = r_fcntl(fd, cmd, arg);
    if (cmd == F_SETFL && fd == 2)
        g_asked = 1;
    else if (cmd == F_GETFD && k >= 0)
        g_asked = 3;
    else if (cmd == F_GETFD && fd == 1 && before == 1)
        g_asked = 2;
    return k;
}

#define ASKED(name)                                                                                                    \
    int name(int fd, int cmd, ...)                                                                                     \
    {                                                                                                                  \
        va_list ap;                                                                                                    \
        va_start(ap, cmd);                                                                                             \
        void *arg = va_arg(ap, void *);                                                                                \
        va_end(ap);                                                                                                    \
        return asked(fd, cmd, arg);                                                                                    \
    }
ASKED(fcntl)
ASKED(fcntl64)

static int ends_in(const char *s, size_t n, const char *tail)
{
    size_t k = strlen(tail);
    return n >= k && !memcmp(s + n - k, tail, k);
}

/* Make's line on its own -jN under an inherited auth, whole in one fputs, or one write under -O. */
static int reset_line(const char *s, size_t n)
{
    return getpid() == g_pid && memmem(s, n, ": warning: -j", 13) &&
           (ends_in(s, n, " forced in submake: resetting jobserver mode.\n") ||
            ends_in(s, n, " forced in makefile: resetting jobserver mode.\n") ||
            ends_in(s, n, " forced in submake: disabling jobserver mode.\n"));
}

static int is_vault(int fd)
{
    struct stat st;
    return g_par >= 0 && fstat(fd, &st) == 0 && st.st_dev == g_adev && st.st_ino == g_aino;
}

/* Make's own fd of the inherited pool, in make itself. */
static int lends(int fd)
{
    return getpid() == g_pid && is_vault(fd);
}

/* make's fatal signals, as it installs them; its handler runs with its own signal blocked */
static const int FATAL[] = {SIGINT, SIGHUP, SIGQUIT, SIGTERM, SIGXCPU, SIGXFSZ};

static void fatal_set(sigset_t *set)
{
    sigemptyset(set);
    for (size_t i = 0; i < sizeof FATAL / sizeof *FATAL; i++)
        sigaddset(set, FATAL[i]);
}

/* A lent token's byte into `fd` and its count, no fatal signal between the two: one would send it home again. */
static ssize_t send_lent(int fd, const void *byte)
{
    sigset_t fatal, old;
    fatal_set(&fatal);
    sigprocmask(SIG_BLOCK, &fatal, &old);
    ssize_t k = g_lent > 0 ? r_write(fd, byte, 1) : 0;
    int saved = errno;
    g_lent -= k == 1;
    if (k == 1)
        metered(fd, -1);
    sigprocmask(SIG_SETMASK, &old, NULL);
    errno = saved;
    return k;
}

/* UX-3066: what make still holds of the inherited pool, home through our own description: make closed its own. */
static void lent_home(void)
{
    while (g_lent > 0 && getpid() == g_pid && send_lent(g_par, "+") == 1)
        ;
}

ssize_t write(int fd, const void *buf, size_t n)
{
    if (!r_write)
        resolve();
    if (g_ours && n > 13 && reset_line(buf, n))
        return (ssize_t)n;
    if (g_lent > 0 && n == 1 && lends(fd))
        return send_lent(fd, buf);
    if (g_ninja && n == 1 && g_meter.held > 0 && lends(fd)) {
        ssize_t k = r_write(fd, buf, n);
        if (k == 1)
            metered(fd, -1);
        return k;
    }
    if (g_on && g_cand && n == 1 && (fd == g_w || (fd != g_r && same(fd) && (g_w = fd) >= 0))) {
        if (g_held > 0 && g_dead && getpid() == g_pid) { /* a dead relay's copy goes nowhere */
            g_held--;
            return 1;
        }
        if (g_held > 0) {
            ssize_t k = r_write(fd, buf, n);
            g_held -= k == 1;
            return k;
        }
        if (*(const char *)buf == '+' && getpid() == g_pid)
            return swallow(fd);
    }
    return r_write(fd, buf, n);
}

/* The relay's end of done is closed: it holds it until it exits, so the relay is gone. */
static int hung_up(int done)
{
    struct pollfd p = {done, POLLIN, 0};
    return done >= 0 && poll(&p, 1, 0) == 1 && (p.revents & (POLLHUP | POLLERR));
}

static int pool_read(int fd)
{
    return g_on && g_frozen && getpid() == g_pid && (fd == g_r || (fd != g_w && same(fd)));
}

/* Before each of make's pool reads: the owed `+` sent, and a done hung up is the relay gone. */
static void check(int fd)
{
    if (g_done < 0 || g_dead || !pool_read(fd))
        return;
    flush_owed(g_ctl, fd);
    if (!g_dead && hung_up(g_done))
        died(fd);
}

static void count(int fd, ssize_t k)
{
    if (k > 0 && pool_read(fd)) {
        g_r = fd;
        g_held += k;
    } else if (k == 1 && lends(fd)) {
        g_lent += !g_ninja;
        g_meter.want = 0;
        metered(fd, 1);
    } else if (g_ninja && k < 0 && errno == EAGAIN && lends(fd)) {
        metered(fd, 0);
        g_meter.want = 1; /* a job is ready and no token is: its polls are the wait until a job ends, whose pipe it closes */
    }
}

/* Make's wait for a token: 4.2 and later sit in a pselect on the pool alone, with a job ready and another running. */
int pselect(int n, fd_set *in, fd_set *out, fd_set *err, const struct timespec *limit, const sigset_t *mask)
{
    if (!r_pselect)
        resolve();
    /* a stranger's set is never looked at: it may be wider than fd_set, or no address */
    int waits = g_ours && getpid() == g_pid && n > 0 && n <= FD_SETSIZE && in && !out && !err && FD_ISSET(n - 1, in) &&
                lends(n - 1);
    g_meter.from = waits ? metered(n - 1, 0) : 0;
    int k = r_pselect(n, in, out, err, limit, mask), saved = errno;
    if (waits)
        waited(mono_ns());
    errno = saved;
    return k;
}

int ppoll(struct pollfd *fds, nfds_t n, const struct timespec *limit, const sigset_t *mask)
{
    if (!r_ppoll)
        resolve();
    int waits = g_meter.want && getpid() == g_pid;
    g_meter.from = waits ? mono_ns() : 0;
    int k = r_ppoll(fds, n, limit, mask), saved = errno;
    if (waits)
        waited(mono_ns());
    errno = saved;
    return k;
}

/* Make re-reads a makefile it remade by an exec of itself: that image's figures end here. */
int execvp(const char *file, char *const argv[])
{
    if (!r_execvp)
        resolve();
    if (g_pid && getpid() == g_pid)
        meter_end();
    return r_execvp(file, argv);
}

/* After make's stop, its own read of its pool: `+` up to its seed, then EOF, with no syscall; -1 when not one. */
static int counted(int fd, void *buf, size_t n)
{
    if (!g_armed || !n || getpid() != g_pid || !same(fd))
        return -1;
    if (g_counted >= g_seeded)
        return 0;
    g_counted++;
    *(char *)buf = '+';
    return 1;
}

/* UX-2672: *k is 0 when a 4.2's one-byte read of a pool finds the byte its pselect saw gone: that make takes 0
 * as no token and goes back to reap. Upstream's own read blocks, its ended children's tokens held, and on a description
 * a newer make left O_NONBLOCK its EAGAIN is fatal. Returns 0 for any other read, or with no /proc to look through. */
static int sniped(int fd, void *buf, size_t n, ssize_t *k)
{
    struct stat st;
    if (!g_sniped || n != 1 || getpid() != g_pid || fstat(fd, &st) != 0 ||
        !(pool_read(fd) || (st.st_dev == g_adev && st.st_ino == g_aino)))
        return 0;
    int own = reopened(fd, O_RDONLY);
    if (own < 0)
        return 0;
    *k = r_read(own, buf, 1);
    if (*k < 0 && errno == EAGAIN)
        *k = 0;
    r_close(own);
    return 1;
}

ssize_t read(int fd, void *buf, size_t n)
{
    if (!r_read)
        resolve();
    int home = counted(fd, buf, n);
    if (home >= 0)
        return home;
    check(fd);
    ssize_t k;
    if (!sniped(fd, buf, n, &k))
        k = r_read(fd, buf, n);
    count(fd, k);
    return k;
}

ssize_t __read_chk(int fd, void *buf, size_t n, size_t room)
{
    if (!r_read_chk)
        resolve();
    int home = counted(fd, buf, n);
    if (home >= 0)
        return home;
    check(fd);
    ssize_t k;
    if (!sniped(fd, buf, n, &k))
        k = r_read_chk(fd, buf, n, room);
    count(fd, k);
    return k;
}

static void fatal_home(int sig)
{
    lent_home();
    meter_end();
    r_signal(sig, SIG_DFL);
    kill(getpid(), sig); /* blocked until this returns */
}

/* The first call of make's handler: signal(sig, SIG_DFL). Ours holds the others, so of two pending the one that the
 * default would take ends make. */
void (*signal(int sig, void (*to)(int)))(int)
{
    if (!r_signal)
        resolve();
    struct sigaction ours = {.sa_handler = fatal_home, .sa_flags = SA_RESTART}, was;
    fatal_set(&ours.sa_mask);
    if (g_lent > 0 && to == SIG_DFL && getpid() == g_pid && sigismember(&ours.sa_mask, sig) == 1 &&
        sigaction(sig, &ours, &was) == 0)
        return was.sa_handler;
    if (to == SIG_DFL && sigismember(&ours.sa_mask, sig) == 1)
        meter_end();
    return r_signal(sig, to);
}

/* Its handler leaves by exit() on SIGQUIT. */
__attribute__((destructor)) static void jsgate_fini(void)
{
    lent_home();
    meter_end();
}

int fputs(const char *s, FILE *f)
{
    if (!r_fputs)
        resolve();
    return g_ours && f == stderr && reset_line(s, strlen(s)) ? 1 : r_fputs(s, f);
}

/* Inside make's fatal-signal handler: a fatal signal blocked now that was not at start. */
static int dying(void)
{
    sigset_t now;
    sigprocmask(SIG_BLOCK, NULL, &now);
    for (size_t i = 0; i < sizeof FATAL / sizeof *FATAL; i++)
        if (sigismember(&now, FATAL[i]) == 1 && sigismember(&g_start, FATAL[i]) != 1)
            return 1;
    return 0;
}

/* Each gate fd is taken once, by whichever of stop and close reaches it first, and closed by that one alone. */
static int take(int *slot)
{
    return __atomic_exchange_n(slot, -1, __ATOMIC_SEQ_CST);
}

/* The stop line formatted at the spawn, with the seed's count appended by hand: one write(2), no stdio. */
static void say_unanswered(void)
{
    static const char tail[] = " seed bytes home without it\n";
    char line[sizeof g_said_stop + 32], digits[24];
    int n = 0, len = g_said_stop_n;
    unsigned long v = (unsigned long)g_seeded;
    memcpy(line, g_said_stop, (size_t)len);
    do
        digits[n++] = (char)('0' + v % 10);
    while ((v /= 10) > 0);
    while (n > 0)
        line[len++] = digits[--n];
    memcpy(line + len, tail, sizeof tail - 1);
    say(line, (size_t)len + sizeof tail - 1);
}

/* The relay's own progress: owed `+` sent (it made room on ctl) or ctl's backlog fell (it read). Make's pool is not
 * the relay's alone: others move its count while the relay is stopped, so FIONREAD is never progress (UX-2040). */
static int progressed(int ctl, long *was)
{
    int out = 0;
    if (ctl >= 0)
        ioctl(ctl, TIOCOUTQ, &out);
    int moved = g_owed < was[0] || out < was[1];
    was[0] = g_owed;
    was[1] = out;
    return moved;
}

static void stop(int w)
{
    char c;
    ssize_t k;
    struct stat st;
    char mark[64];
    struct timespec t0;
    /* 4.4.1's handler closes the pool with children still reading it: the relay ends on ctl EOF, and make dies by
     * its signal; setenv is not async-signal-safe there either */
    int fatal = dying(), life = take(&g_life);
    if (life >= 0)
        r_close(life); /* before the stop byte: make's own L, so the relay's tail waits on its children alone */
    int ctl = take(&g_ctl), done = take(&g_done);
    if (fatal && ctl >= 0) {
        r_close(ctl);
        ctl = -1;
    }
    /* every owed `+` goes before the `.`; ANSWER_MS bounds the relay's silence, restarting on each sign of its own
     * progress (ctl drained), never the stop's total: a wide pool's answer is long, a stalled one quiet */
    int sent = fatal || g_dead || ctl < 0, answered = g_dead || done < 0;
    long seen[2] = {LONG_MAX, LONG_MAX};
    progressed(ctl, seen);
    clock_gettime(CLOCK_MONOTONIC, &t0);
    while (!answered) {
        if (!sent) {
            flush_owed(ctl, w);
            ssize_t dot = g_dead || g_owed ? 0 : send(ctl, ".", 1, MSG_NOSIGNAL | MSG_DONTWAIT);
            if (dot < 0 && (errno == EPIPE || errno == ECONNRESET))
                died(w);
            sent = dot == 1;
            if (g_dead)
                break;
        }
        if (progressed(ctl, seen))
            clock_gettime(CLOCK_MONOTONIC, &t0);
        long left = ANSWER_MS - ms_since(&t0);
        struct pollfd p[2] = {{done, POLLIN, 0}, {sent ? -1 : ctl, POLLOUT, 0}};
        int ready = poll(p, 2, left <= 0 ? 0 : left < TICK_MS ? (int)left : TICK_MS);
        k = ready > 0 && p[0].revents ? r_read(done, &c, 1) : 1;
        if (k == 0 || (k < 0 && errno != EINTR && errno != EAGAIN)) {
            if (!sent)
                died(w); /* done shut before our `.`: the relay is gone, not answering */
            answered = 1;
        } else if ((ready == 0 && left <= 0) || (ready < 0 && errno != EINTR)) {
            break; /* the look comes before the clock: an answer there is read, however late make looks */
        }
    }
    if (g_dead)
        answered = 1;
    if (!answered)
        say_unanswered();
    g_armed = 1;
    if (ctl >= 0)
        r_close(ctl);
    if (done >= 0)
        r_close(done);
    g_on = 0;
    /* make closes its pool before it re-execs itself (4.3): the next image finds the vault here */
    if (!fatal && fstat(g_par, &st) == 0 && r_fcntl(g_par, F_SETFD, 0) == 0) {
        snprintf(mark, sizeof mark, "%d:%llu:%llu", g_par, (unsigned long long)st.st_dev, (unsigned long long)st.st_ino);
        setenv(MARK, mark, 1);
    }
}

int close(int fd)
{
    if (!r_close)
        resolve();
    if (fd < 0 || getpid() != g_pid) /* a vfork child shares our memory, never our books */
        return r_close(fd);
    if ((fd == g_ctl && take(&g_ctl) != fd) || (fd == g_done && take(&g_done) != fd) ||
        (fd == g_life && take(&g_life) != fd))
        return 0; /* stop took it first and closes it */
    g_meter.want = 0;
    if (g_on && (fd == g_w || fd == g_r)) {
        if (g_frozen && fd == g_w && (g_ctl >= 0 || g_dead))
            stop(fd);
        if (fd == g_r) /* its number may next be a file's; the pool is matched by inode */
            g_r = -1;
        if (fd == g_w)
            g_w = -1;
    }
    return r_close(fd);
}
