#!/usr/bin/env python3
"""Compare checkout-based and in-place branch creation for a branch split."""
import os, pathlib, subprocess, tempfile

def run(cwd, env, *args):
    return subprocess.run(["git", *args], cwd=cwd, env=env, text=True,
                          capture_output=True, check=True).stdout.strip()

def fixture(path):
    p=pathlib.Path(path); p.mkdir(); env=os.environ.copy(); env.update(GIT_AUTHOR_NAME="Course Student", GIT_AUTHOR_EMAIL="student@example.invalid", GIT_COMMITTER_NAME="Course Student", GIT_COMMITTER_EMAIL="student@example.invalid", GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
    run(p,env,"init","-b","main");(p/"notes.txt").write_text("alpha\n");run(p,env,"add","notes.txt");run(p,env,"commit","-m","A")
    with (p/"notes.txt").open("a") as f:f.write("beta\n")
    run(p,env,"commit","-am","B");b=run(p,env,"rev-parse","HEAD")
    run(p,env,"branch","topic",b);(p/"todo.txt").write_text("one\n");run(p,env,"add","todo.txt");run(p,env,"commit","-m","C")
    return p,env,b,run(p,env,"rev-parse","HEAD")

with tempfile.TemporaryDirectory(prefix="R12-T046-") as td:
    root=pathlib.Path(td); p1,e1,b1,c1=fixture(root/"checkout");p2,e2,b2,c2=fixture(root/"branch")
    # Guide workflow: the new branch is checked out temporarily.
    run(p1,e1,"checkout","-b","new_branch");assert run(p1,e1,"branch","--show-current")=="new_branch"
    assert run(p1,e1,"rev-parse","HEAD")==c1
    run(p1,e1,"checkout","main");run(p1,e1,"reset","--hard",b1)
    # Alternative workflow: create the ref without detaching from main.
    run(p2,e2,"branch","new_branch");assert run(p2,e2,"branch","--show-current")=="main"
    assert run(p2,e2,"rev-parse","new_branch")==c2
    run(p2,e2,"reset","--hard",b2)
    states=[]
    for p,e,b,c in ((p1,e1,b1,c1),(p2,e2,b2,c2)):
        state=(run(p,e,"branch","--show-current"),run(p,e,"rev-parse","main"),run(p,e,"rev-parse","new_branch"),run(p,e,"status","--porcelain"),(p/"notes.txt").read_text(),(p/"todo.txt").exists())
        assert state==("main",b,c,"","alpha\nbeta\n",False),state
        assert run(p,e,"rev-parse","topic")==b
        states.append(state)
    assert states[0]==states[1]
    print("PASS: both equivalent fixtures end with main at B and new_branch at C")
    print("PASS: topic remains at B; index and worktree are clean at the split point")
    print("PASS: observable intermediate difference: checkout workflow switches HEAD to new_branch; git branch keeps HEAD on main")
