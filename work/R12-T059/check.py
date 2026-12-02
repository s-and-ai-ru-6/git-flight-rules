#!/usr/bin/env python3
"""R12-T059: make the prerequisites of "I want to set my HEAD to track the
default remote branch" visible and check each one.

Guide command anchors: git branch -r
                       git remote set-head origin --auto

Every prerequisite in the README checklist has a setup step or an assertion
below: a repository with an `origin` remote, a reachable remote whose HEAD
names the wanted branch, and a fetched remote-tracking branch. The check also
shows what the command leaves alone (current branch, staged and unstaged
changes, local config) and that the user's global Git config is never read or
written: all config lives in temporary files.

Run from the repository root:  python3 work/R12-T059/check.py
Exit status is 0 when every assertion holds, 1 when one fails and 2 when a
Git command fails unexpectedly. Results are written to evidence.json.
"""

import hashlib
import json
import os
import platform
import subprocess
import sys
import tempfile
from pathlib import Path

TASK = "R12-T059"
HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parents[1]
NAME, EMAIL = "Course Student", "student@example.invalid"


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
    return env, global_cfg


def git(cwd, env, *args, check=True):
    return subprocess.run(
        ["git", *args], cwd=cwd, env=env, capture_output=True, text=True, check=check
    )


def out(cwd, env, *args):
    return git(cwd, env, *args).stdout.strip()


def user_global_config_digest():
    """Hash of the real user's global Git config, to prove it is untouched.
    Only the digest is compared; the contents are never stored."""
    paths = [Path(os.environ.get("HOME", "~")).expanduser() / ".gitconfig"]
    xdg = os.environ.get("XDG_CONFIG_HOME")
    paths.append(Path(xdg) / "git" / "config" if xdg else Path.home() / ".config" / "git" / "config")
    return {str(i): hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() else None
            for i, p in enumerate(paths)}


def build_fixture(root, env):
    """main: A (notes.txt "alpha"), B (append "beta"), C (todo.txt "one");
    topic at B. Matches the README's minimal setup."""
    local = root / "local"
    git(root, env, "init", "-q", "-b", "main", str(local))
    (local / "notes.txt").write_bytes(b"alpha\n")
    git(local, env, "add", "notes.txt")
    git(local, env, "commit", "-q", "-m", "A: create notes.txt")
    with open(local / "notes.txt", "ab") as fh:
        fh.write(b"beta\n")
    git(local, env, "commit", "-q", "-am", "B: append beta to notes.txt")
    (local / "todo.txt").write_bytes(b"one\n")
    git(local, env, "add", "todo.txt")
    git(local, env, "commit", "-q", "-m", "C: add todo.txt")
    git(local, env, "branch", "topic", "HEAD~1")
    ids = {
        "B": out(local, env, "rev-parse", "HEAD~1"),
        "C": out(local, env, "rev-parse", "HEAD"),
    }
    # README minimal setup, step by step.
    server = root / "server.git"
    git(root, env, "init", "-q", "--bare", "-b", "main", str(server))
    git(local, env, "remote", "add", "origin", server.as_uri())
    git(local, env, "push", "-q", "origin", "main", "topic")
    git(local, env, "fetch", "-q", "origin")
    git(local, env, "branch", "-q", "--set-upstream-to=origin/main", "main")
    git(local, env, "remote", "set-head", "origin", "topic")  # the wrong state from the guide
    return local, server, ids


def origin_head(local, env):
    return out(local, env, "symbolic-ref", "refs/remotes/origin/HEAD")


def snapshot(local, env):
    """Things set-head must not change."""
    return {
        "current_branch": out(local, env, "symbolic-ref", "HEAD"),
        "status": git(local, env, "status", "--porcelain").stdout.splitlines(),
        "staged_diff": out(local, env, "diff", "--cached"),
        "local_config": sorted(out(local, env, "config", "--local", "--list").splitlines()),
    }


