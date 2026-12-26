/* UX-2059: the two questions about an fd pair, and UX-3661 one reader of make's flags, pure so that jsgate's -nostdlib build links them. */
#pragma once
#include <fcntl.h>
#include <stddef.h>
#include <sys/stat.h>

/* Is this one pool: both FIFO, one inode (the attach's question about make's own pool). */
static inline int pool_same(const struct stat *a, const struct stat *b)
{
    return S_ISFIFO(a->st_mode) && S_ISFIFO(b->st_mode) && a->st_dev == b->st_dev && a->st_ino == b->st_ino;
}

/* May an inherited auth be read as a pool: one pool, R reads, W writes, one fd only read-write. */
static inline int pair_trusted(int r, int w, const struct stat *a, const struct stat *b, int fr, int fw)
{
    return pool_same(a, b) && !(fr & O_PATH) && !(fw & O_PATH) && (fr & O_ACCMODE) != O_WRONLY &&
           (fw & O_ACCMODE) != O_RDONLY && (r != w || (fr & O_ACCMODE) == O_RDWR);
}

/* The next word of a flags value, NULL at its end, `*flags` past it. As make splits (UX-3661): on a space or a tab that no
 * backslash escapes, so a value's `\\ -j3` is no switch. */
static inline const char *flag_word(const char **flags)
{
    const char *s = *flags ? *flags : "";
    while (*s == ' ' || *s == '\t')
        s++;
    const char *word = s;
    for (; *s && *s != ' ' && *s != '\t'; s++)
        if (*s == '\\' && s[1])
            s++;
    *flags = s;
    return *word ? word : NULL;
}

/* An auth's value with a blank in it, escaped or a newline, names no pool: a log or a ledger row would be cut there. */
static inline int plain_word(const char *s, size_t len)
{
    while (len && (unsigned char)s[len - 1] > ' ')
        len--;
    return len == 0;
}
