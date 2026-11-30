#!/usr/bin/env python3
"""Compare forking/pushing with git format-patch and git am for code contribution."""
import os, pathlib, subprocess, tempfile

def run(cwd, env, *args, check=True):
    return subprocess.run(["git", *args], cwd=cwd, env=env, text=True,
                          capture_output=True, check=check).stdout.strip()

def fixture(path):
    p = pathlib.Path(path)
    p.mkdir()
    env = os.environ.copy()
    env.update(
        GIT_AUTHOR_NAME="Course Student",
        GIT_AUTHOR_EMAIL="student@example.invalid",
        GIT_COMMITTER_NAME="Course Student",
        GIT_COMMITTER_EMAIL="student@example.invalid",
        GIT_AUTHOR_DATE="2026-01-01T00:00:00Z",
        GIT_COMMITTER_DATE="2026-01-01T00:00:00Z",
        GIT_CONFIG_GLOBAL=os.devnull,
        GIT_CONFIG_NOSYSTEM="1",
    )
    run(p, env, "init", "-b", "main")
    (p / "notes.txt").write_text("alpha\n")
    run(p, env, "add", "notes.txt")
    run(p, env, "commit", "-m", "A: create notes.txt")
    a = run(p, env, "rev-parse", "HEAD")

    with (p / "notes.txt").open("a") as f:
        f.write("beta\n")
    run(p, env, "commit", "-am", "B: append beta")
    b = run(p, env, "rev-parse", "HEAD")
    run(p, env, "branch", "topic", b)

    (p / "todo.txt").write_text("one\n")
    run(p, env, "add", "todo.txt")
    run(p, env, "commit", "-m", "C: add todo.txt")
    c = run(p, env, "rev-parse", "HEAD")
    return p, env, b, c

with tempfile.TemporaryDirectory(prefix="R12-T036-") as td:
    root = pathlib.Path(td)
    p1, e1, b1, c1 = fixture(root / "fork_flow")
    p2, e2, b2, c2 = fixture(root / "patch_flow")

    # Workflow 1: Hosted Fork and Branch Push (Guide workflow)
    bare = root / "fork.git"
    run(root, e1, "init", "--bare", str(bare))
    run(p1, e1, "remote", "add", "fork", f"file://{bare.resolve()}")
    run(p1, e1, "checkout", "topic")
    with (p1 / "notes.txt").open("a") as f:
        f.write("delta (contribution)\n")
    run(p1, e1, "commit", "-am", "D: contributor commit")
    d1 = run(p1, e1, "rev-parse", "HEAD")
    run(p1, e1, "push", "fork", "topic")
    remote_ref = run(p1, e1, "rev-parse", "refs/remotes/fork/topic")

    # Workflow 2: Decentralized git format-patch and git am (Alternative workflow)
    run(p2, e2, "checkout", "topic")
    with (p2 / "notes.txt").open("a") as f:
        f.write("delta (contribution)\n")
    run(p2, e2, "commit", "-am", "D: contributor commit")
    d2_orig = run(p2, e2, "rev-parse", "HEAD")
    assert d2_orig == d1, "Both workflows start with the exact same commit on topic"

    patches_dir = root / "patches"
    patches_dir.mkdir()
    patch_file = run(p2, e2, "format-patch", "-1", "HEAD", "-o", str(patches_dir))
    assert pathlib.Path(patch_file).exists(), "Patch file must be generated"

    # Maintainer receives and applies the patch in upstream repository
    upstream = root / "upstream_repo"
    run(root, e2, "clone", f"file://{p2.resolve()}", str(upstream))
    run(upstream, e2, "checkout", "-b", "review-topic", b2)
    e_maint = e2.copy()
    e_maint.update(
        GIT_COMMITTER_NAME="Maintainer",
        GIT_COMMITTER_EMAIL="maintainer@example.invalid",
    )
    run(upstream, e_maint, "am", patch_file)
    d2_am = run(upstream, e_maint, "rev-parse", "HEAD")

    # Assert observable differences:
    # 1. Fork push preserves exact commit SHA on remote ref
    assert remote_ref == d1
    # 2. git am produces a different commit SHA due to maintainer committer metadata
    assert d2_am != d1
    # 3. Both produce the identical tree object (exact same code changes)
    tree1 = run(p1, e1, "rev-parse", f"{d1}^{{tree}}")
    tree2 = run(upstream, e_maint, "rev-parse", f"{d2_am}^{{tree}}")
    assert tree1 == tree2
    # 4. Author metadata matches, but committer differs
    assert run(upstream, e_maint, "log", "-1", "--format=%an") == "Course Student"
    assert run(upstream, e_maint, "log", "-1", "--format=%cn") == "Maintainer"
    assert run(p1, e1, "log", "-1", "--format=%cn") == "Course Student"
    # 5. Status and branch facts
    assert run(p1, e1, "status", "--porcelain") == ""
    assert run(upstream, e_maint, "status", "--porcelain") == ""
    assert run(p1, e1, "rev-parse", "main") == c1
    assert run(p1, e1, "rev-parse", "topic~1") == b1
    assert run(p2, e2, "rev-parse", "topic~1") == b2

    print("PASS: both workflows start from equivalent fixtures (commits A, B, C; topic at B)")
    print("PASS: fork push preserves commit SHA (refs/remotes/fork/topic == d1), while format-patch/am produces new SHA with identical tree")
    print("PASS: author metadata preserved across both workflows; committer updated by git am; status and refs verified")
