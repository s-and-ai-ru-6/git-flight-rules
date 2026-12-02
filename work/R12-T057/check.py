#!/usr/bin/env python3
"""R12-T057: explain the failure in "Push a branch and a tag that have the same name".

Guide command anchors: git push origin <branch>
                       error: failed to push some refs to '<git server>'
                       git push origin refs/heads/<branch-name>

Violated precondition: the short name given to `git push` must resolve to one
local ref. Here `topic` is both a branch (at B) and a tag (at C), so
`git push origin topic` exits non-zero and the remote is left untouched. The
smallest correction is to spell out refs/heads/topic.

The check asserts on exit codes and on the refs in the bare remote, never on
the exact wording of Git's error, because that wording changes between Git
versions. The captured stderr is saved to evidence.json for reference only.

Run from the repository root:  python3 work/R12-T057/check.py
Exit status is 0 when every assertion holds, 1 when one fails and 2 when a
Git command fails unexpectedly.
"""

import json
import os
import platform
import subprocess
import sys
import tempfile
from pathlib import Path

TASK = "R12-T057"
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
    return env


def git(cwd, env, *args, check=True):
    return subprocess.run(
        ["git", *args], cwd=cwd, env=env, capture_output=True, text=True, check=check
    )


def out(cwd, env, *args):
    return git(cwd, env, *args).stdout.strip()


def build_fixture(root, env):
    """main: A (notes.txt "alpha"), B (append "beta"), C (todo.txt "one");
    topic at B; a bare file:// remote that already has main."""
    root.mkdir()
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
        "A": out(local, env, "rev-parse", "HEAD~2"),
        "B": out(local, env, "rev-parse", "HEAD~1"),
        "C": out(local, env, "rev-parse", "HEAD"),
    }
    server = root / "server.git"
    git(root, env, "init", "-q", "--bare", "-b", "main", str(server))
    git(local, env, "remote", "add", "origin", server.as_uri())
    git(local, env, "push", "-q", "origin", "main")
    return local, server, ids


def remote_refs(server, env):
    """{refname: object id} for every ref in the bare remote."""
    text = out(server, env, "for-each-ref", "--format=%(refname) %(objectname)")
    return dict(line.split(" ", 1) for line in text.splitlines())


def run(tmp, checks, evidence):
    env = make_env(tmp)

    # --- the failing case ----------------------------------------------------
    local, server, ids = build_fixture(tmp / "ambiguous", env)
    evidence["fixture_ids"] = ids
    git(local, env, "tag", "topic", "main")  # violate the precondition

    checks.expect(
        "precondition violated: refs/heads/topic and refs/tags/topic both exist locally",
        [f"{ids['B']} refs/heads/topic", f"{ids['C']} refs/tags/topic"],
        out(local, env, "show-ref", "topic").splitlines(),
    )
    before = remote_refs(server, env)
    bad = git(local, env, "push", "origin", "topic", check=False)
    after_bad = remote_refs(server, env)
    evidence["bad_push"] = {
        "command": "git push origin topic",
        "returncode": bad.returncode,
        "stderr_first_line": bad.stderr.strip().splitlines()[0] if bad.stderr.strip() else "",
    }
    checks.expect("bad push: git exits non-zero", True, bad.returncode != 0)
    checks.expect("bad push: remote refs unchanged", before, after_bad)
    checks.expect("bad push: no refs/heads/topic on the remote", False, "refs/heads/topic" in after_bad)

    # --- the correction -------------------------------------------------------
    fixed = git(local, env, "push", "origin", "refs/heads/topic", check=False)
    after_fix = remote_refs(server, env)
    evidence["fixed_push"] = {"command": "git push origin refs/heads/topic", "returncode": fixed.returncode}
    checks.expect("fixed push: git exits 0", 0, fixed.returncode)
    checks.expect("fixed push: remote refs/heads/topic is B", ids["B"], after_fix.get("refs/heads/topic"))
    checks.expect("fixed push: the tag was not pushed", False, "refs/tags/topic" in after_fix)
    checks.expect("fixed push: remote main untouched", ids["C"], after_fix.get("refs/heads/main"))

    tag_push = git(local, env, "push", "origin", "refs/tags/topic", check=False)
    after_tag = remote_refs(server, env)
    checks.expect("tag push: git exits 0", 0, tag_push.returncode)
    checks.expect("tag push: remote refs/tags/topic is C", ids["C"], after_tag.get("refs/tags/topic"))
    checks.expect("tag push: remote branch topic still B", ids["B"], after_tag.get("refs/heads/topic"))

    # --- a tag that only exists on the remote --------------------------------
    local2, server2, ids2 = build_fixture(tmp / "remote-tag-only", env)
    git(local2, env, "push", "-q", "origin", f"{ids2['C']}:refs/tags/topic")
    checks.expect("remote-only tag: no local tag called topic", "",
                  git(local2, env, "tag", "--list", "topic").stdout.strip())
    plain = git(local2, env, "push", "origin", "topic", check=False)
    refs2 = remote_refs(server2, env)
    evidence["remote_only_tag_push"] = {"command": "git push origin topic", "returncode": plain.returncode}
    checks.expect("remote-only tag: plain push exits 0", 0, plain.returncode)
    checks.expect("remote-only tag: remote refs/heads/topic is B", ids2["B"], refs2.get("refs/heads/topic"))
    checks.expect("remote-only tag: remote tag left at C", ids2["C"], refs2.get("refs/tags/topic"))


def check_readme(checks):
    lines = (REPO_ROOT / "README.md").read_text(encoding="utf-8").splitlines()
    heading = "### Push a branch and a tag that have the same name"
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
                  "(#push-a-branch-and-a-tag-that-have-the-same-name)" in "\n".join(lines[:start]))
    checks.expect("README: code fences balanced in section", 0,
                  sum(1 for l in section if l.startswith("```")) % 2)
    checks.expect("README: fix command still present", True, "git push origin refs/heads/<branch-name>" in text)
    checks.expect("README: troubleshooting example present", True, "git push origin refs/heads/topic" in text)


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
                       "topic at B; bare origin (file://) with main pushed",
            "author": f"{NAME} <{EMAIL}>",
            "violated_precondition": "git tag topic main (local branch and tag both named topic)",
            "commands": ["git push origin topic", "git push origin refs/heads/topic", "git push origin refs/tags/topic"],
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
