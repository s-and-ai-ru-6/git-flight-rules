#!/usr/bin/env python3
"""Check an invalid reset target and recover the prior commit through reflog."""
import os, pathlib, subprocess, tempfile

with tempfile.TemporaryDirectory(prefix="R12-T047-") as td:
    repo=pathlib.Path(td); env=os.environ.copy();env.update(GIT_AUTHOR_NAME="Course Student",GIT_AUTHOR_EMAIL="student@example.invalid",GIT_COMMITTER_NAME="Course Student",GIT_COMMITTER_EMAIL="student@example.invalid",GIT_CONFIG_GLOBAL=os.devnull,GIT_CONFIG_NOSYSTEM="1")
    def run(*args,ok=True):
        p=subprocess.run(["git",*args],cwd=repo,env=env,text=True,capture_output=True)
        if ok and p.returncode: raise subprocess.CalledProcessError(p.returncode,p.args,p.stdout,p.stderr)
        return p
    run("init","-b","main");(repo/"notes.txt").write_text("alpha\n");run("add","notes.txt");run("commit","-m","A")
    with (repo/"notes.txt").open("a") as f:f.write("beta\n")
    run("commit","-am","B");b=run("rev-parse","HEAD").stdout.strip();run("branch","topic",b)
    (repo/"todo.txt").write_text("one\n");run("add","todo.txt");run("commit","-m","C");c=run("rev-parse","HEAD").stdout.strip()
    # Simulate the mistaken hard reset from C to B; reflog retains C.
    run("reset","--hard",b);assert run("rev-parse","HEAD").stdout.strip()==b
    bad=run("reset","--hard","SHA1234",ok=False)
    assert bad.returncode != 0
    diagnostic=(bad.stdout+bad.stderr).lower()
    assert any(word in diagnostic for word in ("unknown revision","ambiguous argument","invalid object name","needed a single revision")),diagnostic
    recovered=run("rev-parse","HEAD@{1}").stdout.strip()
    assert recovered==c,(recovered,c)
    run("reset","--hard",recovered)
    assert run("rev-parse","HEAD").stdout.strip()==c
    assert (repo/"notes.txt").read_text()=="alpha\nbeta\n"
    assert (repo/"todo.txt").read_text()=="one\n"
    assert run("status","--porcelain").stdout==""
    assert run("rev-parse","topic").stdout.strip()==b
    print("PASS: placeholder SHA1234 failed with a revision-resolution error (nonzero exit)")
    print("PASS: reflog HEAD@{1} resolved dynamically to the prior C commit")
    print("PASS: reset to the resolved ID restored C's tree; topic remained at B; worktree clean")
