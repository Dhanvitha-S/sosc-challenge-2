#!/usr/bin/env python3
"""Ready to PR? - a small helper for beginner contributors.

Current scope: foundation, Check 1 (branch), Check 2 (original project and
behind), Check 3 (secret files), Check 4 (junk folders), Check 5 (conflict
markers), and optional AI advice with --ai. The only Git command that changes
anything is `git fetch`. Fix commands are only printed, never run.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.request
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath

SCRIPT_PATH = Path(__file__).resolve()
FETCH_TIMEOUT_SECONDS = 30
ALLOWED_ENV_NAMES = {".env.example", ".env.sample", ".env.template"}
JUNK_FOLDER_NAMES = {"node_modules", "__pycache__"}
SAFE_CI_PATH = re.compile(r"^[A-Za-z0-9._/-]+$")

# Easy to change: edit OPENROUTER_MODEL here or set it in .env next to this script.
OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"
OPENROUTER_MODEL = "meta-llama/llama-3.3-70b-instruct:free"
OPENROUTER_TIMEOUT_SECONDS = 30
AI_DOC_CHAR_LIMIT = 8000
AI_COMMIT_CHAR_LIMIT = 4000
AI_FILES_CHAR_LIMIT = 4000
AI_SYSTEM_PROMPT = (
    "You are a friendly pull request adviser for beginners. Use only the "
    "provided CONTRIBUTING.md, branch name, commit messages, and changed file "
    "names. Never ask for code. Reply with 3 to 6 short lines. Each line must "
    "start with OK:, MISSING:, or UNSURE: followed by one short reason. Only "
    "give advice."
)


@dataclass
class CheckResult:
    name: str
    status: str  # "PASS", "WARN", or "FAIL"
    what: str
    why: str = ""
    fix: list[str] = field(default_factory=list)


@dataclass
class BaseInfo:
    remotes_ok: bool = True
    remotes_error: str = ""
    upstream_exists: bool = False
    origin_exists: bool = False
    remote: str | None = None
    base_ref: str | None = None
    fetch_ok: bool = True
    fetch_error: str = ""


@dataclass
class SecretFinding:
    path: str
    commit: str
    pushed: bool


class GitError(Exception):
    """Raised when Git itself cannot be run."""


def run_git(
    *args: str,
    timeout: int = 15,
    env_overrides: dict[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    """Run a Git command and capture its output."""
    env = None
    if env_overrides:
        env = os.environ.copy()
        env.update(env_overrides)

    try:
        return subprocess.run(
            ["git", *args],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            env=env,
        )
    except FileNotFoundError as exc:
        raise GitError(
            "Git was not found. Install Git and make sure 'git' is on your PATH."
        ) from exc
    except subprocess.TimeoutExpired as exc:
        raise GitError("Git took too long to respond.") from exc


def command_error(result: subprocess.CompletedProcess[str]) -> str:
    """Return one short line describing why a Git command failed."""
    text = (result.stderr or result.stdout or "").strip()
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    for line in lines:
        if line.lower().startswith(("fatal:", "error:")):
            return line
    if lines:
        return lines[0]
    return f"git exited with code {result.returncode}"


def print_not_a_repo() -> None:
    print("This folder is not inside a Git project.")
    print("Open a terminal inside the project you want to check, then run:")
    print(f'  python "{SCRIPT_PATH}"')
    print()
    print("If you downloaded the project as a ZIP, clone it with Git first.")


def check_branch() -> CheckResult:
    """Check 1: the user should work on a branch, not main or master."""
    name = "Check 1 - Branch"
    result = run_git("branch", "--show-current")

    if result.returncode != 0:
        reason = result.stderr.strip() or "git branch --show-current failed"
        return CheckResult(name, "WARN", f"Could not check your branch ({reason}).")

    branch = result.stdout.strip()

    if branch in ("main", "master"):
        return CheckResult(
            name,
            "FAIL",
            f'You are working on "{branch}".',
            "Each PR should have its own branch, so main stays clean and your changes are easy to review.",
            ["git switch -c my-fix"],
        )

    if not branch:
        return CheckResult(
            name,
            "FAIL",
            "You are not on a branch (detached HEAD).",
            "Commits made here are not attached to a branch and are easy to lose. A PR needs a branch.",
            ["git switch -c my-fix"],
        )

    return CheckResult(
        name,
        "PASS",
        f'You are on branch "{branch}", not main or master.',
    )


def fetch_remote(remote: str) -> tuple[bool, str]:
    """Fetch one remote. A failure is returned as a message, not raised."""
    try:
        result = run_git(
            "fetch",
            remote,
            timeout=FETCH_TIMEOUT_SECONDS,
            env_overrides={
                "GIT_TERMINAL_PROMPT": "0",
                "GCM_INTERACTIVE": "never",
            },
        )
    except GitError as error:
        return False, str(error)

    if result.returncode != 0:
        return False, command_error(result)
    return True, ""


def ref_exists(ref: str) -> bool:
    result = run_git("rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}")
    return result.returncode == 0


def find_base_ref(remote: str) -> str | None:
    """Find the remote's default branch: HEAD first, then main, then master."""
    head = run_git(
        "symbolic-ref",
        "--quiet",
        "--short",
        f"refs/remotes/{remote}/HEAD",
    )
    if head.returncode == 0:
        ref = head.stdout.strip()
        if ref.startswith(f"{remote}/") and ref_exists(ref):
            return ref

    for branch_name in ("main", "master"):
        ref = f"{remote}/{branch_name}"
        if ref_exists(ref):
            return ref
    return None


