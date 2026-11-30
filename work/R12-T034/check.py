#!/usr/bin/env python3
"""Clarify branch and remote behavior when moving unstaged edits from topic to main."""
import os, pathlib, subprocess, tempfile

def run(cwd, env, *args):
    return subprocess.run(["git", *args], cwd=cwd, env=env, text=True,
                          capture_output=True, check=True).stdout.strip()

with tempfile.TemporaryDirectory(prefix="R12-T034-") as td:
    root = pathlib.Path(td)
    bare = root / "remote.git"
    repo = root / "local"
    repo.mkdir()

    env = os.environ.copy()
    env.update(
        GIT_AUTHOR_NAME="Course Student",
        GIT_AUTHOR_EMAIL="student@example.invalid",
        GIT_COMMITTER_NAME="Course Student",
        GIT_COMMITTER_EMAIL="student@example.invalid",
        GIT_CONFIG_GLOBAL=os.devnull,
        GIT_CONFIG_NOSYSTEM="1",
    )

    # 1. Initialize local fixture repo
    run(repo, env, "init", "-b", "main")
    (repo / "notes.txt").write_text("alpha\n")
    run(repo, env, "add", "notes.txt")
    run(repo, env, "commit", "-m", "A: create notes.txt")
    a = run(repo, env, "rev-parse", "HEAD")

    with (repo / "notes.txt").open("a") as f:
        f.write("beta\n")
    run(repo, env, "commit", "-am", "B: append beta")
    b = run(repo, env, "rev-parse", "HEAD")

    run(repo, env, "branch", "topic", b)
    (repo / "todo.txt").write_text("one\n")
    run(repo, env, "add", "todo.txt")
    run(repo, env, "commit", "-m", "C: add todo.txt")
    c = run(repo, env, "rev-parse", "HEAD")

    # 2. Local bare remote with file:// URL
    run(root, env, "init", "--bare", str(bare))
    remote_url = f"file://{bare.resolve()}"
    run(repo, env, "remote", "add", "origin", remote_url)
    run(repo, env, "push", "origin", "main", "topic")

    assert run(repo, env, "rev-parse", "refs/remotes/origin/main") == c
    assert run(repo, env, "rev-parse", "refs/remotes/origin/topic") == b

    # 3. Check out topic branch and create unstaged edits
    run(repo, env, "checkout", "topic")
    assert run(repo, env, "branch", "--show-current") == "topic"
    with (repo / "notes.txt").open("a") as f:
        f.write("gamma (unstaged on topic)\n")
    assert "gamma" in (repo / "notes.txt").read_text()
    assert "notes.txt" in run(repo, env, "status", "--porcelain")

    # 4. Guide commands: git stash | git checkout main | git stash pop
    run(repo, env, "stash")
    assert run(repo, env, "status", "--porcelain") == ""
    run(repo, env, "checkout", "main")
    assert run(repo, env, "branch", "--show-current") == "main"
    run(repo, env, "stash", "pop")

    # 5. Assertions on state facts
    assert run(repo, env, "branch", "--show-current") == "main"
    assert "gamma (unstaged on topic)\n" in (repo / "notes.txt").read_text()
    assert run(repo, env, "rev-parse", "refs/heads/topic") == b
    assert run(repo, env, "rev-parse", "refs/heads/main") == c
    assert run(repo, env, "rev-parse", "refs/remotes/origin/topic") == b
    assert run(repo, env, "rev-parse", "refs/remotes/origin/main") == c

    # Commit on main to show intended ref advances while topic & remote stay fixed
    run(repo, env, "commit", "-am", "D: apply unstaged edits to main")
    d = run(repo, env, "rev-parse", "HEAD")
    assert run(repo, env, "rev-parse", "refs/heads/main") == d
    assert d != c
    assert run(repo, env, "rev-parse", "refs/heads/topic") == b
    assert run(repo, env, "rev-parse", "refs/remotes/origin/main") == c
    assert run(repo, env, "rev-parse", "refs/remotes/origin/topic") == b

    print("PASS: unstaged edits moved from topic to main using stash, checkout, and stash pop")
    print("PASS: intended ref (refs/heads/main) advanced after commit; refs/heads/topic and remote refs stayed fixed")
    print("PASS: operation executed in temporary repository with no public remote or personal branch")
