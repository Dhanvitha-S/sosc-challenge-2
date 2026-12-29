#!/usr/bin/env python3
"""Ready to PR? - a small, read-only helper for beginner contributors.

Current scope: foundation and Check 1 (branch).
Only read-only Git commands are run here. Fix commands are only printed.
"""

from __future__ import annotations

import subprocess
import sys
from collections import Counter
from dataclasses import dataclass, field


@dataclass
class CheckResult:
    name: str
    status: str  # "PASS", "WARN", or "FAIL"
    what: str
    why: str = ""
    fix: list[str] = field(default_factory=list)


class GitError(Exception):
    """Raised when Git itself cannot be run."""


def run_git(*args: str, timeout: int = 15) -> subprocess.CompletedProcess[str]:
    """Run a Git command and capture its output."""
    try:
        return subprocess.run(
            ["git", *args],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
        )
    except FileNotFoundError as exc:
        raise GitError(
            "Git was not found. Install Git and make sure 'git' is on your PATH."
        ) from exc
    except subprocess.TimeoutExpired as exc:
        raise GitError("Git took too long to respond.") from exc


def print_not_a_repo() -> None:
    print("This folder is not inside a Git project.")
    print("Open a terminal inside the project you want to check, then run:")
    print("  python ready_to_pr.py")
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
    except GitError as error:
        print(f"Error: {error}")
        return 1

    print_results(results)
    print()
    print_summary(results)
    return 0


if __name__ == "__main__":
    sys.exit(main())
