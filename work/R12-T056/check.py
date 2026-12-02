#!/usr/bin/env python3
"""R12-T056: compare two ways of combining only the unpushed commits.

Guide: README.md, "I want to combine only unpushed commits".
Guide command:  (main)$ git rebase -i @{u}
Compared with:  (main)$ git reset --soft @{u} && git commit

Both workflows start from the same fixture (fixed dates make the commit IDs
identical, which the check asserts). Every difference stated in the README
table is asserted against refs, trees, the index or `git status`.

Run from the repository root:  python3 work/R12-T056/check.py
Exit status is 0 when every assertion holds, 1 when one fails and 2 when a
Git command fails unexpectedly. Results are written to evidence.json next to
this file.
"""

import json
import os
import platform
import subprocess
import sys
import tempfile
from pathlib import Path

TASK = "R12-T056"
HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parents[1]
NAME, EMAIL = "Course Student", "student@example.invalid"
FIXED_DATE = "2026-01-01T12:00:00+0000"

MSG_A = "A: create notes.txt"
MSG_B = "B: append beta to notes.txt"
MSG_C = "C: add todo.txt"
NEW_MSG = "Combine unpushed work"

# GIT_SEQUENCE_EDITOR: keep the first "pick" and turn every later one into
# "squash", which is what a person would type in the todo list.
SQUASH_EDITOR = """\
import sys
path = sys.argv[1]
with open(path) as fh:
    lines = fh.readlines()
picks = 0
for i, line in enumerate(lines):
    if line.startswith("pick "):
        picks += 1
        if picks > 1:
            lines[i] = "squash " + line[len("pick "):]
with open(path, "w") as fh:
    fh.writelines(lines)
"""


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
            "GIT_AUTHOR_DATE": FIXED_DATE,
            "GIT_COMMITTER_DATE": FIXED_DATE,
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
    topic at B; origin is a bare repo whose main is at A, so B and C are the
    unpushed commits and @{u} resolves to A."""
    root.mkdir()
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
        "C_tree": out(local, env, "rev-parse", "HEAD^{tree}"),
    }

    server = root / "server.git"
    git(root, env, "init", "-q", "--bare", "-b", "main", str(server))
    git(local, env, "remote", "add", "origin", server.as_uri())
    git(local, env, "push", "-q", "origin", f"{ids['A']}:refs/heads/main")
    git(local, env, "fetch", "-q", "origin")
    git(local, env, "branch", "-q", "--set-upstream-to=origin/main", "main")
    return local, server, ids


def remote_main(server, env):
    return out(server, env, "rev-parse", "refs/heads/main")


def run(tmp, checks, evidence):
    env = make_env(tmp)
    editor = tmp / "squash_editor.py"
    editor.write_text(SQUASH_EDITOR)
    rebase_env = dict(env, GIT_SEQUENCE_EDITOR=f'"{sys.executable}" "{editor}"', GIT_EDITOR="true")

    # Workflow 1: the guide's command.
    rb, rb_server, rb_ids = build_fixture(tmp / "rebase", env)
    # Workflow 2: the alternative.
    rs, rs_server, rs_ids = build_fixture(tmp / "reset", env)

    evidence["fixture_ids"] = {k: v for k, v in rb_ids.items()}
    checks.expect("both workflows start from identical fixtures", rb_ids, rs_ids)
    checks.expect("@{u} is commit A before either command", rb_ids["A"], out(rb, env, "rev-parse", "@{u}"))
    checks.expect(
        "unpushed commits are B and C",
        [rb_ids["C"], rb_ids["B"]],
        out(rb, env, "rev-list", "@{u}..HEAD").splitlines(),
    )

    # --- git rebase -i @{u} -------------------------------------------------
    git(rb, rebase_env, "rebase", "-i", "@{u}")
    rb_head = out(rb, env, "rev-parse", "HEAD")
    rb_msg = out(rb, env, "log", "-1", "--format=%B")
    checks.expect("rebase: new commit's parent is @{u} (A)", rb_ids["A"], out(rb, env, "rev-parse", "HEAD^"))
    checks.expect("rebase: one commit left above @{u}", "1", out(rb, env, "rev-list", "--count", "@{u}..HEAD"))
    checks.expect("rebase: tree equals the old tip C", rb_ids["C_tree"], out(rb, env, "rev-parse", "HEAD^{tree}"))
    checks.expect(
        "rebase: squash keeps both original messages",
        True,
        MSG_B in rb_msg and MSG_C in rb_msg,
    )
    checks.expect("rebase: nothing left staged or modified", "", out(rb, env, "status", "--porcelain"))
    checks.expect("rebase: remote main still at A", rb_ids["A"], remote_main(rb_server, env))

    # --- git reset --soft @{u} + commit --------------------------------------
    git(rs, env, "reset", "--soft", "@{u}")
    checks.expect("reset: HEAD moves straight to @{u} (A)", rs_ids["A"], out(rs, env, "rev-parse", "HEAD"))
    checks.expect("reset: index already holds C's tree", rs_ids["C_tree"], out(rs, env, "write-tree"))
    checks.expect(
        "reset: every unpushed change is staged",
        ["notes.txt", "todo.txt"],
        out(rs, env, "diff", "--cached", "--name-only").splitlines(),
    )
    checks.expect(
        "reset: status shows staged edits before the commit",
        ["M  notes.txt", "A  todo.txt"],
        git(rs, env, "status", "--porcelain").stdout.splitlines(),
    )
    git(rs, env, "commit", "-q", "-m", NEW_MSG)
    rs_head = out(rs, env, "rev-parse", "HEAD")
    rs_msg = out(rs, env, "log", "-1", "--format=%B")
    checks.expect("reset: new commit's parent is @{u} (A)", rs_ids["A"], out(rs, env, "rev-parse", "HEAD^"))
    checks.expect("reset: one commit left above @{u}", "1", out(rs, env, "rev-list", "--count", "@{u}..HEAD"))
    checks.expect("reset: tree equals the old tip C", rs_ids["C_tree"], out(rs, env, "rev-parse", "HEAD^{tree}"))
    checks.expect("reset: old messages are gone, only the new one", NEW_MSG, rs_msg)
    checks.expect("reset: nothing left staged or modified", "", out(rs, env, "status", "--porcelain"))
    checks.expect("reset: remote main still at A", rs_ids["A"], remote_main(rs_server, env))

    # --- results side by side -----------------------------------------------
    checks.expect(
        "same final tree from both workflows",
        out(rb, env, "rev-parse", "HEAD^{tree}"),
        out(rs, env, "rev-parse", "HEAD^{tree}"),
    )
    checks.expect("different commit IDs (messages differ)", True, rb_head != rs_head)

    # --- precondition: a dirty worktree ---------------------------------------
    drb, _, drb_ids = build_fixture(tmp / "rebase-dirty", env)
    (drb / "notes.txt").write_bytes(b"alpha\nbeta\nlocal edit\n")
    dirty = git(drb, rebase_env, "rebase", "-i", "@{u}", check=False)
    evidence["dirty_rebase"] = {"returncode": dirty.returncode, "stderr": dirty.stderr.strip()}
    checks.expect("dirty worktree: rebase -i refuses (non-zero exit)", True, dirty.returncode != 0)
    checks.expect("dirty worktree: rebase leaves HEAD at C", drb_ids["C"], out(drb, env, "rev-parse", "HEAD"))
    checks.expect("dirty worktree: rebase leaves the edit unstaged", [" M notes.txt"],
                  git(drb, env, "status", "--porcelain").stdout.splitlines())

    drs, _, drs_ids = build_fixture(tmp / "reset-dirty", env)
    (drs / "notes.txt").write_bytes(b"alpha\nbeta\nlocal edit\n")
    git(drs, env, "reset", "--soft", "@{u}")
    checks.expect("dirty worktree: reset --soft still moves HEAD to A", drs_ids["A"], out(drs, env, "rev-parse", "HEAD"))
    checks.expect("dirty worktree: reset --soft keeps the edit in the worktree", "alpha\nbeta\nlocal edit\n",
                  (drs / "notes.txt").read_text())

    evidence["results"] = {
        "rebase_commit": rb_head,
        "rebase_message": rb_msg,
        "reset_commit": rs_head,
        "reset_message": rs_msg,
        "final_tree": rb_ids["C_tree"],
    }


def check_readme(checks):
    """The edited guide section still has balanced fences, a regular table and
    its anchor/TOC entry."""
    lines = (REPO_ROOT / "README.md").read_text(encoding="utf-8").splitlines()
    heading = "#### I want to combine only unpushed commits"
    start = lines.index(heading)
    end, in_fence = len(lines), False
    for i in range(start + 1, len(lines)):
        if lines[i].startswith("```"):
            in_fence = not in_fence
        elif not in_fence and lines[i].startswith("#") and len(lines[i]) - len(lines[i].lstrip("#")) <= 4:
            end = i
            break
    section = lines[start:end]
    checks.expect("README: anchor kept above heading", '<a name="rebase-unpushed-commits"></a>', lines[start - 1])
    checks.expect("README: TOC still links the section", True,
                  "(#i-want-to-combine-only-unpushed-commits)" in "\n".join(lines[:start]))
    checks.expect("README: code fences balanced in section", 0,
                  sum(1 for l in section if l.startswith("```")) % 2)
    checks.expect("README: guide command still present", True, "(main)$ git rebase -i @{u}" in section)
    rows = [l for l in section if l.startswith("|")]
    checks.expect("README: comparison table present", True, len(rows) >= 3)
    checks.expect("README: every table row has the same column count", 1, len({r.count("|") for r in rows}))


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
            "fixture": "main: A creates notes.txt 'alpha\\n'; B appends 'beta\\n'; C adds todo.txt 'one\\n'; "
                       "topic at B; bare origin (file://) with main at A",
            "author": f"{NAME} <{EMAIL}>",
            "workflow_1": ["git rebase -i @{u}  (todo: pick B, squash C)"],
            "workflow_2": ["git reset --soft @{u}", f"git commit -m '{NEW_MSG}'"],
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
