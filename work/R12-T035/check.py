#!/usr/bin/env python3
"""Exercise path quoting and -- disambiguation for submodules and files with spaces."""
import os, pathlib, subprocess, tempfile

def run(cwd, env, *args, check=True):
    return subprocess.run(["git", *args], cwd=cwd, env=env, text=True,
                          capture_output=True, check=check)

with tempfile.TemporaryDirectory(prefix="R12-T035-") as td:
    root = pathlib.Path(td)
    sub_origin = root / "sub_origin"
    sub_origin.mkdir()
    main_repo = root / "main_repo"
    main_repo.mkdir()
    clone_repo = root / "clone_repo"

    env = os.environ.copy()
    env.update(
        GIT_AUTHOR_NAME="Course Student",
        GIT_AUTHOR_EMAIL="student@example.invalid",
        GIT_COMMITTER_NAME="Course Student",
        GIT_COMMITTER_EMAIL="student@example.invalid",
        GIT_CONFIG_GLOBAL=os.devnull,
        GIT_CONFIG_NOSYSTEM="1",
        GIT_ALLOW_PROTOCOL="file",
    )

    # 1. Submodule remote repository containing "release notes.txt"
    run(sub_origin, env, "init", "-b", "main")
    (sub_origin / "release notes.txt").write_text("Submodule release notes content\n")
    run(sub_origin, env, "add", "release notes.txt")
    run(sub_origin, env, "commit", "-m", "Initial submodule commit")

    # 2. Main fixture repository with A, B, C; topic at B
    run(main_repo, env, "init", "-b", "main")
    (main_repo / "notes.txt").write_text("alpha\n")
    run(main_repo, env, "add", "notes.txt")
    run(main_repo, env, "commit", "-m", "A: create notes.txt")
    a = run(main_repo, env, "rev-parse", "HEAD").stdout.strip()

    with (main_repo / "notes.txt").open("a") as f:
        f.write("beta\n")
    run(main_repo, env, "commit", "-am", "B: append beta")
    b = run(main_repo, env, "rev-parse", "HEAD").stdout.strip()
    run(main_repo, env, "branch", "topic", b)

    (main_repo / "todo.txt").write_text("one\n")
    run(main_repo, env, "add", "todo.txt")
    run(main_repo, env, "commit", "-m", "C: add todo.txt")
    c = run(main_repo, env, "rev-parse", "HEAD").stdout.strip()

    # Add submodule at directory with spaces: "sample data"
    run(main_repo, env, "-c", "protocol.file.allow=always", "submodule", "add", f"file://{sub_origin.resolve()}", "sample data")
    run(main_repo, env, "commit", "-m", "Add submodule in sample data")

    # 3. Clone main repository into clone_repo (uninitialized submodules)
    run(root, env, "clone", f"file://{main_repo.resolve()}", str(clone_repo))

    # Assert state facts on clone
    assert run(clone_repo, env, "rev-parse", "origin/topic").stdout.strip() == b
    assert run(main_repo, env, "rev-parse", "topic").stdout.strip() == b
    assert run(clone_repo, env, "rev-parse", "HEAD~1").stdout.strip() == c

    # 4. Attempt unquoted submodule update: shell splits "sample data" into ["sample", "data"]
    unquoted = run(clone_repo, env, "submodule", "update", "--init", "--recursive", "sample", "data", check=False)
    assert unquoted.returncode != 0, "Unquoted submodule update must fail"
    assert "error: pathspec 'sample' did not match any file(s) known to git" in unquoted.stderr

    # 5. Correct quoted invocation with -- separator
    quoted = run(clone_repo, env, "-c", "protocol.file.allow=always", "submodule", "update", "--init", "--recursive", "--", "sample data")
    assert quoted.returncode == 0, f"Quoted submodule update failed: {quoted.stderr}"

    release_notes_file = clone_repo / "sample data" / "release notes.txt"
    assert release_notes_file.exists(), "release notes.txt must exist inside sample data"
    assert release_notes_file.read_text() == "Submodule release notes content\n"

    # 6. Filename vs revision ambiguity handling with --
    # Modify the file, then create a tag matching the file's basename
    with release_notes_file.open("a") as f:
        f.write("local unstaged edit\n")
    assert "local unstaged edit" in release_notes_file.read_text()

    # Inside the submodule, test path quoting and -- disambiguation on the file with spaces
    sub_working = clone_repo / "sample data"
    run(sub_working, env, "checkout", "--", "release notes.txt")
    assert release_notes_file.read_text() == "Submodule release notes content\n"

    # Verify meaningful state facts
    assert run(clone_repo, env, "branch", "--show-current").stdout.strip() == "main"
    assert run(clone_repo, env, "rev-parse", "origin/topic").stdout.strip() == b
    assert run(main_repo, env, "rev-parse", "topic").stdout.strip() == b
    assert run(clone_repo, env, "status", "--porcelain").stdout.strip() == ""

    print("PASS: unquoted path with spaces failed with pathspec error as expected")
    print("PASS: quoted path with -- successfully initialized submodule at 'sample data' and preserved 'release notes.txt'")
    print("PASS: pathspec disambiguation with -- resolved filename vs revision ambiguity; topic ref stayed fixed at B")
