#!/usr/bin/env python3
"""R12-T058: check the guide test for "I pulled from/into the wrong branch".

Runs tests/guides/pull_wrong_branch.py as a child process three times:

1. as written: must exit 0 with every state fact passing;
2. with --omit-reset (the guide's decisive `git reset --hard` skipped):
   must exit 1, and the HEAD/branch/index/worktree facts must fail;
3. with --pull-branch pointing at a branch that does not exist, so a Git
   child process fails: must exit 2.

After each run the temporary directory the test printed must be gone.

Run from the repository root:  python3 work/R12-T058/check.py
Exit status is 0 when every assertion holds and 1 otherwise. Results are
written to evidence.json next to this file.
"""

import json
import platform
import subprocess
import sys
import tempfile
from pathlib import Path

TASK = "R12-T058"
HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parents[1]
GUIDE_TEST = REPO_ROOT / "tests" / "guides" / "pull_wrong_branch.py"

RESET_FACTS = {
    "HEAD is back at B",
    "refs/heads/topic is back at B",
    "index matches B's tree",
    "todo.txt (from C) is gone from the worktree",
    "newest reflog entry is the reset",
}


class Checks:
    def __init__(self):
        self.results = []

    def expect(self, name, expected, actual):
        self.results.append(
            {"check": name, "expected": expected, "actual": actual, "passed": expected == actual}
        )

    def failed(self):
        return [r for r in self.results if not r["passed"]]


def run_guide_test(*extra):
    with tempfile.TemporaryDirectory(prefix=f"{TASK}-report-") as d:
        report_path = Path(d) / "report.json"
        proc = subprocess.run(
            [sys.executable, str(GUIDE_TEST), "--report", str(report_path), *extra],
            capture_output=True, text=True, cwd=REPO_ROOT,
        )
        report = json.loads(report_path.read_text()) if report_path.exists() else {}
    return proc, report


def facts_by_name(report):
    return {f["fact"]: f["passed"] for f in report.get("facts", [])}


def tmp_removed(report):
    """True when the child reported a temp directory and it no longer exists."""
    return bool(report.get("tmpdir")) and not Path(report["tmpdir"]).exists()


def public(report):
    """Report without the machine-specific temp path."""
    return {k: v for k, v in report.items() if k != "tmpdir"}


def check_readme(checks):
    lines = (REPO_ROOT / "README.md").read_text(encoding="utf-8").splitlines()
    heading = "### I pulled from/into the wrong branch"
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
    checks.expect("README: anchor kept above heading", '<a name="pull-wrong-branch"></a>', lines[start - 1])
    checks.expect("README: TOC still links the section", True,
                  "(#i-pulled-frominto-the-wrong-branch)" in "\n".join(lines[:start]))
    checks.expect("README: code fences balanced in section", 0,
                  sum(1 for l in section if l.startswith("```")) % 2)
    checks.expect("README: guide commands unchanged", True,
                  "(main)$ git reflog" in text and "$ git reset --hard c5bc55a" in text)
    checks.expect("README: links the guide test", True,
                  "(tests/guides/pull_wrong_branch.py)" in text)
    checks.expect("README: shows how to run it", True,
                  "$ python3 tests/guides/pull_wrong_branch.py" in text)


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
                       "topic at B; main and topic pushed to a bare file:// origin",
            "author": "Course Student <student@example.invalid>",
            "mistake": "(topic)$ git pull --no-rebase origin main",
            "guide_commands": ["git reflog", "git reset --hard <sha of the entry before the pull>"],
            "guide_test": "tests/guides/pull_wrong_branch.py",
        },
        "runs": {},
    }

    checks.expect("guide test file exists", True, GUIDE_TEST.is_file())

    # 1. as written
    ok, ok_report = run_guide_test()
    evidence["runs"]["as_written"] = public(ok_report)
    checks.expect("as written: exits 0", 0, ok.returncode)
    ok_facts = facts_by_name(ok_report)
    checks.expect("as written: asserts at least three state facts", True, len(ok_facts) >= 3)
    checks.expect("as written: every fact passes", True, bool(ok_facts) and all(ok_facts.values()))
    checks.expect("as written: temp directory removed", True, tmp_removed(ok_report))

    # 2. decisive command omitted
    omit, omit_report = run_guide_test("--omit-reset")
    evidence["runs"]["omit_reset"] = public(omit_report)
    checks.expect("omit reset: exits 1", 1, omit.returncode)
    failing = {name for name, passed in facts_by_name(omit_report).items() if not passed}
    checks.expect("omit reset: HEAD/ref/index/worktree/reflog facts fail", sorted(RESET_FACTS), sorted(failing & RESET_FACTS))
    checks.expect("omit reset: temp directory removed", True, tmp_removed(omit_report))

    # 3. a Git child process fails
    broken, broken_report = run_guide_test("--pull-branch", "no-such-branch")
    evidence["runs"]["git_failure"] = public(broken_report)
    checks.expect("git failure: exits 2", 2, broken.returncode)
    checks.expect("git failure: failing command is recorded", True,
                  "pull" in broken_report.get("git_error", {}).get("cmd", []))
    checks.expect("git failure: temp directory removed", True, tmp_removed(broken_report))

    check_readme(checks)

    evidence["checks"] = checks.results
    (HERE / "evidence.json").write_text(json.dumps(evidence, indent=2) + "\n")
    for r in checks.results:
        print(("PASS " if r["passed"] else "FAIL ") + r["check"])
    failed = checks.failed()
    print(f"\n{len(checks.results) - len(failed)}/{len(checks.results)} checks passed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
