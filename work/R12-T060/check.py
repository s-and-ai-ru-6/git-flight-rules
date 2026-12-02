#!/usr/bin/env python3
"""R12-T060: check the worked exercise for "I want to find a string in any commit".

Guide command anchor: git log -S "string to find"

The README exercise asks the reader to predict four `git log -S` results on a
small repository and then explains each one. This check builds that
repository, runs the four commands, and asserts:

* each command prints exactly the answer the README gives (the answers are
  also looked up in the README text, so the guide and the real output can't
  drift apart);
* the object behind each answer: B is the commit whose notes.txt blob takes
  the count of "beta" from 0 to 1, and B leaves the count of "alpha" at 1;
* `git log -S` moves no ref and leaves the index and working tree alone.

Run from the repository root:  python3 work/R12-T060/check.py
Exit status is 0 when every assertion holds, 1 when one fails and 2 when a
Git command fails unexpectedly. Results are written to evidence.json.
"""

import json
import os
import platform
import subprocess
import sys
import tempfile
from pathlib import Path

TASK = "R12-T060"
HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parents[1]
NAME, EMAIL = "Course Student", "student@example.invalid"

MSG_A = "A: create notes.txt"
MSG_B = "B: append beta to notes.txt"
MSG_C = "C: add todo.txt"

# (command args, expected stdout lines) -- mirrors the README exercise.
EXERCISE = [
    (["log", "-S", "beta", "--format=%s"], [MSG_B]),
    (["log", "-S", "alpha", "--format=%s"], [MSG_A]),
    (["log", "-S", "one", "--format=%s", "topic"], []),
    (["log", "-S", "one", "--all", "--source", "--format=%s %S"], [f"{MSG_C} refs/heads/main"]),
]


class Checks:
    def __init__(self):
        self.results = []

    def expect(self, name, expected, actual):
        self.results.append(
            {"check": name, "expected": expected, "actual": actual, "passed": expected == actual}
        )

    def failed(self):
        return [r for r in self.results if not r["passed"]]


def make_env(home):
    """Environment that ignores the user's global and system Git config."""
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    global_cfg = home / "empty-global.gitconfig"
    global_cfg.touch()
    env.update(
        {
            "HOME": str(home),
            "XDG_CONFIG_HOME": str(home / ".config"),
            "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_CONFIG_GLOBAL": str(global_cfg),
            "GIT_AUTHOR_NAME": NAME,
            "GIT_AUTHOR_EMAIL": EMAIL,
            "GIT_COMMITTER_NAME": NAME,
            "GIT_COMMITTER_EMAIL": EMAIL,
            "GIT_TERMINAL_PROMPT": "0",
            "LC_ALL": "C",
        }
    )
    return env


def git(cwd, env, *args, check=True):
    return subprocess.run(
        ["git", *args], cwd=cwd, env=env, capture_output=True, text=True, check=check
    )


def out(cwd, env, *args):
    return git(cwd, env, *args).stdout.strip()


def build_fixture(root, env):
    """main: A (notes.txt "alpha"), B (append "beta"), C (todo.txt "one");
    topic at B. No remote is needed for this guide."""
    local = root / "local"
    git(root, env, "init", "-q", "-b", "main", str(local))
    (local / "notes.txt").write_bytes(b"alpha\n")
    git(local, env, "add", "notes.txt")
    git(local, env, "commit", "-q", "-m", MSG_A)
    with open(local / "notes.txt", "ab") as fh:
        fh.write(b"beta\n")
    git(local, env, "commit", "-q", "-am", MSG_B)
    (local / "todo.txt").write_bytes(b"one\n")
    git(local, env, "add", "todo.txt")
    git(local, env, "commit", "-q", "-m", MSG_C)
    git(local, env, "branch", "topic", "HEAD~1")
    ids = {
        "A": out(local, env, "rev-parse", "HEAD~2"),
        "B": out(local, env, "rev-parse", "HEAD~1"),
        "C": out(local, env, "rev-parse", "HEAD"),
    }
    return local, ids


def state(local, env):
    return {
        "refs": out(local, env, "for-each-ref", "--format=%(refname) %(objectname)").splitlines(),
        "HEAD": out(local, env, "symbolic-ref", "HEAD"),
        "index_tree": out(local, env, "write-tree"),
        "status": out(local, env, "status", "--porcelain"),
    }


