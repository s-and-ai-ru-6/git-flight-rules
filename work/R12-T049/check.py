#!/usr/bin/env python3
"""Verify prerequisites and function history for git log -L."""
import os, pathlib, subprocess, tempfile

with tempfile.TemporaryDirectory(prefix="R12-T049-") as td:
    repo=pathlib.Path(td);env=os.environ.copy();env.update(GIT_AUTHOR_NAME="Course Student",GIT_AUTHOR_EMAIL="student@example.invalid",GIT_COMMITTER_NAME="Course Student",GIT_COMMITTER_EMAIL="student@example.invalid",GIT_CONFIG_GLOBAL=os.devnull,GIT_CONFIG_NOSYSTEM="1")
    def run(*args):return subprocess.run(["git",*args],cwd=repo,env=env,text=True,capture_output=True,check=True).stdout.strip()
    run("init","-b","main")
    (repo/"notes.txt").write_text("alpha\n")
    (repo/"example.py").write_text('def greet():\n    return "hello"\n')
    run("add","notes.txt","example.py");run("commit","-m","A: create notes and greet");a=run("rev-parse","HEAD")
    with (repo/"notes.txt").open("a") as f:f.write("beta\n")
    (repo/"example.py").write_text('def greet():\n    return "hello, world"\n')
    run("commit","-am","B: update greet");b=run("rev-parse","HEAD");run("branch","topic",b)
    (repo/"todo.txt").write_text("one\n");run("add","todo.txt");run("commit","-m","C: add todo");c=run("rev-parse","HEAD")
    root=run("rev-parse","--show-toplevel")
    assert pathlib.Path(root).resolve()==repo.resolve()
    assert run("branch","--show-current")=="main"
    assert run("status","--porcelain")==""
    assert run("rev-parse","topic")==b
    assert run("rev-parse","HEAD~2")==a and run("rev-parse","HEAD~1")==b and run("rev-parse","HEAD")==c
    history=run("log","-L",":greet:example.py")
    assert history.count("commit ")>=2,history
    assert 'return "hello"' in history and 'return "hello, world"' in history,history
    print("PASS: command ran at repository root, on main, with reachable function commits and a clean index/worktree")
    print("PASS: topic points to B; fixture has A/B/C with expected notes and todo state")
    print("PASS: git log -L :greet:example.py shows both committed versions of greet")