def prepare_base() -> BaseInfo:
    """Fetch upstream (or origin as fallback) and find the base branch."""
    info = BaseInfo()

    remotes = run_git("remote")
    if remotes.returncode != 0:
        info.remotes_ok = False
        info.remotes_error = command_error(remotes)
        return info

    names = set(remotes.stdout.splitlines())
    info.upstream_exists = "upstream" in names
    info.origin_exists = "origin" in names

    if info.upstream_exists:
        info.remote = "upstream"
    elif info.origin_exists:
        info.remote = "origin"

    if info.remote is None:
        return info

    info.fetch_ok, info.fetch_error = fetch_remote(info.remote)
    info.base_ref = find_base_ref(info.remote)
    return info


def count_commit_word(count: int) -> str:
    return "commit" if count == 1 else "commits"


def check_original_and_behind(base: BaseInfo) -> CheckResult:
    """Check 2: upstream should be connected and the branch not behind it."""
    name = "Check 2 - Original project and behind"

    if not base.remotes_ok:
        return CheckResult(
            name,
            "WARN",
            f"Could not check the original project ({base.remotes_error}).",
            "Git could not list the project's remotes.",
        )

    if not base.upstream_exists:
        what = 'The original project is not connected: there is no remote named "upstream".'
        why = (
            'Without "upstream", the tool cannot compare your branch with the '
            'original project. The other checks will compare with "origin" instead.'
        )
        if base.remote == "origin":
            if not base.fetch_ok:
                what += f' Fetching "origin" also failed ({base.fetch_error}).'
            if base.base_ref is None:
                what += ' No base branch was found on "origin" either.'
        else:
            why += ' There is no "origin" remote either, so there is nothing to compare with yet.'

        return CheckResult(
            name,
            "WARN",
            what,
            why,
            [
                "git remote add upstream <original-repo-url>",
                "git fetch upstream",
            ],
        )

    if not base.fetch_ok:
        return CheckResult(
            name,
            "WARN",
            f'Could not fetch the original project from "upstream" ({base.fetch_error}).',
            (
                "The tool could not reach the original project, so it cannot tell "
                "whether your branch is up to date or behind. It will keep going "
                "and use the last fetched copy if one exists."
            ),
            ["git fetch upstream"],
        )

    if base.base_ref is None:
        return CheckResult(
            name,
            "WARN",
            (
                "Could not check whether you are behind: no base branch was found "
                'on "upstream" (looked for upstream/HEAD, upstream/main, upstream/master).'
            ),
            (
                "Without the original project's base branch, the tool cannot "
                "compare your work with it."
            ),
            [
                "git fetch upstream",
                "git remote set-head upstream --auto",
            ],
        )

    counted = run_git("rev-list", "--count", f"HEAD..{base.base_ref}")
    if counted.returncode != 0:
        return CheckResult(
            name,
            "WARN",
            f'Could not check whether you are behind "{base.base_ref}" ({command_error(counted)}).',
            (
                "Git could not compare your branch with that base branch. Make "
                "sure your branch has at least one commit, then run the check again."
            ),
        )

    try:
        behind = int(counted.stdout.strip())
    except ValueError:
        return CheckResult(
            name,
            "WARN",
            f'Could not check whether you are behind "{base.base_ref}".',
            "Git returned an unexpected answer when counting commits.",
        )

    if behind > 0:
        return CheckResult(
            name,
            "WARN",
            f'Your branch is behind "{base.base_ref}" by {behind} {count_commit_word(behind)}.',
            (
                "The original project has newer commits that your branch does not "
                "have yet. Updating keeps your PR current and prevents avoidable conflicts."
            ),
            [
                "git fetch upstream",
                f"git merge {base.base_ref}",
            ],
        )

    return CheckResult(
        name,
        "PASS",
        f'Your branch is up to date with "{base.base_ref}".',
    )


