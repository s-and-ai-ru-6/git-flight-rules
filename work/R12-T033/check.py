import json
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
        tmp_path = Path(tmp)
        remote_bare = tmp_path / "remote.git"
        remote_bare.mkdir()
        run(["git", "init", "--bare", "-b", "main"], cwd=remote_bare)

        repo = tmp_path / "repo"
        repo.mkdir()
        run(["git", "init", "-b", "main"], cwd=repo)
        run(["git", "config", "user.name", "Course Student"], cwd=repo)
        run(["git", "config", "user.email", "student@example.invalid"], cwd=repo)
        run(["git", "remote", "add", "origin", remote_bare.as_uri()], cwd=repo)

        (repo / "notes.txt").write_text("alpha\n", encoding="utf-8")
        run(["git", "add", "notes.txt"], cwd=repo)
        run(["git", "commit", "-m", "Commit A: create notes.txt"], cwd=repo)
        commit_a = run(["git", "rev-parse", "HEAD"], cwd=repo)

        with (repo / "notes.txt").open("a", encoding="utf-8") as f:
            f.write("beta\n")
        run(["git", "add", "notes.txt"], cwd=repo)
        run(["git", "commit", "-m", "Commit B: append beta"], cwd=repo)
        commit_b = run(["git", "rev-parse", "HEAD"], cwd=repo)

        run(["git", "branch", "topic"], cwd=repo)

        (repo / "todo.txt").write_text("one\n", encoding="utf-8")
        run(["git", "add", "todo.txt"], cwd=repo)
        run(["git", "commit", "-m", "Commit C: add todo.txt"], cwd=repo)
        commit_c = run(["git", "rev-parse", "HEAD"], cwd=repo)

        run(["git", "push", "-u", "origin", "main"], cwd=repo)

        run(["git", "checkout", "-b", "my-branch", "topic"], cwd=repo)
        (repo / "feature.txt").write_text("feature-work\n", encoding="utf-8")
        run(["git", "add", "feature.txt"], cwd=repo)
        run(["git", "commit", "-m", "Commit D: add feature.txt"], cwd=repo)
        commit_d = run(["git", "rev-parse", "HEAD"], cwd=repo)
        tree_before_rebase = run(["git", "rev-parse", "HEAD^{tree}"], cwd=repo)
        run(["git", "push", "-u", "origin", "my-branch"], cwd=repo)

        run(["git", "rebase", "main"], cwd=repo)
        rebased_head = run(["git", "rev-parse", "HEAD"], cwd=repo)
        assert rebased_head != commit_d

        recovery_point = run(["git", "rev-parse", "my-branch@{1}"], cwd=repo)
        assert recovery_point == commit_d

        run(["git", "merge", "--no-edit", "origin/my-branch"], cwd=repo)
        merged_head = run(["git", "rev-parse", "HEAD"], cwd=repo)

        run(["git", "branch", "recovered-pre-rebase", recovery_point], cwd=repo)
        recovered_tree = run(["git", "rev-parse", "recovered-pre-rebase^{tree}"], cwd=repo)
        recovered_notes = run(["git", "show", "recovered-pre-rebase:notes.txt"], cwd=repo) + "\n"
        recovered_feature = run(["git", "show", "recovered-pre-rebase:feature.txt"], cwd=repo) + "\n"

        run(["git", "push", "origin", "my-branch"], cwd=repo)
        remote_my_branch = run(["git", "rev-parse", "origin/my-branch"], cwd=repo)

        assert recovered_tree == tree_before_rebase
        assert recovered_notes == "alpha\nbeta\n"
        assert recovered_feature == "feature-work\n"
        assert remote_my_branch == merged_head

        evidence = {
            "task": "R12-T033",
            "tool_versions": {"git": git_version},
            "inputs": {
                "author": "Course Student <student@example.invalid>",
                "commits": {"A": commit_a, "B": commit_b, "C": commit_c, "D_pre_rebase": commit_d},
                "rebased_commit": rebased_head,
                "recovery_point": recovery_point,
            },
            "expected_vs_actual": {
                "reflog_recovery_point_matches_D": {"expected": commit_d, "actual": recovery_point, "pass": recovery_point == commit_d},
                "recovered_tree_matches_pre_rebase": {"expected": tree_before_rebase, "actual": recovered_tree, "pass": recovered_tree == tree_before_rebase},
                "non_force_push_updates_remote": {"expected": merged_head, "actual": remote_my_branch, "pass": remote_my_branch == merged_head},
            },
        }
        (out_dir / "evidence.json").write_text(json.dumps(evidence, indent=2) + "\n", encoding="utf-8")
        print("ALL CHECKS PASSED")


if __name__ == "__main__":
    main()
