"""Tests for which CI jobs a pull request may skip: .github/ci-changes.rules and the wiring of ci.yaml.

The decision and the verdict are gh-composite-actions' ci-changes and ci-result, tested there. Here:
every tracked file has a rule, and ci.yaml hands the two actions what they need. The workflows are
read as the lines prettier writes, so the tests need no YAML library; a layout they do not recognise
fails them.
"""

#
# MIT License
#
# Copyright (c) 2026 Roberto Leinardi
#
# Permission is hereby granted, free of charge, to any person obtaining a copy
# of this software and associated documentation files (the "Software"), to deal
# in the Software without restriction, including without limitation the rights
# to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
# copies of the Software, and to permit persons to whom the Software is
# furnished to do so, subject to the following conditions:
#
# The above copyright notice and this permission notice shall be included in all
# copies or substantial portions of the Software.
#
# THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
# IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
# FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
# AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
# LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
# OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
# SOFTWARE.
#

from __future__ import annotations

import re
import subprocess
from fnmatch import fnmatchcase
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
RULES = REPO_ROOT / ".github" / "ci-changes.rules"
CI = REPO_ROOT / ".github" / "workflows" / "ci.yaml"
WARM_UP = REPO_ROOT / ".github" / "workflows" / "pre-commit-warmup.yaml"

# The reviewdog jobs: annotation only, not needed by ci-result.
ANNOTATE_ONLY = {"actionlint", "pre-commit-hooks", "markdownlint", "mypy", "ruff", "shellcheck", "yamllint"}
UNLESS_UNAFFECTED = "${{ !cancelled() && needs.changes.outputs.code != 'false' }}"
# The only conditions a job that ci-result needs may have, each matching one of its skips.
CONDITIONS = {
    "template-check": UNLESS_UNAFFECTED,
    "template-clippy": UNLESS_UNAFFECTED,
    "conventional-commits": "github.event_name != 'push'",
}
SKIPS = "conventional-commits:non-pr template-check,template-clippy:code"


def parse_rules(text: str) -> list[tuple[str, str]]:
    """The (outputs, glob) pairs of a rules file, refusing a line ci-changes would not read."""
    rules = []
    for line in text.splitlines():
        if line.strip() and not line.startswith("#"):
            match = re.fullmatch(r"(none|code)  ([\w./@+*-]+)", line, re.ASCII)
            assert match is not None, f"not a rule: {line}"
            assert match[2].strip("*"), f"matches every path: {line}"
            rules.append((match[1], match[2]))
    return rules


def needed(rules: list[tuple[str, str]], path: str) -> str | None:
    """The outputs of the first rule matching path, or None, for which ci-changes runs everything."""
    return next((outputs for outputs, glob in rules if fnmatchcase(path, glob)), None)


def test_every_tracked_file_has_a_rule() -> None:
    rules = parse_rules(RULES.read_text(encoding="utf-8"))
    listed = subprocess.run(["git", "ls-files", "-z"], cwd=REPO_ROOT, capture_output=True, text=True, check=True)
    tracked = [path for path in listed.stdout.split("\0") if path]
    assert tracked
    assert [path for path in tracked if needed(rules, path) is None] == []

    read_by_the_template_jobs = {
        path for path in tracked if path.startswith("skills/gtk-rs-new-app/") or path in {".github/workflows/ci.yaml", ".github/ci-changes.rules"}
    }
    assert {path for path in tracked if needed(rules, path) == "code"} == read_by_the_template_jobs
    assert needed(rules, "unknown/file") is None


def jobs(workflow: str) -> dict[str, list[str]]:
    """Each job's lines, without comments and blank lines."""
    found: dict[str, list[str]] = {}
    lines: list[str] = []
    for line in workflow.partition("\njobs:\n")[2].splitlines():
        if match := re.fullmatch(r"  ([\w-]+):", line):
            lines = found.setdefault(match[1], [])
        elif line.strip() and not line.lstrip().startswith("#"):
            assert line.startswith("    "), f"not a job header: {line}"
            lines.append(line)
    return found


def value(lines: list[str], key: str) -> str | None:
    """What follows `key:` at the top level of a job, or None without it."""
    return next((line.partition(":")[2].strip() for line in lines if line.startswith(f"    {key}:")), None)


def needs(lines: list[str]) -> list[str]:
    inline = value(lines, "needs")
    if inline is None or inline:
        return [inline] if inline else []
    found = []
    for line in lines[lines.index("    needs:") + 1 :]:
        if not line.startswith("      - "):
            break
        found.append(line.removeprefix("      - "))
    return found


def steps(lines: list[str]) -> list[list[str]]:
    """Each step's lines, stripped of their indentation."""
    found: list[list[str]] = []
    for line in lines[lines.index("    steps:") + 1 :]:
        if line.startswith("      - "):
            found.append([])
        found[-1].append(line.strip().removeprefix("- "))
    return found


def uses(step: list[str], action: str) -> bool:
    return any(line.startswith(f"uses: {action}@") for line in step)


