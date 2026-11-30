#!/usr/bin/env python3
"""Exercise safe merging strategy (git merge --no-ff --no-commit) and prove omission fails."""
import os, pathlib, subprocess, tempfile

def call(repo, env, *args, check=True):
    res = subprocess.run(["git", *args], cwd=repo, env=env, text=True, capture_output=True)
    if check and res.returncode != 0:
        raise subprocess.CalledProcessError(res.returncode, res.args, res.stdout, res.stderr)
    return res

def make_fixture(repo, env):
    call(repo, env, "init", "-b", "main")
    (repo / "notes.txt").write_text("alpha\n")
    call(repo, env, "add", "notes.txt")
    call(repo, env, "commit", "-m", "A: create notes.txt")
    a = call(repo, env, "rev-parse", "HEAD").stdout.strip()

    with (repo / "notes.txt").open("a") as f:
        f.write("beta\n")
    call(repo, env, "commit", "-am", "B: append beta")
    b = call(repo, env, "rev-parse", "HEAD").stdout.strip()
    call(repo, env, "branch", "topic", b)

    (repo / "todo.txt").write_text("one\n")
    call(repo, env, "add", "todo.txt")
    call(repo, env, "commit", "-m", "C: add todo.txt")
    c = call(repo, env, "rev-parse", "HEAD").stdout.strip()

    # Create a feature commit on topic
    call(repo, env, "checkout", "topic")
    (repo / "feature.txt").write_text("feature content\n")
    call(repo, env, "add", "feature.txt")
    call(repo, env, "commit", "-m", "D: topic feature")
    d = call(repo, env, "rev-parse", "HEAD").stdout.strip()

    call(repo, env, "checkout", "main")
    return b, c, d

with tempfile.TemporaryDirectory(prefix="R12-T038-") as td:
    root = pathlib.Path(td)
    env = os.environ.copy()
    env.update(
        GIT_AUTHOR_NAME="Course Student",
        GIT_AUTHOR_EMAIL="student@example.invalid",
        GIT_COMMITTER_NAME="Course Student",
        GIT_COMMITTER_EMAIL="student@example.invalid",
        GIT_CONFIG_GLOBAL=os.devnull,
        GIT_CONFIG_NOSYSTEM="1",
    )

    # 1. Successful guide workflow: execute git merge --no-ff --no-commit topic
    good = root / "good"
    good.mkdir()
    b, c, d = make_fixture(good, env)

    # Decisive guide command
    call(good, env, "merge", "--no-ff", "--no-commit", "topic")

    # Assert intermediate state before commit
    assert call(good, env, "rev-parse", "MERGE_HEAD").stdout.strip() == d
    assert call(good, env, "rev-parse", "HEAD").stdout.strip() == c
    assert "feature.txt" in call(good, env, "diff", "--cached", "--name-only").stdout

    # Complete the inspected merge
    call(good, env, "commit", "-m", "Merge topic safely")
    merge_commit = call(good, env, "rev-parse", "HEAD").stdout.strip()
    parents = call(good, env, "rev-parse", "HEAD^1", "HEAD^2").stdout.splitlines()
    assert parents == [c, d]
    assert call(good, env, "rev-parse", "topic").stdout.strip() == d
    assert call(good, env, "status", "--porcelain").stdout.strip() == ""

    # 2. Deliberate omission test: omit the decisive merge command
    omission = root / "omission"
    omission.mkdir()
    b_om, c_om, d_om = make_fixture(omission, env)

    # Without git merge --no-ff --no-commit:
    merge_head_res = call(omission, env, "rev-parse", "MERGE_HEAD", check=False)
    assert merge_head_res.returncode != 0, "MERGE_HEAD must not exist when decisive command is omitted"
    assert call(omission, env, "diff", "--cached", "--name-only").stdout.strip() == ""

    # Attempting to commit without running the decisive merge fails
    failed_commit = call(omission, env, "commit", "-m", "Attempt merge without merge command", check=False)
    assert failed_commit.returncode != 0, "git commit must fail when merge was not initiated"

    print("PASS: decisive command (git merge --no-ff --no-commit) staged incoming topic changes and recorded MERGE_HEAD")
    print("PASS: committing created merge commit with two parents (C and D); worktree and index are clean")
    print("PASS: deliberately omitting the decisive merge command failed to establish the merge state or commit")
