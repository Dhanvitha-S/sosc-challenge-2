# Ready to PR? - Build Plan

## Goal

A small terminal tool for beginners that checks a branch before they open a pull request.

- One Python file: `ready_to_pr.py`.
- Only Python's standard library and Git are used.
- The tool reports problems and prints fix commands. It never runs a fix.
- It is advisory: findings never block the user.

## Agreed rules

1. The original project is the remote named `upstream`.
2. The tool may run `git fetch upstream` itself. If the fetch fails (for example, there is no internet), it shows a WARN and continues with what it can check.
3. If `upstream` is not connected, Check 2 shows a WARN explaining how to connect it. The other checks still run by comparing with `origin`.
4. Only committed files are checked. A local, never-committed `.env` is normal.
5. Allowed template names: `.env.example`, `.env.sample`, `.env.template`.
   Secret names: `.env`, any other `.env.*`, `*.pem`, `*.key`, and `id_rsa`.
6. A completed report exits with code 0, even when a check returns FAIL. A non-zero exit code means the tool itself could not run (for example, Git is missing or the folder is not a Git project).
7. If a check cannot run, it says "Could not check ..." and returns WARN. It is never shown as PASS.
8. The tool only runs read-only Git commands, plus `git fetch`. It must never run merge, pull, reset, rebase, add, commit, rm, push, or any other fix command. Fix commands are only printed.
9. The code stays small and simple so it can be explained in an interview.

## Statuses and output

Each check returns one of:

- `PASS` - this check found no problem.
- `WARN` - something needs attention, or the check could not run.
- `FAIL` - a problem was found.

Every result shows a title and a "What" line. A problem also shows "Why" and "Fix" lines. Commands are printed on their own indented lines so they are easy to copy.

At the end a summary counts passed, warnings, and failed. The overall result is PASS only when every check passed. The overall result is never PASS if any check was WARN or FAIL.

## Shared foundation

- A `run_git()` helper runs Git with an argument list (no shell), captures output, uses a timeout, and gives a clear error if Git is missing.
- Before checking anything, the tool confirms it is inside a Git working tree. If not, it prints a short message and exits without a traceback. That message prints the script's full path, so its command works from any folder.
- Small result and printing functions keep the five checks separate and easy to read.
- Later checks share one way of finding the base:
  - Fetch `upstream` if it exists; otherwise fetch `origin` if it exists.
  - Prefer `refs/remotes/upstream/HEAD`, then `upstream/main`, then `upstream/master`.
  - If `upstream` is missing, use the same lookup on `origin`.
  - If no base can be found, base-dependent checks report "Could not check ..." instead of guessing.

## Checks

### Check 1 - Branch (built)

- Read the current branch with `git branch --show-current`.
- `main` or `master` -> FAIL. Fix: `git switch -c my-fix`.
- Detached HEAD (no branch) -> FAIL. Fix: `git switch -c my-fix`.
- Any other branch -> PASS.
- If Git cannot report the branch -> WARN with "Could not check ...".

### Check 2 - Original project connected and behind (built)

- Fetch the base remote as described above. A failed or timed-out fetch is a WARN; it never crashes the tool.
- No `upstream` remote -> WARN explaining how to add and fetch it. The rest of the checks use `origin`.
- `upstream` exists but its base branch is not available -> WARN with fetch instructions and "Could not check ...".
- Count commits in the base that are not in the current branch. If there are any -> WARN, with commands to fetch and merge the real base branch.
- If the fetch failed, do not claim the branch is up to date.

### Check 3 - Secret files (built)

- Compare every commit on the branch with the base, not just the latest commit.
- Match file basenames, ignoring case:
  - allowed: `.env.example`, `.env.sample`, `.env.template`
  - secret: `.env`, `.env.*` other than the allowed names, `*.pem`, `*.key`, `id_rsa`
- A secret file that was committed and later deleted is still found in the older commit.
- A file that already existed in the base branch is not introduced by this branch.
- Determine "pushed" from local remote-tracking branches. If there is any doubt, treat it as pushed.

#### If the secret was not pushed

The fix must remove it from the commits before pushing. The chosen method is `git reset --soft` because it is easier to explain than interactive rebase:

1. Find the oldest new commit that added the secret and take its parent. That parent is "just before the secret was added".
2. Print `git reset --soft <parent-commit>`.
3. Print `git rm --cached -- <secret paths>` so the files stay on disk but leave the commit.
4. Tell the user to add those paths to `.gitignore`, run `git add .gitignore`, and make one new commit without the secret.

Trade-off: every commit from the secret commit onward is combined into that one new commit. This is acceptable for the simpler beginner workflow.

This recipe was tested in a separate practice repository before it was added to the tool. The fake `.env` was gone from the branch history, the other work files stayed, and the local `.env` stayed on disk. It was also tested with a secret deleted in a later commit. Do not test this in the project folder.

#### If the secret was already pushed

- Lead with: change or revoke the key immediately. Other people may already have it.
- Explain that deleting the file in a new commit does not remove it from the old commits.
- Show how to stop tracking it going forward (`git rm --cached`, add to `.gitignore`, commit).
- Removing it from already-pushed history needs rewriting and force-pushing, and should only happen on the user's own branch with maintainer agreement. It is not presented as a complete fix.

### Check 4 - Junk folders (later)

- Look at what the final branch adds compared with the base, so local untracked folders do not cause false alarms.
- Flag tracked files under any folder named `node_modules` or `__pycache__`.
- FAIL with `git rm -r --cached` for the actual folder, adding the folder name to `.gitignore`, and committing.
- A folder that existed in the base branch is not blamed on this branch.

### Check 5 - Leftover conflict markers (later)

- Scan tracked files changed by the branch (including uncommitted edits) for a real conflict block: `<<<<<<<`, `=======`, and `>>>>>>>`.
- A lone `=======` (for example a Markdown heading underline) must not be flagged.
- FAIL and show the file and line, then edit the file, `git add` it, and commit.

### Optional AI check (last, only if still wanted)

- Not part of the first version.
- A real AI check needs a network connection and an API key. Offline keyword rules would not really be an AI check.
- It would only give advice and never affect PASS/FAIL for the five core checks.

## Build order

- [x] Phase 0: Foundation - Git helper, Git-project check, report printing, summary, non-Git message.
- [x] Phase 1: Check 1 - Branch.
- [x] Phase 2: Check 2 - Upstream fetch, missing-upstream fallback to `origin`, behind check.
- [x] Phase 3: Check 3 - Secrets. The `git reset --soft` recipe was tested in a separate practice repo first.
- [ ] Phase 4: Check 4 - Junk folders.
- [ ] Phase 5: Check 5 - Conflict markers.
- [ ] Phase 6: Edge cases, full clean-run test, final summary behavior.
- [ ] Phase 7: Optional AI check, only after asking.

Each phase is tested in throwaway repositories before moving to the next one. The project folder itself is only for `ready_to_pr.py`, `PLAN.md`, and later maybe a short README if requested.

## Current scope

Phases 0, 1, 2, and 3 are built. Checks 4 and 5 are not built yet.
