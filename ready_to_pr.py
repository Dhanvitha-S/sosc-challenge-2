#!/usr/bin/env python3
"""Ready to PR? - a small helper for beginner contributors.

Current scope: foundation, Check 1 (branch), and Check 2 (original project
and behind). The only Git command that changes anything is `git fetch`.
Fix commands are only printed, never run.
"""

from __future__ import annotations

import os
import subprocess
import sys
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

SCRIPT_PATH = Path(__file__).resolve()
FETCH_TIMEOUT_SECONDS = 30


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


def print_results(results: list[CheckResult]) -> None:
    for index, result in enumerate(results):
        if index:
            print()
        print(f"[{result.status}] {result.name}")
        print(f"  What: {result.what}")
        if result.why:
            print(f"  Why:  {result.why}")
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
    except GitError as error:
        print(f"Error: {error}")
        return 1

    print_results(results)
    print()
    print_summary(results)
    return 0


if __name__ == "__main__":
    sys.exit(main())
