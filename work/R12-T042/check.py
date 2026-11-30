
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

        git(repo, "init", "-b", "main")
        git(repo, "config", "user.name", "Course Student")
        git(repo, "config", "user.email", "student@example.invalid")

        # Commit A
        (repo / "notes.txt").write_text("alpha\n")
        git(repo, "add", "notes.txt")
        git(repo, "commit", "-m", "A")
        commit_a = git(repo, "rev-parse", "HEAD")

        # Commit B
        (repo / "notes.txt").write_text("alpha\nbeta\n")
        git(repo, "add", "notes.txt")
        git(repo, "commit", "-m", "B")
        commit_b = git(repo, "rev-parse", "HEAD")

        git(repo, "branch", "topic", commit_b)

        # Commit C
        (repo / "todo.txt").write_text("one\n")
        git(repo, "add", "todo.txt")
        git(repo, "commit", "-m", "C")
        commit_c = git(repo, "rev-parse", "HEAD")

        # Modify both files
        (repo / "notes.txt").write_text("alpha\nbeta\ngamma\n")
        (repo / "todo.txt").write_text("one\ntwo\n")

        # Stage all changes in each file using 'a'
        git(repo, "add", "-p", input_text="a\na\n")

        actual = {
            "head": git(repo, "rev-parse", "HEAD"),
            "branch": git(repo, "branch", "--show-current"),
            "topic": git(repo, "rev-parse", "topic"),
            "staged": git(repo, "diff", "--cached", "--name-only").splitlines(),
            "unstaged": git(repo, "diff", "--name-only").splitlines()
        }

        expected = {
            "head": commit_c,
            "branch": "main",
            "topic": commit_b,
            "staged": ["notes.txt", "todo.txt"],
            "unstaged": []
        }

        checks = {
            key: actual[key] == expected[key]
            for key in expected
        }

        results = {
            "commits": {"A": commit_a, "B": commit_b, "C": commit_c},
            "expected": expected,
            "actual": actual,
            "checks": checks,
            "git_version": git(repo, "--version"),
            "python_version": platform.python_version()
        }

    (results_dir / "results.json").write_text(
        json.dumps(results, indent=2) + "\n"
    )

    print(json.dumps(results, indent=2))

    if not all(checks.values()):
        raise SystemExit("FAILED: Git state verification")

    print("SUCCESS: All checks passed!")

if __name__ == "__main__":
    main()
