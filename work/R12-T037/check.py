#!/usr/bin/env python3
"""Diagnose git rm --cached failure when staged content differs and verify smallest fix (-f)."""
import os, pathlib, subprocess, tempfile

def run(cwd, env, *args, check=True):
    return subprocess.run(["git", *args], cwd=cwd, env=env, text=True,
                          capture_output=True, check=check)

with tempfile.TemporaryDirectory(prefix="R12-T037-") as td:
    repo = pathlib.Path(td)
    env = os.environ.copy()
    env.update(
        GIT_AUTHOR_NAME="Course Student",
        GIT_AUTHOR_EMAIL="student@example.invalid",
        GIT_COMMITTER_NAME="Course Student",
        GIT_COMMITTER_EMAIL="student@example.invalid",
        GIT_CONFIG_GLOBAL=os.devnull,
        GIT_CONFIG_NOSYSTEM="1",
    )

    # 1. Initialize fixture repository with commits A, B, C; branch topic at B
    run(repo, env, "init", "-b", "main")
    (repo / "notes.txt").write_text("alpha\n")
    run(repo, env, "add", "notes.txt")
    run(repo, env, "commit", "-m", "A: create notes.txt")
    a = run(repo, env, "rev-parse", "HEAD").stdout.strip()

    with (repo / "notes.txt").open("a") as f:
        f.write("beta\n")
    run(repo, env, "commit", "-am", "B: append beta")
    b = run(repo, env, "rev-parse", "HEAD").stdout.strip()
    run(repo, env, "branch", "topic", b)

    (repo / "todo.txt").write_text("one\n")
    (repo / "log.txt").write_text("initial log\n")
    run(repo, env, "add", "todo.txt", "log.txt")
    run(repo, env, "commit", "-m", "C: add todo.txt and log.txt")
    c = run(repo, env, "rev-parse", "HEAD").stdout.strip()

    # 2. Triggering state: violated precondition
    # File has staged changes differing from HEAD, and further unstaged modifications in worktree
    (repo / "log.txt").write_text("staged log changes\n")
    run(repo, env, "add", "log.txt")
    (repo / "log.txt").write_text("working tree newer changes\n")

    # 3. Bad case: git rm --cached log.txt must fail
    bad = run(repo, env, "rm", "--cached", "log.txt", check=False)
    assert bad.returncode != 0, "git rm --cached must fail when staged content differs from file and HEAD"
    assert "staged content different" in bad.stderr or "use -f" in bad.stderr

    # Assert log.txt is still tracked in the index after the failure
    ls_check = run(repo, env, "ls-files", "--error-unmatch", "log.txt", check=False)
    assert ls_check.returncode == 0, "log.txt must remain in index after failed removal"

    # 4. Smallest correction: git rm --cached -f log.txt
    repaired = run(repo, env, "rm", "--cached", "-f", "log.txt")
    assert repaired.returncode == 0, f"git rm --cached -f failed: {repaired.stderr}"

    # 5. Assertions on state facts
    # File still exists on disk with untracked working tree content
    assert (repo / "log.txt").exists(), "log.txt must be preserved on disk"
    assert (repo / "log.txt").read_text() == "working tree newer changes\n"

    # File is removed from index
    ls_after = run(repo, env, "ls-files", "--error-unmatch", "log.txt", check=False)
    assert ls_after.returncode != 0, "log.txt must no longer be tracked in the index"

    # Ref state: topic at B, main at C, branch is main
    assert run(repo, env, "branch", "--show-current").stdout.strip() == "main"
    assert run(repo, env, "rev-parse", "topic").stdout.strip() == b
    assert run(repo, env, "rev-parse", "HEAD").stdout.strip() == c

    status_out = run(repo, env, "status", "--porcelain").stdout
    assert "D  log.txt" in status_out or "D log.txt" in status_out
    assert "?? log.txt" in status_out

    print("PASS: git rm --cached failed with nonzero exit code when file had conflicting staged/worktree content")
    print("PASS: smallest correction (-f) succeeded and untracked file was preserved on disk")
    print("PASS: verified repository state: log.txt removed from index, main at C, topic at B")
