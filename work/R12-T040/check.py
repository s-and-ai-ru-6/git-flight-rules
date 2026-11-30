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

        # Create tag v1.0 and branch topic at B
        git(local_dir, "tag", "v1.0", commit_b)
        git(local_dir, "branch", "topic", commit_b)

        # Commit C: adds todo.txt with "one\n"
        (local_dir / "todo.txt").write_text("one\n")
        git(local_dir, "add", "todo.txt")
        git(local_dir, "commit", "-m", "C")
        commit_c = git(local_dir, "rev-parse", "HEAD")

        # Push main, topic, and tag v1.0 to remote
        git(local_dir, "push", "origin", "main", "topic", "v1.0")

        # Verify initial presence of tag locally and on remote
        tag_before_local = git(local_dir, "rev-parse", "refs/tags/v1.0")
        tag_before_remote = git(local_dir, "ls-remote", "--tags", "origin", "refs/tags/v1.0")
        assert tag_before_local == commit_b
        assert "refs/tags/v1.0" in tag_before_remote

        # Execute target commands: Delete tag locally and on remote
        git(local_dir, "tag", "-d", "v1.0")
        git(local_dir, "push", "origin", ":refs/tags/v1.0")

        # Verify post-deletion state
        local_tag_check = subprocess.run(
            ["git", "rev-parse", "--verify", "refs/tags/v1.0"],
            cwd=local_dir,
            capture_output=True,
            text=True
        )
        local_tag_deleted = (local_tag_check.returncode != 0)

        remote_tag_ls = git(local_dir, "ls-remote", "--tags", "origin", "refs/tags/v1.0")
        remote_tag_deleted = (len(remote_tag_ls) == 0)

        commit_b_check = subprocess.run(
            ["git", "cat-file", "-e", commit_b],
            cwd=local_dir,
            capture_output=True
        )
        commit_b_exists = (commit_b_check.returncode == 0)

        porcelain_status = git(local_dir, "status", "--porcelain")

        actual = {
            "head": git(local_dir, "rev-parse", "HEAD"),
            "branch": git(local_dir, "branch", "--show-current"),
            "topic": git(local_dir, "rev-parse", "topic"),
            "local_tag_deleted": local_tag_deleted,
            "remote_tag_deleted": remote_tag_deleted,
            "commit_b_exists": commit_b_exists,
            "clean_worktree": len(porcelain_status) == 0
        }

        expected = {
            "head": commit_c,
            "branch": "main",
            "topic": commit_b,
            "local_tag_deleted": True,
            "remote_tag_deleted": True,
            "commit_b_exists": True,
            "clean_worktree": True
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
