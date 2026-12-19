/* The scenario lab's payload (UX-2272): installed under a compile tool's own name, it charges the
 * step's declared virtual seconds to the accountant over its unix socket, then execs <name>-real;
 * the socket is CLOEXEC, so the exec ends the charge's connection.
 * Kind from argv[0]: cc1, cc1plus (cpp with -E), as, collect2 (link), lto1, clang (backend),
 * ld.lld (lld, or lld-serial with a distributor), bga-burn (burn). lto-wrapper and collect2 with
 * --help or --version run uncharged; @files are read. Any failure to charge exits 70. */
#define _GNU_SOURCE
#include <errno.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>
#include <sys/socket.h>
#include <sys/un.h>

#ifndef REAL_DIR
#define REAL_DIR "/bga-model/libexec"
#endif
#define MAXKEY 1024
#define FAIL 70
#define RSPCHUNK 65536
#define MAXRSP (64 << 20) /* a response file past this is refused, never cut */

static const char *VALUE_OPTS[] = {"-o", "-dumpdir", "-dumpbase", "-dumpbase-ext", "-auxbase", "-auxbase-strip",
    "-imultiarch", "-isystem", "-iprefix", "-isysroot", "-include", "-imacros", "-idirafter", "-iquote",
    "-iwithprefix", "-iwithprefixbefore", "-MF", "-MT", "-MQ", "-MD", "-MMD", "-param", "-x", "-G", "-I", "-D", "-U", NULL};

static int die(const char *what, const char *detail)
{
    fprintf(stderr, "bga-vcpu-payload: %s%s%s\n", what, *detail ? ": " : "", detail);
    return FAIL;
}

static int takes_value(const char *arg)
{
    for (int i = 0; VALUE_OPTS[i]; i++)
        if (!strcmp(arg, VALUE_OPTS[i]))
            return 1;
    return 0;
}

static int has_arg(int argc, char **argv, const char *flag)
{
    for (int i = 1; i < argc; i++)
        if (!strcmp(argv[i], flag))
            return 1;
    return 0;
}

/* The value of `-o X` or `-oX`, else NULL. */
static const char *output_of(int argc, char **argv)
{
    const char *found = NULL;
    for (int i = 1; i < argc; i++) {
        if (!strcmp(argv[i], "-o") && i + 1 < argc)
            found = argv[++i];
        else if (!strncmp(argv[i], "-o", 2) && argv[i][2])
            found = argv[i] + 2;
    }
    return found;
}

/* The first argument that is no option and no option's value; "-" is stdin. */
static const char *input_of(int argc, char **argv)
{
    for (int i = 1; i < argc; i++) {
        if (argv[i][0] == '-' && argv[i][1])
            i += takes_value(argv[i]) && i + 1 < argc;
        else
            return argv[i];
    }
    return NULL;
}

static int has_component(const char *path, const char *name)
{
    size_t n = strlen(name);
    for (const char *p = path; (p = strstr(p, name)); p += n)
        if ((p == path || p[-1] == '/') && (p[n] == '/' || p[n] == 0))
            return 1;
    return 0;
}

static int under_prefix(const char *path, const char *dir)
{
    size_t n = strlen(dir);
    return n && !strncmp(path, dir, n) && !strncmp(path + n, "/cc", 3);
}

/* A compiler temp, or a cmake scratch or compiler-identification path: the meter classes it probe. */
static int probe_path(const char *abs)
{
    const char *tmp = getenv("TMPDIR");
    if (under_prefix(abs, "/tmp") || (tmp && under_prefix(abs, tmp)))
        return 1;
    if (has_component(abs, "CMakeScratch") || has_component(abs, "CMakeTmp"))
        return 1;
    const char *files = strstr(abs, "/CMakeFiles/");
    return files && strstr(files, "/CompilerId");
}

static void absolute(const char *path, char *out, size_t size)
{
    char cwd[2048];
    if (path[0] == '/' || !getcwd(cwd, sizeof cwd))
        snprintf(out, size, "%s", path);
    else
        snprintf(out, size, "%s/%s", cwd, path);
}

/* The key for a path: the absolute path when it is a probe, else its basename. */
static void key_of_path(const char *path, char *key, size_t size)
{
    char abs[MAXKEY];
    absolute(path, abs, sizeof abs);
    if (probe_path(abs)) {
        snprintf(key, size, "%s", abs);
        return;
    }
    const char *base = strrchr(path, '/');
    snprintf(key, size, "%s", base ? base + 1 : path);
}

/* `<anything>.ltrans<K><tail>` with only digits for K: writes `ltrans<K>`. */
static int ltrans_key(const char *path, const char *tail, char *key, size_t size)
{
    size_t pl = strlen(path), tl = strlen(tail);
    if (pl <= tl || strcmp(path + pl - tl, tail))
        return 0;
    const char *end = path + pl - tl, *p = end;
    while (p > path && p[-1] >= '0' && p[-1] <= '9')
        p--;
    if (p == end || p - path < 7 || strncmp(p - 7, ".ltrans", 7))
        return 0;
    snprintf(key, size, "ltrans%.*s", (int)(end - p), p);
    return 1;
}

