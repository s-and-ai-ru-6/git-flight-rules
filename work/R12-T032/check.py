import json
import os
import subprocess
import tempfile
from pathlib import Path


def run(cmd, cwd):
    res = subprocess.run(
        cmd,
        cwd=cwd,
        text=True,
        capture_output=True,
        check=True,
    )
    return res.stdout.strip()


def main():
    out_dir = Path(__file__).resolve().parent
    git_version = run(["git", "--version"], cwd=out_dir)

    with tempfile.TemporaryDirectory() as tmp:
        repo = Path(tmp) / "repo"
        repo.mkdir()

        # Initialize repo on branch main with required author identity
        run(["git", "init", "-b", "main"], cwd=repo)
        run(["git", "config", "user.name", "Course Student"], cwd=repo)
        run(["git", "config", "user.email", "student@example.invalid"], cwd=repo)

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

        # Create branch topic at B
        run(["git", "branch", "topic"], cwd=repo)

        # Commit C: adds todo.txt with "one\n"
        (repo / "todo.txt").write_text("one\n", encoding="utf-8")
        run(["git", "add", "todo.txt"], cwd=repo)
        run(["git", "commit", "-m", "Commit C: add todo.txt"], cwd=repo)
        commit_c = run(["git", "rev-parse", "HEAD"], cwd=repo)

        # Create dirty working tree & staged changes before stashing
        with (repo / "notes.txt").open("a", encoding="utf-8") as f:
            f.write("wip-unstaged\n")
        with (repo / "todo.txt").open("a", encoding="utf-8") as f:
            f.write("wip-staged\n")
        run(["git", "add", "todo.txt"], cwd=repo)

        pre_status = run(["git", "status", "--short"], cwd=repo)

        # Named operation: git stash push -m
        stash_msg = "WIP: notes and todo updates"
        run(["git", "stash", "push", "-m", stash_msg], cwd=repo)

        post_head = run(["git", "rev-parse", "HEAD"], cwd=repo)
        post_main = run(["git", "rev-parse", "refs/heads/main"], cwd=repo)
        post_topic = run(["git", "rev-parse", "refs/heads/topic"], cwd=repo)
        stash_ref = run(["git", "rev-parse", "refs/stash"], cwd=repo)
        stash_parent_0 = run(["git", "rev-parse", "refs/stash^1"], cwd=repo)
        stash_parent_1 = run(["git", "rev-parse", "refs/stash^2"], cwd=repo)
        stash_list = run(["git", "stash", "list"], cwd=repo)
        post_status = run(["git", "status", "--short"], cwd=repo)
        notes_after = (repo / "notes.txt").read_text(encoding="utf-8")
        todo_after = (repo / "todo.txt").read_text(encoding="utf-8")

        # Assertions verifying expected Git state transitions
        assert post_head == commit_c, f"Expected HEAD={commit_c}, got {post_head}"
        assert post_main == commit_c, f"Expected main={commit_c}, got {post_main}"
        assert post_topic == commit_b, f"Expected topic={commit_b}, got {post_topic}"
        assert stash_parent_0 == commit_c, "Stash base parent must be Commit C"
        assert stash_parent_1 != commit_c, "Index commit parent must record staged index tree"
        assert stash_msg in stash_list, f"Stash message missing from stash list: {stash_list}"
        assert post_status == "", f"Working tree and index should be clean, got: {post_status}"
        assert notes_after == "alpha\nbeta\n", f"Unexpected notes.txt content: {notes_after!r}"
        assert todo_after == "one\n", f"Unexpected todo.txt content: {todo_after!r}"

        evidence = {
            "task": "R12-T032",
            "tool_versions": {
                "git": git_version,
            },
            "inputs": {
                "author": "Course Student <student@example.invalid>",
                "commits": {
                    "A": commit_a,
                    "B": commit_b,
                    "C": commit_c,
                },
                "branches": {
                    "main": post_main,
                    "topic": post_topic,
                },
                "pre_stash_status": pre_status.splitlines(),
                "command": f'git stash push -m "{stash_msg}"',
            },
            "expected_vs_actual": {
                "HEAD_unchanged_at_C": {"expected": commit_c, "actual": post_head, "pass": post_head == commit_c},
                "topic_unchanged_at_B": {"expected": commit_b, "actual": post_topic, "pass": post_topic == commit_b},
                "refs_stash_created": {"expected_parent": commit_c, "actual_stash": stash_ref, "actual_parent": stash_parent_0, "pass": stash_parent_0 == commit_c},
                "working_tree_and_index_clean": {"expected": "", "actual": post_status, "pass": post_status == ""},
                "stash_list_entry": {"expected_substring": stash_msg, "actual": stash_list, "pass": stash_msg in stash_list},
            },
        }

        (out_dir / "evidence.json").write_text(json.dumps(evidence, indent=2) + "\n", encoding="utf-8")
        print("ALL CHECKS PASSED")


if __name__ == "__main__":
    main()