def is_secret_file(path: str) -> bool:
    """Match secret file names by basename, ignoring case."""
    name = PurePosixPath(path).name.lower()
    if name in ALLOWED_ENV_NAMES:
        return False
    if name == ".env" or name.startswith(".env."):
        return True
    return name.endswith((".pem", ".key")) or name == "id_rsa"


def path_for_command(path: str) -> str:
    if SAFE_CI_PATH.fullmatch(path):
        return path
    return '"' + path.replace('"', '\\"') + '"'


def files_in_tree(ref: str) -> set[str] | None:
    result = run_git(
        "ls-tree", "-r", "--full-tree", "--name-only", "-z", ref
    )
    if result.returncode != 0:
        return None
    return {path for path in result.stdout.split("\0") if path}


def commit_is_pushed(commit: str) -> bool:
    """If Git cannot tell, treat the commit as pushed to stay safe."""
    result = run_git("branch", "-r", "--contains", commit)
    if result.returncode != 0:
        return True
    return bool(result.stdout.strip())


def find_secret_files(base_ref: str) -> tuple[list[SecretFinding], str]:
    """Return findings in commit order, plus an error message if reading failed."""
    base_files = files_in_tree(base_ref)
    if base_files is None:
        return [], f'could not read the base branch "{base_ref}"'

    commits = run_git(
        "rev-list", "--reverse", "--topo-order", f"{base_ref}..HEAD"
    )
    if commits.returncode != 0:
        return [], command_error(commits)

    findings: list[SecretFinding] = []
    seen_paths: set[str] = set()

    for commit in commits.stdout.splitlines():
        commit = commit.strip()
        if not commit:
            continue
        files = files_in_tree(commit)
        if files is None:
            return [], f"could not read commit {commit[:7]}"
        for path in sorted(files - base_files):
            if path in seen_paths or not is_secret_file(path):
                continue
            seen_paths.add(path)
            findings.append(SecretFinding(path, commit, commit_is_pushed(commit)))
    return findings, ""


def reset_target_for(commit: str, base_ref: str) -> str:
    """Return the parent of the first bad commit, or the base if it has no parent."""
    parent = run_git("rev-parse", "--verify", f"{commit}^")
    if parent.returncode == 0 and parent.stdout.strip():
        return parent.stdout.strip()
    return base_ref


