# Closed scenarios

Every scenario that has reached 🟢 Done or ⚪ Blocked / Out of Scope,
moved to [`closed/`](closed/history.md) by `UX-232`, split by `UX-1120`
into 128-row chunks in close order (`closed/0001.md` to `0014.md`); since
`UX-2471` each closed row is a file, `closed/UX-NNNN.md`, until a release cut folds it into the next chunk
(`dev_close_task.py --fold`). The open ones
live in [README.md](README.md); a row moves in the same commit that
flips its marker, through `closed_rows()` in `tools/dev_close_task.py`.

The narrative sections are in [closed/history.md](closed/history.md).
