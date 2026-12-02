import json, os, subprocess, tempfile
from pathlib import Path

def run(cmd, cwd, env=None):
    merged = {**os.environ, **(env or {})}
    return subprocess.run(cmd, cwd=cwd, env=merged, text=True, capture_output=True, check=True).stdout.strip()

def setup_repo(base: Path):
    bare = base / "remote.git"
    bare.mkdir()
    run(["git", "init", "--bare", "-b", "main"], bare)
    repo = base / "repo"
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
    return repo, ca, cb, cc

def main():
    out_dir = Path(__file__).resolve().parent
    gv = run(["git", "--version"], out_dir)
    pv = run(["python3", "--version"], out_dir)
    with tempfile.TemporaryDirectory() as t1:
        r1, ca1, cb1, cc1 = setup_repo(Path(t1))
        run(["git", "checkout", "topic"], r1)
        run(["git", "checkout", "main"], r1)
        omit_anc = subprocess.run(["git", "merge-base", "--is-ancestor", cc1, "topic"], cwd=r1).returncode == 0
        assert not omit_anc, "Omitting rebase must not include commit C in topic"
    with tempfile.TemporaryDirectory() as t2:
        tp = Path(t2)
        r2, ca, cb, cc = setup_repo(tp)
        seq = tp / "seq.sh"
        seq.write_text("#!/usr/bin/env sh\n:\n", encoding="utf-8")
        seq.chmod(0o755)
        run(["git", "checkout", "topic"], r2)
        run(["git", "rebase", "-i", "main"], r2, {"GIT_SEQUENCE_EDITOR": str(seq)})
        rt = run(["git", "rev-parse", "topic"], r2)
        anc = subprocess.run(["git", "merge-base", "--is-ancestor", cc, "topic"], cwd=r2).returncode == 0
        notes_val = (r2 / "notes.txt").read_text(encoding="utf-8")
        todo_val = (r2 / "todo.txt").read_text(encoding="utf-8")
        status_val = run(["git", "status", "--short"], r2)
        assert rt != cb and anc and notes_val == "alpha\nbeta\n" and todo_val == "one\n" and status_val == ""
        ev = {
            "task": "R12-T028",
            "tool_versions": {"git": gv, "python3": pv},
            "inputs": {"author": "Course Student <student@example.invalid>", "commits": {"A": ca, "B": cb, "C": cc}, "topic_initial": cb},
            "expected_vs_actual": {
                "omit_decisive_rebase_lacks_C": {"expected": False, "actual": omit_anc, "pass": not omit_anc},
                "rebased_topic_has_C_ancestor": {"expected": True, "actual": anc, "pass": anc},
                "files_preserved": {"expected": {"notes.txt": "alpha\nbeta\n", "todo.txt": "one\n"}, "actual": {"notes.txt": notes_val, "todo.txt": todo_val}, "pass": True},
                "clean_worktree": {"expected": "", "actual": status_val, "pass": status_val == ""}
            }
        }
        (out_dir / "evidence.json").write_text(json.dumps(ev, indent=2) + "\n", encoding="utf-8")
        print("ALL R12-T028 CHECKS PASSED")

if __name__ == "__main__":
    main()