def build_secret_result(findings: list[SecretFinding], base_ref: str) -> CheckResult:
    name = "Check 3 - Secret files"
    pushed = [finding for finding in findings if finding.pushed]
    unpushed = [finding for finding in findings if not finding.pushed]

    lead = ""
    if pushed:
        lead = "Change the key now. " if len(pushed) == 1 else "Change these keys now. "

    if len(findings) == 1:
        finding = findings[0]
        state = "already pushed" if finding.pushed else "not pushed yet"
        what = (
            f'{lead}Secret file "{finding.path}" was committed in commit '
            f"{finding.commit[:7]} and is {state}."
        )
    else:
        lines = [lead + f"{len(findings)} secret files were committed on this branch:"]
        for finding in pushed + unpushed:
            state = "already pushed" if finding.pushed else "not pushed yet"
            lines.append(
                f'- "{finding.path}" (commit {finding.commit[:7]}, {state})'
            )
        what = "\n".join(lines)

    key_word = "key" if len(pushed) == 1 else "keys"
    if pushed and unpushed:
        why = (
            "A pushed secret may already be in other people's hands, and deleting "
            "the file in a new commit does not remove it from old commits. Change "
            f"the pushed {key_word} now. The unpushed secret commits can still be "
            "removed from your branch before they are pushed."
        )
    elif pushed:
        why = (
            "Other people may already have a copy. Deleting the file in a new "
            "commit does not remove it from the old commits, so changing the "
            f"{key_word} is the only real fix for the leak."
        )
    else:
        why = (
            "Secret files should never be committed. Because this commit has not "
            "been pushed yet, you can remove the file from your commits before it "
            "leaves your computer. If you already pushed it another way, treat it "
            "as pushed and change the key now."
        )

    fix: list[str] = []
    if pushed:
        key_action = "the key" if len(pushed) == 1 else "the keys"
        key_object = "it" if len(pushed) == 1 else "them"
        fix.append(
            f"Change {key_action} now, before doing anything with Git: go to the "
            f"service that issued {key_object} and revoke or rotate {key_object}."
        )
        fix.append("Run the Git commands from the repository's top folder.")
        fix.append("Then stop tracking the pushed secret files in future commits:")
        for finding in pushed:
            path = path_for_command(finding.path)
            fix.append(f"  git rm --cached --ignore-unmatch -- {path}")
        line_phrase = "this line" if len(pushed) == 1 else "these lines"
        fix.append(
            f"  Add {line_phrase} to .gitignore (create the file if needed):"
        )
        for finding in pushed:
            fix.append(f"    {finding.path}")
        fix.append("  git add -- .gitignore")
        fix.append('  git commit -m "Stop tracking secret files"')
        fix.append(
            "This does not remove the secret from old pushed commits. Rewriting "
            "pushed history needs maintainer agreement; do not force-push a shared branch."
        )

    if unpushed:
        if not pushed:
            fix.append("Run these commands from the repository's top folder.")
        fix.append("Remove the secret files that are not pushed yet from your commits:")
        fix.append(
            "This keeps the files on your laptop and combines the affected commits "
            "and later work into one new commit."
        )
        target = reset_target_for(unpushed[0].commit, base_ref)
        fix.append(f"  git reset --soft {target}")
        paths = " ".join(path_for_command(finding.path) for finding in unpushed)
        fix.append(f"  git rm --cached --ignore-unmatch -- {paths}")
        line_phrase = "this line" if len(unpushed) == 1 else "these lines"
        fix.append(
            f"  Add {line_phrase} to .gitignore (create the file if needed):"
        )
        for finding in unpushed:
            fix.append(f"    {finding.path}")
        fix.append("  git add -- .gitignore")
        fix.append('  git commit -m "My changes without secret files"')
        if not pushed:
            fix.append(
                "If you already pushed this another way, treat it as pushed: "
                "change the key now."
            )

    return CheckResult(name, "FAIL", what, why, fix)


def check_secret_files(base: BaseInfo) -> CheckResult:
    """Check 3: no secret files in any new commit on the branch."""
    name = "Check 3 - Secret files"

    if base.base_ref is None:
        return CheckResult(
            name,
            "WARN",
            "Could not check for secret files: no base branch is available to compare your new commits with.",
            "Fix Check 2 above first, then run the tool again.",
        )

    findings, error = find_secret_files(base.base_ref)
    if error:
        return CheckResult(
            name,
            "WARN",
            f"Could not check for secret files ({error}).",
            "The tool could not read the commits or files it needs from Git. Check that your branch has at least one commit, then run the check again.",
        )

    if not findings:
        return CheckResult(
            name,
            "PASS",
            "No secret files were found in your new commits.",
        )

    return build_secret_result(findings, base.base_ref)


def find_junk_folders(paths: set[str]) -> set[str]:
    """Return the outermost node_modules or __pycache__ folder in each path."""
    folders: set[str] = set()
    for path in paths:
        parts = PurePosixPath(path).parts
        for index, part in enumerate(parts[:-1]):
            if part in JUNK_FOLDER_NAMES:
                folders.add("/".join(parts[: index + 1]))
                break
    return folders


