import json
import os
import subprocess
import tempfile
from pathlib import Path


def run(cmd, cwd, env=None):
    merged_env = os.environ.copy()
    if env:
        merged_env.update(env)
    res = subprocess.run(
        cmd,
        cwd=cwd,
        env=merged_env,
        text=True,
        capture_output=True,
        check=True,
    )
    return res.stdout.strip()


def setup_base_repo(tmp_path: Path):
    remote_bare = tmp_path / "remote.git"
    remote_bare.mkdir()
    run(["git", "init", "--bare", "-b", "main"], cwd=remote_bare)

    repo = tmp_path / "repo"
    repo.mkdir()
    run(["git", "init", "-b", "main"], cwd=repo)
    run(["git", "config", "user.name", "Course Student"], cwd=repo)
    run(["git", "config", "user.email", "student@example.invalid"], cwd=repo)
    run(["git", "remote", "add", "origin", remote_bare.as_uri()], cwd=repo)

    # Commit A: creates notes.txt with "alpha\n"
    (repo / "notes.txt").write_text("alpha\n", encoding="utf-8")
    run(["git", "add", "notes.txt"], cwd=repo)
    run(["git", "commit", "-m", "Commit A: create notes.txt"], cwd=repo)
    commit_a = run(["git", "rev-parse", "HEAD"], cwd=repo)

    # Commit B: appends "beta\n"
    with (repo / "notes.txt").open("a", encoding="utf-8") as f:
        f.write("beta\n")
    run(["git", "add", "notes.txt"], cwd=repo)
    run(["git", "commit", "-m", "Commit B: append beta"], cwd=repo)
    commit_b = run(["git", "rev-parse", "HEAD"], cwd=repo)

    # Branch topic at B
    run(["git", "branch", "topic", commit_b], cwd=repo)

    # Commit C: adds todo.txt with "one\n"
    (repo / "todo.txt").write_text("one\n", encoding="utf-8")
    run(["git", "add", "todo.txt"], cwd=repo)
    run(["git", "commit", "-m", "Commit C: add todo.txt"], cwd=repo)
    commit_c = run(["git", "rev-parse", "HEAD"], cwd=repo)

    run(["git", "push", "-u", "origin", "main"], cwd=repo)
    return repo, remote_bare, commit_a, commit_b, commit_c


def main():
    out_dir = Path(__file__).resolve().parent
    git_version = run(["git", "--version"], cwd=out_dir)
    py_version = run(["python3", "--version"], cwd=out_dir)

    # 1. Verify that omitting the decisive rebase leaves topic lacking commit C
    with tempfile.TemporaryDirectory() as tmp_omit:
        repo_omit, _, commit_a, commit_b, commit_c = setup_base_repo(Path(tmp_omit))
        run(["git", "checkout", "topic"], cwd=repo_omit)
        run(["git", "checkout", "main"], cwd=repo_omit)
        topic_without_rebase = run(["git", "rev-parse", "topic"], cwd=repo_omit)
        has_c_without_rebase = (
            subprocess.run(
                ["git", "merge-base", "--is-ancestor", commit_c, "topic"],
                cwd=repo_omit,
                capture_output=True,
            ).returncode
            == 0
        )
        assert topic_without_rebase == commit_b
        assert not has_c_without_rebase, "Omitting rebase must not make commit C an ancestor of topic"

    # 2. Run the decisive rebase of topic onto main and assert Git state facts
    with tempfile.TemporaryDirectory() as tmp_run:
        tmp_path = Path(tmp_run)
        repo, _, commit_a, commit_b, commit_c = setup_base_repo(tmp_path)
        run(["git", "checkout", "topic"], cwd=repo)
        run(["git", "checkout", "main"], cwd=repo)
        run(["git", "checkout", "topic"], cwd=repo)

        # Use non-interactive sequence editor so automated rebase runs cleanly
        seq_script = tmp_path / "seq.sh"
        seq_script.write_text("#!/usr/bin/env sh\n: \"$1\"\n", encoding="utf-8")
        seq_script.chmod(0o755)
        run(
            ["git", "rebase", "-i", "main"],
            cwd=repo,
            env={"GIT_SEQUENCE_EDITOR": str(seq_script)},
        )

        rebased_topic = run(["git", "rev-parse", "topic"], cwd=repo)
        main_tip = run(["git", "rev-parse", "main"], cwd=repo)
        is_c_ancestor = (
            subprocess.run(
                ["git", "merge-base", "--is-ancestor", commit_c, "topic"],
                cwd=repo,
                capture_output=True,
            ).returncode
            == 0
        )
        notes_content = run(["git", "show", "topic:notes.txt"], cwd=repo) + "\n"
        todo_content = run(["git", "show", "topic:todo.txt"], cwd=repo) + "\n"
        status_short = run(["git", "status", "--short"], cwd=repo)

        assert rebased_topic != commit_b, "Rebased topic commit must have a new object ID"
        assert main_tip == commit_c, "main must remain at commit C"
        assert is_c_ancestor, "Commit C must be an ancestor of rebased topic"
        assert notes_content == "alpha\nbeta\n", f"Unexpected notes.txt: {notes_content!r}"
        assert todo_content == "one\n", f"Unexpected todo.txt: {todo_content!r}"
        assert status_short == "", f"Working tree must be clean, got: {status_short!r}"

        evidence = {
            "task": "R12-T028",
            "tool_versions": {"git": git_version, "python3": py_version},
            "inputs": {
                "author": "Course Student <student@example.invalid>",
                "commits": {"A": commit_a, "B": commit_b, "C": commit_c},
                "topic_before_rebase": commit_b,
            },
            "expected_vs_actual": {
                "omitting_rebase_lacks_commit_c": {
                    "expected": False,
                    "actual": has_c_without_rebase,
                    "pass": has_c_without_rebase is False,
                },
                "rebased_topic_has_commit_c_ancestor": {
                    "expected": True,
                    "actual": is_c_ancestor,
                    "pass": is_c_ancestor is True,
                },
                "notes_and_todo_preserved": {
                    "expected": {"notes.txt": "alpha\nbeta\n", "todo.txt": "one\n"},
                    "actual": {"notes.txt": notes_content, "todo.txt": todo_content},
                    "pass": notes_content == "alpha\nbeta\n" and todo_content == "one\n",
                },
                "clean_working_tree": {
                    "expected": "",
                    "actual": status_short,
                    "pass": status_short == "",
                },
            },
        }
        (out_dir / "evidence.json").write_text(json.dumps(evidence, indent=2) + "\n", encoding="utf-8")
        print("ALL R12-T028 CHECKS PASSED")


if __name__ == "__main__":
    main()