static void escape(const char *in, char *out, size_t size)
{
    size_t o = 0;
    for (; *in && o + 4 < size; in++) {
        unsigned char c = (unsigned char)*in;
        if (c <= 0x20 || c == '%' || c >= 0x7f)
            o += snprintf(out + o, size - o, "%%%02X", c);
        else
            out[o++] = (char)c;
    }
    out[o] = 0;
}

/* Appends s to *out, growing it so a NULL always fits after; the new count, or -1 when out of memory. */
static int push(char ***out, int *cap, int n, char *s)
{
    if (n + 2 > *cap) {
        int grown = *cap * 2 + 64;
        char **more = realloc(*out, grown * sizeof **out);
        if (!more)
            return -1;
        *out = more;
        *cap = grown;
    }
    (*out)[n] = s;
    return n + 1;
}

/* The whole file in a NUL-terminated buffer, or NULL when it is past MAXRSP or memory ran out. */
static char *slurp(FILE *f, size_t *len)
{
    size_t cap = RSPCHUNK, n = 0;
    char *buf = malloc(cap + 1);
    while (buf) {
        n += fread(buf + n, 1, cap - n, f);
        if (n < cap)
            break;
        if (cap >= MAXRSP) {
            if (getc(f) == EOF && !ferror(f))
                break; /* exactly MAXRSP bytes: the cap itself is read */
            free(buf);
            return NULL;
        }
        char *more = realloc(buf, cap * 2 + 1);
        if (!more) {
            free(buf);
            return NULL;
        }
        buf = more;
        cap *= 2;
    }
    if (buf)
        buf[n] = 0;
    *len = n;
    return buf;
}

/* argv with each readable @file spliced in as gcc reads it: whitespace splits, a backslash or a quote groups. */
static char **expand(int *argc, char **argv)
{
    int cap = *argc + 1, n = 0;
    char **out = malloc(cap * sizeof *out);
#define PUSH(s) \
    do { \
        if ((n = push(&out, &cap, n, (s))) < 0) \
            return argv; \
    } while (0)
    if (!out)
        return argv;
    for (int i = 0; i < *argc; i++) {
        FILE *f = argv[i][0] == '@' && i ? fopen(argv[i] + 1, "r") : NULL;
        size_t len = 0;
        char *buf = f ? slurp(f, &len) : NULL;
        if (f)
            fclose(f);
        if (f && !buf)
            exit(die("response file unreadable or past 64 MiB", argv[i] + 1));
        if (!buf) {
            PUSH(argv[i]);
            continue;
        }
        char *w = buf, quote = 0;
        int open = 0;
        for (size_t r = 0; r <= len; r++) {
            char c = buf[r];
            if (c == '\\' && r < len) {
                if (!open && (open = 1))
                    PUSH(w);
                *w++ = buf[++r];
            } else if (quote ? c == quote : (c == '\'' || c == '"')) {
                quote = quote ? 0 : c;
                if (!open && (open = 1))
                    PUSH(w);
            } else if (!quote && (c == ' ' || c == '\n' || c == '\t' || c == '\r' || !c)) {
                if (open)
                    *w++ = 0;
                open = 0;
            } else {
                if (!open && (open = 1))
                    PUSH(w);
                *w++ = c;
            }
        }
    }
    out[n] = NULL;
    *argc = n;
    return out;
#undef PUSH
}

static const char *has_prefix_arg(int argc, char **argv, const char *prefix)
{
    for (int i = 1; i < argc; i++)
        if (!strncmp(argv[i], prefix, strlen(prefix)))
            return argv[i] + strlen(prefix);
    return NULL;
}