def check_junk_folders(base: BaseInfo) -> CheckResult:
    """Check 4: the branch should not add tracked node_modules or __pycache__ folders."""
    name = "Check 4 - Junk folders"

    if base.base_ref is None:
        return CheckResult(
            name,
            "WARN",
            "Could not check for junk folders: no base branch is available to compare your new commits with.",
            "Fix Check 2 above first, then run the tool again.",
        )

    head_files = files_in_tree("HEAD")
    if head_files is None:
        return CheckResult(
            name,
            "WARN",
            "Could not check for junk folders (could not read the latest commit).",
            "Make sure your branch has at least one commit, then run the check again.",
        )

    base_files = files_in_tree(base.base_ref)
    if base_files is None:
        return CheckResult(
            name,
            "WARN",
            f'Could not check for junk folders (could not read the base branch "{base.base_ref}").',
            "The tool could not read the base branch it compares your work with.",
        )

    new_folders = sorted(find_junk_folders(head_files) - find_junk_folders(base_files))
    if not new_folders:
        return CheckResult(
            name,
            "PASS",
            "No tracked node_modules or __pycache__ folders were added by this branch.",
        )

    if len(new_folders) == 1:
        what = f'This branch adds a tracked junk folder: "{new_folders[0]}".'
    else:
        lines = ["This branch adds these tracked junk folders:"]
        lines.extend(f'- "{folder}"' for folder in new_folders)
        what = "\n".join(lines)

    why = (
        "Folders like node_modules and __pycache__ hold downloaded or generated "
        "files, not source code. They make the PR hard to review and should stay "
        "out of Git."
    )
    fix = ["Run these commands from the repository's top folder."]
    for folder in new_folders:
        fix.append(f"  git rm -r --cached -- {path_for_command(folder)}")
    line_phrase = "this line" if len(new_folders) == 1 else "these lines"
    fix.append(f"  Add {line_phrase} to .gitignore (create the file if needed):")
    for folder in new_folders:
        fix.append(f"    {folder}/")
    fix.append("  git add -- .gitignore")
    fix.append('  git commit -m "Remove junk folders"')

    return CheckResult(name, "FAIL", what, why, fix)


def conflict_block_lines(text: str) -> list[int]:
    """Return start line numbers of complete <<<<<<< / ======= / >>>>>>> blocks."""
    blocks: list[int] = []
    start = 0
    stage = 0
    for number, line in enumerate(text.splitlines(), 1):
        if line.startswith("<<<<<<<"):
            start = number
            stage = 1
        elif stage == 1 and line.startswith("======="):
            stage = 2
        elif stage == 2 and line.startswith(">>>>>>>"):
            blocks.append(start)
            stage = 0
    return blocks


def check_conflict_markers(base: BaseInfo) -> CheckResult:
    """Check 5: files changed by the branch should have no conflict markers."""
    name = "Check 5 - Conflict markers"

    if base.base_ref is None:
        return CheckResult(
            name,
            "WARN",
            "Could not check for conflict markers: no base branch is available to compare your changes with.",
            "Fix Check 2 above first, then run the tool again.",
        )

    changed = run_git("diff", "--name-only", "-z", base.base_ref, "--")
    if changed.returncode != 0:
        return CheckResult(
            name,
            "WARN",
            f"Could not check for conflict markers ({command_error(changed)}).",
            "Git could not list the files changed by your branch.",
        )

    top = run_git("rev-parse", "--show-toplevel")
    if top.returncode != 0:
        return CheckResult(
            name,
            "WARN",
            f"Could not check for conflict markers ({command_error(top)}).",
            "Git could not find the top folder of the project.",
        )
    repo_root = Path(top.stdout.strip())

    findings: list[tuple[str, int]] = []
    for path in sorted({p for p in changed.stdout.split("\0") if p}):
        full_path = repo_root / path
        if not full_path.is_file():
            continue
        try:
            text = full_path.read_text(encoding="utf-8", errors="replace")
        except OSError as error:
            return CheckResult(
                name,
                "WARN",
                f'Could not check "{path}" for conflict markers ({error}).',
                "The tool could not read that file.",
            )
        for line_number in conflict_block_lines(text):
            findings.append((path, line_number))

    if not findings:
        return CheckResult(
            name,
            "PASS",
            "No conflict markers were found in files changed by this branch.",
        )

    if len(findings) == 1:
        path, line_number = findings[0]
        what = f'Conflict markers were found in "{path}" at line {line_number}.'
    else:
        lines = [f"{len(findings)} conflict blocks were found in files changed by this branch:"]
        lines.extend(f'- "{path}" at line {line_number}' for path, line_number in findings)
        what = "\n".join(lines)

    why = (
        "Conflict markers like <<<<<<<, =======, and >>>>>>> are left over from "
        "a merge. They are not valid code and should be removed before opening a PR."
    )
    fix = [
        "Run these commands from the repository's top folder.",
        "Open each file listed above and remove the conflict markers, keeping the code you want.",
    ]
    for path in sorted({path for path, _ in findings}):
        fix.append(f"  git add -- {path_for_command(path)}")
    fix.append('  git commit -m "Resolve conflict markers"')

    return CheckResult(name, "FAIL", what, why, fix)


