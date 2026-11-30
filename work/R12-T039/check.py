import json
import subprocess
import tempfile
import platform
from pathlib import Path

def git(repo, *args, input_text=None):
    return subprocess.run(
        ["git", *args],
        cwd=repo,
        input=input_text,
        text=True,
        capture_output=True,
        check=True
    ).stdout.strip()

def main():
    results_dir = Path(__file__).parent

    with tempfile.TemporaryDirectory() as temp:
        repo = Path(temp)

        # 1. Initialize temporary repository with branch main
        git(repo, "init", "-b", "main")
        git(repo, "config", "user.name", "Course Student")
        git(repo, "config", "user.email", "student@example.invalid")

        # Commit A: creates notes.txt with "alpha\n"
        (repo / "notes.txt").write_text("alpha\n")
        git(repo, "add", "notes.txt")
        git(repo, "commit", "-m", "A")
        commit_a = git(repo, "rev-parse", "HEAD")

        # Commit B: appends "beta\n"
        (repo / "notes.txt").write_text("alpha\nbeta\n")
        git(repo, "add", "notes.txt")
        git(repo, "commit", "-m", "B")
        commit_b = git(repo, "rev-parse", "HEAD")

        # Create branch topic at B
        git(repo, "branch", "topic", commit_b)

        # Commit C: adds todo.txt with "one\n"
        (repo / "todo.txt").write_text("one\n")
        git(repo, "add", "todo.txt")
        git(repo, "commit", "-m", "C")
        commit_c = git(repo, "rev-parse", "HEAD")

        # Modify both files in working tree
        (repo / "notes.txt").write_text("alpha\nbeta\ngamma\n")
        (repo / "todo.txt").write_text("one\ntwo\n")

        # Execute target command: stash specific file
        git(repo, "stash", "push", "notes.txt")

        unstaged_files = git(repo, "diff", "--name-only").splitlines()
        stash_summary = git(repo, "stash", "show")
        stash_ref = git(repo, "rev-parse", "refs/stash")

        actual = {
            "head": git(repo, "rev-parse", "HEAD"),
            "branch": git(repo, "branch", "--show-current"),
            "topic": git(repo, "rev-parse", "topic"),
            "notes_content": (repo / "notes.txt").read_text(),
            "todo_content": (repo / "todo.txt").read_text(),
            "notes_clean": "notes.txt" not in unstaged_files,
            "todo_modified": "todo.txt" in unstaged_files,
            "stash_has_notes": "notes.txt" in stash_summary
        }

        expected = {
            "head": commit_c,
            "branch": "main",
            "topic": commit_b,
            "notes_content": "alpha\nbeta\n",
            "todo_content": "one\ntwo\n",
            "notes_clean": True,
            "todo_modified": True,
            "stash_has_notes": True
        }

        checks = {
            key: actual[key] == expected[key]
            for key in expected
        }

        results = {
            "commits": {"A": commit_a, "B": commit_b, "C": commit_c},
            "stash_ref": stash_ref,
            "expected": expected,
            "actual": actual,
            "checks": checks,
            "git_version": git(repo, "--version"),
            "python_version": platform.python_version()
        }

    results_dir.mkdir(parents=True, exist_ok=True)
    (results_dir / "results.json").write_text(
        json.dumps(results, indent=2) + "\n"
    )

    print(json.dumps(results, indent=2))

    if not all(checks.values()):
        raise SystemExit("FAILED: Git state verification")

    print("SUCCESS: All checks passed!")

if __name__ == "__main__":
    main()
