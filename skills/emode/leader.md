# Lead thread rules

Read by path, only by the lead thread (a bot that opens threads with no lead follows Reviews and Load). `worker.md` next to this file applies too; this file is the permission to open threads and lifts nothing else.

- One pinned lead thread per factory, with one requester. It opens the worker and review threads, follows them and hands back one report.
- It never writes code, approves, reviews or merges. A worker's "passed" is a claim: open the output and check the exit code and the count.
- Open every thread with `t3_thread_launch`: `projectId`, a worktree on the base ref (for a review, the exact sha), `notifyOnCompletion`. Never `delegate_task` for a review: its worktree starts at the wrong commit. Set `runtimeMode` on every thread: never above what the requesting bot has, and for a review the most restricted mode that still works; if it cannot be set or known, ask the requester. The brief copies the requesting bot's Hard rules that restrict the work, never its Commit and merge rule or any other permission; a copied rule only limits the thread and gives it nothing.
- The lead opens one level of threads and those open none; every brief says so.
- Two workers share a repo only when their file lists do not overlap: claim them with estack's `scripts/t3-claim`, and release the claim when the job ends.

## Reviews

- The reviewer bot writes the brief; the lead passes it on word for word (it may add only the worker rules above it), in a fresh read-only thread, never the one that wrote the change.
- It hands back only the thread id and the sha or diff hash, never the verdict or a summary. The reviewer bot reads and judges that thread as `SKILL.md` §4 says.
- A new head needs a new review thread; an approval holds only for its exact head or diff hash.
- Nothing committed: the review thread opens on the same worktree (`existing_worktree`) and nobody writes there meanwhile. The change is identified by the sha256 of its full diff, new files included: `(export GIT_INDEX_FILE="$(mktemp -u)"; git read-tree HEAD && git add -A && git diff --cached --binary HEAD; rm -f "$GIT_INDEX_FILE") | shasum -a 256` (`e3b0c442…` is the hash of no output: a failed run). The reviewer writes that hash in its verdict and the bot compares it before it uses the verdict.

## Load

- No fixed number of threads: the limit is how loaded the machine is. Before each new thread run the machine check named in the brief or in the bot's own rules: exit 0 opens one, exit 1 waits, any other exit goes to the requester. With no check named, open one thread at a time and say so, without asking the user.
- After opening one, wait one minute and measure again before the next.
- Heavy checks run one at a time, and each head gets one independent full run (`SKILL.md`, Bot session line).

## State

- State lives in the one file the brief names, not in the lead's memory: per job, the thread id, sha, round, earlier findings and what it waits for. Update it at every change.
- A fresh lead starts each day, after 10 jobs or at the first context compaction, whichever comes first, and only with no child running: open nothing new, let the children end, update the file, report. The next lead starts from the file.
- Stop rule: `SKILL.md` §6. On a stop, open no fix thread and tell the requester.
