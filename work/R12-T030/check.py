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
        run(["git", "commit", "-m", "Commit A"], repo)
        ca = run(["git", "rev-parse", "HEAD"], repo)
        with (repo / "notes.txt").open("a", encoding="utf-8") as f:
            f.write("beta\n")
        run(["git", "add", "notes.txt"], repo)
        run(["git", "commit", "-m", "Commit B"], repo)
        cb = run(["git", "rev-parse", "HEAD"], repo)
        run(["git", "branch", "topic", cb], repo)
        (repo / "todo.txt").write_text("one\n", encoding="utf-8")
        run(["git", "add", "todo.txt"], repo)
        run(["git", "commit", "-m", "Commit C"], repo)
        cc = run(["git", "rev-parse", "HEAD"], repo)
        run(["git", "push", "-u", "origin", "main"], repo)
        expected_notes_blob = run(["git", "rev-parse", ":notes.txt"], repo)
        expected_todo_blob = run(["git", "rev-parse", ":todo.txt"], repo)
        (repo / "notes.txt").write_text("alpha\nbeta\ndirty\n", encoding="utf-8")
        (repo / "todo.txt").write_text("one\ndirty\n", encoding="utf-8")
        dirty_notes_blob = run(["git", "hash-object", "notes.txt"], repo)
        assert dirty_notes_blob != expected_notes_blob
        run(["git", "checkout", "notes.txt"], repo)
        restored_notes_blob = run(["git", "hash-object", "notes.txt"], repo)
        still_dirty_todo_blob = run(["git", "hash-object", "todo.txt"], repo)
        status_after = run(["git", "status", "--short"], repo)
        head_after = run(["git", "rev-parse", "HEAD"], repo)
        assert head_after == cc
        assert restored_notes_blob == expected_notes_blob
        assert still_dirty_todo_blob != expected_todo_blob
        assert status_after == "M todo.txt"
        ev = {
            "task": "R12-T030",
            "tool_versions": {"git": gv, "python3": pv},
            "inputs": {"commits": {"A": ca, "B": cb, "C": cc}, "index_notes_blob": expected_notes_blob},
            "expected_vs_actual": {
                "restored_notes_blob_matches_index": {"expected": expected_notes_blob, "actual": restored_notes_blob, "pass": restored_notes_blob == expected_notes_blob},
                "todo_remains_modified": {"expected": "M todo.txt", "actual": status_after, "pass": status_after == "M todo.txt"},
                "head_unchanged": {"expected": cc, "actual": head_after, "pass": head_after == cc}
            }
        }
        (out_dir / "evidence.json").write_text(json.dumps(ev, indent=2) + "\n", encoding="utf-8")
        print("ALL R12-T030 CHECKS PASSED")

if __name__ == "__main__":
    main()
