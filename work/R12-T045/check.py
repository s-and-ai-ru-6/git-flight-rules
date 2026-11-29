#!/usr/bin/env python3
"""Verify checkout -- restores only the selected tracked paths from the index."""
import os
import pathlib
import subprocess
import tempfile


def git(cwd, *args, **kwargs):
    return subprocess.run(["git", *args], cwd=cwd, text=True, capture_output=True,
                          check=True, **kwargs).stdout.strip()

with tempfile.TemporaryDirectory(prefix="R12-T045-") as td:
    repo = pathlib.Path(td)
    env = os.environ.copy()
    env.update(GIT_AUTHOR_NAME="Course Student", GIT_AUTHOR_EMAIL="student@example.invalid",
               GIT_COMMITTER_NAME="Course Student", GIT_COMMITTER_EMAIL="student@example.invalid",
               GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
    def run(*args, **kwargs):
        return subprocess.run(["git", *args], cwd=repo, env=env, text=True,
                              capture_output=True, check=True, **kwargs)
    run("init", "-b", "main")
    (repo / "notes.txt").write_text("alpha\n")
    run("add", "notes.txt"); run("commit", "-m", "A: create notes")
    a = git(repo, "rev-parse", "HEAD")
    with (repo / "notes.txt").open("a") as f: f.write("beta\n")
    run("commit", "-am", "B: append beta")
    b = git(repo, "rev-parse", "HEAD")
    run("branch", "topic", b)
    (repo / "todo.txt").write_text("one\n")
    (repo / "release notes.txt").write_text("release 1\n")
    (repo / "sample data").mkdir()
    (repo / "sample data" / "guide.txt").write_text("guide v1\n")
    (repo / "-draft.txt").write_text("draft v1\n")
    run("add", "--", "todo.txt", "release notes.txt", "sample data/guide.txt", "-draft.txt")
    run("commit", "-m", "C: add todo and named paths")
    c = git(repo, "rev-parse", "HEAD")
    # Stage one edit and then add a separate unstaged edit to the same path.
    (repo / "todo.txt").write_text("one\nstaged\n")
    run("add", "todo.txt")
    (repo / "todo.txt").write_text("one\nstaged\nunstaged\n")
    (repo / "release notes.txt").write_text("discard this\n")
    (repo / "sample data" / "guide.txt").write_text("discard this too\n")
    (repo / "-draft.txt").write_text("discard dash path\n")
    result = run("checkout", "--", "release notes.txt", "sample data/guide.txt", "-draft.txt", "todo.txt")
    assert result.stdout == "" and result.stderr == ""
    assert (repo / "release notes.txt").read_text() == "release 1\n"
    assert (repo / "sample data" / "guide.txt").read_text() == "guide v1\n"
    assert (repo / "-draft.txt").read_text() == "draft v1\n"
    assert (repo / "todo.txt").read_text() == "one\nstaged\n"
    status = git(repo, "status", "--short")
    assert status == "M  todo.txt", status
    assert git(repo, "branch", "--show-current") == "main"
    assert git(repo, "rev-parse", "topic") == b
    assert [a, b, c] == [git(repo, "rev-parse", "HEAD~2"), git(repo, "rev-parse", "HEAD~1"), git(repo, "rev-parse", "HEAD")]
    print("PASS: quoted space paths and a leading-dash path restored from the index")
    print("PASS: staged todo edit preserved; its unstaged edit discarded")
    print("PASS: HEAD stayed on main at C; topic stayed at B; status is 'M  todo.txt'")
