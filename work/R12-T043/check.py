import json
import subprocess
import tempfile
import platform
import re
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

def git_raw(repo, *args):
    res = subprocess.run(
        ["git", *args],
        cwd=repo,
        text=True,
        capture_output=True,
        check=True
    )
    return res.stdout

def main():
    results_dir = Path(__file__).parent

    with tempfile.TemporaryDirectory() as temp_path:
        repo = Path(temp_path)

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

        # Create annotated tag v1.0 pointing to commit B
        git(repo, "tag", "-a", "v1.0", "-m", "Release 1.0", commit_b)
        orig_tag_hash = git(repo, "rev-parse", "refs/tags/v1.0")
        orig_commit_hash = git(repo, "rev-parse", "refs/tags/v1.0^{commit}")
        orig_tree_hash = git(repo, "rev-parse", "refs/tags/v1.0^{tree}")

        # Commit C: adds todo.txt with "one\n"
        (repo / "todo.txt").write_text("one\n")
        git(repo, "add", "todo.txt")
        git(repo, "commit", "-m", "C")
        commit_c = git(repo, "rev-parse", "HEAD")

        # Simulate mistake: Delete tag v1.0
        git(repo, "tag", "-d", "v1.0")

        # Verify tag is deleted
        tags_after_del = git(repo, "tag", "-l").splitlines()
        assert "v1.0" not in tags_after_del

        # Find unreachable tag using git fsck --unreachable
        fsck_proc = subprocess.run(
            ["git", "fsck", "--unreachable"],
            cwd=repo,
            text=True,
            capture_output=True
        )
        fsck_output = fsck_proc.stdout + "\n" + fsck_proc.stderr

        tag_hashes = re.findall(r"unreachable tag ([0-9a-fA-F]+)", fsck_output)
        assert len(tag_hashes) > 0, "No unreachable tag found in fsck output"
        recovered_unreachable_hash = tag_hashes[0]

        # Execute recovery using git update-ref
        git(repo, "update-ref", "refs/tags/v1.0", recovered_unreachable_hash)

        # Collect state post-recovery
        recovered_tag_hash = git(repo, "rev-parse", "refs/tags/v1.0")
        recovered_commit_hash = git(repo, "rev-parse", "refs/tags/v1.0^{commit}")
        recovered_tree_hash = git(repo, "rev-parse", "refs/tags/v1.0^{tree}")
        notes_content_at_tag = git_raw(repo, "show", "refs/tags/v1.0:notes.txt")
        porcelain_status = git(repo, "status", "--porcelain")

        actual = {
            "head": git(repo, "rev-parse", "HEAD"),
            "branch": git(repo, "branch", "--show-current"),
            "topic": git(repo, "rev-parse", "topic"),
            "recovered_tag_hash": recovered_tag_hash,
            "recovered_commit": recovered_commit_hash,
            "recovered_tree": recovered_tree_hash,
            "notes_content_at_tag": notes_content_at_tag,
            "clean_worktree": len(porcelain_status) == 0
        }

        expected = {
            "head": commit_c,
            "branch": "main",
            "topic": commit_b,
            "recovered_tag_hash": orig_tag_hash,
            "recovered_commit": commit_b,
            "recovered_tree": orig_tree_hash,
            "notes_content_at_tag": "alpha\nbeta\n",
            "clean_worktree": True
        }

        checks = {
            key: actual[key] == expected[key]
            for key in expected
        }

        results = {
            "commits": {"A": commit_a, "B": commit_b, "C": commit_c},
            "original_tag_hash": orig_tag_hash,
            "recovered_unreachable_hash": recovered_unreachable_hash,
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