/* Fills kind, key and width; returns 0 for a step that runs uncharged. */
static int classify(const char *name, int argc, char **argv, const char **kind, char *key, int *width)
{
    const char *in = input_of(argc, argv), *out = output_of(argc, argv);
    *width = 1;
    snprintf(key, MAXKEY, "-");
    if (!strcmp(name, "lto-wrapper"))
        return 0;
    if (!strcmp(name, "cc1") || !strcmp(name, "cc1plus")) {
        *kind = has_arg(argc, argv, "-E") ? "cpp" : "cc1";
        const char *dumpdir = NULL;
        for (int i = 1; i + 1 < argc; i++)
            if (!strcmp(argv[i], "-dumpdir"))
                dumpdir = argv[i + 1];
        char abs[MAXKEY];
        if (in && strcmp(in, "-"))
            key_of_path(in, key, MAXKEY);
        if (dumpdir && (absolute(dumpdir, abs, sizeof abs), probe_path(abs)))
            snprintf(key, MAXKEY, "%s", abs);
    } else if (!strcmp(name, "as") || !strcmp(name, "collect2")) {
        if (name[0] == 'c' && (has_arg(argc, argv, "--help") || has_arg(argc, argv, "--version")))
            return 0;
        *kind = name[0] == 'a' ? "as" : "link";
        if (out && name[0] == 'a' && ltrans_key(out, ".ltrans.o", key, MAXKEY))
            return 1;
        key_of_path(out ? out : "a.out", key, MAXKEY);
    } else if (!strcmp(name, "lto1")) {
        *kind = "lto1";
        if (has_arg(argc, argv, "-fwpa"))
            snprintf(key, MAXKEY, "wpa");
        else if (in && ltrans_key(in, ".o", key, MAXKEY))
            return 1;
        else if (!out)
            snprintf(key, MAXKEY, "wpa");
        else
            key_of_path(out, key, MAXKEY);
    } else if (!strcmp(name, "clang") || !strcmp(name, "ld.lld")) {
        if (argc == 2 && (!strcmp(argv[1], "--help") || !strcmp(argv[1], "--version") || !strcmp(argv[1], "-v")))
            return 0;
        if (name[0] == 'c') {
            *kind = "backend";
            for (int i = 1; i + 2 < argc; i++)
                if (!strcmp(argv[i], "-x") && !strcmp(argv[i + 1], "ir"))
                    key_of_path(argv[i + 2], key, MAXKEY);
        } else {
            const char *jobs = has_prefix_arg(argc, argv, "--thinlto-jobs=");
            *kind = has_prefix_arg(argc, argv, "--thinlto-distributor=") ? "lld-serial" : "lld";
            *width = !strcmp(*kind, "lld") ? (jobs ? atoi(jobs) : 0) : 1;
            key_of_path(out ? out : "a.out", key, MAXKEY);
        }
    } else if (!strcmp(name, "bga-burn")) {
        *kind = "burn";
        snprintf(key, MAXKEY, "%s", argc > 1 ? argv[1] : "0");
    } else {
        *kind = name;
    }
    return 1;
}

static int socket_path(struct sockaddr_un *addr)
{
    const char *given = getenv("BGA_VCPU_SOCK"), *log = getenv("BST_TRACE_LOG");
    char path[512];
    if (given && *given) {
        snprintf(path, sizeof path, "%s", given);
    } else if (log && *log) {
        const char *slash = strrchr(log, '/');
        snprintf(path, sizeof path, "%.*s/model/vcpu.sock", slash ? (int)(slash - log) : 1, slash ? log : ".");
    } else {
        return 0;
    }
    if (strlen(path) >= sizeof addr->sun_path)
        return 0;
    addr->sun_family = AF_UNIX;
    strcpy(addr->sun_path, path);
    return 1;
}

int main(int argc, char **argv)
{
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    long long t0_ns = ts.tv_sec * 1000000000LL + ts.tv_nsec;
    const char *name = strrchr(argv[0], '/');
    name = name ? name + 1 : argv[0];
    char key[MAXKEY], ekey[3 * MAXKEY + 1], eel[3 * MAXKEY + 1], line[8192], reply[512];
    const char *kind;
    int width;
    int xc = argc;
    char **xv = expand(&xc, argv);
    if (classify(name, xc, xv, &kind, key, &width)) {
        struct sockaddr_un addr;
        memset(&addr, 0, sizeof addr);
        if (!socket_path(&addr))
            return die("no socket: BGA_VCPU_SOCK and BST_TRACE_LOG name none that fits", "");
        int fd = socket(AF_UNIX, SOCK_STREAM | SOCK_CLOEXEC, 0);
        if (fd < 0 || connect(fd, (struct sockaddr *)&addr, sizeof addr))
            return die("cannot connect", addr.sun_path);
        const char *element = getenv("BST_TRACE_ELEMENT");
        char element_cut[MAXKEY];
        snprintf(element_cut, sizeof element_cut, "%s", element && *element ? element : "-");
        escape(element_cut, eel, sizeof eel);
        escape(key, ekey, sizeof ekey);
        int n = snprintf(line, sizeof line, "charge %s %s %s %d %lld\n", kind, eel, ekey, width, t0_ns);
        for (int sent = 0; sent < n;) {
            ssize_t w = send(fd, line + sent, n - sent, MSG_NOSIGNAL);
            if (w < 0 && errno == EINTR)
                continue;
            if (w <= 0)
                return die("write failed", strerror(errno));
            sent += (int)w;
        }
        size_t have = 0;
        while (have < sizeof reply - 1 && !memchr(reply, '\n', have)) {
            ssize_t r = read(fd, reply + have, sizeof reply - 1 - have);
            if (r < 0 && errno == EINTR)
                continue;
            if (r <= 0)
                return die("connection closed before done", "");
            have += (size_t)r;
        }
        reply[have] = 0;
        if (strncmp(reply, "done ", 5))
            return die("charge refused", strtok(reply, "\n"));
    }
    char real[1024];
    snprintf(real, sizeof real, "%s/%s-real", REAL_DIR, name);
    execv(real, argv);
    return die("cannot exec", real);
}
