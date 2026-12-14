/* UX-2059: the two questions about an fd pair, pure so that jsgate's -nostdlib build links them. */
#pragma once
#include <fcntl.h>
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
