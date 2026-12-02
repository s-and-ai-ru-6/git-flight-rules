import json, subprocess, tempfile
from pathlib import Path

def run(cmd, cwd):
    return subprocess.run(cmd, cwd=cwd, text=True, capture_output=True, check=True).stdout.strip()

def main():
    out_dir = Path(__file__).resolve().parent
    gv = run(["git", "--version"], out_dir)
    pv = run(["python3", "--version"], out_dir)
    with tempfile.TemporaryDirectory() as tmp:
        tp = Path(tmp)
        bare = tp / "remote.git"
        bare.mkdir()
        run(["git", "init", "--bare", "-b", "main"], bare)
        repo = tp / "repo"
        repo.mkdir()
        run(["git", "init", "-b", "main"], repo)
        run(["git", "config", "--local", "user.name", "Course Student"], repo)
        run(["git", "config", "--local", "user.email", "student@example.invalid"], repo)
        run(["git", "remote", "add", "origin", bare.as_uri()], repo)
        (repo / "notes.txt").write_text("alpha\n", encoding="utf-8")
        run(["git", "add", "notes.txt"], repo)
        run(["git", "commit", "-m", "Commit A: create notes.txt"], repo)
        ca = run(["git", "rev-parse", "HEAD"], repo)
        with (repo / "notes.txt").open("a", encoding="utf-8") as f:
            f.write("beta\n")
        run(["git", "add", "notes.txt"], repo)
        run(["git", "commit", "-m", "Commit B: append beta"], repo)
        cb = run(["git", "rev-parse", "HEAD"], repo)
        run(["git", "branch", "topic", cb], repo)
        (repo / "todo.txt").write_text("one\n", encoding="utf-8")
        run(["git", "add", "todo.txt"], repo)
        run(["git", "commit", "-m", "Commit C: add todo.txt"], repo)
        cc = run(["git", "rev-parse", "HEAD"], repo)
        run(["git", "push", "-u", "origin", "main"], repo)
        run(["git", "checkout", "-b", "my-branch", "main"], repo)
        (repo / "feat1.txt").write_text("part 1\n", encoding="utf-8")
        run(["git", "add", "feat1.txt"], repo)
        run(["git", "commit", "-m", "WIP 1"], repo)
        (repo / "feat2.txt").write_text("part 2\n", encoding="utf-8")
        run(["git", "add", "feat2.txt"], repo)
        run(["git", "commit", "-m", "WIP 2"], repo)
        cur_branch = run(["git", "branch", "--show-current"], repo)
        pre_status = run(["git", "status", "--short"], repo)
        ahead_before = int(run(["git", "rev-list", "--count", "main..my-branch"], repo))
        assert cur_branch == "my-branch" and pre_status == "" and ahead_before == 2
        run(["git", "reset", "--soft", "main"], repo)
        staged = sorted(run(["git", "diff", "--cached", "--name-only"], repo).splitlines())
        assert staged == ["feat1.txt", "feat2.txt"]
        run(["git", "commit", "-am", "New awesome feature"], repo)
        ahead_after = int(run(["git", "rev-list", "--count", "main..my-branch"], repo))
        subj = run(["git", "log", "-1", "--format=%s"], repo)
        parent = run(["git", "rev-parse", "HEAD^"], repo)
        post_status = run(["git", "status", "--short"], repo)
        assert ahead_after == 1 and subj == "New awesome feature" and parent == cc and post_status == ""
        ev = {
            "task": "R12-T029",
            "tool_versions": {"git": gv, "python3": pv},
            "inputs": {"author": "Course Student <student@example.invalid>", "commits": {"A": ca, "B": cb, "C": cc}, "commits_ahead_before": ahead_before},
            "expected_vs_actual": {
                "prerequisites_verified": {"expected": {"branch": "my-branch", "clean": True}, "actual": {"branch": cur_branch, "clean": pre_status == ""}, "pass": True},
                "soft_reset_staged_files": {"expected": ["feat1.txt", "feat2.txt"], "actual": staged, "pass": staged == ["feat1.txt", "feat2.txt"]},
                "combined_commits_count_ahead_of_main": {"expected": 1, "actual": ahead_after, "pass": ahead_after == 1},
                "combined_commit_parent_is_main": {"expected": cc, "actual": parent, "pass": parent == cc}
            }
        }
        (out_dir / "evidence.json").write_text(json.dumps(ev, indent=2) + "\n", encoding="utf-8")
        print("ALL R12-T029 CHECKS PASSED")

if __name__ == "__main__":
    main()