def read_env_file(path: Path) -> dict[str, str]:
    """Read simple KEY=VALUE lines from a .env file without printing them."""
    values: dict[str, str] = {}
    try:
        text = path.read_text(encoding="utf-8-sig")
    except OSError:
        return values
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        if line.startswith("export "):
            line = line[7:].strip()
        name, value = line.split("=", 1)
        values[name.strip()] = value.strip().strip('"').strip("'")
    return values


def find_contributing_file(repo_root: Path) -> Path | None:
    for candidate in (
        repo_root / "CONTRIBUTING.md",
        repo_root / ".github" / "CONTRIBUTING.md",
        repo_root / "docs" / "CONTRIBUTING.md",
    ):
        if candidate.is_file():
            return candidate
    return None


def clip_text(text: str, limit: int) -> str:
    if len(text) <= limit:
        return text
    return text[:limit].rstrip() + "\n...[shortened]"


def collect_ai_details(base_ref: str) -> tuple[dict[str, str] | None, str]:
    """Collect only the guide, branch name, commit messages, and changed file names."""
    top = run_git("rev-parse", "--show-toplevel")
    if top.returncode != 0:
        return None, "could not find the project folder"
    repo_root = Path(top.stdout.strip())

    contributing = find_contributing_file(repo_root)
    if contributing is None:
        return None, "no CONTRIBUTING.md found in the project root, .github, or docs"
    try:
        contributing_text = contributing.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None, "could not read CONTRIBUTING.md"

    branch_result = run_git("branch", "--show-current")
    if branch_result.returncode != 0:
        return None, "could not read the branch name"
    branch = branch_result.stdout.strip() or "(detached HEAD)"

    commits_result = run_git("log", "--reverse", "--format=%B", f"{base_ref}..HEAD")
    if commits_result.returncode != 0:
        return None, "could not read commit messages"
    commits = commits_result.stdout.strip() or "(no new commits)"

    changed_result = run_git("diff", "--name-only", base_ref, "--")
    if changed_result.returncode != 0:
        return None, "could not list changed file names"
    changed = changed_result.stdout.strip() or "(no changed files)"

    return {
        "contributing": clip_text(contributing_text.strip(), AI_DOC_CHAR_LIMIT),
        "branch": branch,
        "commits": clip_text(commits, AI_COMMIT_CHAR_LIMIT),
        "files": clip_text(changed, AI_FILES_CHAR_LIMIT),
    }, ""


def build_ai_payload(model: str, details: dict[str, str]) -> dict:
    user_text = (
        "CONTRIBUTING.md:\n"
        + details["contributing"]
        + "\n\nBranch name:\n"
        + details["branch"]
        + "\n\nCommit messages:\n"
        + details["commits"]
        + "\n\nChanged file names:\n"
        + details["files"]
    )
    return {
        "model": model,
        "messages": [
            {"role": "system", "content": AI_SYSTEM_PROMPT},
            {"role": "user", "content": user_text},
        ],
    }


def call_openrouter(api_key: str, payload: dict) -> str:
    data = json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(
        OPENROUTER_URL,
        data=data,
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "X-Title": "Ready to PR?",
        },
        method="POST",
    )
    with urllib.request.urlopen(
        request, timeout=OPENROUTER_TIMEOUT_SECONDS
    ) as response:
        return response.read().decode("utf-8", errors="replace")


def parse_ai_reply(content: str) -> list[tuple[str, str]]:
    items: list[tuple[str, str]] = []
    for raw in content.splitlines():
        line = re.sub(r"^[-*•]\s*", "", raw.strip().replace("**", ""))
        match = re.match(r"^(OK|MISSING|UNSURE)\s*[:\-–]\s*(.+)$", line, re.IGNORECASE)
        if match:
            reason = " ".join(match.group(2).split())
            if reason:
                items.append((match.group(1).upper(), reason[:300]))
    return items


