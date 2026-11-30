import json
import subprocess
import tempfile
import platform
from pathlib import Path

def git(repo, *args, check=True):
    res = subprocess.run(
        ["git", *args],
        cwd=repo,
        text=True,
        capture_output=True,
        check=check
    )
    return res.stdout.strip()

def main():
    results_dir = Path(__file__).parent

    with tempfile.TemporaryDirectory() as temp_path:
        temp = Path(temp_path)
        remote_dir = temp / "remote.git"
        local_dir = temp / "local"

        # Initialize bare remote repository
        git(temp, "init", "--bare", str(remote_dir))

        # Initialize local repository with branch main
        local_dir.mkdir()
        git(local_dir, "init", "-b", "main")
        git(local_dir, "config", "user.name", "Course Student")
        git(local_dir, "config", "user.email", "student@example.invalid")
        git(local_dir, "remote", "add", "origin", f"file://{remote_dir}")

        # Commit A: creates notes.txt with "alpha\n"
        (local_dir / "notes.txt").write_text("alpha\n")
        git(local_dir, "add", "notes.txt")
        git(local_dir, "commit", "-m", "A")
        commit_a = git(local_dir, "rev-parse", "HEAD")

        # Commit B: appends "beta\n"
        (local_dir / "notes.txt").write_text("alpha\nbeta\n")
        git(local_dir, "add", "notes.txt")
        git(local_dir, "commit", "-m", "B")
        commit_b = git(local_dir, "rev-parse", "HEAD")

        # Create branch topic at B
        git(local_dir, "branch", "topic", commit_b)

        # Commit C: adds todo.txt with "one\n" on main
        (local_dir / "todo.txt").write_text("one\n")
        git(local_dir, "add", "todo.txt")
        git(local_dir, "commit", "-m", "C")
        commit_c = git(local_dir, "rev-parse", "HEAD")

        # Push main and topic to remote
        git(local_dir, "push", "origin", "main", "topic")

        # Switch to branch topic
        git(local_dir, "checkout", "topic")

        # Commit D on topic: delete notes.txt
        git(local_dir, "rm", "notes.txt")
        git(local_dir, "commit", "-m", "D: delete notes.txt")
        commit_d = git(local_dir, "rev-parse", "HEAD")
        git(local_dir, "push", "origin", "topic")

        # Execute target commands: Find deleting commit and restore file
        deleting_commit = git(local_dir, "rev-list", "-n", "1", "HEAD", "--", "notes.txt")
        assert deleting_commit == commit_d, f"Expected {commit_d}, got {deleting_commit}"

        git(local_dir, "checkout", f"{deleting_commit}^", "--", "notes.txt")

        # Check state immediately after checkout (staged in index, restored in worktree)
        staged_files = git(local_dir, "diff", "--cached", "--name-only").splitlines()
        notes_content_restored = (local_dir / "notes.txt").read_text()
        head_before_commit = git(local_dir, "rev-parse", "HEAD")
        main_before_commit = git(local_dir, "rev-parse", "main")
        origin_main_before_commit = git(local_dir, "rev-parse", "origin/main")

        assert "notes.txt" in staged_files
        assert notes_content_restored == "alpha\nbeta\n"
        assert head_before_commit == commit_d
        assert main_before_commit == commit_c
        assert origin_main_before_commit == commit_c

        # Commit the restored file on topic
        git(local_dir, "commit", "-m", "E: restore notes.txt")
        commit_e = git(local_dir, "rev-parse", "HEAD")

        porcelain_status = git(local_dir, "status", "--porcelain")

        actual = {
            "head": git(local_dir, "rev-parse", "HEAD"),
            "branch": git(local_dir, "branch", "--show-current"),
            "topic": git(local_dir, "rev-parse", "topic"),
            "main": git(local_dir, "rev-parse", "main"),
            "origin_main": git(local_dir, "rev-parse", "origin/main"),
            "notes_content": (local_dir / "notes.txt").read_text(),
            "clean_worktree": len(porcelain_status) == 0
        }

        expected = {
            "head": commit_e,
            "branch": "topic",
            "topic": commit_e,
            "main": commit_c,
            "origin_main": commit_c,
            "notes_content": "alpha\nbeta\n",
            "clean_worktree": True
        }

        checks = {
            key: actual[key] == expected[key]
            for key in expected
        }

        results = {
            "commits": {"A": commit_a, "B": commit_b, "C": commit_c, "D": commit_d, "E": commit_e},
            "deleting_commit": deleting_commit,
            "expected": expected,
            "actual": actual,
            "checks": checks,
            "git_version": git(local_dir, "--version"),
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