def run(tmp, checks, evidence):
    env, global_cfg = make_env(tmp)
    local, server, ids = build_fixture(tmp, env)
    evidence["fixture_ids"] = ids

    # Staged and unstaged edits that must survive the command.
    (local / "notes.txt").write_bytes(b"alpha\nbeta\nstaged\n")
    git(local, env, "add", "notes.txt")
    (local / "todo.txt").write_bytes(b"one\nunstaged\n")

    # --- prerequisites -------------------------------------------------------
    checks.expect("prereq: inside a Git working tree", "true", out(local, env, "rev-parse", "--is-inside-work-tree"))
    checks.expect("prereq: a remote called origin exists", ["origin"], out(local, env, "remote").splitlines())
    ls = out(local, env, "ls-remote", "--symref", "origin", "HEAD").splitlines()
    checks.expect("prereq: remote is reachable and its HEAD names main", "ref: refs/heads/main\tHEAD", ls[0] if ls else "")
    checks.expect("prereq: origin/main fetched", ids["C"], out(local, env, "rev-parse", "--verify", "refs/remotes/origin/main"))
    checks.expect("starting state: origin/HEAD points at origin/topic", "refs/remotes/origin/topic", origin_head(local, env))
    checks.expect("starting state: git branch -r shows it",
                  "origin/HEAD -> origin/topic", out(local, env, "branch", "-r").splitlines()[0].strip())

    before = snapshot(local, env)
    checks.expect("starting state: one staged and one unstaged change",
                  ["M  notes.txt", " M todo.txt"], before["status"])

    # --- the guide's command --------------------------------------------------
    auto = git(local, env, "remote", "set-head", "origin", "--auto")
    evidence["auto_output"] = (auto.stdout + auto.stderr).strip()
    checks.expect("--auto: origin/HEAD now points at origin/main", "refs/remotes/origin/main", origin_head(local, env))
    checks.expect("--auto: git branch -r shows it",
                  "origin/HEAD -> origin/main", out(local, env, "branch", "-r").splitlines()[0].strip())
    after = snapshot(local, env)
    checks.expect("--auto: current branch unchanged", before["current_branch"], after["current_branch"])
    checks.expect("--auto: staged and unstaged changes unchanged", before["status"], after["status"])
    checks.expect("--auto: staged content unchanged", before["staged_diff"], after["staged_diff"])
    checks.expect("--auto: local config unchanged (no config needed)", before["local_config"], after["local_config"])

    # --- a missing remote ----------------------------------------------------
    missing = git(local, env, "remote", "set-head", "upstream", "--auto", check=False)
    evidence["missing_remote"] = {"command": "git remote set-head upstream --auto", "returncode": missing.returncode}
    checks.expect("no such remote: command fails", True, missing.returncode != 0)
    checks.expect("no such remote: origin/HEAD untouched", "refs/remotes/origin/main", origin_head(local, env))

    # --- --auto copies whatever the remote says --------------------------------
    git(server, env, "symbolic-ref", "HEAD", "refs/heads/topic")
    git(local, env, "remote", "set-head", "origin", "--auto")
    checks.expect("remote HEAD is topic: --auto follows it to origin/topic",
                  "refs/remotes/origin/topic", origin_head(local, env))
    git(local, env, "remote", "set-head", "origin", "main")
    checks.expect("explicit set-head origin main overrides it", "refs/remotes/origin/main", origin_head(local, env))

    # --- config isolation ----------------------------------------------------
    checks.expect("temporary global config is still empty", 0, global_cfg.stat().st_size)


def check_readme(checks):
    lines = (REPO_ROOT / "README.md").read_text(encoding="utf-8").splitlines()
    heading = "### I want to set my HEAD to track the default remote branch"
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
    checks.expect("README: anchor kept above heading", '<a name="head-to-track-remote-branch"></a>', lines[start - 1])
    checks.expect("README: TOC still links the section", True,
                  "(#i-want-to-set-my-head-to-track-the-default-remote-branch)" in "\n".join(lines[:start]))
    checks.expect("README: code fences balanced in section", 0,
                  sum(1 for l in section if l.startswith("```")) % 2)
    checks.expect("README: guide command still present", True, "$ git remote set-head origin --auto" in text)
    checks.expect("README: precondition checklist present", True,
                  sum(1 for l in section if l.startswith("* ")) >= 4)
    checks.expect("README: minimal setup present", True, "git remote set-head origin topic" in text)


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
                       "topic at B; bare file:// origin with HEAD -> main; origin/HEAD set to topic",
            "author": f"{NAME} <{EMAIL}>",
            "commands": ["git branch -r", "git remote set-head origin --auto",
                         "git remote set-head upstream --auto", "git remote set-head origin main"],
        },
    }
    user_cfg_before = user_global_config_digest()
    status = 0
    tmp_paths = []
    try:
        with tempfile.TemporaryDirectory(prefix=f"{TASK}-") as tmp:
            tmp_paths += [tmp, os.path.realpath(tmp)]
            run(Path(tmp), checks, evidence)
    except subprocess.CalledProcessError as exc:
        evidence["error"] = {"cmd": exc.cmd, "returncode": exc.returncode, "stderr": exc.stderr}
        print(f"git command failed: {exc.cmd}\n{exc.stderr}", file=sys.stderr)
        status = 2
    checks.expect("your own global Git config is unchanged", user_cfg_before, user_global_config_digest())
    check_readme(checks)

    evidence["checks"] = [
        dict(r, expected="(digest)", actual="(digest)") if r["check"].startswith("your own global") else r
        for r in checks.results
    ]
    text = json.dumps(evidence, indent=2) + "\n"
    for path in sorted(set(tmp_paths), key=len, reverse=True):
        text = text.replace(path, "<tmp>")  # keep machine-specific paths out of the evidence
    (HERE / "evidence.json").write_text(text)
    for r in checks.results:
        print(("PASS " if r["passed"] else "FAIL ") + r["check"])
    failed = checks.failed()
    print(f"\n{len(checks.results) - len(failed)}/{len(checks.results)} checks passed")
    if failed and status == 0:
        status = 1
    return status


if __name__ == "__main__":
    sys.exit(main())