def changes_problems(changes: list[str]) -> list[str]:
    decision = steps(changes)
    if len(decision) != 2 or not uses(decision[0], "actions/checkout") or not uses(decision[1], "leinardi/gh-composite-actions/ci-changes"):
        return ["changes is not a checkout and ci-changes"]
    problems = []
    if "fetch-depth: 2" not in decision[0]:
        problems.append("changes does not fetch both parents of the merge commit")
    if "id: changes" not in decision[1] or "      code: ${{ steps.changes.outputs.code }}" not in changes:
        problems.append("changes does not declare its code output")
    return problems


def result_problems(result: list[str], required: set[str]) -> list[str]:
    verdict = steps(result)
    if len(verdict) != 1 or not uses(verdict[0], "leinardi/gh-composite-actions/ci-result"):
        return ["ci-result is not the ci-result action alone"]
    problems = []
    if value(result, "if") != "always()" or any(line.startswith("if:") for line in verdict[0]):
        problems.append("ci-result does not always judge")
    if set(needs(result)) != required:
        problems.append("ci-result does not need every job but the annotations")
    if f"jobs: {' '.join(needs(result))}" not in verdict[0] or "needs: ${{ toJSON(needs) }}" not in verdict[0]:
        problems.append("ci-result is not given its own needs")
    if f"skips: {SKIPS}" not in verdict[0]:
        problems.append("ci-result accepts other skips")
    return problems


def wiring_problems(ci: str, warm_up: str) -> list[str]:
    found = jobs(ci)
    required = set(found) - ANNOTATE_ONLY - {"ci-result"}
    problems = changes_problems(found["changes"]) + result_problems(found["ci-result"], required)
    for name in sorted(required):
        if value(found[name], "if") != CONDITIONS.get(name):
            problems.append(f"{name} has another condition")
        if needs(found[name]) != (["changes"] if CONDITIONS.get(name) == UNLESS_UNAFFECTED else []):
            problems.append(f"{name} has other needs")
    for name in sorted({*required, "ci-result"}):
        if any(line.strip().removeprefix("- ").startswith("continue-on-error:") for line in found[name]):
            problems.append(f"{name} can pass with a failed step")

    # The pre-commit cache's key holds the Python version, so every job that runs a hook names the
    # warm-up's exact release. The inline-comment actions set up a floating one when given none.
    users = [name for name, job in found.items() if name == "pre-commit-all" or "leinardi/gha-pre-commit-reviewdog-actions/" in "\n".join(job)]
    pythons = [python for name in users for python in re.findall(r"^ +python-version: (.+)$", "\n".join(found[name]), re.MULTILINE)]
    pythons += re.findall(r"^ +python_version: (.+)$", warm_up, re.MULTILINE)
    if len(pythons) != len(users) + 1 or len(set(pythons)) != 1 or not re.fullmatch(r'"3\.\d+\.\d+"', pythons[0]):
        problems.append(f"pre-commit's Python is not one exact release: {pythons}")
    return problems


def test_a_job_header_it_cannot_read_is_refused() -> None:
    with pytest.raises(AssertionError, match="not a job header"):
        jobs("on: push\njobs:\n  extra: # a gate\n    steps: []\n")


def test_the_template_jobs_skip_only_on_the_decision() -> None:
    assert wiring_problems(CI.read_text(encoding="utf-8"), WARM_UP.read_text(encoding="utf-8")) == []


@pytest.mark.parametrize(
    ("old", "new", "problem"),
    [
        ("/ci-changes@", "/other@", "changes is not a checkout and ci-changes"),
        ("          fetch-depth: 2\n", "          fetch-depth: 1\n", "changes does not fetch both parents of the merge commit"),
        ("code: ${{ steps.", "template: ${{ steps.", "changes does not declare its code output"),
        ("/ci-result@", "/other@", "ci-result is not the ci-result action alone"),
        ("if: always()", "if: success()", "ci-result does not always judge"),
        ("      - name: Check the needed jobs\n", "      - name: Check the needed jobs\n        if: false\n", "ci-result does not always judge"),
        ("      - test\n", "", "ci-result does not need every job but the annotations"),
        ("jobs: pre-commit-all test ", "jobs: pre-commit-all ", "ci-result is not given its own needs"),
        ("          skips: ", "          skips: test:code ", "ci-result accepts other skips"),
        (UNLESS_UNAFFECTED, "needs.changes.outputs.code == 'true'", "template-check has another condition"),
        ("github.event_name != 'push'", "github.event_name == 'pull_request'", "conventional-commits has another condition"),
        ("    needs: changes\n", "    needs: test\n", "template-check has other needs"),
        ("  test:\n", "  test:\n    continue-on-error: true\n", "test can pass with a failed step"),
        ('python-version: "3.', 'python-version: "4.', "pre-commit's Python is not one exact release"),
        ("head.sha }}\n          python-version: ", "head.sha }}\n          other: ", "pre-commit's Python is not one exact release"),
    ],
)
def test_each_broken_wiring_is_found(old: str, new: str, problem: str) -> None:
    ci = CI.read_text(encoding="utf-8")
    altered = ci.replace(old, new, 1)
    assert altered != ci
    assert any(found.startswith(problem) for found in wiring_problems(altered, WARM_UP.read_text(encoding="utf-8")))