def run(tmp, checks, evidence):
    env = make_env(tmp)
    local, ids = build_fixture(tmp, env)
    evidence["fixture_ids"] = ids
    before = state(local, env)

    evidence["exercise"] = []
    for args, expected in EXERCISE:
        actual = git(local, env, *args).stdout.splitlines()
        evidence["exercise"].append({"command": "git " + " ".join(args), "expected": expected, "actual": actual})
        checks.expect(f"git {' '.join(args)}", expected, actual)

    # Same answers by commit ID, so the subjects aren't standing in for the objects.
    checks.expect("-S beta finds commit B by ID", [ids["B"]],
                  out(local, env, "log", "-S", "beta", "--format=%H").splitlines())
    checks.expect("-S alpha finds commit A by ID", [ids["A"]],
                  out(local, env, "log", "-S", "alpha", "--format=%H").splitlines())
    checks.expect("-S one --all finds commit C by ID", [ids["C"]],
                  out(local, env, "log", "-S", "one", "--all", "--format=%H").splitlines())

    # Why: the changed object behind each answer.
    checks.expect("B changes exactly one path, notes.txt", ["notes.txt"],
                  out(local, env, "diff-tree", "--no-commit-id", "--name-only", "-r", ids["B"]).splitlines())
    b_parent_blob = out(local, env, "rev-parse", f"{ids['B']}^:notes.txt")
    b_blob = out(local, env, "rev-parse", f"{ids['B']}:notes.txt")
    old_text = out(local, env, "cat-file", "-p", b_parent_blob)
    new_text = out(local, env, "cat-file", "-p", b_blob)
    evidence["notes_txt_blobs"] = {"before_B": b_parent_blob, "at_B": b_blob}
    checks.expect("notes.txt blob changes in B", True, b_parent_blob != b_blob)
    checks.expect("'beta' count in notes.txt goes 0 -> 1 in B", [0, 1], [old_text.count("beta"), new_text.count("beta")])
    checks.expect("'alpha' count in notes.txt stays 1 -> 1 in B", [1, 1], [old_text.count("alpha"), new_text.count("alpha")])
    checks.expect("C is not reachable from topic", False,
                  git(local, env, "merge-base", "--is-ancestor", ids["C"], "topic", check=False).returncode == 0)

    after = state(local, env)
    checks.expect("refs unchanged after the exercise", before["refs"], after["refs"])
    checks.expect("HEAD still on main", "refs/heads/main", after["HEAD"])
    checks.expect("index unchanged", before["index_tree"], after["index_tree"])
    checks.expect("worktree clean", "", after["status"])


def check_readme(checks):
    lines = (REPO_ROOT / "README.md").read_text(encoding="utf-8").splitlines()
    heading = "### I want to find a string in any commit"
    start = lines.index(heading)
    end, in_fence = len(lines), False
    for i in range(start + 1, len(lines)):
        if lines[i].startswith("```"):
            in_fence = not in_fence
        elif not in_fence and lines[i].startswith("#") and len(lines[i]) - len(lines[i].lstrip("#")) <= 3:
            end = i
            break
    section = lines[start:end]
    text = "\n".join(section)
    checks.expect("README: TOC still links the section", True,
                  "(#i-want-to-find-a-string-in-any-commit)" in "\n".join(lines[:start]))
    checks.expect("README: code fences balanced in section", 0,
                  sum(1 for l in section if l.startswith("```")) % 2)
    checks.expect("README: guide command still present", True, '$ git log -S "string to find"' in text)
    commands_in_readme = [
        "(main)$ git log -S beta --format=%s",
        "(main)$ git log -S alpha --format=%s",
        "(main)$ git log -S one --format=%s topic",
        "(main)$ git log -S one --all --source --format='%s %S'",
    ]
    checks.expect("README: all four exercise commands present", True, all(c in text for c in commands_in_readme))
    answers = [MSG_B, MSG_A, f"{MSG_C} refs/heads/main"]
    checks.expect("README: answers match the generated output", True, all(f"`{a}`" in text for a in answers))
    checks.expect("README: next section's anchor intact", '<a name="find-by-committer"></a>', lines[end - 1])


def main():
    checks = Checks()
    evidence = {
        "task": TASK,
        "tools": {
            "git": subprocess.run(["git", "--version"], capture_output=True, text=True, check=True).stdout.strip(),
            "python": platform.python_version(),
            "os": f"{platform.system()} {platform.release()}",
        },
        "inputs": {
            "fixture": "main: A creates notes.txt 'alpha\\n'; B appends 'beta\\n'; C adds todo.txt 'one\\n'; topic at B",
            "author": f"{NAME} <{EMAIL}>",
            "commit_messages": [MSG_A, MSG_B, MSG_C],
        },
    }
    status = 0
    try:
        with tempfile.TemporaryDirectory(prefix=f"{TASK}-") as tmp:
            run(Path(tmp), checks, evidence)
    except subprocess.CalledProcessError as exc:
        evidence["error"] = {"cmd": exc.cmd, "returncode": exc.returncode, "stderr": exc.stderr}
        print(f"git command failed: {exc.cmd}\n{exc.stderr}", file=sys.stderr)
        status = 2
    check_readme(checks)

    evidence["checks"] = checks.results
    (HERE / "evidence.json").write_text(json.dumps(evidence, indent=2) + "\n")
    for r in checks.results:
        print(("PASS " if r["passed"] else "FAIL ") + r["check"])
    failed = checks.failed()
    print(f"\n{len(checks.results) - len(failed)}/{len(checks.results)} checks passed")
    if failed and status == 0:
        status = 1
    return status


if __name__ == "__main__":
    sys.exit(main())
