#!/usr/bin/env python3
"""Guide test for README.md, "I pulled from/into the wrong branch".

Replays the guide in a throwaway repository:

    (topic)$ git pull origin main        # the mistake: wrong branch pulled
    (topic)$ git reflog                  # find where HEAD was before the pull
    (topic)$ git reset --hard <sha>      # the guide's decisive command

and then asserts on HEAD, the branch ref, the index, the working tree and the
reflog. Every Git call is checked, so a failing child process stops the test
with a non-zero exit. The temporary directory is removed whether the test
passes or fails, and your own repositories and global Git config are not used.

Usage:
    python3 tests/guides/pull_wrong_branch.py
    python3 tests/guides/pull_wrong_branch.py --omit-reset   # must fail
    python3 tests/guides/pull_wrong_branch.py --report out.json

Exit status: 0 all assertions passed, 1 an assertion failed, 2 a Git command
failed.
"""

import argparse
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

NAME, EMAIL = "Course Student", "student@example.invalid"


def make_env(home):
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    global_cfg = home / "empty-global.gitconfig"
    global_cfg.touch()
    env.update(
        {
            "HOME": str(home),
            "XDG_CONFIG_HOME": str(home / ".config"),
            "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_CONFIG_GLOBAL": str(global_cfg),
            "GIT_AUTHOR_NAME": NAME,
            "GIT_AUTHOR_EMAIL": EMAIL,
            "GIT_COMMITTER_NAME": NAME,
            "GIT_COMMITTER_EMAIL": EMAIL,
            "GIT_TERMINAL_PROMPT": "0",
            "LC_ALL": "C",
        }
    )
    return env


def git(cwd, env, *args):
    return subprocess.run(
        ["git", *args], cwd=cwd, env=env, capture_output=True, text=True, check=True
    ).stdout.strip()


def build_fixture(root, env):
    """main: A (notes.txt "alpha"), B (append "beta"), C (todo.txt "one");
    topic at B; both pushed to a bare file:// remote."""
    local = root / "local"
    git(root, env, "init", "-q", "-b", "main", str(local))
    (local / "notes.txt").write_bytes(b"alpha\n")
    git(local, env, "add", "notes.txt")
    git(local, env, "commit", "-q", "-m", "A: create notes.txt")
    with open(local / "notes.txt", "ab") as fh:
        fh.write(b"beta\n")
    git(local, env, "commit", "-q", "-am", "B: append beta to notes.txt")
    (local / "todo.txt").write_bytes(b"one\n")
    git(local, env, "add", "todo.txt")
    git(local, env, "commit", "-q", "-m", "C: add todo.txt")
    git(local, env, "branch", "topic", "HEAD~1")
    ids = {
        "A": git(local, env, "rev-parse", "HEAD~2"),
        "B": git(local, env, "rev-parse", "HEAD~1"),
        "C": git(local, env, "rev-parse", "HEAD"),
        "B_tree": git(local, env, "rev-parse", "HEAD~1^{tree}"),
    }
    server = root / "server.git"
    git(root, env, "init", "-q", "--bare", "-b", "main", str(server))
    git(local, env, "remote", "add", "origin", server.as_uri())
    git(local, env, "push", "-q", "origin", "main", "topic")
    git(local, env, "fetch", "-q", "origin")
    return local, ids


def run_guide(root, omit_reset, pull_branch):
    env = make_env(root)
    local, ids = build_fixture(root, env)
    facts = []

    def fact(name, expected, actual):
        facts.append({"fact": name, "expected": expected, "actual": actual, "passed": expected == actual})

    git(local, env, "switch", "-q", "topic")
    # The mistake: pull the wrong branch into topic.
    git(local, env, "pull", "-q", "--no-rebase", "origin", pull_branch)
    pulled_to = git(local, env, "rev-parse", "HEAD")

    # The guide: read the reflog and pick the entry just before the pull.
    reflog = [line.split("\t", 1) for line in git(local, env, "reflog", "--format=%H%x09%gs").splitlines()]
    pull_index = next(i for i, (_, subject) in enumerate(reflog) if subject.startswith("pull"))
    target = reflog[pull_index + 1][0]

    if not omit_reset:
        git(local, env, "reset", "--hard", target)

    fact("the wrong pull moved topic to main's tip (C)", ids["C"], pulled_to)
    fact("reflog entry before the pull is B", ids["B"], target)
    fact("HEAD is back at B", ids["B"], git(local, env, "rev-parse", "HEAD"))
    fact("refs/heads/topic is back at B", ids["B"], git(local, env, "rev-parse", "refs/heads/topic"))
    fact("index matches B's tree", ids["B_tree"], git(local, env, "write-tree"))
    fact("todo.txt (from C) is gone from the worktree", False, (local / "todo.txt").exists())
    fact("git status is clean", "", git(local, env, "status", "--porcelain"))
    fact("main still at C", ids["C"], git(local, env, "rev-parse", "refs/heads/main"))
    fact("origin/main still at C", ids["C"], git(local, env, "rev-parse", "refs/remotes/origin/main"))
    newest = git(local, env, "reflog", "-1", "--format=%gs")
    fact("newest reflog entry is the reset", True, newest.startswith("reset: moving to"))
    return {"ids": ids, "reflog_target": target, "newest_reflog": newest, "facts": facts}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--omit-reset", action="store_true",
                        help="skip `git reset --hard` to show the test catches it")
    parser.add_argument("--pull-branch", default="main",
                        help="branch pulled by mistake (default: main)")
    parser.add_argument("--report", type=Path, help="write the facts as JSON to this file")
    args = parser.parse_args(argv)

    report = {"omit_reset": args.omit_reset, "pull_branch": args.pull_branch}
    status = 0
    with tempfile.TemporaryDirectory(prefix="pull-wrong-branch-") as tmp:
        report["tmpdir"] = tmp
        print(f"tmpdir: {tmp}")
        try:
            report.update(run_guide(Path(tmp), args.omit_reset, args.pull_branch))
        except subprocess.CalledProcessError as exc:
            report["git_error"] = {"cmd": exc.cmd, "returncode": exc.returncode, "stderr": exc.stderr.strip()}
            print(f"git command failed ({exc.returncode}): {' '.join(exc.cmd)}\n{exc.stderr}", file=sys.stderr)
            status = 2

    for f in report.get("facts", []):
        print(("PASS " if f["passed"] else "FAIL ") + f["fact"])
    if status == 0 and not all(f["passed"] for f in report["facts"]):
        status = 1
    report["exit_status"] = status
    if args.report:
        args.report.write_text(json.dumps(report, indent=2) + "\n")
    return status


if __name__ == "__main__":
    sys.exit(main())
