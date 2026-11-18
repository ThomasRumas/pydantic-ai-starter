"""The rule-check gate must pass on the installed tree and fail on a violating scratch tree."""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

RUNNER = Path(".opencodereview/checks/rules-check.py")


def _repo_root() -> Path:
    return Path(__file__).resolve().parents[4]


def test_rule_runner_passes_on_the_installed_tree() -> None:
    root = _repo_root()
    # argv is fixed (this interpreter + this repo's runner), so S603 has nothing to guard.
    result = subprocess.run(  # noqa: S603
        [sys.executable, str(root / RUNNER)],
        cwd=root,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0
    assert "resolved 10/10" in result.stdout
    assert "no scaffolding" in result.stdout


def test_rule_runner_fails_on_a_violating_scratch_tree(tmp_path: Path) -> None:
    root = _repo_root()
    shutil.copytree(
        root / ".opencode/rules/fastapi/checks", tmp_path / ".opencode/rules/fastapi/checks"
    )
    (tmp_path / "backend/src/scaffolding").mkdir(parents=True)
    (tmp_path / "backend/src/probe.py").write_text(
        "import os\n\nprint(os.getenv('X'))\n\nfrom fastapi import FastAPI\n\n"
        "first = FastAPI()\nsecond = FastAPI()\n",
        encoding="utf-8",
    )
    # same fixed argv, only tmp_path is a data argument -> still nothing for S603 to guard.
    result = subprocess.run(  # noqa: S603
        [sys.executable, str(root / RUNNER), "--root", str(tmp_path)],
        cwd=root,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 1
    assert "UNRESOLVED" in result.stdout
    assert "SCAFFOLDING" in result.stdout