def run_ai_advice(base: BaseInfo) -> None:
    """Optional bonus: ask OpenRouter for advice based on CONTRIBUTING.md."""
    if base.base_ref is None:
        print("AI advice: skipped - no base branch is available to compare with.")
        return

    details, error = collect_ai_details(base.base_ref)
    if details is None:
        print(f"AI advice: skipped - {error}.")
        return

    env = read_env_file(SCRIPT_PATH.parent / ".env")
    api_key = env.get("OPENROUTER_API_KEY", "").strip()
    if not api_key:
        print(
            "AI advice: skipped - no OPENROUTER_API_KEY was found in .env "
            "next to the script."
        )
        print("  Copy .env.example to .env next to the script and add your key.")
        return

    model = env.get("OPENROUTER_MODEL", "").strip() or OPENROUTER_MODEL
    payload = build_ai_payload(model, details)

    print("AI advice - this is what will be sent to OpenRouter (API key not shown):")
    print(json.dumps(payload, indent=2, ensure_ascii=False))
    try:
        answer = input("Send this to OpenRouter? Type yes or no: ")
    except (EOFError, KeyboardInterrupt):
        print()
        print("Not sent. AI advice skipped.")
        return

    if answer.strip().lower() != "yes":
        print("Not sent. AI advice skipped.")
        return

    print("Waiting for OpenRouter...")
    try:
        raw = call_openrouter(api_key, payload)
    except urllib.error.HTTPError as http_error:
        if http_error.code == 429:
            print(
                "AI advice: unavailable - OpenRouter limit reached (HTTP 429). "
                "Try again later or change OPENROUTER_MODEL."
            )
        elif http_error.code in (401, 403):
            print(
                f"AI advice: unavailable - OpenRouter rejected the API key "
                f"(HTTP {http_error.code})."
            )
        else:
            print(
                f"AI advice: unavailable - OpenRouter returned HTTP "
                f"{http_error.code}. Try again or change OPENROUTER_MODEL."
            )
        return
    except (urllib.error.URLError, TimeoutError, OSError):
        print(
            "AI advice: unavailable - could not reach OpenRouter "
            "(check your internet connection)."
        )
        return
    except Exception:
        print("AI advice: unavailable - could not reach OpenRouter.")
        return

    try:
        reply = json.loads(raw)
        content = reply["choices"][0]["message"]["content"]
        if not isinstance(content, str):
            raise ValueError
    except (ValueError, KeyError, IndexError, TypeError):
        print("AI advice: could not read OpenRouter's reply.")
        return

    items = parse_ai_reply(content)
    if not items:
        print("AI advice: could not read the reply (expected OK, MISSING, or UNSURE lines).")
        return

    print("AI advice (advisory only):")
    for status, reason in items:
        print(f"  {status}: {reason}")


def print_field(label: str, text: str) -> None:
    lines = text.splitlines() or [""]
    print(f"  {label} {lines[0]}")
    for line in lines[1:]:
        print(f"      {line}")


def print_results(results: list[CheckResult]) -> None:
    for index, result in enumerate(results):
        if index:
            print()
        print(f"[{result.status}] {result.name}")
        print_field("What:", result.what)
        if result.why:
            print_field("Why: ", result.why)
        if result.fix:
            print("  Fix:")
            for command in result.fix:
                print(f"    {command}")


def print_summary(results: list[CheckResult]) -> None:
    counts = Counter(result.status for result in results)
    passed = counts["PASS"]
    warnings = counts["WARN"]
    failed = counts["FAIL"]
    warning_word = "warning" if warnings == 1 else "warnings"

    print(f"Summary: {passed} passed, {warnings} {warning_word}, {failed} failed")

    if failed:
        print("Result: FAIL - fix the items above, then run the check again.")
    elif warnings:
        print("Result: WARN - review the warnings above.")
    else:
        print("Result: PASS - no problems found.")


def main() -> int:
    print("Ready to PR?")
    print("=" * 11)
    print()

    try:
        repo = run_git("rev-parse", "--is-inside-work-tree")
    except GitError as error:
        print(f"Error: {error}")
        return 1

    if repo.returncode != 0 or repo.stdout.strip() != "true":
        print_not_a_repo()
        return 1

    try:
        results = [check_branch()]
        base = prepare_base()
        results.append(check_original_and_behind(base))
        results.append(check_secret_files(base))
        results.append(check_junk_folders(base))
        results.append(check_conflict_markers(base))
    except GitError as error:
        print(f"Error: {error}")
        return 1

    print_results(results)
    if "--ai" in sys.argv[1:]:
        print()
        try:
            run_ai_advice(base)
        except Exception:
            print("AI advice: unavailable - could not run the AI check.")
    print()
    print_summary(results)
    return 0


if __name__ == "__main__":
    sys.exit(main())
