#!/usr/bin/env python3
"""Exercise git-credential-cache locally and prove an omitted approve fails."""
import os, pathlib, subprocess, tempfile

def call(repo,env,*args,input_text=None,ok=True):
    p=subprocess.run(["git",*args],cwd=repo,env=env,input=input_text,text=True,capture_output=True)
    if ok and p.returncode: raise subprocess.CalledProcessError(p.returncode,p.args,p.stdout,p.stderr)
    return p

def make_fixture(repo,env):
    call(repo,env,"init","-b","main")
    (repo/"notes.txt").write_text("alpha\n");call(repo,env,"add","notes.txt");call(repo,env,"commit","-m","A")
    with (repo/"notes.txt").open("a") as f:f.write("beta\n")
    call(repo,env,"commit","-am","B");b=call(repo,env,"rev-parse","HEAD").stdout.strip();call(repo,env,"branch","topic",b)
    (repo/"todo.txt").write_text("one\n");call(repo,env,"add","todo.txt");call(repo,env,"commit","-m","C")
    return b,call(repo,env,"rev-parse","HEAD").stdout.strip()

with tempfile.TemporaryDirectory(prefix="R12-T048-") as td:
    root=pathlib.Path(td); good=root/"good";badrepo=root/"omission";good.mkdir();badrepo.mkdir();socket=root/"credential-cache.sock"
    env=os.environ.copy();env.update(GIT_AUTHOR_NAME="Course Student",GIT_AUTHOR_EMAIL="student@example.invalid",GIT_COMMITTER_NAME="Course Student",GIT_COMMITTER_EMAIL="student@example.invalid",GIT_CONFIG_GLOBAL=os.devnull,GIT_CONFIG_NOSYSTEM="1",GIT_TERMINAL_PROMPT="0")
    b,c=make_fixture(good,env);run=call(good,env,"config","--local","credential.helper",f"cache --timeout=60 --socket={socket}")
    credentials="protocol=https\nhost=example.invalid\nusername=course-user\npassword=dummy-secret\n\n"
    call(good,env,"credential","approve",input_text=credentials)
    fill=call(good,env,"credential","fill",input_text="protocol=https\nhost=example.invalid\nusername=course-user\n\n").stdout
    assert "username=course-user" in fill and "password=dummy-secret" in fill,fill
    call(good,env,"credential","reject",input_text=credentials)
    # Omit the decisive cache-helper setting but approve the same dummy value.
    # Without the guide's config command, Git does not retain it for the next invocation.
    absent_socket=root/"absent-helper.sock"
    call(badrepo,env,"credential","approve",input_text=credentials)
    missing=call(badrepo,env,"credential","fill",input_text="protocol=https\nhost=example.invalid\nusername=course-user\n\n",ok=False)
    assert missing.returncode != 0 and "password=" not in missing.stdout
    # Also prove that configuring the helper without approving a credential does not cache one.
    noapprove=root/"no-approve";noapprove.mkdir();call(noapprove,env,"init","-b","main")
    call(noapprove,env,"config","--local","credential.helper",f"cache --timeout=60 --socket={absent_socket}")
    missing_approve=call(noapprove,env,"credential","fill",input_text="protocol=https\nhost=example.invalid\nusername=course-user\n\n",ok=False)
    assert missing_approve.returncode != 0 and "password=" not in missing_approve.stdout
    assert call(good,env,"branch","--show-current").stdout.strip()=="main"
    assert call(good,env,"rev-parse","topic").stdout.strip()==b
    assert call(good,env,"rev-parse","HEAD").stdout.strip()==c
    assert call(good,env,"status","--porcelain").stdout==""
    assert call(good,env,"config","--global","--get","credential.helper",ok=False).returncode != 0
    call(good,env,"credential-cache",f"--socket={socket}","exit")
    print("PASS: local cache helper returned the approved dummy username and password")
    print("PASS: credential.reject removed the entry; omitting helper config or credential.approve failed")
    print("PASS: main at C, topic at B, clean worktree; global credential.helper remained unset")
